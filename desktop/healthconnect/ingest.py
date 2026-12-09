import gzip
import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import ssl
import subprocess
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import sync
from .db import DATA, config
from .importer import from_payload, store

DIR = DATA / "ingest"
CERT = DIR / "cert.pem"
KEY = DIR / "key.pem"
DEVICES = DIR / "devices.json"
PAIR = DIR / "pair.json"
SERVICE = "_healthconnect._tcp"
MAX_BODY = 64 << 20
LOCK = threading.Lock()


def port():
    return int(config().get("ingest_port", 8766))


def ensure_cert():
    DIR.mkdir(parents=True, exist_ok=True)
    DIR.chmod(0o700)
    if CERT.exists() and KEY.exists():
        return
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-keyout", str(KEY), "-out", str(CERT), "-days", "3650", "-subj", "/CN=health-connect-pc"],
                   check=True, capture_output=True)
    KEY.chmod(0o600)


def fingerprint():
    ensure_cert()
    der = ssl.PEM_cert_to_DER_cert(CERT.read_text())
    return hashlib.sha256(der).hexdigest().upper()


def short_fp(fp=None):
    fp = fp or fingerprint()
    return " ".join(fp[i:i + 4] for i in range(0, 16, 4))


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False))
    tmp.chmod(0o600)
    tmp.replace(path)


def devices():
    return read_json(DEVICES, {})


def remove_device(key):
    with LOCK:
        devs = devices()
        devs.pop(key, None)
        write_json(DEVICES, devs)


def new_pairing(minutes=5):
    code = f"{secrets.randbelow(10 ** 6):06d}"
    write_json(PAIR, {"code": code, "expires": time.time() + minutes * 60, "tries": 0})
    return code


def cancel_pairing():
    PAIR.unlink(missing_ok=True)


def token_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def lan_addresses():
    out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"], capture_output=True, text=True).stdout
    addrs = []
    for line in out.splitlines():
        parts = line.split()
        if parts[1].startswith(("docker", "br-", "veth", "virbr")):
            continue
        addrs.append(parts[3].split("/")[0])
    return addrs


def listening():
    try:
        with socket.create_connection(("127.0.0.1", port()), timeout=1):
            return True
    except OSError:
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "HealthConnectPC/1"
    sys_version = ""

    def log_message(self, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        ip = ipaddress.ip_address(self.client_address[0])
        return ip.is_private or ip.is_loopback or ip.is_link_local

    def body(self):
        size = int(self.headers.get("Content-Length") or 0)
        if size <= 0 or size > MAX_BODY:
            raise ValueError("tamanho inválido")
        raw = self.rfile.read(size)
        if self.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
            if len(raw) > MAX_BODY * 4:
                raise ValueError("tamanho inválido")
        return json.loads(raw)

    def do_GET(self):
        if not self.allowed():
            return self.send_json({"error": "rede não permitida"}, 403)
        if self.path == "/hello":
            return self.send_json({"name": socket.gethostname(), "version": 1})
        self.send_json({"error": "rota inexistente"}, 404)

    def do_POST(self):
        if not self.allowed():
            return self.send_json({"error": "rede não permitida"}, 403)
        try:
            if self.path == "/pair":
                return self.pair(self.body())
            if self.path == "/ingest":
                return self.ingest()
        except (ValueError, OSError, EOFError) as e:
            return self.send_json({"error": f"pedido inválido: {e}"}, 400)
        self.send_json({"error": "rota inexistente"}, 404)

    def pair(self, req):
        with LOCK:
            pending = read_json(PAIR, None)
            if not pending or pending["expires"] < time.time():
                cancel_pairing()
                return self.send_json({"error": "Abra 'Parear celular' no computador e tente de novo"}, 403)
            if not hmac.compare_digest(str(req.get("code", "")), pending["code"]):
                pending["tries"] += 1
                if pending["tries"] >= 5:
                    cancel_pairing()
                else:
                    write_json(PAIR, pending)
                return self.send_json({"error": "Código incorreto"}, 403)
            cancel_pairing()
            token = secrets.token_urlsafe(32)
            devs = devices()
            devs[token_key(token)] = {"device": str(req.get("device") or "Celular")[:80],
                                      "paired": datetime.now().isoformat(timespec="seconds"), "last_seen": None}
            write_json(DEVICES, devs)
        sync.log(True, f"Celular pareado: {devs[token_key(token)]['device']}")
        self.send_json({"token": token, "name": socket.gethostname()})

    def ingest(self):
        auth = self.headers.get("Authorization", "")
        key = token_key(auth[7:]) if auth.startswith("Bearer ") else ""
        if not key or key not in devices():
            return self.send_json({"error": "Celular não pareado"}, 401)
        payload = self.body()
        window = (int(payload["from"]), int(payload["to"]))
        if window[0] >= window[1]:
            raise ValueError("janela inválida")
        data, apps = from_payload(payload)
        with LOCK:
            summary = store(data, window)
            devs = devices()
            if key in devs:
                devs[key]["last_seen"] = datetime.now().isoformat(timespec="seconds")
                write_json(DEVICES, devs)
            state = sync.load_state()
            if apps:
                state["apps"] = apps
            state["received"] = datetime.now().isoformat(timespec="seconds")
            sync.save_state(state)
        days = round((window[1] - window[0]) / 86400000)
        msg = f"Recebido do celular ({days} dias): {summary}"
        sync.log(True, msg)
        self.send_json({"ok": True, "message": msg})


def publish(fp):
    try:
        return subprocess.Popen(["avahi-publish", "-s", f"Health Connect PC ({socket.gethostname()})", SERVICE,
                                 str(port()), f"fp={fp}", "v=1"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def main():
    ensure_cert()
    fp = fingerprint()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(CERT, KEY)
    server = ThreadingHTTPServer(("0.0.0.0", port()), Handler)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    avahi = publish(fp)
    print(f"Recebendo em {', '.join(lan_addresses())}:{port()} · {short_fp(fp)}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if avahi:
            avahi.terminate()


if __name__ == "__main__":
    main()
