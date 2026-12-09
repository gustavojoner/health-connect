import math
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Pango, PangoCairo


def hex_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def nice_ticks(lo, hi, count=4):
    if hi - lo < 1e-9:
        hi = lo + 1
    raw = (hi - lo) / count
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    start = math.floor(lo / step + 1e-9) * step
    end = math.ceil(hi / step - 1e-9) * step
    n = int(round((end - start) / step))
    return [start + i * step for i in range(n + 1)]


def hhmm(ms):
    return datetime.fromtimestamp(ms / 1000).strftime("%H:%M")


def rounded_rect(cr, x, y, w, h, r, top_only=False):
    r = max(0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    if top_only:
        cr.line_to(x + w, y + h)
        cr.line_to(x, y + h)
    else:
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Chart(Gtk.DrawingArea):
    def __init__(self, height=180, axes=True):
        super().__init__()
        self.axes = axes
        self.mouse = None
        self.plot = (0, 0, 1, 1)
        self.ylo, self.yhi = 0, 1
        self.set_content_height(height)
        self.set_hexpand(True)
        self.set_vexpand(axes)
        self.set_draw_func(self._draw)
        if axes:
            motion = Gtk.EventControllerMotion()
            motion.connect("motion", self._on_motion)
            motion.connect("leave", self._on_leave)
            self.add_controller(motion)

    def _on_motion(self, _ctl, x, y):
        self.mouse = (x, y)
        self.queue_draw()

    def _on_leave(self, _ctl):
        self.mouse = None
        self.queue_draw()

    def fg(self, cr, alpha=1.0):
        c = self.get_color()
        cr.set_source_rgba(c.red, c.green, c.blue, alpha)

    def is_dark(self):
        c = self.get_color()
        return 0.2126 * c.red + 0.7152 * c.green + 0.0722 * c.blue > 0.5

    def layout(self, text, scale=0.8, weight=None):
        layout = self.create_pango_layout(text)
        desc = self.get_pango_context().get_font_description().copy()
        desc.set_size(int(desc.get_size() * scale))
        if weight:
            desc.set_weight(weight)
        layout.set_font_description(desc)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_font_features_new("tnum"))
        layout.set_attributes(attrs)
        return layout

    def text(self, cr, s, x, y, ax=0.0, ay=0.0, alpha=0.55, scale=0.8, weight=None, rgb=None):
        layout = self.layout(s, scale, weight)
        w, h = layout.get_pixel_size()
        cr.move_to(round(x - w * ax), round(y - h * ay))
        if rgb:
            cr.set_source_rgba(*rgb, alpha)
        else:
            self.fg(cr, alpha)
        PangoCairo.show_layout(cr, layout)
        return w, h

    def Y(self, v):
        _x0, y0, _x1, y1 = self.plot
        return y1 - (v - self.ylo) / (self.yhi - self.ylo) * (y1 - y0)

    def has_data(self):
        return True

    def y_domain(self):
        return 0, 1

    def fmt_y(self, v):
        return f"{v:g}"

    def draw_x(self, cr):
        pass

    def render(self, cr):
        pass

    def hover(self, x, y):
        return None

    def _draw(self, _area, cr, w, h):
        if not self.has_data():
            if self.axes:
                self.text(cr, "Sem dados", w / 2, h / 2, 0.5, 0.5, alpha=0.4, scale=0.95)
            return
        if not self.axes:
            lo, hi = self.y_domain()
            pad = (hi - lo) * 0.12 or 1
            self.ylo, self.yhi = lo - pad, hi + pad
            self.plot = (1, 2, w - 1, h - 2)
            self.render(cr)
            return
        ticks = nice_ticks(*self.y_domain())
        self.ylo, self.yhi = ticks[0], ticks[-1]
        label_w = max(self.layout(self.fmt_y(t)).get_pixel_size()[0] for t in ticks)
        self.plot = (0, 8, w - label_w - 10, h - 24)
        x0, _y0, x1, _y1 = self.plot
        cr.set_line_width(1)
        gap = abs(self.Y(ticks[0]) - self.Y(ticks[1])) if len(ticks) > 1 else h
        every = math.ceil(self.layout("0").get_pixel_size()[1] * 1.15 / max(gap, 1))
        for i, t in enumerate(ticks):
            y = round(self.Y(t)) + 0.5
            self.fg(cr, 0.16 if t == ticks[0] else 0.07)
            cr.move_to(x0, y)
            cr.line_to(x1, y)
            cr.stroke()
            if (len(ticks) - 1 - i) % every == 0:
                self.text(cr, self.fmt_y(t), x1 + 10, y, 0, 0.5, alpha=0.5)
        self.draw_x(cr)
        self.render(cr)
        if self.mouse:
            tip = self.hover(*self.mouse)
            if tip:
                self.draw_tip(cr, w, *tip)

    def x_label(self, cr, s, x):
        x0, _y0, x1, y1 = self.plot
        layout = self.layout(s)
        lw = layout.get_pixel_size()[0]
        x = min(max(x, x0 + lw / 2), x1 - lw / 2)
        self.text(cr, s, x, y1 + 6, 0.5, 0, alpha=0.5)

    def draw_tip(self, cr, width, x, lines):
        _x0, y0, _x1, y1 = self.plot
        self.fg(cr, 0.25)
        cr.set_line_width(1)
        cr.move_to(round(x) + 0.5, y0)
        cr.line_to(round(x) + 0.5, y1)
        cr.stroke()
        layouts = [self.layout(lines[0], 0.8, Pango.Weight.SEMIBOLD)] + [self.layout(s, 0.8) for s in lines[1:]]
        sizes = [l.get_pixel_size() for l in layouts]
        bw = max(s[0] for s in sizes) + 16
        bh = sum(s[1] for s in sizes) + 10
        bx = min(max(x - bw / 2, 0), width - bw)
        by = y0
        self.fg(cr, 0.92)
        rounded_rect(cr, bx, by, bw, bh, 6)
        cr.fill()
        ink = (0.12, 0.12, 0.14) if self.is_dark() else (1, 1, 1)
        ty = by + 5
        for layout, (lw, lh) in zip(layouts, sizes):
            cr.move_to(round(bx + 8), round(ty))
            cr.set_source_rgb(*ink)
            PangoCairo.show_layout(cr, layout)
            ty += lh


class BarChart(Chart):
    def __init__(self, color, height=180, axes=True):
        super().__init__(height, axes)
        self.color = hex_rgb(color)
        self.values = []
        self.labels = []
        self.goal = None
        self.tip = None
        self.fmt = lambda v: f"{v:g}"

    def set_data(self, values, labels=None, goal=None, tip=None, fmt=None):
        self.values = list(values)
        self.labels = labels or [""] * len(self.values)
        self.goal = goal
        self.tip = tip
        if fmt:
            self.fmt = fmt
        self.queue_draw()

    def has_data(self):
        return any(v for v in self.values)

    def y_domain(self):
        return 0, max(max(self.values), self.goal or 0, 1)

    def fmt_y(self, v):
        return self.fmt(v)

    def slot(self):
        x0, _y0, x1, _y1 = self.plot
        return (x1 - x0) / max(len(self.values), 1)

    def draw_x(self, cr):
        x0 = self.plot[0]
        s = self.slot()
        for i, label in enumerate(self.labels):
            if label:
                self.x_label(cr, label, x0 + s * (i + 0.5))

    def index_at(self, x):
        x0, _y0, x1, _y1 = self.plot
        if not x0 <= x < x1:
            return None
        return min(int((x - x0) / self.slot()), len(self.values) - 1)

    def render(self, cr):
        x0, _y0, _x1, y1 = self.plot
        s = self.slot()
        bw = max(1.5, min(s * 0.62, 36)) if self.axes else max(1.0, s * 0.7)
        hover = self.index_at(self.mouse[0]) if self.mouse else None
        base = self.Y(max(self.ylo, 0)) if self.axes else y1
        for i, v in enumerate(self.values):
            if not v:
                continue
            alpha = 1.0
            if hover is not None and hover != i:
                alpha = 0.45
            elif self.goal and v < self.goal:
                alpha = 0.7
            top = self.Y(v)
            cr.set_source_rgba(*self.color, alpha)
            rounded_rect(cr, x0 + s * i + (s - bw) / 2, top, bw, max(base - top, 1), min(4, bw / 2), True)
            cr.fill()
        if self.goal and self.axes:
            y = round(self.Y(self.goal)) + 0.5
            cr.set_source_rgba(*self.color, 0.9)
            cr.set_line_width(1)
            cr.set_dash([4, 4])
            cr.move_to(x0, y)
            cr.line_to(self.plot[2], y)
            cr.stroke()
            cr.set_dash([])

    def hover(self, x, y):
        i = self.index_at(x)
        if i is None or not self.tip:
            return None
        return self.plot[0] + self.slot() * (i + 0.5), self.tip(i)


class StackedBarChart(BarChart):
    def __init__(self, keys, colors, height=200):
        super().__init__("#000000", height)
        self.keys = keys
        self.colors = {k: hex_rgb(c) for k, c in colors.items()}
        self.rows = []

    def set_rows(self, rows, labels, tip, fmt):
        self.rows = rows
        self.set_data([sum(r.get(k, 0) for k in self.keys) for r in rows], labels, None, tip, fmt)

    def render(self, cr):
        x0 = self.plot[0]
        s = self.slot()
        bw = max(1.5, min(s * 0.62, 36))
        hover = self.index_at(self.mouse[0]) if self.mouse else None
        for i, row in enumerate(self.rows):
            acc = 0
            alpha = 0.45 if hover is not None and hover != i else 1.0
            total = sum(row.get(k, 0) for k in self.keys)
            if not total:
                continue
            for j, key in enumerate(self.keys):
                v = row.get(key, 0)
                if not v:
                    continue
                bottom, top = self.Y(acc), self.Y(acc + v)
                acc += v
                cr.set_source_rgba(*self.colors[key], alpha)
                last = all(not row.get(k, 0) for k in self.keys[j + 1:])
                if last:
                    rounded_rect(cr, x0 + s * i + (s - bw) / 2, top, bw, bottom - top, min(4, bw / 2), True)
                else:
                    cr.rectangle(x0 + s * i + (s - bw) / 2, top, bw, bottom - top - 1)
                cr.fill()


class LineChart(Chart):
    def __init__(self, height=200, axes=True):
        super().__init__(height, axes)
        self.series = []
        self.band = None
        self.band_color = None
        self.xdom = (0, 1)
        self.xticks = []
        self.gap = None
        self.tip = None
        self.floor = None
        self.fmt = lambda v: f"{v:g}"

    def set_data(self, series, xdom, xticks=(), band=None, band_color=None, gap=None, tip=None, fmt=None, floor=None):
        self.series = [dict(s, color=hex_rgb(s["color"])) for s in series]
        self.band = band
        self.band_color = hex_rgb(band_color) if band_color else None
        self.xdom = xdom
        self.xticks = list(xticks)
        self.gap = gap
        self.tip = tip
        self.floor = floor
        if fmt:
            self.fmt = fmt
        self.queue_draw()

    def has_data(self):
        return any(s["points"] for s in self.series) or bool(self.band)

    def y_domain(self):
        ys = [y for s in self.series for _x, y in s["points"]]
        if self.band:
            ys += [v for _x, lo, hi in self.band for v in (lo, hi)]
        lo, hi = min(ys), max(ys)
        if self.floor is not None:
            lo = min(lo, self.floor)
        return lo, hi

    def fmt_y(self, v):
        return self.fmt(v)

    def X(self, x):
        x0, _y0, x1, _y1 = self.plot
        a, b = self.xdom
        return x0 + (x - a) / ((b - a) or 1) * (x1 - x0)

    def draw_x(self, cr):
        for x, label in self.xticks:
            self.x_label(cr, label, self.X(x))

    def runs(self, points):
        run = []
        for p in points:
            if run and self.gap and p[0] - run[-1][0] > self.gap:
                yield run
                run = []
            run.append(p)
        if run:
            yield run

    def render(self, cr):
        if self.band:
            cr.set_source_rgba(*self.band_color, 0.18)
            for run in self.runs(self.band):
                if len(run) == 1:
                    x, lo, hi = run[0]
                    cr.rectangle(self.X(x) - 2, self.Y(hi), 4, max(self.Y(lo) - self.Y(hi), 1))
                    continue
                cr.move_to(self.X(run[0][0]), self.Y(run[0][2]))
                for x, _lo, hi in run[1:]:
                    cr.line_to(self.X(x), self.Y(hi))
                for x, lo, _hi in reversed(run):
                    cr.line_to(self.X(x), self.Y(lo))
                cr.close_path()
            cr.fill()
        cr.set_line_join(1)
        cr.set_line_cap(1)
        for s in self.series:
            cr.set_source_rgba(*s["color"], s.get("alpha", 1.0))
            cr.set_line_width(s.get("width", 2 if self.axes else 1.5))
            cr.set_dash(s.get("dash", []))
            for run in self.runs(s["points"]):
                if len(run) == 1 or s.get("dots"):
                    for x, y in run:
                        cr.arc(self.X(x), self.Y(y), s.get("width", 2) + 0.5, 0, 2 * math.pi)
                        cr.fill()
                    if len(run) == 1:
                        continue
                cr.move_to(self.X(run[0][0]), self.Y(run[0][1]))
                for x, y in run[1:]:
                    cr.line_to(self.X(x), self.Y(y))
                cr.stroke()
            cr.set_dash([])

    def hover(self, x, y):
        if not self.tip:
            return None
        pts = [p for s in self.series for p in s["points"]] or [(b[0], b[2]) for b in self.band or []]
        if not pts:
            return None
        px, _py = min(pts, key=lambda p: abs(self.X(p[0]) - x))
        if abs(self.X(px) - x) > 40:
            return None
        self.hx = px
        lines = self.tip(px)
        return (self.X(px), lines) if lines else None

    def draw_tip(self, cr, width, x, lines):
        for s in self.series:
            for px, py in s["points"]:
                if px == self.hx:
                    cr.set_source_rgb(*s["color"])
                    cr.arc(x, self.Y(py), 4, 0, 2 * math.pi)
                    cr.fill()
        super().draw_tip(cr, width, x, lines)


class Hypnogram(Chart):
    LANES = ("awake", "rem", "light", "deep")
    NAMES = {"awake": "Acordado", "rem": "REM", "light": "Leve", "deep": "Profundo"}

    def __init__(self, colors, height=190):
        super().__init__(height)
        self.colors = {k: hex_rgb(c) for k, c in colors.items()}
        self.segments = []
        self.span = (0, 1)

    def set_data(self, segments, start, end):
        self.segments = segments
        self.span = (start or 0, end or 1)
        self.queue_draw()

    def has_data(self):
        return bool(self.segments)

    def X(self, t):
        x0, _y0, x1, _y1 = self.plot
        a, b = self.span
        return x0 + (t - a) / ((b - a) or 1) * (x1 - x0)

    def _draw(self, _area, cr, w, h):
        if not self.segments:
            self.text(cr, "Sem dados", w / 2, h / 2, 0.5, 0.5, alpha=0.4, scale=0.95)
            return
        label_w = max(self.layout(n).get_pixel_size()[0] for n in self.NAMES.values())
        self.plot = (0, 4, w - label_w - 12, h - 24)
        x0, y0, x1, y1 = self.plot
        lane = (y1 - y0) / len(self.LANES)
        for i, key in enumerate(self.LANES):
            cy = y0 + lane * (i + 0.5)
            self.text(cr, self.NAMES[key], x1 + 12, cy, 0, 0.5, alpha=0.55)
            self.fg(cr, 0.05)
            rounded_rect(cr, x0, y0 + lane * i + 2, x1 - x0, lane - 4, 4)
            cr.fill()
        a, b = self.span
        hour = 3_600_000
        first = (a // hour + 1) * hour
        px = (x1 - x0) * hour / max(b - a, 1)
        need = self.layout("00:00").get_pixel_size()[0] + 16
        step = next((n for n in (1, 2, 3, 4, 6, 12) if n * px >= need), 12) * hour
        t = first
        while t < b:
            self.x_label(cr, hhmm(t), self.X(t))
            t += step
        hovered = None
        for s, e, stage in self.segments:
            i = self.LANES.index(stage) if stage in self.LANES else 2
            x = self.X(s)
            wd = max(self.X(e) - x, 1.5)
            hit = self.mouse and x <= self.mouse[0] <= x + wd
            if hit:
                hovered = (s, e, stage)
            cr.set_source_rgba(*self.colors[stage], 1.0 if hit or not self.mouse else 0.75)
            rounded_rect(cr, x, y0 + lane * i + 4, wd, lane - 8, min(3, wd / 2))
            cr.fill()
        if hovered:
            s, e, stage = hovered
            mins = (e - s) // 60_000
            self.draw_tip(cr, w, self.X((s + e) / 2), [self.NAMES[stage], f"{hhmm(s)}–{hhmm(e)} · {mins} min"])


class Ring(Gtk.DrawingArea):
    def __init__(self, color, size=132, width=11):
        super().__init__()
        self.color = hex_rgb(color)
        self.width = width
        self.value = 0
        self.goal = 1
        self.center = ("", "")
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_draw_func(self._draw)

    def set_value(self, value, goal, title, subtitle):
        self.value, self.goal = value or 0, goal or 1
        self.center = (title, subtitle)
        self.queue_draw()

    def _draw(self, _area, cr, w, h):
        c = self.get_color()
        r = min(w, h) / 2 - self.width / 2 - 1
        cx, cy = w / 2, h / 2
        cr.set_line_width(self.width)
        cr.set_source_rgba(c.red, c.green, c.blue, 0.08)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        frac = min(self.value / self.goal, 1)
        if frac > 0:
            cr.set_line_cap(1)
            cr.set_source_rgb(*self.color)
            cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * frac)
            cr.stroke()
        title, sub = self.center
        for text, scale, weight, alpha, dy in ((title, 1.35, Pango.Weight.BOLD, 1.0, -0.58), (sub, 0.8, None, 0.55, 0.62)):
            layout = self.create_pango_layout(text)
            desc = self.get_pango_context().get_font_description().copy()
            desc.set_size(int(desc.get_size() * scale))
            if weight:
                desc.set_weight(weight)
            layout.set_font_description(desc)
            tw, th = layout.get_pixel_size()
            cr.move_to(round(cx - tw / 2), round(cy - th / 2 + dy * th))
            cr.set_source_rgba(c.red, c.green, c.blue, alpha)
            PangoCairo.show_layout(cr, layout)
