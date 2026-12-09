import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import queries, sync
from .db import BASE, config

STATIC = BASE / "static"
HOST = "127.0.0.1"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC), **kwargs)

    def log_message(self, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            return super().do_GET()
        fn = queries.ROUTES.get(url.path[5:])
        if not fn:
            return self.send_json({"error": "rota inexistente"}, 404)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            self.send_json(fn(q))
        except ValueError as e:
            self.send_json({"error": str(e)}, 400)

    def do_POST(self):
        if self.path != "/api/sync":
            return self.send_json({"error": "rota inexistente"}, 404)
        if self.headers.get("X-Requested-With") != "health-connect":
            return self.send_json({"error": "origem não permitida"}, 403)
        row = sync.last()
        self.send_json({"ok": bool(row and row[1]), "message": row[2] if row else "Nenhum envio do celular ainda"})


def main():
    port = config()["port"]
    server = ThreadingHTTPServer((HOST, port), Handler)
    print(f"Dashboard em http://{HOST}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
