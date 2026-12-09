import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .db import connect

PREFERRED_APPS = ("com.sec.android.app.shealth",)

SLEEP_STAGES = {1: "awake", 3: "awake", 7: "awake", 2: "light", 4: "light", 5: "deep", 6: "rem"}

EXERCISES = {
    0: "Treino", 2: "Badminton", 5: "Basquete", 8: "Ciclismo", 9: "Bicicleta ergométrica",
    10: "Bootcamp", 11: "Boxe", 13: "Calistenia", 16: "Dança", 25: "Elíptico",
    26: "Aula de exercício", 32: "Golfe", 33: "Respiração guiada", 36: "HIIT", 37: "Trilha",
    44: "Artes marciais", 48: "Pilates", 51: "Escalada", 53: "Remo", 54: "Remo ergométrico",
    56: "Corrida", 57: "Esteira", 64: "Futebol", 68: "Escadas", 69: "Simulador de escada",
    70: "Musculação", 71: "Alongamento", 73: "Natação em águas abertas", 74: "Natação",
    75: "Tênis de mesa", 76: "Tênis", 78: "Vôlei", 79: "Caminhada", 81: "Levantamento de peso",
    83: "Ioga",
}


class ImportFailed(Exception):
    pass


def extract(zip_path, workdir):
    with zipfile.ZipFile(zip_path) as z:
        members = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith((".db", ".sqlite"))]
        if not members:
            names = ", ".join(z.namelist()[:10])
            raise ImportFailed(f"Export sem banco SQLite. Conteúdo: {names}")
        member = max(members, key=lambda i: i.file_size)
        target = Path(workdir) / "healthconnect.db"
        with z.open(member) as src, open(target, "wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
    return target


class Source:
    def __init__(self, path):
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.tables = {r[0] for r in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.apps = {}
        self.used = set()
        if "application_info_table" in self.tables:
            self.apps = dict(self.con.execute("SELECT row_id, package_name FROM application_info_table"))

    def close(self):
        self.con.close()

    def has(self, *tables):
        return all(t in self.tables for t in tables)

    def columns(self, table):
        return {r[1] for r in self.con.execute(f'PRAGMA table_info("{table}")')}

    def app_filter(self, table, alias=""):
        if "app_info_id" not in self.columns(table):
            return "", ()
        counts = dict(self.con.execute(f'SELECT app_info_id, COUNT(*) FROM "{table}" GROUP BY app_info_id'))
        if len(counts) <= 1:
            self.used.update(self.apps.get(k) for k in counts if self.apps.get(k))
            return "", ()
        by_pkg = {self.apps.get(k): k for k in counts}
        chosen = next((by_pkg[p] for p in PREFERRED_APPS if p in by_pkg), max(counts, key=counts.get))
        if self.apps.get(chosen):
            self.used.add(self.apps[chosen])
        col = f"{alias}.app_info_id" if alias else "app_info_id"
        return f" WHERE {col} = ?", (chosen,)

    def rows(self, sql, table, alias=""):
        where, args = self.app_filter(table, alias)
        return self.con.execute(sql.replace("{where}", where), args).fetchall()


def local_day(ms):
    return datetime.fromtimestamp(ms / 1000).date().isoformat()


def kcal(energy):
    return None if energy is None else round(energy / 1000, 1)


def read_all(src):
    out = {}

    if src.has("steps_record_table"):
        out["steps"] = src.rows("SELECT start_time, end_time, SUM(count) FROM steps_record_table{where} GROUP BY start_time, end_time", "steps_record_table")

    if src.has("heart_rate_record_table", "heart_rate_record_series_table"):
        out["heart_rate"] = src.rows(
            "SELECT s.epoch_millis, AVG(s.beats_per_minute) FROM heart_rate_record_series_table s "
            "JOIN heart_rate_record_table r ON s.parent_key = r.row_id{where} GROUP BY s.epoch_millis",
            "heart_rate_record_table", "r",
        )

    if src.has("resting_heart_rate_record_table"):
        daily = {}
        for t, bpm in src.rows("SELECT time, beats_per_minute FROM resting_heart_rate_record_table{where} ORDER BY time", "resting_heart_rate_record_table"):
            daily[local_day(t)] = bpm
        out["resting_hr"] = list(daily.items())

    if src.has("oxygen_saturation_record_table"):
        out["spo2"] = src.rows("SELECT time, AVG(percentage) FROM oxygen_saturation_record_table{where} GROUP BY time", "oxygen_saturation_record_table")

    if src.has("sleep_session_record_table"):
        sessions = src.rows("SELECT row_id, start_time, end_time FROM sleep_session_record_table{where}", "sleep_session_record_table")
        stages = {}
        if src.has("sleep_stages_table"):
            for parent, s, e, kind in src.con.execute("SELECT parent_key, stage_start_time, stage_end_time, stage_type FROM sleep_stages_table"):
                if kind in SLEEP_STAGES and e > s:
                    stages.setdefault(parent, []).append((s, e, SLEEP_STAGES[kind]))
        segs = {}
        for row_id, s, e in sessions:
            for seg in stages.get(row_id) or [(s, e, "light")]:
                segs[seg[0]] = seg
        out["sleep_stage"] = list(segs.values())

    if src.has("distance_record_table"):
        out["distance"] = src.rows("SELECT start_time, end_time, SUM(distance) FROM distance_record_table{where} GROUP BY start_time, end_time", "distance_record_table")

    if src.has("active_calories_burned_record_table"):
        out["calories"] = [(s, e, (en or 0) / 1000) for s, e, en in src.rows(
            "SELECT start_time, end_time, SUM(energy) FROM active_calories_burned_record_table{where} GROUP BY start_time, end_time",
            "active_calories_burned_record_table")]

    if src.has("exercise_session_record_table"):
        energy = []
        if src.has("active_calories_burned_record_table"):
            energy = src.rows("SELECT start_time, end_time, energy FROM active_calories_burned_record_table{where}", "active_calories_burned_record_table")
        sessions = src.rows("SELECT start_time, end_time, exercise_type, title FROM exercise_session_record_table{where}", "exercise_session_record_table")
        ex = {}
        for s, e, kind, title in sessions:
            burned = sum(en for a, b, en in energy if a < e and b > s and en) or None
            ex[s] = (s, e, title or EXERCISES.get(kind, "Exercício"), kcal(burned))
        out["exercise"] = list(ex.values())

    return out


INSERTS = {
    "steps": "INSERT OR REPLACE INTO steps VALUES (?, ?, ?)",
    "heart_rate": "INSERT OR REPLACE INTO heart_rate VALUES (?, ?)",
    "resting_hr": "INSERT OR REPLACE INTO resting_hr VALUES (?, ?)",
    "spo2": "INSERT OR REPLACE INTO spo2 VALUES (?, ?)",
    "sleep_stage": "INSERT OR REPLACE INTO sleep_stage VALUES (?, ?, ?)",
    "exercise": "INSERT OR REPLACE INTO exercise VALUES (?, ?, ?, ?)",
    "distance": "INSERT OR REPLACE INTO distance VALUES (?, ?, ?)",
    "calories": "INSERT OR REPLACE INTO calories VALUES (?, ?, ?)",
}

LABELS = {
    "steps": "passos", "heart_rate": "FC", "resting_hr": "FC repouso",
    "spo2": "SpO₂", "sleep_stage": "sono", "exercise": "exercícios",
    "distance": "distância", "calories": "calorias",
}


def store(data, window=None):
    with closing(connect()) as con, con:
        for table, rows in data.items():
            if window is None:
                con.execute(f"DELETE FROM {table}")
            elif table == "resting_hr":
                con.execute("DELETE FROM resting_hr WHERE day BETWEEN ? AND ?", (local_day(window[0]), local_day(window[1] - 1)))
            else:
                col = "ts_ms" if table in ("heart_rate", "spo2") else "start_ms"
                con.execute(f"DELETE FROM {table} WHERE {col} >= ? AND {col} < ?", window)
            con.executemany(INSERTS[table], rows)
    return ", ".join(f"{len(rows)} {LABELS[t]}" for t, rows in data.items())


def pick(rows, used):
    counts = {}
    for r in rows:
        counts[r[-1]] = counts.get(r[-1], 0) + 1
    if not counts:
        return []
    chosen = next((p for p in PREFERRED_APPS if p in counts), max(counts, key=counts.get))
    used.add(chosen)
    return [r[:-1] for r in rows if r[-1] == chosen]


def from_payload(payload):
    rec = payload.get("records") or {}
    used = set()
    out = {}
    if "steps" in rec:
        out["steps"] = pick(rec["steps"], used)
    if "heart_rate" in rec:
        avg = {}
        for t, bpm in pick(rec["heart_rate"], used):
            avg.setdefault(t, []).append(bpm)
        out["heart_rate"] = [(t, sum(v) / len(v)) for t, v in avg.items()]
    if "resting_hr" in rec:
        daily = {}
        for t, bpm in sorted(pick(rec["resting_hr"], used)):
            daily[local_day(t)] = bpm
        out["resting_hr"] = list(daily.items())
    if "spo2" in rec:
        out["spo2"] = list({t: (t, pct) for t, pct in pick(rec["spo2"], used)}.values())
    if "sleep" in rec:
        segs = {}
        for s, e, stages in pick(rec["sleep"], used):
            parts = [(a, b, SLEEP_STAGES[k]) for a, b, k in stages if k in SLEEP_STAGES and b > a]
            for seg in parts or [(s, e, "light")]:
                segs[seg[0]] = seg
        out["sleep_stage"] = list(segs.values())
    for key in ("distance", "calories"):
        if key in rec:
            sums = {}
            for s, e, v in pick(rec[key], used):
                sums[(s, e)] = sums.get((s, e), 0) + (v or 0)
            out[key] = [(s, e, v) for (s, e), v in sums.items()]
    if "exercise" in rec:
        burned = out.get("calories", [])
        ex = {}
        for s, e, kind, title in pick(rec["exercise"], used):
            total = sum(v for a, b, v in burned if a < e and b > s) or None
            ex[s] = (s, e, title or EXERCISES.get(kind, "Exercício"), None if total is None else round(total, 1))
        out["exercise"] = list(ex.values())
    return out, sorted(used)


def import_zip(zip_path):
    with tempfile.TemporaryDirectory() as tmp:
        src = Source(extract(zip_path, tmp))
        try:
            data = read_all(src)
            apps = sorted(src.used)
        except sqlite3.Error as e:
            tables = ", ".join(sorted(t for t in src.tables if t.endswith("_table")))
            raise ImportFailed(f"Formato inesperado ({e}). Tabelas: {tables}") from e
        finally:
            src.close()
    if not data:
        raise ImportFailed("Export não tem nenhuma tabela conhecida")
    return store(data), apps
