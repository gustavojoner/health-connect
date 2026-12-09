import random
from contextlib import closing
from datetime import date, datetime, timedelta

from .db import connect

MIN = 60_000


def ms(dt):
    return int(dt.timestamp() * 1000)


def local(d, h=0, m=0):
    return datetime.combine(d, datetime.min.time()).astimezone() + timedelta(hours=h, minutes=m)


def sleep_night(rng, wake_day):
    start = local(wake_day - timedelta(days=1), 23, rng.randint(0, 70))
    end = local(wake_day, 6, rng.randint(15, 75))
    stages, t, cycle = [], start, 0
    stages.append((t, t + timedelta(minutes=rng.randint(5, 15)), "light"))
    t = stages[-1][1]
    while t < end:
        cycle += 1
        deep = max(5, rng.randint(25, 45) - cycle * 8)
        rem = min(40, rng.randint(8, 15) + cycle * 5)
        for stage, dur in (("light", rng.randint(25, 45)), ("deep", deep), ("light", rng.randint(10, 20)), ("rem", rem)):
            nxt = min(end, t + timedelta(minutes=dur))
            if nxt > t:
                stages.append((t, nxt, stage))
            t = nxt
        if t < end and rng.random() < 0.4:
            nxt = min(end, t + timedelta(minutes=rng.randint(2, 8)))
            stages.append((t, nxt, "awake"))
            t = nxt
    return start, end, stages


def generate(days=45, seed=7):
    rng = random.Random(seed)
    today = date.today()
    hr, steps, sleep, spo2, ex, rest = [], [], [], [], [], []
    for i in range(days, -1, -1):
        d = today - timedelta(days=i)
        s_start, s_end, stages = sleep_night(rng, d)
        sleep += [(ms(a), ms(b), st) for a, b, st in stages]
        t = s_start
        while t < s_end:
            spo2.append((ms(t), round(rng.uniform(93, 99), 1)))
            t += timedelta(minutes=30)
        base = rng.uniform(54, 61)
        rest.append((d.isoformat(), round(base, 1)))
        workout = None
        if rng.random() < 0.55:
            ws = local(d, rng.choice([7, 12, 18, 19]), rng.randint(0, 50))
            we = ws + timedelta(minutes=rng.randint(25, 55))
            kind = rng.choice(["Caminhada", "Corrida", "Bicicleta"])
            workout = (ws, we)
            ex.append((ms(ws), ms(we), kind, round((we - ws).seconds / 60 * rng.uniform(5, 10))))
        limit = datetime.now().astimezone() if d == today else local(d + timedelta(days=1))
        t = local(d)
        while t < limit:
            asleep = t < s_end or t.hour >= 23
            bpm = base - rng.uniform(2, 6) if asleep else base + 14 + rng.gauss(0, 6)
            if workout and workout[0] <= t < workout[1]:
                bpm = rng.uniform(115, 150)
            hr.append((ms(t), round(bpm)))
            t += timedelta(minutes=5)
        for h in range(7, 23):
            bs = local(d, h)
            if bs >= limit:
                break
            n = int(max(0, rng.gauss(550, 300)))
            if workout and workout[0].hour == h:
                n += rng.randint(2000, 4000)
            steps.append((ms(bs), ms(bs + timedelta(hours=1)), n))
    with closing(connect()) as con, con:
        for table in ("heart_rate", "resting_hr", "steps", "sleep_stage", "spo2", "exercise"):
            con.execute(f"DELETE FROM {table}")
        con.executemany("INSERT INTO heart_rate VALUES (?, ?)", hr)
        con.executemany("INSERT INTO resting_hr VALUES (?, ?)", rest)
        con.executemany("INSERT INTO steps VALUES (?, ?, ?)", steps)
        con.executemany("INSERT INTO sleep_stage VALUES (?, ?, ?)", sleep)
        con.executemany("INSERT INTO spo2 VALUES (?, ?)", spo2)
        con.executemany("INSERT INTO exercise VALUES (?, ?, ?, ?)", ex)
    return len(hr)


if __name__ == "__main__":
    print(f"demo: {generate()} amostras de FC")
