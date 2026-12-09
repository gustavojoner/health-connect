import json
import time
from contextlib import closing

from .db import DATA, connect

STATE = DATA / "state.json"


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False))


def log(ok, message):
    with closing(connect()) as con, con:
        con.execute("INSERT OR REPLACE INTO sync_log VALUES (?, ?, ?)", (int(time.time() * 1000), int(ok), message))


def last():
    with closing(connect()) as con:
        return con.execute("SELECT ts_ms, ok, message FROM sync_log ORDER BY ts_ms DESC LIMIT 1").fetchone()
