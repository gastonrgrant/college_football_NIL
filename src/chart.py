"""Interactive scatter: football roster cost vs wins."""

from __future__ import annotations

import csv
import json
from pathlib import Path

CONF_COLORS = {
    "sec": "#b45309",
    "big10": "#1d4e89",
    "big12": "#c2410c",
    "acc": "#1e4d8c",
    "american": "#0f766e",
    "belt": "#92400e",
    "mwest": "#3f6212",
    "midam": "#6d28d9",
    "usa": "#9f1239",
    "pac12": "#1e3a5f",
    "ind": "#44403c",
}


def chart_payload(seasons: list[dict], pulled_on: str, prediction: dict | None = None) -> dict:
    return {
        "pulledOn": pulled_on,
        "colors": CONF_COLORS,
        "prediction": prediction,
        "seasons": [
            {
                "year": season["year"],
                "spendAsOf": season["spend_as_of"],
                "missingSpend": season["missing_spend"],
                "postseasonGames": season["postseason_games"],
                "teams": [
                    {
                        "name": team["name"],
                        "conference": team["conference"],
                        "abbrev": team["conference_abbrev"],
                        "logo": team["logo"],
                        "power": team["power"],
                        "group6": team["group6"],
                        "wins": team["wins"],
                        "losses": team["losses"],
                        "games": team["games"],
                        "nil": team["nil_spend"],
                        "sor": team["sor_wins"],
                        "expected": team["expected_top25_wins"],
                        "sp": team.get("sp_plus"),
                    }
                    for team in season["teams"]
                ],
            }
            for season in seasons
        ],
    }


def write_residuals(path: Path, season: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fit = season.get("fit_all") or {}
    fields = [
        "name",
        "conference",
        "wins",
        "losses",
        "nil_spend",
        "games",
        "sor_wins",
        "expected_top25_wins",
        "vs_line",
    ]
    rows = []
    for team in season["teams"]:
        vs_line = None
        if fit and team["nil_spend"]:
            import math

            predicted = fit["intercept"] + fit["slope"] * math.log(team["nil_spend"])
            vs_line = team["sor_wins"] - predicted
        rows.append(
            {
                "name": team["name"],
                "conference": team["conference"],
                "wins": team["wins"],
                "losses": team["losses"],
                "nil_spend": "" if team["nil_spend"] is None else round(team["nil_spend"]),
                "games": team["games"],
                "sor_wins": round(team["sor_wins"], 3),
                "expected_top25_wins": round(team["expected_top25_wins"], 3),
                "vs_line": "" if vs_line is None else round(vs_line, 3),
            }
        )
    rows.sort(
        key=lambda row: (
            row["vs_line"] == "",
            -(row["vs_line"] if row["vs_line"] != "" else row["sor_wins"]),
        )
    )
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_chart(path: Path, seasons: list[dict], pulled_on: str, prediction: dict | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(chart_payload(seasons, pulled_on, prediction)).replace("<", "\\u003c")
    path.write_text(_PAGE.replace("__DATA__", data))


_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Roster cost vs strength of record</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: #f4f0e6;
    color: #1c1915;
    font-family: "Iowan Old Style", Palatino, Georgia, serif;
  }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 28px 20px 72px; }
  h1 { font-size: 30px; font-weight: 600; letter-spacing: -0.03em; margin: 0 0 8px; }
  .lede { max-width: 72ch; margin: 0 0 18px; line-height: 1.45; font-size: 17px; }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px; }
  button, input, select {
    font-family: ui-sans-serif, system-ui, sans-serif;
    font-size: 13px;
    background: transparent;
    color: #1c1915;
    border: 1px solid #1c1915;
    padding: 6px 10px;
    border-radius: 0;
  }
  button { cursor: pointer; }
  button.active, select.active { background: #1c1915; color: #f4f0e6; }
  input { min-width: 180px; }
  .stage { position: relative; background: #fffdf8; border: 1px solid #e4dccb; }
  svg { width: 100%; height: auto; display: block; }
  .tip {
    position: absolute; pointer-events: none; display: none;
    background: #1c1915; color: #f4f0e6; padding: 8px 10px;
    font-family: ui-sans-serif, system-ui, sans-serif; font-size: 12px; line-height: 1.4;
    width: 300px; z-index: 2;
  }
  .tip-meta { color: #d6d3d1; margin: 2px 0 8px; }
  .tip-block { margin-top: 8px; }
  .meta, .note { font-family: ui-sans-serif, system-ui, sans-serif; font-size: 12px; color: #5c564c; line-height: 1.45; }
  .meta { margin: 8px 0 18px; }
  table { width: 100%; border-collapse: collapse; font-family: ui-sans-serif, system-ui, sans-serif; font-size: 13px; }
  th, td { text-align: left; padding: 7px 8px; border-bottom: 1px solid #e4dccb; }
  th { font-weight: 600; cursor: pointer; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .pos { color: #166534; }
  .neg { color: #9f1239; }
  .logo-cell { width: 28px; }
  .logo-cell img { width: 22px; height: 22px; display: block; }
  .legend { display: flex; flex-wrap: wrap; gap: 10px 14px; margin: 8px 0 0; font-family: ui-sans-serif, system-ui, sans-serif; font-size: 12px; }
  .swatch { width: 9px; height: 9px; display: inline-block; margin-right: 5px; vertical-align: middle; }
  h2 { font-size: 18px; margin: 28px 0 8px; }
</style>
</head>
<body>
<div class="wrap">
  <h1 id="title">Roster cost vs strength of record</h1>
  <p class="lede" id="lede"></p>
  <div class="controls">
    <button id="tab-actual" type="button">Actual rosters</button>
    <button id="tab-predicted" type="button">Predicted from past seasons</button>
  </div>
  <div class="controls">
    <button id="y-sor" type="button">SOR</button>
    <button id="y-sp" type="button">ESPN SP+</button>
    <button id="y-wins" type="button">Wins</button>
  </div>
  <div class="controls">
    <span id="years"></span>
    <button id="all" type="button">All FBS</button>
    <button id="power" type="button">Power 4 + Notre Dame</button>
    <button id="group" type="button">Group of 6</button>
    <select id="conf" aria-label="One conference"><option value="">One conference</option></select>
    <input id="q" type="search" placeholder="Find a team" aria-label="Find a team">
    <button id="refresh" type="button">Update results</button>
  </div>
  <p class="meta" id="live"></p>
  <div class="stage" id="stage">
    <svg id="plot" viewBox="0 0 1100 680" role="img" aria-label="Scatter plot of roster cost and the selected result"></svg>
    <div class="tip" id="tip"></div>
  </div>
  <div class="legend" id="legend"></div>
  <p class="meta" id="meta"></p>
  <h2 id="table-title">Versus the line</h2>
  <table>
    <thead>
      <tr>
        <th></th>
        <th id="sort-name">Team</th>
        <th>Conference</th>
        <th class="num" id="sort-record">Record</th>
        <th class="num" id="sort-nil">Roster cost</th>
        <th class="num" id="sort-y">Strength of record</th>
        <th class="num" id="sort-gap">Versus the line</th>
      </tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>
  <p class="note" id="note"></p>
</div>
<script>
let DATA = __DATA__;
const svg = document.getElementById("plot");
const tip = document.getElementById("tip");
const NS = "http://www.w3.org/2000/svg";
let year = DATA.seasons[DATA.seasons.length - 1].year;
let page = "actual";
let metric = "sor";
let mode = "all";
let conf = "";
let query = "";
let sortKey = "gap";
let sortDir = -1;

function season() { return DATA.seasons.find(s => s.year === year); }
function renderYears() {
  const box = document.getElementById("years");
  if (page === "predicted") {
    box.replaceChildren();
    return;
  }
  const years = DATA.seasons.map(s => s.year).sort((a, b) => b - a);
  if (!years.includes(year)) year = years[0];
  box.replaceChildren();
  for (const y of years) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = String(y);
    button.classList.toggle("active", y === year);
    button.onclick = () => { year = y; draw(); };
    box.appendChild(button);
  }
}
function yearList(years) {
  const labels = years.map(String);
  if (labels.length < 2) return labels[0] || "";
  if (labels.length === 2) return labels.join(" and ");
  return labels.slice(0, -1).join(", ") + ", and " + labels[labels.length - 1];
}
function money(n) {
  if (n == null) return "—";
  return "$" + (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
}
function chance(n) {
  if (n == null) return "—";
  return Math.abs(n - Math.round(n)) < 0.05 ? String(Math.round(n)) : n.toFixed(1);
}
function signed(n) { return (n >= 0 ? "+" : "") + n.toFixed(1); }
function color(abbrev) { return DATA.colors[abbrev] || "#57534e"; }
function inView(team) {
  if (mode === "power") return team.power;
  if (mode === "group") return team.group6;
  if (mode === "conf") return team.abbrev === conf;
  return true;
}
function yOf(team) {
  if (metric === "wins") return team.wins;
  if (metric === "sp") return team.sp;
  return team.sor;
}
function hasY(team) {
  const y = yOf(team);
  return y != null && y !== "";
}
function formatY(n) {
  if (n == null) return "—";
  return metric === "sor" ? signed(n) : Number(n).toFixed(1);
}
function metricName() {
  if (metric === "wins") return "Wins";
  if (metric === "sp") return "ESPN SP+";
  return "Strength of record";
}
function fitLine(teams) {
  const pts = teams.filter(t => t.nil != null && hasY(t));
  if (pts.length < 5) return null;
  const xs = pts.map(t => Math.log(t.nil));
  const ys = pts.map(yOf);
  const n = xs.length;
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;
  let num = 0, den = 0;
  for (let i = 0; i < n; i++) {
    num += (xs[i] - mx) * (ys[i] - my);
    den += (xs[i] - mx) * (xs[i] - mx);
  }
  const slope = den ? num / den : 0;
  const intercept = my - slope * mx;
  let ssTot = 0, ssRes = 0;
  for (let i = 0; i < n; i++) {
    const predicted = intercept + slope * xs[i];
    ssTot += (ys[i] - my) * (ys[i] - my);
    ssRes += (ys[i] - predicted) * (ys[i] - predicted);
  }
  return { intercept, slope, r2: ssTot ? 1 - ssRes / ssTot : 0, n };
}
function gapOf(team, line) {
  if (!line || team.nil == null || !hasY(team)) return null;
  return yOf(team) - (line.intercept + line.slope * Math.log(team.nil));
}
function lineTeams() {
  if (page === "predicted") {
    return (DATA.prediction.points || []).filter(t => t.nil != null && inView(t));
  }
  const rows = [];
  for (const s of DATA.seasons) {
    for (const t of s.teams) {
      if (t.nil == null || !inView(t)) continue;
      rows.push(t);
    }
  }
  return rows;
}
function spendYears() {
  return DATA.seasons.filter(s => s.teams.some(t => t.nil != null)).map(s => s.year);
}
function matching(requireSpend, useQuery) {
  return season().teams.filter(t => {
    if (!hasY(t)) return false;
    if (requireSpend && t.nil == null) return false;
    if (!inView(t)) return false;
    if (useQuery && query && !t.name.toLowerCase().includes(query)) return false;
    return true;
  });
}
function el(name, attrs) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  return node;
}
function nice(min, max, count) {
  const span = max - min || 1;
  const step = Math.pow(10, Math.floor(Math.log10(span / count)));
  const err = (span / count) / step;
  const mult = err >= 7 ? 10 : err >= 3 ? 5 : err >= 1.5 ? 2 : 1;
  const size = mult * step;
  const start = Math.ceil(min / size) * size;
  const ticks = [];
  for (let v = start; v <= max + size * 0.01; v += size) ticks.push(v);
  return ticks;
}

let fillingConferences = false;
function fillConferences() {
  fillingConferences = true;
  const select = document.getElementById("conf");
  const seen = new Map();
  for (const team of season().teams) seen.set(team.abbrev, team.conference);
  select.replaceChildren();
  const blank = document.createElement("option");
  blank.value = "";
  blank.textContent = "One conference";
  select.appendChild(blank);
  for (const [abbrev, name] of [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]))) {
    const option = document.createElement("option");
    option.value = abbrev;
    option.textContent = name;
    select.appendChild(option);
  }
  select.value = mode === "conf" ? conf : "";
  select.classList.toggle("active", mode === "conf");
  fillingConferences = false;
}
function viewLabel() {
  if (mode === "power") return "Power 4 + Notre Dame";
  if (mode === "group") return "Group of 6";
  if (mode === "conf") {
    const team = season().teams.find(t => t.abbrev === conf);
    return team ? team.conference : "Conference";
  }
  return "All FBS";
}
function draw() {
  if (page === "predicted") year = DATA.prediction.targetYear;
  renderYears();
  document.getElementById("tab-actual").classList.toggle("active", page === "actual");
  document.getElementById("tab-predicted").classList.toggle("active", page === "predicted");
  document.getElementById("y-sor").classList.toggle("active", metric === "sor");
  document.getElementById("y-sp").classList.toggle("active", metric === "sp");
  document.getElementById("y-wins").classList.toggle("active", metric === "wins");
  document.getElementById("title").textContent = metric === "sp"
    ? "Roster cost vs ESPN SP+"
    : metric === "wins"
    ? "Roster cost vs wins"
    : "Roster cost vs strength of record";
  document.getElementById("sort-y").textContent = metricName();
  fillConferences();
  const history = lineTeams();
  const pool = matching(true, false);
  const teams = matching(true, true);
  const line = fitLine(history);
  const s = season();
  svg.replaceChildren();
  document.getElementById("all").classList.toggle("active", mode === "all");
  document.getElementById("power").classList.toggle("active", mode === "power");
  document.getElementById("group").classList.toggle("active", mode === "group");
  const seasonHasSpend = s.teams.some(t => t.nil != null);
  const years = spendYears();
  const growth = DATA.prediction ? Math.round(DATA.prediction.rate * 1000) / 10 : 0;
  const axisMeaning = metric === "wins"
    ? "Bottom to top is wins. A logo above the line has more wins than teams at that roster cost."
    : metric === "sp"
    ? "Bottom to top is ESPN SP+. Higher is a stronger team. A logo above the line has a higher SP+ than teams at that roster cost."
    : "Bottom to top is strength of record: wins compared with what an average top-25 team would win on the same schedule. Higher is a better résumé. A logo above the line has a better résumé than teams at that roster cost.";
  document.getElementById("lede").textContent = page === "predicted"
    ? `Each logo is a 2026 team at its real roster cost. The line is what ${yearList(DATA.prediction.sampleSeasons)} produced after those football budgets are restated as 2026 roster costs. Reported football spending rose about ${growth}% a year, and that rate is carried through 2026. This year's results are not used to draw the line. ${axisMeaning}`
    : seasonHasSpend
    ? `Each logo is an FBS team. Left to right is how much the roster cost. ${axisMeaning}`
    : "This season's games are included. There is no complete roster-cost figure for every FBS team this season, so there is no scatter. The 2026 scatter uses The Sideline's football roster estimates.";
  const updated = DATA.pulledOn;
  if (!seasonHasSpend || !teams.length) {
    document.getElementById("stage").style.display = "none";
    document.getElementById("legend").style.display = "none";
    document.getElementById("legend").replaceChildren();
    drawTable(matching(false, true), null);
    const count = matching(false, true).length;
    document.getElementById("meta").textContent = seasonHasSpend
      ? `No teams match in ${viewLabel()}.`
      : `${count} FBS teams in ${viewLabel()} · scores through ${updated}`;
    document.getElementById("note").textContent = "Group of 6 is the American, Sun Belt, MAC, Conference USA, Mountain West, and Pac-12, plus independents other than Notre Dame.";
    document.getElementById("table-title").textContent = year + " records";
    return;
  }
  document.getElementById("stage").style.display = "";
  document.getElementById("legend").style.display = "";
  const W = 1100, H = 680, m = { l: 78, r: 28, t: 24, b: 58 };
  const nils = pool.map(t => t.nil);
  const xMin = Math.log(Math.min(...nils));
  const xMax = Math.log(Math.max(...nils));
  const yCandidates = pool.map(yOf);
  if (line) {
    yCandidates.push(line.intercept + line.slope * xMin, line.intercept + line.slope * xMax);
  }
  let yMin = Math.min(...yCandidates);
  let yMax = Math.max(...yCandidates);
  const yPad = Math.max((yMax - yMin) * 0.08, 1);
  yMin -= yPad; yMax += yPad;
  if (yMax - yMin < 3) {
    const mid = (yMax + yMin) / 2;
    yMin = mid - 1.5;
    yMax = mid + 1.5;
  }
  const xPad = (xMax - xMin) * 0.06 || 0.05;
  const x0 = xMin - xPad, x1 = xMax + xPad;
  const plotW = W - m.l - m.r, plotH = H - m.t - m.b;
  const X = v => m.l + (Math.log(v) - x0) / (x1 - x0) * plotW;
  const Y = v => m.t + (yMax - v) / (yMax - yMin) * plotH;
  svg.appendChild(el("rect", { x: m.l, y: m.t, width: plotW, height: plotH, fill: "#fffdf8" }));
  const clip = el("clipPath", { id: "plotclip" });
  clip.appendChild(el("rect", { x: m.l, y: m.t, width: plotW, height: plotH }));
  const defs = el("defs", {});
  defs.appendChild(clip);
  svg.appendChild(defs);
  for (const tick of [2e6, 5e6, 1e7, 2e7, 5e7]) {
    if (tick < Math.exp(x0) || tick > Math.exp(x1)) continue;
    const x = X(tick);
    svg.appendChild(el("line", { x1: x, x2: x, y1: m.t, y2: H - m.b, stroke: "#efe8da", "stroke-width": 1 }));
    const label = el("text", { x, y: H - m.b + 22, "text-anchor": "middle", fill: "#5c564c", "font-size": 12, "font-family": "ui-sans-serif, system-ui, sans-serif" });
    label.textContent = money(tick);
    svg.appendChild(label);
  }
  const seenY = new Set();
  for (const tick of nice(yMin, yMax, 6)) {
    const y = Y(tick);
    const labelText = chance(tick);
    if (y < m.t - 1 || y > H - m.b + 1 || seenY.has(labelText)) continue;
    seenY.add(labelText);
    svg.appendChild(el("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: "#efe8da", "stroke-width": 1 }));
    const label = el("text", { x: m.l - 10, y: y + 4, "text-anchor": "end", fill: "#5c564c", "font-size": 12, "font-family": "ui-sans-serif, system-ui, sans-serif" });
    label.textContent = labelText;
    svg.appendChild(label);
  }
  const axis = el("text", { x: 18, y: H / 2, fill: "#1c1915", "font-size": 13, "font-family": "ui-sans-serif, system-ui, sans-serif", transform: `rotate(-90 18 ${H / 2})` });
  axis.textContent = metricName();
  svg.appendChild(axis);
  const xlab = el("text", { x: m.l + plotW / 2, y: H - 8, "text-anchor": "middle", fill: "#1c1915", "font-size": 13, "font-family": "ui-sans-serif, system-ui, sans-serif" });
  xlab.textContent = page === "predicted" ? "2026 roster cost" : "Estimated roster cost";
  svg.appendChild(xlab);
  const xA = Math.exp(x0), xB = Math.exp(x1);
  if (line) {
    const yAt = dollars => line.intercept + line.slope * Math.log(dollars);
    const x1p = X(xA), y1p = Y(yAt(xA)), x2p = X(xB), y2p = Y(yAt(xB));
    svg.appendChild(el("line", {
      x1: x1p, y1: y1p, x2: x2p, y2: y2p,
      stroke: "#1c1915", "stroke-width": 2, "clip-path": "url(#plotclip)"
    }));
    const hit = el("line", {
      x1: x1p, y1: y1p, x2: x2p, y2: y2p,
      stroke: "#000", "stroke-opacity": 0, "stroke-width": 18, "stroke-linecap": "round",
      "pointer-events": "stroke", "clip-path": "url(#plotclip)"
    });
    hit.style.cursor = "crosshair";
    const marker = el("circle", { r: 5, fill: "#1c1915", display: "none", "pointer-events": "none" });
    hit.addEventListener("mousemove", event => {
      const rect = svg.getBoundingClientRect();
      const sx = (event.clientX - rect.left) / rect.width * 1100;
      const clamped = Math.min(Math.max(sx, Math.min(x1p, x2p)), Math.max(x1p, x2p));
      const logDollars = x0 + (clamped - m.l) / plotW * (x1 - x0);
      const dollars = Math.exp(logDollars);
      const y = yAt(dollars);
      const gap = Math.abs(y).toFixed(1);
      const reading = metric === "wins"
        ? `Teams at this cost usually win ${y.toFixed(1)} games.`
        : metric === "sp"
        ? `Teams at this cost usually rate ${y.toFixed(1)} in ESPN SP+. A higher number is a stronger team.`
        : Math.abs(y) < 0.05
        ? "Teams at this cost usually win as many games as an average top-25 team would against the same opponents."
        : `Teams at this cost usually win ${gap} ${y > 0 ? "more" : "fewer"} games than an average top-25 team would against the same opponents.`;
      marker.setAttribute("cx", clamped);
      marker.setAttribute("cy", Y(y));
      marker.setAttribute("display", "inline");
      tip.style.display = "block";
      tip.innerHTML = `<strong>${money(dollars)}</strong><br>${reading}`;
      moveTip(event);
    });
    hit.addEventListener("mouseleave", () => {
      marker.setAttribute("display", "none");
      tip.style.display = "none";
    });
    svg.appendChild(hit);
    svg.appendChild(marker);
  }
  const seen = new Map();
  for (const team of teams) {
    const cx = X(team.nil), cy = Y(yOf(team));
    const g = el("g", {});
    g.appendChild(el("circle", { cx, cy, r: 16, fill: color(team.abbrev) }));
    g.appendChild(el("image", { href: team.logo, x: cx - 13, y: cy - 13, width: 26, height: 26 }));
    g.style.cursor = "pointer";
    g.addEventListener("mouseenter", event => showTip(team, line, event));
    g.addEventListener("mousemove", event => moveTip(event));
    g.addEventListener("mouseleave", () => { tip.style.display = "none"; });
    svg.appendChild(g);
    seen.set(team.abbrev, team.conference);
  }
  const legend = document.getElementById("legend");
  legend.replaceChildren();
  for (const [abbrev, name] of [...seen.entries()].sort((a, b) => a[1].localeCompare(b[1]))) {
    const item = document.createElement("span");
    item.innerHTML = `<span class="swatch" style="background:${color(abbrev)}"></span>${name}`;
    legend.appendChild(item);
  }
  const dates = s.spendAsOf ? `${s.spendAsOf[0]} to ${s.spendAsOf[1]}` : "";
  const omitted = (s.missingSpend || []).length
    ? ` · Not in the roster table: ${s.missingSpend.join(", ")}`
    : "";
  const countLabel = query ? `${teams.length} shown of ${pool.length} in ${viewLabel()}` : `${teams.length} teams in ${viewLabel()}`;
  const yearLabel = yearList(page === "predicted" ? DATA.prediction.sampleSeasons : years);
  const fitLabel = line ? `line from ${yearLabel}, ${line.n} team-seasons, R² ${line.r2.toFixed(2)}` : "not enough teams to fit a line";
  document.getElementById("meta").textContent = page === "predicted"
    ? `${countLabel} · ${fitLabel} · football spending inflated ${growth}% a year into 2026 · department-to-roster map R² ${DATA.prediction.mapR2.toFixed(2)} on ${DATA.prediction.mapN} schools · 2026 dots are The Sideline roster index · scores through ${updated}`
    : `${countLabel} · ${fitLabel} · roster estimates ${dates} · The Sideline football roster index, not an audited payroll · scores through ${updated}` + omitted;
  const sample = page === "predicted" && metric === "sp"
    ? "The 2026 logos use this season's ESPN SP+. The 2021–2024 SP+ tables are on Insider, so there is no line from those seasons."
    : page === "predicted"
    ? `The line is fit to ${yearLabel} after each football budget is restated in 2026 roster dollars. It does not use 2026 results.`
    : years.length > 1
    ? `The line is fit to ${yearLabel} together.`
    : `The line is still only ${yearLabel}. No complete roster-cost table exists for the other season.`;
  const meaning = metric === "wins"
    ? " The line is how many games teams at each roster cost won. A season that played a bowl has more games, so its win total can be higher."
    : metric === "sp"
    ? " SP+ is ESPN's rating of team strength. Higher is a stronger team."
    : " Strength of record compares a team's wins with what an average top-25 team would win on that schedule. Higher is a better résumé.";
  document.getElementById("note").textContent =
    sample + meaning + " The line describes that pattern. It does not say the spending caused the results. Group of 6 is the American, Sun Belt, MAC, Conference USA, Mountain West, and Pac-12, plus independents other than Notre Dame. Logos are the small images ESPN already hosts.";
  document.getElementById("table-title").textContent = "Versus the line";
  drawTable(teams, line);
}
function showTip(team, line, event) {
  const gap = gapOf(team, line);
  const who = page === "predicted" ? "Past seasons at this cost" : "Teams at this cost";
  const blocks = [];
  if (metric === "sor") {
    const ahead = team.wins - team.expected;
    const compared = Math.abs(ahead) < 0.05
      ? `${team.name} won ${team.wins}, the same number.`
      : `${team.name} won ${team.wins}, which is ${Math.abs(ahead).toFixed(1)} ${ahead > 0 ? "more" : "fewer"}.`;
    blocks.push(`A top-25 team would win ${team.expected.toFixed(1)} of these ${team.games}. ${compared}`);
    if (gap != null) {
      const usual = team.wins - gap;
      blocks.push(`${who} usually win ${usual.toFixed(1)} on a schedule like this. ${gap >= 0 ? "Above" : "Below"} the line by ${Math.abs(gap).toFixed(1)} wins.`);
    }
  } else if (metric === "sp") {
    blocks.push(`ESPN SP+ ${Number(team.sp).toFixed(1)}. A higher number is a stronger team.`);
    if (gap != null) {
      const usual = team.sp - gap;
      blocks.push(`${who} usually rate ${usual.toFixed(1)}. ${gap >= 0 ? "Above" : "Below"} the line by ${Math.abs(gap).toFixed(1)}.`);
    }
  } else if (gap != null) {
    const usual = team.wins - gap;
    blocks.push(`${who} usually win ${usual.toFixed(1)} games. ${gap >= 0 ? "Above" : "Below"} the line by ${Math.abs(gap).toFixed(1)} wins.`);
  }
  tip.style.display = "block";
  tip.innerHTML = `<strong>${team.name}</strong><div class="tip-meta">${team.wins}–${team.losses} · ${team.conference}<br>Roster cost ${money(team.nil)}</div>${blocks.map(text => `<div class="tip-block">${text}</div>`).join("")}`;
  moveTip(event);
}
function moveTip(event) {
  const stage = document.getElementById("stage").getBoundingClientRect();
  const width = tip.offsetWidth || 300;
  let left = event.clientX - stage.left + 14;
  if (left + width > stage.width - 8) left = event.clientX - stage.left - width - 14;
  tip.style.left = Math.max(8, left) + "px";
  tip.style.top = (event.clientY - stage.top + 14) + "px";
}
function drawTable(teams, line) {
  const body = document.getElementById("rows");
  const ranked = teams.map(t => ({ ...t, gap: gapOf(t, line) }));
  const key = !line && (sortKey === "gap" || sortKey === "nil") ? "record" : sortKey;
  const dir = sortDir;
  const valueOf = (team, key) => key === "name" ? team.name : key === "record" ? team.wins - team.losses : key === "nil" ? (team.nil || -1) : key === "y" ? (hasY(team) ? yOf(team) : -999) : (team.gap == null ? -999 : team.gap);
  ranked.sort((a, b) => {
    const av = valueOf(a, key);
    const bv = valueOf(b, key);
    if (typeof av === "string") return av.localeCompare(bv) * dir;
    return (av - bv) * dir;
  });
  body.replaceChildren();
  for (const team of ranked) {
    const tr = document.createElement("tr");
    const gap = team.gap == null ? "—" : signed(team.gap);
    const gapClass = team.gap == null ? "" : team.gap >= 0 ? "pos" : "neg";
    tr.innerHTML = `<td class="logo-cell"><img alt="" src="${team.logo}"></td><td>${team.name}</td><td>${team.conference}</td><td class="num">${team.wins}–${team.losses}</td><td class="num">${money(team.nil)}</td><td class="num">${formatY(hasY(team) ? yOf(team) : null)}</td><td class="num ${gapClass}">${gap}</td>`;
    body.appendChild(tr);
  }
}
function setMode(next) {
  mode = next;
  if (next !== "conf") conf = "";
  draw();
}
document.getElementById("tab-actual").onclick = () => { page = "actual"; draw(); };
document.getElementById("tab-predicted").onclick = () => { page = "predicted"; draw(); };
document.getElementById("y-sor").onclick = () => { metric = "sor"; draw(); };
document.getElementById("y-sp").onclick = () => { metric = "sp"; draw(); };
document.getElementById("y-wins").onclick = () => { metric = "wins"; draw(); };
document.getElementById("all").onclick = () => setMode("all");
document.getElementById("power").onclick = () => setMode("power");
document.getElementById("group").onclick = () => setMode("group");
document.getElementById("conf").onchange = event => {
  if (fillingConferences) return;
  conf = event.target.value;
  mode = conf ? "conf" : "all";
  draw();
};
document.getElementById("q").oninput = event => { query = event.target.value.trim().toLowerCase(); draw(); };
document.getElementById("refresh").onclick = () => loadLive(true);
for (const [id, key] of [["sort-name","name"],["sort-record","record"],["sort-nil","nil"],["sort-y","y"],["sort-gap","gap"]]) {
  document.getElementById(id).onclick = () => {
    if (sortKey === key) sortDir *= -1; else { sortKey = key; sortDir = key === "name" ? 1 : -1; }
    draw();
  };
}
async function loadLive(force) {
  const live = document.getElementById("live");
  if (force) live.textContent = "Asking ESPN…";
  try {
    const response = await fetch("/api/chart" + (force ? "?refresh=1" : ""), { cache: "no-store" });
    if (!response.ok) throw new Error(String(response.status));
    DATA = await response.json();
    live.textContent = "Reloaded the scores and recomputed the résumé. Roster dollars stay the saved Sideline snapshot.";
    draw();
  } catch (err) {
    if (location.protocol === "file:") {
      live.textContent = "This file is a saved snapshot. Run python analyze.py --serve and open that page so the chart reloads when ESPN updates after games.";
    } else if (force) {
      live.textContent = "Could not reach ESPN just now. The chart is still showing the last copy it had.";
    }
  }
}
draw();
loadLive(false);
</script>
</body>
</html>
"""
