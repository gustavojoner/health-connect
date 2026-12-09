from datetime import date, datetime, timedelta

from .db import config, query

STAGES = ("awake", "rem", "light", "deep")


def ms(dt):
    return int(dt.timestamp() * 1000)


def day_start(d, hours=0):
    return datetime.combine(d, datetime.min.time()).astimezone() + timedelta(hours=hours)


def day_range(d):
    return ms(day_start(d)), ms(day_start(d + timedelta(days=1)))


def night_range(d):
    return ms(day_start(d - timedelta(days=1), 18)), ms(day_start(d, 18))


def parse_day(q, key="date"):
    s = q.get(key)
    return date.fromisoformat(s) if s else date.today()


def period(q):
    end = parse_day(q, "end")
    days = max(1, min(366, int(q.get("days", 7))))
    return [end - timedelta(days=i) for i in range(days - 1, -1, -1)]


def heart_stats(d):
    a, b = day_range(d)
    rows = query("SELECT ts_ms, bpm FROM heart_rate WHERE ts_ms >= ? AND ts_ms < ? ORDER BY ts_ms", (a, b))
    rest = query("SELECT bpm FROM resting_hr WHERE day = ?", (d.isoformat(),))
    vals = [r[1] for r in rows]
    return {
        "points": rows,
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
        "avg": round(sum(vals) / len(vals)) if vals else None,
        "latest": vals[-1] if vals else None,
        "resting": rest[0][0] if rest else None,
    }


def steps_stats(d):
    a, b = day_range(d)
    rows = query("SELECT start_ms, end_ms, count FROM steps WHERE start_ms >= ? AND start_ms < ?", (a, b))
    hourly = [0] * 24
    for start, _end, n in rows:
        hourly[datetime.fromtimestamp(start / 1000).hour] += n
    granular = any(end - start <= 3600000 for start, end, _n in rows)
    return {"total": sum(hourly), "hourly": hourly, "granular": granular, "goal": config()["steps_goal"]}


def move_stats(d):
    a, b = day_range(d)
    meters = [0.0] * 24
    kcal = [0.0] * 24
    for table, col, acc in (("distance", "meters", meters), ("calories", "kcal", kcal)):
        for start, v in query(f"SELECT start_ms, {col} FROM {table} WHERE start_ms >= ? AND start_ms < ?", (a, b)):
            acc[datetime.fromtimestamp(start / 1000).hour] += v
    peak = max(range(24), key=lambda h: meters[h])
    return {
        "meters": meters,
        "kcal_hourly": kcal,
        "distance": sum(meters),
        "kcal": sum(kcal),
        "peak": peak if meters[peak] else None,
        "active_hours": sum(1 for m in meters if m >= 250),
    }


def sleep_stats(d):
    a, b = night_range(d)
    rows = query("SELECT start_ms, end_ms, stage FROM sleep_stage WHERE end_ms > ? AND end_ms <= ? ORDER BY start_ms", (a, b))
    totals = {s: 0 for s in STAGES}
    for s, e, st in rows:
        totals[st] = totals.get(st, 0) + (e - s) // 60_000
    asleep_segs = [r for r in rows if r[2] != "awake"]
    first = asleep_segs[0][0] if asleep_segs else None
    last = asleep_segs[-1][1] if asleep_segs else None
    wakes = sum(1 for st, en, stg in rows if stg == "awake" and first and first < st and en < last)
    hr = [v for (v,) in query("SELECT bpm FROM heart_rate WHERE ts_ms >= ? AND ts_ms <= ?", (first, last))] if first else []
    return {
        "segments": rows,
        "minutes": totals,
        "latency": (first - rows[0][0]) // 60_000 if first else None,
        "wakes": wakes,
        "hr_avg": round(sum(hr) / len(hr)) if hr else None,
        "hr_min": min(hr) if hr else None,
        "asleep": sum(v for k, v in totals.items() if k != "awake"),
        "start": rows[0][0] if rows else None,
        "end": rows[-1][1] if rows else None,
    }


def spo2_stats(d):
    a, b = night_range(d)
    vals = [r[0] for r in query("SELECT pct FROM spo2 WHERE ts_ms > ? AND ts_ms <= ?", (a, b))]
    return {
        "avg": round(sum(vals) / len(vals), 1) if vals else None,
        "min": min(vals) if vals else None,
        "max": max(vals) if vals else None,
    }


def exercises(d):
    a, b = day_range(d)
    rows = query("SELECT start_ms, end_ms, kind, calories FROM exercise WHERE start_ms >= ? AND start_ms < ? ORDER BY start_ms", (a, b))
    return [{"start": s, "end": e, "kind": k, "calories": c} for s, e, k, c in rows]


def summary(q):
    d = parse_day(q)
    last = query("SELECT ts_ms, ok, message FROM sync_log ORDER BY ts_ms DESC LIMIT 1")
    return {
        "date": d.isoformat(),
        "heart": heart_stats(d),
        "steps": steps_stats(d),
        "sleep": sleep_stats(d),
        "spo2": spo2_stats(d),
        "move": move_stats(d),
        "exercise": exercises(d),
        "last_sync": {"ts": last[0][0], "ok": bool(last[0][1]), "message": last[0][2]} if last else None,
    }


def trend(q):
    metric = q.get("metric", "steps")
    days = period(q)
    out = []
    for d in days:
        if metric == "steps":
            v = {"total": steps_stats(d)["total"]}
        elif metric == "heart":
            h = heart_stats(d)
            v = {k: h[k] for k in ("min", "max", "avg", "resting")}
            v["sleep_hr"] = sleep_stats(d)["hr_avg"]
        elif metric == "sleep":
            s = sleep_stats(d)
            v = {"asleep": s["asleep"], **s["minutes"], "start": s["start"], "end": s["end"], "hr_avg": s["hr_avg"]}
        elif metric == "move":
            m = move_stats(d)
            v = {"distance": m["distance"], "kcal": m["kcal"]}
        elif metric == "spo2":
            v = spo2_stats(d)
        else:
            raise ValueError(f"métrica desconhecida: {metric}")
        out.append({"date": d.isoformat(), **v})
    return {"metric": metric, "days": out}


ROUTES = {"summary": summary, "trend": trend}


def _avg(vals):
    vals = [v for v in vals if v]
    return sum(vals) / len(vals) if vals else None


def _hm(minutes):
    h, m = divmod(int(round(abs(minutes))), 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def insights(d):
    prev = [d - timedelta(days=i) for i in range(1, 8)]
    out = []
    steps = steps_stats(d)["total"]
    avg = _avg(steps_stats(p)["total"] for p in prev)
    if steps and avg:
        pct = round(steps * 100 / avg)
        if d == date.today():
            out.append(("steps", f"Até agora, {pct}% da sua média de {round(avg):,} passos por dia".replace(",", ".").replace("agora.", "agora,")))
        else:
            diff = pct - 100
            out.append(("steps", f"Passos {abs(diff)}% {'acima' if diff >= 0 else 'abaixo'} da sua média de {round(avg):,}".replace(",", ".")))
    s = sleep_stats(d)
    if s["asleep"]:
        avg = _avg(sleep_stats(p)["asleep"] for p in prev)
        if avg and abs(s["asleep"] - avg) >= 10:
            out.append(("sleep", f"Dormiu {_hm(s['asleep'] - avg)} {'a mais' if s['asleep'] > avg else 'a menos'} que a média das últimas noites"))
        deep = round(s["minutes"]["deep"] * 100 / s["asleep"])
        rem = round(s["minutes"]["rem"] * 100 / s["asleep"])
        tag = "dentro do esperado" if 13 <= deep <= 23 else "abaixo do esperado (13–23%)" if deep < 13 else "acima da média típica"
        out.append(("sleep", f"Sono profundo em {deep}% da noite, {tag}; REM em {rem}%"))
        if s["hr_avg"]:
            out.append(("heart", f"Coração a {s['hr_avg']} bpm em média dormindo, mínima de {round(s['hr_min'])}"))
    m = move_stats(d)
    if m["peak"] is not None:
        out.append(("steps", f"Mais ativo entre {m['peak']:02d}h e {m['peak'] + 1:02d}h, com {round(m['meters'][m['peak']])} m andados"))
    o = spo2_stats(d)
    if o["min"] is not None and o["min"] < 95:
        out.append(("spo2", f"Oxigênio chegou a {round(o['min'])}% durante a noite"))
    return out
