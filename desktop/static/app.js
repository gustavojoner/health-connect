const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
const STAGES = [
  ["awake", "Acordado"],
  ["rem", "REM"],
  ["light", "Leve"],
  ["deep", "Profundo"],
];
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(`--${v}`).trim();
const state = { day: isoDay(new Date()), metric: "steps", days: 7 };

function isoDay(d) {
  const z = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return z.toISOString().slice(0, 10);
}
function shiftDay(iso, n) {
  const d = new Date(iso + "T12:00:00");
  d.setDate(d.getDate() + n);
  return isoDay(d);
}
const hm = (ts) => new Date(ts).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
const dur = (min) => (min == null ? "–" : `${Math.floor(min / 60)}h ${String(Math.round(min % 60)).padStart(2, "0")}min`);
const num = (n) => (n == null ? "–" : Number(n).toLocaleString("pt-BR"));
const shortDate = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
const weekday = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "");

function el(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") n.textContent = v;
    else n.setAttribute(k, v);
  }
  if (parent) parent.appendChild(n);
  return n;
}

const tip = $("tip");
function hover(node, text) {
  node.addEventListener("mousemove", (e) => {
    tip.textContent = text;
    tip.hidden = false;
    tip.style.left = `${e.clientX + 12}px`;
    tip.style.top = `${e.clientY - 30}px`;
  });
  node.addEventListener("mouseleave", () => (tip.hidden = true));
}

function svgIn(container, height) {
  container.replaceChildren();
  const w = Math.max(200, container.clientWidth);
  const svg = el("svg", { viewBox: `0 0 ${w} ${height}`, height });
  container.appendChild(svg);
  return { svg, w, h: height };
}

function empty(container, msg = "Sem dados neste dia") {
  container.replaceChildren();
  const d = document.createElement("div");
  d.className = "empty";
  d.textContent = msg;
  container.appendChild(d);
}

function ring(container, pct, color) {
  container.replaceChildren();
  const svg = el("svg", { viewBox: "0 0 120 120", width: 96, height: 96 });
  const r = 50, c = 2 * Math.PI * r;
  el("circle", { cx: 60, cy: 60, r, fill: "none", stroke: css("grid"), "stroke-width": 12 }, svg);
  el("circle", {
    cx: 60, cy: 60, r, fill: "none", stroke: color, "stroke-width": 12, "stroke-linecap": "round",
    "stroke-dasharray": `${Math.min(1, pct) * c} ${c}`, transform: "rotate(-90 60 60)",
  }, svg);
  el("text", { x: 60, y: 66, "text-anchor": "middle", "font-size": 20, "font-weight": 700, fill: css("text"), text: `${Math.round(pct * 100)}%` }, svg);
  container.appendChild(svg);
}

function bars(container, { labels, series, height = 140, stacked = false, fmt = num, tickEvery = 1, goal, range }) {
  const n = labels.length;
  if (!n) return empty(container);
  const { svg, w, h } = svgIn(container, height);
  const pad = { l: 34, r: 6, t: 8, b: 20 };
  const totals = labels.map((_, i) => (stacked ? series.reduce((s, x) => s + (x.values[i] || 0), 0) : Math.max(...series.map((x) => x.values[i] || 0))));
  let max = Math.max(goal || 0, ...totals, range ? Math.max(...range.hi.filter((v) => v != null)) : 0);
  let min = range ? Math.min(...range.lo.filter((v) => v != null)) - 5 : 0;
  if (!isFinite(max) || max <= min) max = min + 1;
  max = max * 1.08;
  const y = (v) => pad.t + (h - pad.t - pad.b) * (1 - (v - min) / (max - min));
  for (let i = 0; i <= 3; i++) {
    const v = min + ((max - min) * i) / 3;
    el("line", { x1: pad.l, x2: w - pad.r, y1: y(v), y2: y(v), class: "gridline" }, svg);
    el("text", { x: pad.l - 6, y: y(v) + 4, "text-anchor": "end", text: Math.round(v).toLocaleString("pt-BR") }, svg);
  }
  if (goal) el("line", { x1: pad.l, x2: w - pad.r, y1: y(goal), y2: y(goal), stroke: css("muted"), "stroke-dasharray": "4 4" }, svg);
  const slot = (w - pad.l - pad.r) / n;
  const bw = Math.max(2, Math.min(28, slot * 0.6));
  labels.forEach((lab, i) => {
    const cx = pad.l + slot * i + slot / 2;
    const g = el("g", {}, svg);
    if (range) {
      const lo = range.lo[i], hi = range.hi[i];
      if (lo != null && hi != null) {
        el("rect", { x: cx - bw / 2, y: y(hi), width: bw, height: Math.max(2, y(lo) - y(hi)), rx: bw / 2, fill: range.color, opacity: 0.35 }, g);
        if (range.mid[i] != null) el("circle", { cx, cy: y(range.mid[i]), r: Math.min(4, bw / 2), fill: range.color }, g);
      }
    } else {
      let base = 0;
      series.forEach((s) => {
        const v = s.values[i] || 0;
        if (!v) return;
        const y0 = stacked ? y(base) : y(0);
        const y1 = y(stacked ? base + v : v);
        el("rect", { x: cx - bw / 2, y: y1, width: bw, height: Math.max(1, y0 - y1), rx: Math.min(4, bw / 3), fill: s.color }, g);
        if (stacked) base += v;
      });
    }
    el("rect", { x: cx - slot / 2, y: 0, width: slot, height: h, fill: "transparent" }, g);
    hover(g, typeof fmt === "function" ? fmt(i) : String(totals[i]));
    if (i % tickEvery === 0) el("text", { x: cx, y: h - 4, "text-anchor": "middle", text: lab }, svg);
  });
}

function line(container, points, { color, from, to, height = 150 }) {
  if (!points.length) return empty(container);
  const { svg, w, h } = svgIn(container, height);
  const pad = { l: 34, r: 6, t: 8, b: 20 };
  const vals = points.map((p) => p[1]);
  const min = Math.floor(Math.min(...vals) / 10) * 10 - 5;
  const max = Math.ceil(Math.max(...vals) / 10) * 10 + 5;
  const x = (t) => pad.l + ((t - from) / (to - from)) * (w - pad.l - pad.r);
  const y = (v) => pad.t + (h - pad.t - pad.b) * (1 - (v - min) / (max - min));
  for (let i = 0; i <= 3; i++) {
    const v = min + ((max - min) * i) / 3;
    el("line", { x1: pad.l, x2: w - pad.r, y1: y(v), y2: y(v), class: "gridline" }, svg);
    el("text", { x: pad.l - 6, y: y(v) + 4, "text-anchor": "end", text: Math.round(v) }, svg);
  }
  for (let hr = 0; hr <= 24; hr += 6) {
    const t = from + hr * 3600000;
    el("text", { x: x(t), y: h - 4, "text-anchor": "middle", text: `${String(hr % 24).padStart(2, "0")}h` }, svg);
  }
  let d = "";
  points.forEach(([t, v], i) => {
    const gap = i > 0 && t - points[i - 1][0] > 30 * 60000;
    d += `${i === 0 || gap ? "M" : "L"}${x(t).toFixed(1)},${y(v).toFixed(1)}`;
  });
  el("path", { d, fill: "none", stroke: color, "stroke-width": 1.6, "stroke-linejoin": "round" }, svg);
  const cursor = el("line", { y1: pad.t, y2: h - pad.b, stroke: css("muted"), "stroke-width": 1, visibility: "hidden" }, svg);
  const dot = el("circle", { r: 4, fill: color, visibility: "hidden" }, svg);
  const hit = el("rect", { x: pad.l, y: 0, width: w - pad.l - pad.r, height: h, fill: "transparent" }, svg);
  hit.addEventListener("mousemove", (e) => {
    const box = svg.getBoundingClientRect();
    const t = from + ((e.clientX - box.left) * (w / box.width) - pad.l) / (w - pad.l - pad.r) * (to - from);
    let best = points[0];
    for (const p of points) if (Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
    for (const n of [cursor, dot]) n.setAttribute("visibility", "visible");
    cursor.setAttribute("x1", x(best[0]));
    cursor.setAttribute("x2", x(best[0]));
    dot.setAttribute("cx", x(best[0]));
    dot.setAttribute("cy", y(best[1]));
    tip.textContent = `${hm(best[0])} · ${Math.round(best[1])} bpm`;
    tip.hidden = false;
    tip.style.left = `${e.clientX + 12}px`;
    tip.style.top = `${e.clientY - 30}px`;
  });
  hit.addEventListener("mouseleave", () => {
    tip.hidden = true;
    for (const n of [cursor, dot]) n.setAttribute("visibility", "hidden");
  });
}

function hypnogram(container, segments, start, end) {
  if (!segments.length) return empty(container, "Sem registro de sono nesta noite");
  const { svg, w, h } = svgIn(container, 130);
  const pad = { l: 64, r: 6, t: 6, b: 20 };
  const rowH = (h - pad.t - pad.b) / STAGES.length;
  const x = (t) => pad.l + ((t - start) / (end - start)) * (w - pad.l - pad.r);
  STAGES.forEach(([k, label], i) => {
    el("text", { x: pad.l - 8, y: pad.t + rowH * i + rowH / 2 + 4, "text-anchor": "end", text: label }, svg);
    el("line", { x1: pad.l, x2: w - pad.r, y1: pad.t + rowH * (i + 1), y2: pad.t + rowH * (i + 1), class: "gridline" }, svg);
  });
  segments.forEach(([s, e, st]) => {
    const i = STAGES.findIndex(([k]) => k === st);
    const r = el("rect", {
      x: x(s), y: pad.t + rowH * i + 3, width: Math.max(1, x(e) - x(s)), height: rowH - 6, rx: 3, fill: css(st),
    }, svg);
    hover(r, `${STAGES[i][1]} · ${hm(s)}–${hm(e)} (${Math.round((e - s) / 60000)} min)`);
  });
  el("text", { x: pad.l, y: h - 4, text: hm(start) }, svg);
  el("text", { x: w - pad.r, y: h - 4, "text-anchor": "end", text: hm(end) }, svg);
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

let summaryCache = null;
async function loadSummary() {
  $("day").value = state.day;
  $("next").disabled = state.day >= isoDay(new Date());
  const s = await api(`/api/summary?date=${state.day}`);
  summaryCache = s;
  renderSummary(s);
}

function renderSummary(s) {
  const st = s.steps;
  $("steps-total").textContent = num(st.total);
  $("steps-goal").textContent = `meta ${num(st.goal)}`;
  ring($("steps-ring"), st.goal ? st.total / st.goal : 0, css("steps"));
  bars($("steps-hourly"), {
    labels: st.hourly.map((_, i) => `${i}h`),
    series: [{ values: st.hourly, color: css("steps") }],
    height: 110, tickEvery: 6, fmt: (i) => `${i}h–${i + 1}h · ${num(st.hourly[i])} passos`,
  });

  const h = s.heart;
  $("hr-latest").textContent = h.latest ?? "–";
  $("hr-range").textContent = h.min != null ? `${Math.round(h.min)}–${Math.round(h.max)}` : "–";
  $("hr-avg").textContent = h.avg ?? "–";
  $("hr-rest").textContent = h.resting != null ? Math.round(h.resting) : "–";
  const from = new Date(s.date + "T00:00:00").getTime();
  line($("hr-chart"), h.points, { color: css("heart"), from, to: from + 86400000 });

  const sl = s.sleep;
  $("sleep-total").textContent = sl.asleep ? dur(sl.asleep) : "–";
  $("sleep-window").textContent = sl.start ? `${hm(sl.start)} – ${hm(sl.end)}` : "";
  const leg = $("sleep-legend");
  leg.replaceChildren();
  const all = Object.values(sl.minutes).reduce((a, b) => a + b, 0) || 1;
  for (const [k, label] of STAGES) {
    const li = document.createElement("li");
    li.innerHTML = `<i style="background:var(--${k})"></i>${label}<b>${dur(sl.minutes[k])} · ${Math.round((sl.minutes[k] / all) * 100)}%</b>`;
    leg.appendChild(li);
  }
  hypnogram($("sleep-chart"), sl.segments, sl.start, sl.end);

  $("spo2-avg").textContent = s.spo2.avg != null ? `${s.spo2.avg}%` : "–";
  $("spo2-range").textContent = s.spo2.min != null ? `${s.spo2.min}–${s.spo2.max}%` : "–";

  const ex = $("exercise-list");
  ex.replaceChildren();
  if (!s.exercise.length) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="muted">Nenhum exercício registrado</span>`;
    ex.appendChild(li);
  }
  for (const e of s.exercise) {
    const li = document.createElement("li");
    const mins = Math.round((e.end - e.start) / 60000);
    li.innerHTML = `<div><div class="k"></div><div class="muted">${hm(e.start)} – ${hm(e.end)}</div></div><div style="text-align:right"><b>${mins} min</b><div class="muted">${e.calories != null ? num(e.calories) + " kcal" : ""}</div></div>`;
    li.querySelector(".k").textContent = e.kind || "Exercício";
    ex.appendChild(li);
  }

  const ls = s.last_sync;
  const status = $("sync-status");
  status.className = ls && !ls.ok ? "muted err" : "muted";
  status.textContent = ls ? `${ls.ok ? "Atualizado" : "Falhou"} ${new Date(ls.ts).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}` : "Nunca sincronizado";
  status.title = ls ? ls.message : "";
}

let trendCache = null;
async function loadTrend() {
  document.querySelectorAll("#metric-tabs button").forEach((b) => b.classList.toggle("active", b.dataset.metric === state.metric));
  document.querySelectorAll("#period-tabs button").forEach((b) => b.classList.toggle("active", +b.dataset.days === state.days));
  trendCache = await api(`/api/trend?metric=${state.metric}&days=${state.days}&end=${state.day}`);
  renderTrend(trendCache);
}

function stat(label, value) {
  const d = document.createElement("div");
  d.innerHTML = `<span></span><b></b>`;
  d.querySelector("span").textContent = label;
  d.querySelector("b").textContent = value;
  return d;
}

const avg = (xs) => {
  const v = xs.filter((x) => x != null && x !== 0);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
};

function renderTrend(t) {
  const days = t.days;
  const labels = days.map((d) => (state.days <= 7 ? weekday(d.date) : shortDate(d.date)));
  const tickEvery = state.days <= 7 ? 1 : state.days <= 30 ? 5 : 14;
  const stats = $("trend-stats");
  stats.replaceChildren();
  const chart = $("trend-chart");
  if (t.metric === "steps") {
    const v = days.map((d) => d.total);
    const goal = summaryCache?.steps.goal;
    stats.append(stat("Média diária", num(Math.round(avg(v) || 0))), stat("Total", num(v.reduce((a, b) => a + b, 0))), stat("Dias na meta", `${v.filter((x) => x >= goal).length}/${v.length}`));
    bars(chart, { labels, series: [{ values: v, color: css("steps") }], goal, tickEvery, height: 220, fmt: (i) => `${shortDate(days[i].date)} · ${num(v[i])} passos` });
  } else if (t.metric === "heart") {
    const rest = days.map((d) => d.resting);
    stats.append(stat("Repouso médio", `${Math.round(avg(rest) || 0)} bpm`), stat("Média", `${Math.round(avg(days.map((d) => d.avg)) || 0)} bpm`), stat("Máxima", `${Math.max(...days.map((d) => d.max || 0)) || "–"} bpm`));
    bars(chart, {
      labels, series: [], tickEvery, height: 220,
      range: { lo: days.map((d) => d.min), hi: days.map((d) => d.max), mid: rest, color: css("heart") },
      fmt: (i) => `${shortDate(days[i].date)} · ${days[i].min ?? "–"}–${days[i].max ?? "–"} bpm · repouso ${days[i].resting != null ? Math.round(days[i].resting) : "–"}`,
    });
  } else if (t.metric === "sleep") {
    const asleep = days.map((d) => d.asleep);
    stats.append(stat("Média por noite", dur(avg(asleep))), stat("Profundo médio", dur(avg(days.map((d) => d.deep)))), stat("REM médio", dur(avg(days.map((d) => d.rem)))));
    bars(chart, {
      labels, stacked: true, tickEvery, height: 220,
      series: ["deep", "light", "rem", "awake"].map((k) => ({ values: days.map((d) => (d[k] || 0) / 60), color: css(k) })),
      fmt: (i) => `${shortDate(days[i].date)} · ${dur(days[i].asleep)} dormindo`,
    });
  } else {
    stats.append(stat("Média", `${(avg(days.map((d) => d.avg)) || 0).toFixed(1)}%`), stat("Menor", `${Math.min(...days.map((d) => d.min ?? 100))}%`));
    bars(chart, {
      labels, series: [], tickEvery, height: 220,
      range: { lo: days.map((d) => d.min), hi: days.map((d) => d.max), mid: days.map((d) => d.avg), color: css("spo2") },
      fmt: (i) => `${shortDate(days[i].date)} · média ${days[i].avg ?? "–"}%`,
    });
  }
}

async function refresh() {
  try {
    await Promise.all([loadSummary(), loadTrend()]);
  } catch (e) {
    $("sync-status").className = "muted err";
    $("sync-status").textContent = e.message;
  }
}

$("prev").onclick = () => { state.day = shiftDay(state.day, -1); refresh(); };
$("next").onclick = () => { state.day = shiftDay(state.day, 1); refresh(); };
$("day").onchange = (e) => { if (e.target.value) { state.day = e.target.value; refresh(); } };
document.querySelectorAll("#metric-tabs button").forEach((b) => (b.onclick = () => { state.metric = b.dataset.metric; loadTrend(); }));
document.querySelectorAll("#period-tabs button").forEach((b) => (b.onclick = () => { state.days = +b.dataset.days; loadTrend(); }));
document.querySelectorAll(".card[data-metric]").forEach((c) => (c.onclick = () => {
  state.metric = c.dataset.metric;
  loadTrend().then(() => document.querySelector(".trends").scrollIntoView({ behavior: "smooth" }));
}));
$("sync").onclick = async () => {
  const btn = $("sync");
  btn.disabled = true;
  btn.textContent = "Atualizando…";
  try {
    await api("/api/sync", { method: "POST", headers: { "X-Requested-With": "health-connect" } });
  } catch (e) {}
  btn.disabled = false;
  btn.textContent = "Atualizar";
  refresh();
};
let resizeTimer;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { if (summaryCache) renderSummary(summaryCache); if (trendCache) renderTrend(trendCache); }, 150);
});
refresh();
