import json
import subprocess
import sys
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from . import ingest, queries, sync
from .charts import BarChart, Hypnogram, LineChart, Ring, StackedBarChart, hex_rgb, hhmm, rounded_rect
from .db import CONFIG_PATH, DATA, config, query

APP_ID = "br.local.HealthConnect"
ICONS = Path(__file__).resolve().parent / "icons"

COLORS = {
    "steps": "#2bc955",
    "heart": "#ef4f6b",
    "sleep": "#08aeb0",
    "spo2": "#0491dc",
    "exercise": "#62c22a",
}
STAGE_COLORS = {"deep": "#066fb5", "light": "#3cb6e8", "rem": "#19c6b6", "awake": "#a6e05a"}
STAGE_NAMES = {"deep": "Profundo", "light": "Leve", "rem": "REM", "awake": "Acordado"}

WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro")

CSS = """
:root { --accent-bg-color: #0a9fd3; --accent-fg-color: #ffffff; --accent-color: #0786c4; }
.tint-steps { color: #2bc955; }
.tint-heart { color: #ef4f6b; }
.tint-sleep { color: #08aeb0; }
.tint-spo2 { color: #0491dc; }
.tint-exercise { color: #62c22a; }
.tile { padding: 0; transition: transform 160ms ease-out, box-shadow 160ms ease-out; }
.tile:hover { transform: translateY(-3px); box-shadow: 0 10px 24px alpha(#0a6b5c, 0.14), 0 0 0 1px alpha(#000000, 0.04); }
.hero-greet { font-family: "Nunito"; font-size: 24pt; font-weight: 900; }
.hero-date { font-size: 12pt; font-weight: 600; color: #0b8f86; }
.hero-phrase { font-size: 11pt; }
.tile-value { font-size: 22pt; font-weight: 700; }
.sleep-total { font-family: "Nunito"; font-size: 28pt; font-weight: 900; }
.sleep-eff { color: #0b8f86; font-weight: 600; }
.hero-value { font-size: 30pt; font-weight: 700; }
.sidebar-footer { padding: 8px 12px 10px; border: none; box-shadow: none; background: none; }
.footer-btn { color: rgba(255, 255, 255, 0.6); min-width: 28px; min-height: 28px; padding: 0; background: none; box-shadow: none; transition: color 150ms ease-out; }
.footer-btn:hover, .footer-btn:active, .footer-btn:checked { color: #ffffff; background: none; }
.footer-btn > button, .brand-side headerbar button { background: none; box-shadow: none; border: none; outline: none; color: inherit; }
.footer-btn > button:hover, .footer-btn > button:active, .footer-btn > button:checked, .footer-btn > button:focus { background: none; box-shadow: none; outline: none; color: #ffffff; }
.brand-side { background-image: linear-gradient(165deg, #22c25a 0%, #0fb3a6 48%, #0588d6 100%); color: #ffffff; }
.brand-side headerbar { background: none; box-shadow: none; color: #ffffff; }
.brand-side .navigation-sidebar { background: none; }
.brand-side .navigation-sidebar > row { color: #ffffff; font-weight: 600; }
.brand-side .navigation-sidebar > row:hover { background-color: rgba(255, 255, 255, 0.14); }
.brand-side .navigation-sidebar > row:selected { background-color: rgba(255, 255, 255, 0.26); }
.brand-side .sidebar-status { color: rgba(255, 255, 255, 0.6); }
.brand-title { font-family: "Nunito"; font-weight: 900; font-size: 12pt; letter-spacing: 1px; }
.pair-code { font-family: "Nunito"; font-weight: 900; font-size: 30pt; letter-spacing: 4px; color: #0b8f86; }
.brand-content { background-color: #eef9f6; }
.brand-content headerbar { background: none; box-shadow: none; }
.brand-content headerbar button, .brand-content headerbar button > image { background: none; box-shadow: none; outline: none; }
.brand-content headerbar button { color: alpha(#5b6b68, 0.6); transition: color 150ms ease-out; }
.brand-content headerbar button:hover, .brand-content headerbar button:active, .brand-content headerbar button:checked { color: #0fb3a6; }
.brand-content headerbar button:hover > image, .brand-content headerbar button:active > image { background: none; }
.brand-content headerbar button:disabled { color: alpha(#5b6b68, 0.25); }
.brand-content .card { border-radius: 16px; }
popover.cal-pop > contents { padding: 8px; border-radius: 16px; }
calendar.brand-cal { border: none; background: none; }
calendar.brand-cal > header { border: none; background: none; padding-bottom: 4px; }
calendar.brand-cal > header > button { color: #0fb3a6; background: none; box-shadow: none; }
calendar.brand-cal > header > button:hover { color: #0b8f86; background: none; }
calendar.brand-cal > header label { color: #0b8f86; font-weight: 700; }
calendar.brand-cal > grid > label.day-name { color: alpha(#5b6b68, 0.7); font-weight: 600; }
calendar.brand-cal > grid > label.day-number { border-radius: 99px; padding: 0; min-width: 32px; min-height: 32px; margin: 1px 3px; transition: background-color 120ms ease-out; }
calendar.brand-cal > grid > label.day-number:hover { background-color: alpha(#0fb3a6, 0.14); }
calendar.brand-cal > grid > label.today { color: #0b8f86; font-weight: 800; box-shadow: inset 0 0 0 1px alpha(#0fb3a6, 0.6); }
calendar.brand-cal > grid > label.other-month { color: alpha(currentColor, 0.3); }
calendar.brand-cal > grid > label:selected { background-image: none; background-color: alpha(#0fb3a6, 0.16); color: #0b8f86; font-weight: 700; box-shadow: none; outline: none; }
calendar.brand-cal > grid > label:focus { outline: none; }
.chip { border-radius: 9px; padding: 5px; }
.stage-list { background: transparent; }
.stage-list > row { background: transparent; padding-left: 0; padding-right: 0; }
.chip-steps { background-color: alpha(#2bc955, 0.16); }
.chip-heart { background-color: alpha(#ef4f6b, 0.14); }
.chip-sleep { background-color: alpha(#08aeb0, 0.16); }
.chip-spo2 { background-color: alpha(#0491dc, 0.14); }
.chip-exercise { background-color: alpha(#62c22a, 0.16); }
@media (prefers-color-scheme: dark) {
  .brand-content { background-color: #172321; }
}
"""


def num(v, digits=0):
    if v is None:
        return None
    if digits:
        return f"{v:.{digits}f}".replace(".", ",")
    return f"{int(round(v)):,}".replace(",", ".")


def dur(minutes):
    if not minutes:
        return None
    h, m = divmod(int(minutes), 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def long_date(d):
    today = date.today()
    if d == today:
        return "Hoje"
    if d == today - timedelta(days=1):
        return "Ontem"
    text = f"{WEEKDAYS[d.weekday()]}, {d.day} de {MONTHS[d.month - 1]}"
    return text if d.year == today.year else f"{text} de {d.year}"


def short_date(d):
    return f"{WEEKDAYS[d.weekday()][:3]}, {d:%d/%m}"


def trend_labels(dates):
    n = len(dates)
    if n <= 7:
        return [WEEKDAYS[d.weekday()][:3] for d in dates]
    step = 7 if n <= 31 else 15
    return [f"{d:%d/%m}" if (n - 1 - i) % step == 0 else "" for i, d in enumerate(dates)]


def label(text="", classes=(), **kw):
    return Gtk.Label(label=text, xalign=0, css_classes=list(classes), **kw)


def card(title=None, extra=None, spacing=16):
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"], hexpand=True, vexpand=True)
    inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, vexpand=True,
                    margin_top=18, margin_bottom=18, margin_start=20, margin_end=20)
    outer.append(inner)
    if title:
        head = Gtk.Box(spacing=12)
        head.append(label(title, ["heading"], hexpand=True, valign=Gtk.Align.CENTER))
        if extra:
            head.append(extra)
        inner.append(head)
    return outer, inner


def columns(*widgets, homogeneous=True):
    box = Gtk.Box(spacing=20, homogeneous=homogeneous, vexpand=True)
    for w in widgets:
        box.append(w)
    return box


def rows(*widgets):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, homogeneous=True, vexpand=True)
    for w in widgets:
        box.append(w)
    return box


def dot(color, size=10):
    area = Gtk.DrawingArea(content_width=size, content_height=size, valign=Gtk.Align.CENTER)
    rgb = hex_rgb(color)

    def draw(_a, cr, w, h):
        cr.set_source_rgb(*rgb)
        cr.arc(w / 2, h / 2, min(w, h) / 2, 0, 6.2832)
        cr.fill()

    area.set_draw_func(draw)
    return area


class Stat(Gtk.Box):
    def __init__(self, caption, hero=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.set_size_request(118, -1)
        self.append(label(caption, ["caption", "dim-label"]))
        row = Gtk.Box(spacing=5)
        self.value = label("–", ["hero-value" if hero else "title-2", "numeric"], valign=Gtk.Align.BASELINE_FILL)
        self.unit = label("", ["dim-label"], valign=Gtk.Align.BASELINE_FILL)
        row.append(self.value)
        row.append(self.unit)
        self.append(row)

    def set(self, value, unit=""):
        self.value.set_label(value if value is not None else "–")
        self.unit.set_label(unit if value is not None else "")


def stat_row(*captions):
    box = Adw.WrapBox(child_spacing=28, line_spacing=14)
    stats = [Stat(c) for c in captions]
    for s in stats:
        box.append(s)
    return box, stats


class Section:
    key = ""
    title = ""
    icon = ""

    def __init__(self, win):
        self.win = win
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, vexpand=True,
                           margin_top=20, margin_bottom=24, margin_start=24, margin_end=24)
        clamp = Adw.Clamp(maximum_size=1500, tightening_threshold=1200, child=self.box)
        self.widget = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp, vexpand=True)
        self.toggle = None
        self.build()

    def build(self):
        pass

    def period_toggle(self):
        group = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
        for n, text in ((7, "Semana"), (30, "Mês"), (90, "3 meses")):
            group.add(Adw.Toggle(name=str(n), label=text))
        group.set_active_name(str(self.win.days))
        group.connect("notify::active-name", lambda g, _p: self.win.set_period(int(g.get_active_name())))
        self.toggle = group
        return group

    def trend(self, metric):
        if self.toggle:
            self.toggle.set_active_name(str(self.win.days))
        data = queries.trend({"metric": metric, "days": self.win.days, "end": self.win.day.isoformat()})
        days = data["days"]
        dates = [date.fromisoformat(d["date"]) for d in days]
        return days, dates

    def update(self, day, data):
        pass


class Summary(Section):
    key, title, icon = "summary", "Resumo", "hc-summary-symbolic"

    def build(self):
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_bottom=4)
        self.greet = label("", ["hero-greet"])
        self.date = label("", ["hero-date"])
        self.phrase = label("", ["hero-phrase", "dim-label"], wrap=True, margin_top=6)
        hero.append(self.date)
        hero.append(self.greet)
        hero.append(self.phrase)
        self.box.append(hero)
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                min_children_per_line=3, max_children_per_line=3,
                                column_spacing=14, row_spacing=14)
        self.box.append(self.flow)
        self.tiles = {}
        self.fillers = []
        for key, title, icon, chart in (
            ("activity", "Passos", "hc-steps-symbolic", Meter(COLORS["steps"], 14)),
            ("heart", "Frequência cardíaca", "hc-heart-symbolic", LineChart(54, axes=False)),
            ("sleep", "Sono", "hc-sleep-symbolic", StageBar()),
            ("spo2", "Oxigênio no sangue", "hc-oxygen-symbolic", None),
            ("exercise", "Exercícios", "hc-exercise-symbolic", None),
        ):
            self.tiles[key] = self.tile(key, title, icon, chart)
        notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card"])
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                       margin_top=16, margin_bottom=16, margin_start=18, margin_end=18)
        body.append(label("Destaques", ["heading"]))
        self.notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, vexpand=True, valign=Gtk.Align.CENTER)
        body.append(self.notes)
        notes.append(body)
        self.flow.append(Gtk.FlowBoxChild(child=notes, focusable=False))
        box, inner = card("Passos nos últimos 7 dias")
        self.week = BarChart(COLORS["steps"], 60)
        inner.append(self.week)
        self.box.append(box)

    def tile(self, key, title, icon, chart):
        button = Gtk.Button(css_classes=["card", "tile"])
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                       margin_top=16, margin_bottom=16, margin_start=18, margin_end=18)
        head = Gtk.Box(spacing=8)
        tint = {"activity": "steps", "exercise": "exercise"}.get(key, key)
        chip = Gtk.Box(css_classes=["chip", f"chip-{tint}"], valign=Gtk.Align.CENTER)
        chip.append(Gtk.Image(icon_name=icon, css_classes=[f"tint-{tint}"]))
        head.append(chip)
        head.append(label(title, ["heading"], hexpand=True, ellipsize=3))
        head.append(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
        body.append(head)
        value = label("–", ["tile-value", "numeric"], margin_top=8)
        sub = label("", ["dim-label", "caption"], ellipsize=3)
        body.append(value)
        body.append(sub)
        spacer = Gtk.Box(vexpand=True)
        body.append(spacer)
        if chart:
            chart.set_margin_top(10)
            body.append(chart)
        else:
            filler = Gtk.Box(height_request=64)
            body.append(filler)
            self.fillers.append(filler)
        button.set_child(body)
        button.connect("clicked", lambda _b: self.win.show_section(key))
        child = Gtk.FlowBoxChild(child=button, focusable=False)
        self.flow.append(child)
        return value, sub, chart

    def headline(self, day, steps, sleep):
        today = day == date.today()
        weekday = WEEKDAYS[day.weekday()]
        self.date.set_label(f"{weekday}, {day.day} de {MONTHS[day.month - 1]}".upper())
        if today:
            hour = datetime.now().hour
            hello = "Bom dia" if 5 <= hour < 12 else "Boa tarde" if 12 <= hour < 18 else "Boa noite"
            name = ((sync.load_state().get("account") or {}).get("name") or "").split()
            self.greet.set_label(f"{hello}, {name[0].capitalize()}" if name else hello)
        else:
            self.greet.set_label(f"Seu {weekday}" if day.weekday() >= 5 else f"Sua {weekday}")
        total, goal = steps["total"], steps["goal"]
        parts = []
        if sleep["asleep"]:
            parts.append(f"{'Você dormiu' if today else 'Dormiu'} {dur(sleep['asleep'])}")
        if goal and total >= goal:
            parts.append(f"bateu a meta com {num(total)} passos")
        elif today and goal:
            parts.append(f"faltam {num(goal - total)} passos para a meta")
        else:
            parts.append(f"andou {num(total)} passos" if total else "sem passos registrados")
        text = " e ".join(parts)
        self.phrase.set_label(text[0].upper() + text[1:] + ".")

    def update(self, day, data):
        steps, heart, sleep, spo2, ex = data["steps"], data["heart"], data["sleep"], data["spo2"], data["exercise"]
        self.headline(day, steps, sleep)
        value, sub, chart = self.tiles["activity"]
        value.set_label(num(steps["total"]))
        pct = round(steps["total"] * 100 / steps["goal"]) if steps["goal"] else 0
        sub.set_label(f"{pct}% da meta de {num(steps['goal'])}")
        chart.set_fraction(steps["total"] / steps["goal"] if steps["goal"] else 0)

        value, sub, chart = self.tiles["heart"]
        value.set_label(f"{num(heart['latest'])} bpm" if heart["latest"] else "–")
        parts = []
        if heart["resting"]:
            parts.append(f"repouso {num(heart['resting'])}")
        elif sleep["hr_avg"]:
            parts.append(f"dormindo {num(sleep['hr_avg'])}")
        if heart["min"] is not None:
            parts.append(f"{num(heart['min'])}–{num(heart['max'])} no dia")
        sub.set_label(" · ".join(parts) or "Sem medições")
        a, b = queries.day_range(day)
        chart.set_data([{"points": heart["points"], "color": COLORS["heart"]}], (a, b), gap=30 * 60_000)

        value, sub, chart = self.tiles["sleep"]
        value.set_label(dur(sleep["asleep"]) or "–")
        sub.set_label(f"{hhmm(sleep['start'])} – {hhmm(sleep['end'])}" if sleep["start"] else "Sem registro de sono")
        chart.set_minutes(sleep["minutes"])

        value, sub, _ = self.tiles["spo2"]
        value.set_label(f"{num(spo2['avg'], 1)}%" if spo2["avg"] else "–")
        sub.set_label(f"mín {num(spo2['min'])}% · máx {num(spo2['max'])}%" if spo2["avg"] else "Sem medições")

        while child := self.notes.get_first_child():
            self.notes.remove(child)
        items = queries.insights(day) or [("steps", "Sem dados suficientes para comparar")]
        for key, text in items[:3]:
            line = Gtk.Box(spacing=8)
            mark = dot(COLORS[key], 7)
            mark.set_valign(Gtk.Align.START)
            mark.set_margin_top(5)
            line.append(mark)
            line.append(label(text, ["caption"], wrap=True, hexpand=True, width_chars=20, max_width_chars=40))
            self.notes.append(line)

        days = queries.trend({"metric": "steps", "days": 7, "end": day.isoformat()})["days"]
        dates = [date.fromisoformat(d["date"]) for d in days]
        vals = [d["total"] for d in days]
        self.week.set_data(vals, trend_labels(dates), steps["goal"],
                           tip=lambda i: [short_date(dates[i]), f"{num(vals[i])} passos"], fmt=num)

        value, sub, _ = self.tiles["exercise"]
        if ex:
            total = sum((e["end"] - e["start"]) // 60_000 for e in ex)
            value.set_label(dur(total))
            sub.set_label(", ".join(dict.fromkeys(e["kind"] for e in ex)))
        else:
            value.set_label("–")
            sub.set_label("Nenhum exercício")


class Meter(Gtk.DrawingArea):
    def __init__(self, color, height=6):
        super().__init__(content_height=height, hexpand=True, valign=Gtk.Align.END)
        self.rgb = hex_rgb(color)
        self.frac = 0
        self.set_draw_func(self.draw)

    def set_fraction(self, frac):
        self.frac = max(0, min(1, frac))
        self.queue_draw()

    def draw(self, _a, cr, w, h):
        cr.set_source_rgba(*self.rgb, 0.16)
        rounded_rect(cr, 0, 0, w, h, h / 2)
        cr.fill()
        if self.frac:
            cr.set_source_rgb(*self.rgb)
            rounded_rect(cr, 0, 0, max(w * self.frac, h), h, h / 2)
            cr.fill()


class StageBar(Gtk.DrawingArea):
    def __init__(self):
        super().__init__(content_height=14, hexpand=True, valign=Gtk.Align.END)
        self.minutes = {}
        self.set_draw_func(self.draw)

    def set_minutes(self, minutes):
        self.minutes = minutes
        self.queue_draw()

    def draw(self, _a, cr, w, h):
        total = sum(self.minutes.values())
        c = self.get_color()
        cr.set_source_rgba(c.red, c.green, c.blue, 0.08)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        x = 0
        for key in ("deep", "light", "rem", "awake"):
            v = self.minutes.get(key, 0)
            if not total or not v:
                continue
            wd = w * v / total
            cr.set_source_rgb(*hex_rgb(STAGE_COLORS[key]))
            cr.rectangle(x, 0, max(wd - 2, 1), h)
            cr.fill()
            x += wd


class Activity(Section):
    key, title, icon = "activity", "Atividade", "hc-steps-symbolic"

    def build(self):
        box, inner = card("Passos do dia")
        top = Gtk.Box(spacing=28)
        self.ring = Ring(COLORS["steps"])
        top.append(self.ring)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, valign=Gtk.Align.CENTER, hexpand=True)
        wrap, (self.s_left, self.s_dist, self.s_kcal, self.s_peak) = stat_row("Faltam", "Distância", "Calorias ativas", "Hora mais ativa")
        right.append(wrap)
        top.append(right)
        inner.append(top)
        self.hourly_title = label("Movimento por hora", ["caption", "dim-label"])
        inner.append(self.hourly_title)
        self.hourly = BarChart(COLORS["steps"], 70)
        inner.append(self.hourly)
        day_card = box

        box, inner = card("Histórico", self.period_toggle())
        wrap, (self.t_avg, self.t_total, self.t_goal, self.t_best) = stat_row("Média diária", "Total", "Dias na meta", "Melhor dia")
        inner.append(wrap)
        self.chart = BarChart(COLORS["steps"], 70)
        inner.append(self.chart)
        self.box.append(rows(day_card, box))

    def update(self, day, data):
        steps = data["steps"]
        total, goal, hourly = steps["total"], steps["goal"], steps["hourly"]
        pct = round(total * 100 / goal) if goal else 0
        self.ring.set_value(total, goal, num(total), f"{pct}% da meta")
        move = data["move"]
        meters = move["meters"]
        if total >= goal:
            self.s_left.set(num(total - goal), "acima")
        else:
            self.s_left.set(num(goal - total), "passos")
        self.s_dist.set(num(total * 0.75 / 1000, 1), "km")
        self.s_kcal.set(num(move["kcal"]) if move["kcal"] else None, "kcal")
        self.s_peak.set(f"{move['peak']:02d}h" if move["peak"] is not None else None)
        self.hourly.set_data(meters, [f"{h}h" if h % 6 == 0 else "" for h in range(24)],
                             tip=lambda i: [f"{i:02d}:00 – {i:02d}:59", f"{num(meters[i])} m andados", f"{num(move['kcal_hourly'][i])} kcal"],
                             fmt=lambda v: f"{num(v)} m")
        self.hourly.set_visible(any(meters))
        self.hourly_title.set_visible(any(meters))

        days, dates = self.trend("steps")
        vals = [d["total"] for d in days]
        with_data = [v for v in vals if v]
        self.t_avg.set(num(sum(with_data) / len(with_data)) if with_data else None, "passos")
        self.t_total.set(num(sum(vals)), "passos")
        self.t_goal.set(f"{sum(1 for v in vals if v >= goal)} de {len(vals)}")
        best = max(range(len(vals)), key=lambda i: vals[i])
        self.t_best.set(num(vals[best]) if vals[best] else None, short_date(dates[best]) if vals[best] else "")
        self.chart.set_data(vals, trend_labels(dates), goal,
                            tip=lambda i: [short_date(dates[i]), f"{num(vals[i])} passos"], fmt=num)


class Heart(Section):
    key, title, icon = "heart", "Coração", "hc-heart-symbolic"

    def build(self):
        box, inner = card("Frequência cardíaca do dia")
        wrap, (self.s_latest, self.s_avg, self.s_sleep, self.s_min, self.s_max) = stat_row("Última", "Média", "Dormindo", "Mínima", "Máxima")
        inner.append(wrap)
        self.day_chart = LineChart(80)
        inner.append(self.day_chart)
        day_card = box

        box, inner = card("Histórico", self.period_toggle())
        wrap, (self.t_rest, self.t_avg, self.t_range) = stat_row("Média dormindo", "Média do período", "Faixa")
        inner.append(wrap)
        self.trend_chart = LineChart(80)
        inner.append(self.trend_chart)
        legend = Gtk.Box(spacing=18)
        for color, text in ((COLORS["heart"], "Média"), ("#77767b", "Dormindo"), (COLORS["heart"], "Mín–máx")):
            item = Gtk.Box(spacing=6)
            item.append(dot(color, 8))
            item.append(label(text, ["caption", "dim-label"]))
            legend.append(item)
        inner.append(legend)
        self.box.append(rows(day_card, box))

    def update(self, day, data):
        h = data["heart"]
        self.s_latest.set(num(h["latest"]), "bpm")
        sl = data["sleep"]
        self.s_sleep.set(num(sl["hr_avg"]), "bpm")
        self.s_avg.set(num(h["avg"]), "bpm")
        self.s_min.set(num(h["min"]), "bpm")
        self.s_max.set(num(h["max"]), "bpm")
        a, b = queries.day_range(day)
        hour = 3_600_000
        points = h["points"]
        lookup = dict(points)
        self.day_chart.set_data(
            [{"points": points, "color": COLORS["heart"]}], (a, b),
            xticks=[(a + i * hour, f"{i:02d}:00") for i in (0, 6, 12, 18)] + [(b, "24:00")],
            gap=30 * 60_000, fmt=num,
            tip=lambda x: [hhmm(x), f"{num(lookup[x])} bpm"],
        )

        days, dates = self.trend("heart")
        idx = list(range(len(days)))
        avg = [(i, d["avg"]) for i, d in zip(idx, days) if d["avg"] is not None]
        rest = [(i, d["sleep_hr"]) for i, d in zip(idx, days) if d["sleep_hr"] is not None]
        band = [(i, d["min"], d["max"]) for i, d in zip(idx, days) if d["min"] is not None]
        rests = [v for _i, v in rest]
        avgs = [v for _i, v in avg]
        self.t_rest.set(num(sum(rests) / len(rests)) if rests else None, "bpm")
        self.t_avg.set(num(sum(avgs) / len(avgs)) if avgs else None, "bpm")
        self.t_range.set(f"{num(min(b[1] for b in band))}–{num(max(b[2] for b in band))}" if band else None, "bpm")
        labels = trend_labels(dates)
        by_day = {i: d for i, d in zip(idx, days)}

        def tip(i):
            d = by_day[i]
            lines = [short_date(dates[i])]
            if d["avg"] is not None:
                lines.append(f"Média {num(d['avg'])} bpm")
                lines.append(f"Faixa {num(d['min'])}–{num(d['max'])} bpm")
            if d["sleep_hr"] is not None:
                lines.append(f"Dormindo {num(d['sleep_hr'])} bpm")
            return lines

        dots = len(days) <= 31
        self.trend_chart.set_data(
            [{"points": avg, "color": COLORS["heart"], "dots": dots},
             {"points": rest, "color": "#77767b", "dash": [5, 4], "width": 1.5}],
            (-0.5, len(days) - 0.5),
            xticks=[(i, l) for i, l in enumerate(labels) if l],
            band=band, band_color=COLORS["heart"], gap=1.5, tip=tip, fmt=num,
        )


class Sleep(Section):
    key, title, icon = "sleep", "Sono", "hc-sleep-symbolic"

    def build(self):
        self.span = label("", ["dim-label", "numeric"], valign=Gtk.Align.CENTER)
        box, inner = card("Noite", self.span)
        self.hypno = Hypnogram(STAGE_COLORS, 80)
        inner.append(self.hypno)
        night_card = box

        side, inner = card(spacing=12)
        side.set_hexpand(False)
        side.set_size_request(310, -1)
        self.side = side
        inner.append(label("Dormindo", ["caption", "dim-label"]))
        self.asleep = label("–", ["sleep-total", "numeric"], margin_top=-10)
        inner.append(self.asleep)
        self.eff = label("", ["caption", "sleep-eff"], margin_top=-12)
        inner.append(self.eff)
        self.detail = label("", ["caption", "dim-label"], wrap=True)
        inner.append(self.detail)
        inner.append(Gtk.Separator())
        stages = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, vexpand=True, valign=Gtk.Align.CENTER)
        self.stage_rows = {}
        for key in ("deep", "light", "rem", "awake"):
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            line = Gtk.Box(spacing=8)
            line.append(dot(STAGE_COLORS[key], 9))
            line.append(label(STAGE_NAMES[key], hexpand=True))
            pct = label("", ["caption", "dim-label", "numeric"])
            value = label("", ["numeric", "heading"])
            line.append(pct)
            line.append(value)
            item.append(line)
            meter = Meter(STAGE_COLORS[key])
            item.append(meter)
            stages.append(item)
            self.stage_rows[key] = (pct, value, meter)
        inner.append(stages)
        top = columns(night_card, side, homogeneous=False)

        box, inner = card("Histórico", self.period_toggle())
        wrap, (self.t_avg, self.t_deep, self.t_bed, self.t_best) = stat_row("Média por noite", "Profundo médio", "Deitou em média", "Melhor noite")
        inner.append(wrap)
        self.chart = StackedBarChart(("deep", "light", "rem", "awake"), STAGE_COLORS, 80)
        inner.append(self.chart)
        self.box.append(rows(top, box))

    def update(self, day, data):
        s = data["sleep"]
        bed = (s["end"] - s["start"]) // 60_000 if s["start"] else None
        self.asleep.set_label(dur(s["asleep"]) or "–")
        self.eff.set_label(f"{round(s['asleep'] * 100 / bed)}% de eficiência · {dur(bed)} na cama" if bed else "Sem registro")
        self.span.set_label(f"{hhmm(s['start'])} → {hhmm(s['end'])}" if s["start"] else "")
        parts = []
        if s["latency"] is not None:
            parts.append(f"pegou no sono em {s['latency']} min")
        if s["start"]:
            parts.append(f"{s['wakes']} despertar{'es' if s['wakes'] != 1 else ''}")
        if s["hr_avg"]:
            parts.append(f"FC {num(s['hr_avg'])} bpm (mín {num(s['hr_min'])})")
        text = " · ".join(parts)
        self.detail.set_label(text[:1].upper() + text[1:])
        self.detail.set_visible(bool(parts))
        self.hypno.set_data(s["segments"], s["start"], s["end"])
        total = sum(s["minutes"].values())
        for key, (pct, value, meter) in self.stage_rows.items():
            m = s["minutes"].get(key, 0)
            frac = m / total if total else 0
            pct.set_label(f"{round(frac * 100)}%" if total else "")
            value.set_label(dur(m) or "–")
            meter.set_fraction(frac)

        days, dates = self.trend("sleep")
        rows = [{k: d.get(k, 0) / 60 for k in ("deep", "light", "rem", "awake")} for d in days]
        asleep = [d["asleep"] for d in days]
        nights = [v for v in asleep if v]
        deeps = [d["deep"] for d in days if d["asleep"]]
        self.t_avg.set(dur(sum(nights) / len(nights)) if nights else None)
        self.t_deep.set(dur(sum(deeps) / len(deeps)) if deeps else None)
        beds = [(datetime.fromtimestamp(d["start"] / 1000) - timedelta(hours=12)).time() for d in days if d["start"]]
        mins = [t.hour * 60 + t.minute for t in beds]
        if mins:
            m = (round(sum(mins) / len(mins)) + 12 * 60) % 1440
            self.t_bed.set(f"{m // 60:02d}:{m % 60:02d}")
        else:
            self.t_bed.set(None)
        best = max(range(len(asleep)), key=lambda i: asleep[i])
        self.t_best.set(dur(asleep[best]), short_date(dates[best]) if asleep[best] else "")

        def tip(i):
            d = days[i]
            lines = [short_date(dates[i]), f"Dormindo {dur(d['asleep']) or '–'}"]
            lines += [f"{STAGE_NAMES[k]} {dur(d[k])}" for k in ("deep", "light", "rem", "awake") if d.get(k)]
            return lines

        self.chart.set_rows(rows, trend_labels(dates), tip, lambda v: f"{v:g} h")


class Oxygen(Section):
    key, title, icon = "spo2", "Oxigênio", "hc-oxygen-symbolic"

    def build(self):
        box, inner = card("Saturação noturna")
        wrap, (self.s_avg, self.s_min, self.s_max) = stat_row("Média", "Mínima", "Máxima")
        inner.append(wrap)
        note = label("Medida pela pulseira durante o sono. Valores entre 95% e 100% são o esperado em repouso.",
                     ["dim-label", "caption"], wrap=True)
        inner.append(note)
        day_card = box

        box, inner = card("Histórico", self.period_toggle())
        wrap, (self.t_avg, self.t_low) = stat_row("Média do período", "Menor valor")
        inner.append(wrap)
        self.chart = LineChart(80)
        inner.append(self.chart)
        self.box.append(rows(day_card, box))

    def update(self, day, data):
        s = data["spo2"]
        self.s_avg.set(num(s["avg"], 1) if s["avg"] else None, "%")
        self.s_min.set(num(s["min"]), "%")
        self.s_max.set(num(s["max"]), "%")
        days, dates = self.trend("spo2")
        avg = [(i, d["avg"]) for i, d in enumerate(days) if d["avg"] is not None]
        band = [(i, d["min"], d["max"]) for i, d in enumerate(days) if d["min"] is not None]
        vals = [v for _i, v in avg]
        self.t_avg.set(num(sum(vals) / len(vals), 1) if vals else None, "%")
        self.t_low.set(num(min(b[1] for b in band)) if band else None, "%")

        def tip(i):
            d = days[i]
            return [short_date(dates[i]), f"Média {num(d['avg'], 1)}%", f"Faixa {num(d['min'])}–{num(d['max'])}%"] if d["avg"] else None

        labels = trend_labels(dates)
        self.chart.set_data(
            [{"points": avg, "color": COLORS["spo2"], "dots": len(days) <= 31}],
            (-0.5, len(days) - 0.5), xticks=[(i, l) for i, l in enumerate(labels) if l],
            band=band, band_color=COLORS["spo2"], gap=1.5, tip=tip, fmt=lambda v: f"{v:g}%",
        )


class Exercise(Section):
    key, title, icon = "exercise", "Exercícios", "hc-exercise-symbolic"

    def build(self):
        self.day_group = Adw.PreferencesGroup(title="No dia")
        self.recent_group = Adw.PreferencesGroup(title="Últimos 30 dias")
        self.box.append(self.day_group)
        self.box.append(self.recent_group)
        self.rows = []

    def row(self, e, show_date):
        start = datetime.fromtimestamp(e["start"] / 1000)
        minutes = (e["end"] - e["start"]) // 60_000
        sub = f"{hhmm(e['start'])} – {hhmm(e['end'])} · {dur(minutes)}"
        if show_date:
            sub = f"{short_date(start.date())} · {sub}"
        row = Adw.ActionRow(title=e["kind"] or "Exercício", subtitle=sub)
        row.add_prefix(Gtk.Image(icon_name="hc-exercise-symbolic", css_classes=["tint-exercise"]))
        if e["calories"]:
            row.add_suffix(label(f"{num(e['calories'])} kcal", ["numeric", "dim-label"]))
        return row

    def update(self, day, data):
        for group, row in self.rows:
            group.remove(row)
        self.rows = []
        items = data["exercise"] or []
        for e in items:
            r = self.row(e, False)
            self.day_group.add(r)
            self.rows.append((self.day_group, r))
        if not items:
            r = Adw.ActionRow(title="Nenhum exercício registrado", css_classes=["dim-label"])
            self.day_group.add(r)
            self.rows.append((self.day_group, r))
        a = queries.day_range(day - timedelta(days=29))[0]
        b = queries.day_range(day)[1]
        recent = query("SELECT start_ms, end_ms, kind, calories FROM exercise WHERE start_ms >= ? AND start_ms < ? ORDER BY start_ms DESC", (a, b))
        total = sum((e - s) // 60_000 for s, e, _k, _c in recent)
        self.recent_group.set_description(f"{len(recent)} sessões · {dur(total) or '0 min'}" if recent else None)
        for s, e, k, c in recent:
            r = self.row({"start": s, "end": e, "kind": k, "calories": c}, True)
            self.recent_group.add(r)
            self.rows.append((self.recent_group, r))
        if not recent:
            r = Adw.ActionRow(title="Nada nos últimos 30 dias", css_classes=["dim-label"])
            self.recent_group.add(r)
            self.rows.append((self.recent_group, r))


SECTIONS = (Summary, Activity, Heart, Sleep, Oxygen, Exercise)


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Health Connect", default_width=1180, default_height=820)
        self.day = date.today()
        self.days = 7
        self.version = 0
        self.last_ts = None
        self.sections = {cls.key: cls(self) for cls in SECTIONS}
        self.stamp = {}
        self.current = "summary"

        self.listbox = Gtk.ListBox(css_classes=["navigation-sidebar"])
        for sec in self.sections.values():
            row = Gtk.ListBoxRow()
            row.key = sec.key
            box = Gtk.Box(spacing=12, margin_top=8, margin_bottom=8, margin_start=6, margin_end=6)
            box.append(Gtk.Image(icon_name=sec.icon))
            box.append(label(sec.title))
            row.set_child(box)
            self.listbox.append(row)
        self.listbox.connect("row-activated", lambda _l, row: self.show_section(row.key))

        menu = Gio.Menu()
        menu.append("Configurações", "app.preferences")
        menu.append("Atalhos de teclado", "app.shortcuts")
        menu.append("Sobre o Health Connect", "app.about")
        menu_btn = Gtk.MenuButton(icon_name="emblem-system-symbolic", menu_model=menu, primary=True, tooltip_text="Menu",
                                  css_classes=["flat", "circular", "footer-btn"], valign=Gtk.Align.CENTER)
        side_header = Adw.HeaderBar()
        side_header.set_title_widget(label("HEALTH CONNECT", ["brand-title"]))
        side_header.pack_start(menu_btn)
        side = Adw.ToolbarView(css_classes=["brand-side"])
        side.add_top_bar(side_header)
        side.set_content(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=self.listbox))
        sidebar_page = Adw.NavigationPage(title="Health Connect", child=side)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        for sec in self.sections.values():
            self.stack.add_named(sec.widget, sec.key)

        header = Adw.HeaderBar()
        self.wtitle = Adw.WindowTitle()
        header.set_title_widget(self.wtitle)
        nav = Gtk.Box(spacing=2)
        self.prev_btn = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Dia anterior", action_name="app.prev-day",
                                   css_classes=["flat"])
        self.next_btn = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Próximo dia", action_name="app.next-day",
                                   css_classes=["flat"])
        self.calendar = Gtk.Calendar(css_classes=["brand-cal"])
        self.calendar.connect("day-selected", self.on_calendar)
        pop = Gtk.Popover(child=self.calendar, css_classes=["cal-pop"])
        self.cal_btn = Gtk.MenuButton(icon_name="x-office-calendar-symbolic", popover=pop, tooltip_text="Escolher data",
                                     css_classes=["flat"])
        nav.append(self.prev_btn)
        nav.append(self.cal_btn)
        nav.append(self.next_btn)
        header.pack_start(nav)

        self.refresh_stack = Gtk.Stack()
        self.refresh_stack.add_named(Gtk.Image(icon_name="view-refresh-symbolic"), "idle")
        self.refresh_stack.add_named(Adw.Spinner(), "busy")
        self.refresh_btn = Gtk.Button(child=self.refresh_stack, action_name="app.refresh",
                                      tooltip_text="Recarregar (Ctrl+R)", css_classes=["flat", "circular", "footer-btn"],
                                      valign=Gtk.Align.CENTER)
        self.status = Gtk.Label(css_classes=["caption", "sidebar-status"], ellipsize=Pango.EllipsizeMode.END)
        center = Gtk.Box(spacing=4)
        center.append(self.status)
        center.append(self.refresh_btn)
        footer = Gtk.CenterBox(css_classes=["sidebar-footer"], center_widget=center)
        side.add_bottom_bar(footer)

        self.toasts = Adw.ToastOverlay(child=self.stack)
        content = Adw.ToolbarView(css_classes=["brand-content"])
        content.add_top_bar(header)
        content.set_content(self.toasts)
        self.content_page = Adw.NavigationPage(title="Resumo", child=content)

        self.split = Adw.NavigationSplitView(sidebar=sidebar_page, content=self.content_page,
                                             min_sidebar_width=240, max_sidebar_width=280)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)
        low = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-height: 700sp"))
        for sec in self.sections.values():
            low.add_setter(sec.box, "margin-top", 12)
            low.add_setter(sec.box, "margin-bottom", 12)
            low.add_setter(sec.box, "spacing", 12)
        summary = self.sections["summary"]
        low.add_setter(summary.phrase, "visible", False)
        for filler in summary.fillers:
            low.add_setter(filler, "height-request", 20)
        ring = self.sections["activity"].ring
        low.add_setter(ring, "content-width", 104)
        low.add_setter(ring, "content-height", 104)
        self.add_breakpoint(low)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 1000sp"))
        narrow.add_setter(self.sections["sleep"].side, "width-request", 250)
        self.add_breakpoint(narrow)
        self.set_content(self.split)
        self.listbox.select_row(self.listbox.get_row_at_index(0))
        self.reload()
        GLib.timeout_add_seconds(15, self.poll)

    def show_section(self, key):
        self.current = key
        for i, sec in enumerate(self.sections.values()):
            if sec.key == key:
                self.listbox.select_row(self.listbox.get_row_at_index(i))
        self.stack.set_visible_child_name(key)
        self.split.set_show_content(True)
        self.refresh_view()

    def set_day(self, d):
        d = min(d, date.today())
        if d == self.day:
            return
        self.day = d
        self.reload()

    def set_period(self, days):
        if days == self.days:
            return
        self.days = days
        self.version += 1
        self.refresh_view()

    def on_calendar(self, cal):
        dt = cal.get_date()
        self.cal_btn.popdown()
        self.set_day(date(dt.get_year(), dt.get_month(), dt.get_day_of_month()))

    def reload(self):
        self.version += 1
        self.refresh_view()
        self.update_status()

    def refresh_view(self):
        sec = self.sections[self.current]
        self.wtitle.set_subtitle(long_date(self.day))
        self.content_page.set_title(sec.title)
        app = self.get_application()
        app.lookup_action("next-day").set_enabled(self.day < date.today())
        app.lookup_action("today").set_enabled(self.day != date.today())
        self.calendar.select_day(GLib.DateTime.new_local(self.day.year, self.day.month, self.day.day, 0, 0, 0))
        stamp = (self.version, self.day, self.days)
        if self.stamp.get(sec.key) == stamp:
            return
        data = queries.summary({"date": self.day.isoformat()})
        sec.update(self.day, data)
        self.stamp[sec.key] = stamp

    def update_status(self):
        row = sync.last()
        self.last_ts = row[0] if row else None
        if not row:
            self.status.set_label("Aguardando o celular")
            self.status.set_tooltip_text("Abra o app Health Connect PC no celular e pareie em Configurações")
            return
        ts, ok, msg = row
        when = datetime.fromtimestamp(ts / 1000)
        stamp = when.strftime("%H:%M") if when.date() == date.today() else when.strftime("%d/%m %H:%M")
        self.status.set_label(f"Recebido {stamp}" if ok else f"Falhou {stamp}: {msg}")
        self.status.set_tooltip_text(msg)

    def poll(self):
        row = sync.last()
        if row and row[0] != self.last_ts:
            self.reload()
            if row[1]:
                self.toasts.add_toast(Adw.Toast(title="Dados recebidos do celular", timeout=3))
        return True

    def start_sync(self):
        self.refresh_stack.set_visible_child_name("busy")
        self.reload()
        GLib.timeout_add(400, lambda: self.refresh_stack.set_visible_child_name("idle") or False)


APP_NAMES = {
    "com.sec.android.app.shealth": "Samsung Health",
    "com.google.android.apps.fitness": "Google Fit",
    "com.google.android.apps.healthdata": "Health Connect",
}


class Preferences(Adw.PreferencesDialog):
    def __init__(self, on_saved):
        super().__init__(title="Configurações", search_enabled=False)
        self.on_saved = on_saved
        cfg = config()
        state = sync.load_state()

        cel = Adw.PreferencesPage(title="Celular", icon_name="phone-symbolic")
        self.devs = Adw.PreferencesGroup(title="Celulares pareados",
                                         description="O app Health Connect PC no celular lê o Health Connect e envia os dados para este computador pela rede Wi-Fi de casa.")
        pair = Gtk.Button(label="Parear celular", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        pair.connect("clicked", self.pair)
        self.devs.set_header_suffix(pair)
        self.dev_rows = []
        self.fill_devices()
        cel.add(self.devs)

        pc = Adw.PreferencesGroup(title="Este computador")
        addr = ", ".join(f"{ip}:{ingest.port()}" for ip in ingest.lan_addresses()) or "sem rede"
        self.receiver = self.info("Receptor", f"Ativo em {addr}" if ingest.listening() else "Parado. Rode: systemctl --user start health-connect-ingest")
        pc.add(self.receiver)
        pc.add(self.info("Impressão digital", ingest.short_fp()))
        cel.add(pc)

        origem = Adw.PreferencesGroup(title="Origem dos dados")
        apps = [APP_NAMES.get(a, a) for a in state.get("apps") or []]
        origem.add(self.info("Relógio", "Samsung Galaxy Fit3"))
        origem.add(self.info("App no celular", ", ".join(apps) or "Nada recebido ainda"))
        origem.add(self.info("Caminho", "Health Connect → Health Connect PC → Wi-Fi → este computador"))
        cel.add(origem)
        self.add(cel)

        sinc = Adw.PreferencesPage(title="Sincronização", icon_name="view-refresh-symbolic")
        agenda = Adw.PreferencesGroup(title="Recebimento",
                                      description="O celular envia sozinho a cada 30 minutos quando está no Wi-Fi, ou na hora pelo botão Enviar agora.")
        row = sync.last()
        if row:
            ts, ok, msg = row
            last = datetime.fromtimestamp(ts / 1000).strftime("%d/%m às %H:%M")
            agenda.add(self.info("Último recebimento", f"{last} · {'ok' if ok else 'falhou'}", msg))
        else:
            agenda.add(self.info("Último recebimento", "Nunca"))
        sinc.add(agenda)
        local = Adw.PreferencesGroup(title="Dados locais")
        pasta = Adw.ActionRow(title="Pasta dos dados", subtitle=str(DATA), activatable=True)
        pasta.add_suffix(Gtk.Image(icon_name="folder-open-symbolic"))
        pasta.connect("activated", lambda *_: Gio.AppInfo.launch_default_for_uri(DATA.as_uri(), None))
        local.add(pasta)
        sinc.add(local)
        self.add(sinc)

        metas = Adw.PreferencesPage(title="Metas", icon_name="hc-steps-symbolic")
        goals = Adw.PreferencesGroup(title="Metas diárias")
        self.goal = Adw.SpinRow.new_with_range(1000, 50000, 500)
        self.goal.set_title("Passos por dia")
        self.goal.set_value(cfg["steps_goal"])
        goals.add(self.goal)
        metas.add(goals)
        self.add(metas)

        self.connect("closed", self.save)

    def info(self, title, value, tooltip=None):
        row = Adw.ActionRow(title=title, subtitle=value, subtitle_selectable=True, css_classes=["property"])
        if tooltip:
            row.set_tooltip_text(tooltip)
        return row

    def fill_devices(self):
        for r in self.dev_rows:
            self.devs.remove(r)
        self.dev_rows = []
        devs = ingest.devices()
        for key, d in devs.items():
            paired = datetime.fromisoformat(d["paired"]).strftime("%d/%m/%Y")
            seen = datetime.fromisoformat(d["last_seen"]).strftime("%d/%m %H:%M") if d.get("last_seen") else "nunca"
            row = Adw.ActionRow(title=d["device"], subtitle=f"Pareado em {paired} · último envio {seen}")
            row.add_prefix(Gtk.Image(icon_name="phone-symbolic"))
            rm = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Desparear", valign=Gtk.Align.CENTER,
                            css_classes=["flat"])
            rm.connect("clicked", lambda _b, k=key: (ingest.remove_device(k), self.fill_devices()))
            row.add_suffix(rm)
            self.devs.add(row)
            self.dev_rows.append(row)
        if not devs:
            row = Adw.ActionRow(title="Nenhum celular pareado", css_classes=["dim-label"])
            self.devs.add(row)
            self.dev_rows.append(row)

    def pair(self, _btn):
        before = set(ingest.devices())
        code = ingest.new_pairing()
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        body.append(Gtk.Label(label=f"{code[:3]} {code[3:]}", css_classes=["pair-code"]))
        body.append(Gtk.Label(label="No celular, abra o Health Connect PC, toque em Parear e digite este código. Vale por 5 minutos.",
                              css_classes=["dim-label"], wrap=True, justify=Gtk.Justification.CENTER))
        body.append(Gtk.Label(label=f"Impressão digital: {ingest.short_fp()}", css_classes=["caption", "dim-label", "monospace"]))
        dlg = Adw.AlertDialog(heading="Parear celular", extra_child=body)
        dlg.add_response("close", "Cancelar")
        state = {"open": True}

        def check():
            if not state["open"]:
                return False
            if set(ingest.devices()) - before:
                state["open"] = False
                dlg.close()
                self.fill_devices()
                self.add_toast(Adw.Toast(title="Celular pareado"))
                return False
            return True

        def closed(*_):
            state["open"] = False
            ingest.cancel_pairing()

        dlg.connect("closed", closed)
        GLib.timeout_add_seconds(1, check)
        dlg.present(self)

    def save(self, _dlg):
        cfg = json.loads(CONFIG_PATH.read_text()) if CONFIG_PATH.exists() else {}
        cfg["steps_goal"] = int(self.goal.get_value())
        for k in ("phone_ip", "rclone_remote"):
            cfg.pop(k, None)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        self.on_saved()


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name("Health Connect")
        Gtk.Window.set_default_icon_name(APP_ID)
        display = Gdk.Display.get_default()
        Gtk.IconTheme.get_for_display(display).add_search_path(str(ICONS))
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, accels, cb in (
            ("refresh", ["<Ctrl>r", "F5"], lambda *_: self.win.start_sync()),
            ("prev-day", ["<Alt>Left"], lambda *_: self.win.set_day(self.win.day - timedelta(days=1))),
            ("next-day", ["<Alt>Right"], lambda *_: self.win.set_day(self.win.day + timedelta(days=1))),
            ("today", ["<Alt>Home"], lambda *_: self.win.set_day(date.today())),
            ("preferences", ["<Ctrl>comma"], lambda *_: self.preferences()),
            ("shortcuts", ["<Ctrl>question"], lambda *_: self.shortcuts()),
            ("about", [], lambda *_: self.about()),
            ("quit", ["<Ctrl>q", "<Ctrl>w"], lambda *_: self.quit()),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", cb)
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)
        for i, cls in enumerate(SECTIONS):
            action = Gio.SimpleAction.new(f"section-{i + 1}", None)
            action.connect("activate", lambda _a, _p, k=cls.key: self.win.show_section(k))
            self.add_action(action)
            self.set_accels_for_action(f"app.section-{i + 1}", [f"<Alt>{i + 1}"])

    def do_activate(self):
        if not self.win:
            if not ingest.listening():
                subprocess.Popen(["systemctl", "--user", "start", "health-connect-ingest"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.win = Window(self)
        self.win.present()

    def preferences(self):
        def saved():
            self.win.version += 1
            self.win.refresh_view()
        Preferences(saved).present(self.win)

    def shortcuts(self):
        dlg = Adw.ShortcutsDialog()
        sec = Adw.ShortcutsSection(title="Geral")
        for title, accel in (("Recarregar", "<Ctrl>r"), ("Dia anterior", "<Alt>Left"),
                             ("Próximo dia", "<Alt>Right"), ("Hoje", "<Alt>Home"),
                             ("Ir para seção", "<Alt>1...6"), ("Configurações", "<Ctrl>comma"),
                             ("Sair", "<Ctrl>q")):
            sec.add(Adw.ShortcutsItem.new(title, accel))
        dlg.add(sec)
        dlg.present(self.win)

    def about(self):
        Adw.AboutDialog(application_name="Health Connect", application_icon=APP_ID, version="2.0",
                        comments="Dados do Galaxy Fit3 enviados pelo celular direto para este computador, sem nuvem.").present(self.win)


def main():
    return App().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
