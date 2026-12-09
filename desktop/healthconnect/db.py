import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
HOME = os.environ.get("HEALTH_CONNECT_HOME")
DATA = Path(HOME) / "data" if HOME else BASE / "data"
DB_PATH = DATA / "health.db"
CONFIG_PATH = Path(HOME) / "config.json" if HOME else BASE / "config.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS heart_rate (ts_ms INTEGER PRIMARY KEY, bpm REAL NOT NULL);
CREATE TABLE IF NOT EXISTS resting_hr (day TEXT PRIMARY KEY, bpm REAL NOT NULL);
CREATE TABLE IF NOT EXISTS steps (start_ms INTEGER, end_ms INTEGER, count INTEGER NOT NULL, PRIMARY KEY (start_ms, end_ms));
CREATE TABLE IF NOT EXISTS sleep_stage (start_ms INTEGER PRIMARY KEY, end_ms INTEGER NOT NULL, stage TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS spo2 (ts_ms INTEGER PRIMARY KEY, pct REAL NOT NULL);
CREATE TABLE IF NOT EXISTS exercise (start_ms INTEGER PRIMARY KEY, end_ms INTEGER NOT NULL, kind TEXT, calories REAL);
CREATE TABLE IF NOT EXISTS distance (start_ms INTEGER, end_ms INTEGER, meters REAL NOT NULL, PRIMARY KEY (start_ms, end_ms));
CREATE TABLE IF NOT EXISTS calories (start_ms INTEGER, end_ms INTEGER, kcal REAL NOT NULL, PRIMARY KEY (start_ms, end_ms));
CREATE TABLE IF NOT EXISTS sync_log (ts_ms INTEGER PRIMARY KEY, ok INTEGER NOT NULL, message TEXT);
"""

DEFAULT_CONFIG = {"steps_goal": 6000, "port": 8765}


def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    return con


def query(sql, args=()):
    with closing(connect()) as con:
        return con.execute(sql, args).fetchall()


def config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    return cfg
