import json
from datetime import date, datetime, time, timedelta

from .db import config, query

DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def ms(d, t=time()):
    return int(datetime.combine(d, t).timestamp() * 1000)


def passos(d):
    return query("SELECT COALESCE(SUM(count), 0) FROM steps WHERE start_ms >= ? AND start_ms < ?", (ms(d), ms(d + timedelta(days=1))))[0][0]


def resumo():
    hoje = date.today()
    meta = config()["steps_goal"]
    semana = [{"dia": DIAS[d.weekday()], "valor": passos(d)} for d in (hoje - timedelta(days=i) for i in range(6, -1, -1))]
    fc = query("SELECT bpm, ts_ms FROM heart_rate ORDER BY ts_ms DESC LIMIT 1")
    fc_dia = query("SELECT MIN(bpm), MAX(bpm) FROM heart_rate WHERE ts_ms >= ?", (ms(hoje),))[0]
    inicio_sono = ms(hoje - timedelta(days=1), time(18))
    sono = query("SELECT COALESCE(SUM(end_ms - start_ms), 0) / 60000 FROM sleep_stage WHERE stage != 'awake' AND end_ms > ? AND end_ms <= ?", (inicio_sono, inicio_sono + 86400000))[0][0]
    spo2 = query("SELECT pct FROM spo2 ORDER BY ts_ms DESC LIMIT 1")
    sync = query("SELECT ts_ms, ok FROM sync_log ORDER BY ts_ms DESC LIMIT 1")
    return {
        "passos": semana[-1]["valor"],
        "meta": meta,
        "fc": round(fc[0][0]) if fc else None,
        "fc_hora": datetime.fromtimestamp(fc[0][1] / 1000).strftime("%H:%M") if fc else None,
        "fc_min": round(fc_dia[0]) if fc_dia[0] else None,
        "fc_max": round(fc_dia[1]) if fc_dia[1] else None,
        "sono_min": int(sono),
        "spo2": round(spo2[0][0]) if spo2 else None,
        "semana": semana,
        "sync": datetime.fromtimestamp(sync[0][0] / 1000).strftime("%d/%m %H:%M") if sync else None,
        "sync_ok": bool(sync[0][1]) if sync else None,
    }


if __name__ == "__main__":
    print(json.dumps(resumo(), ensure_ascii=False))
