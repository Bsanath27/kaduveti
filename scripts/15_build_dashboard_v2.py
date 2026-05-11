#!/usr/bin/env python3
"""15_build_dashboard_v2.py — emit outputs/dashboard.html."""
from __future__ import annotations

import base64
import json
from pathlib import Path

from config import FARM_LAT, FARM_LON, LANG_DEFAULT

ROOT = Path(__file__).parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
THUMBS = ROOT / "data" / "rasters" / "thumbnails"
OUT = ROOT / "outputs" / "dashboard.html"


def load_json(path: Path, default=None):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return default if default is not None else {}
    return default if default is not None else {}


def b64_image(path: Path) -> str:
    if not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def load_months_from_cache() -> list[dict]:
    months = []
    monthly_dir = PROCESSED / "monthly"
    if not monthly_dir.exists():
        return months
    for p in sorted(monthly_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text())
        except Exception:
            continue
        if data.get("status") != "ok":
            continue
        label = data.get("month")
        if label:
            data["thumb_b64"] = b64_image(THUMBS / f"{label}.png")
        months.append(data)
    return months


def list_health_pdfs() -> list[dict]:
    pdf_dir = ROOT / "outputs" / "health-cards"
    if not pdf_dir.exists():
        return []
    items = []
    for p in sorted(pdf_dir.glob("*.pdf")):
        items.append({
            "name": p.name,
            "path": f"outputs/health-cards/{p.name}",
        })
    return items


def gather_data() -> dict:
    return {
        "farm_center": [FARM_LAT, FARM_LON],
        "lang_default": LANG_DEFAULT,
        "ndvi_analytics": load_json(PROCESSED / "ndvi_analytics.json"),
        "actions": load_json(PROCESSED / "actions.json"),
        "climate": load_json(PROCESSED / "climate_summary.json"),
        "forecast": load_json(ROOT / "data" / "climate" / "forecast_14d.json"),
        "benchmark": load_json(PROCESSED / "benchmark.json"),
        "trees": load_json(PROCESSED / "trees_summary.json"),
        "trees_geojson": load_json(PROCESSED / "trees.geojson"),
        "boundary": load_json(RAW / "farm_boundary.geojson"),
        "blocks": load_json(RAW / "crop_blocks.geojson"),
        "months": load_months_from_cache(),
        "thumbnails": {p.stem: b64_image(p) for p in sorted(THUMBS.glob("*.png"))},
        "reports": list_health_pdfs(),
        "i18n": {
            "en": load_json(ROOT / "i18n" / "en.json"),
            "ta": load_json(ROOT / "i18n" / "ta.json"),
        },
    }


CSS = """
:root {
  --ink: #0f172a;
  --muted: #667085;
  --line: #d0d5dd;
  --paper: #ffffff;
  --bg: #f5f6f7;
  --accent: #0b61d6;
  --accent-2: #0e3a7a;
  --ok: #1b9c85;
  --warn: #f4a259;
  --danger: #d72638;
  --mono: "IBM Plex Mono", ui-monospace, monospace;
  --sans: "IBM Plex Sans", "Noto Sans Tamil", sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: var(--sans);
  color: var(--ink);
  background:
    linear-gradient(90deg, rgba(15, 23, 42, 0.03) 1px, transparent 1px) 0 0 / 32px 32px,
    linear-gradient(0deg, rgba(15, 23, 42, 0.03) 1px, transparent 1px) 0 0 / 32px 32px,
    var(--bg);
}
header {
  position: sticky;
  top: 0;
  z-index: 20;
  background: var(--paper);
  border-bottom: 1px solid var(--line);
}
.topbar {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 16px;
  padding: 14px 24px;
}
.brand {
  font-weight: 700;
  font-size: 18px;
  letter-spacing: -0.02em;
}
.brand span {
  font-size: 11px;
  letter-spacing: 0.22em;
  text-transform: uppercase;
  color: var(--muted);
  display: block;
}
nav {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
nav button {
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  padding: 8px 14px;
  font-size: 12px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  cursor: pointer;
  color: var(--muted);
}
nav button.active {
  border-color: var(--ink);
  color: var(--ink);
}
.primary {
  background: var(--accent);
  color: #fff;
  border: 1px solid var(--accent);
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 12px;
  cursor: pointer;
}
.ghost {
  background: transparent;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 12px;
  cursor: pointer;
}
.lang button {
  border: 1px solid var(--line);
  background: var(--paper);
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 12px;
  cursor: pointer;
}
.lang button.active {
  background: var(--accent);
  color: #fff;
  border-color: var(--accent);
}
main {
  max-width: 1280px;
  margin: 0 auto;
  padding: 24px;
}
.page-title {
  font-size: 28px;
  font-weight: 700;
  margin: 0 0 6px;
}
.page-sub { color: var(--muted); margin: 0 0 18px; }
.grid { display: grid; gap: 18px; }
.grid-2 { grid-template-columns: repeat(2, 1fr); }
.grid-3 { grid-template-columns: repeat(3, 1fr); }
.grid-4 { grid-template-columns: repeat(4, 1fr); }
.card {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 18px;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);
  animation: fadeUp 0.6s ease both;
}
@keyframes fadeUp {
  from { opacity: 0; transform: translateY(12px); }
  to { opacity: 1; transform: translateY(0); }
}
.kpi {
  display: grid;
  gap: 8px;
}
.kpi .value {
  font-size: 44px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.kpi .label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.08em; }
.kpi .unit { font-size: 12px; color: var(--muted); }
.actions {
  background: #fef5ea;
  border-left: 4px solid var(--warn);
}
.actions ol { margin: 0; padding-left: 16px; }
.actions li { margin-bottom: 6px; }
.metric {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px dashed var(--line);
}
.metric:last-child { border-bottom: none; }
.metric strong { font-weight: 600; }
.info {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  border: 1px solid var(--line);
  font-size: 11px;
  color: var(--muted);
  cursor: pointer;
}
.forecast {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 8px;
}
.forecast .day {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px;
  text-align: center;
  font-size: 12px;
}
.badge {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--muted);
}
.thumb {
  width: 100%;
  border-radius: 10px;
  border: 1px solid var(--line);
  aspect-ratio: 4 / 3;
  object-fit: cover;
  background: #0f172a;
}
.tile {
  border: 1px solid var(--line);
  border-radius: 10px;
  overflow: hidden;
}
.tile img { width: 100%; aspect-ratio: 1; object-fit: cover; display: block; }
.tile .meta { padding: 8px 10px; font-size: 12px; }
.compare-controls { display: flex; gap: 12px; align-items: center; }
select {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 12px;
}
.chart { height: 320px; }
#map { height: 360px; border-radius: 12px; border: 1px solid var(--line); }
.modal {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.65);
  display: none;
  align-items: center;
  justify-content: center;
  padding: 24px;
  z-index: 50;
}
.modal.show { display: flex; }
.modal-card {
  background: var(--paper);
  border-radius: 12px;
  max-width: 640px;
  width: 100%;
  padding: 20px;
}
.modal-card h3 { margin-top: 0; }
.bucket {
  display: grid;
  grid-template-columns: 80px 90px 1fr 1fr;
  gap: 8px;
  font-size: 12px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--line);
}
.bucket:last-child { border-bottom: none; }
.bucket .swatch { width: 24px; height: 10px; border-radius: 2px; }
.report-link {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--line);
}
.report-link:last-child { border-bottom: none; }
@media (max-width: 900px) {
  .grid-2, .grid-3, .grid-4 { grid-template-columns: 1fr; }
  .topbar { grid-template-columns: 1fr; }
  nav { justify-content: flex-start; }
}
"""


JS = """
const DATA = FARM_DATA;
const navItems = [
  { id: "today", key: "today" },
  { id: "compare", key: "compare" },
  { id: "ndvi", key: "ndvi" },
  { id: "climate", key: "climate" },
  { id: "land", key: "land" },
  { id: "benchmark", key: "benchmark" },
  { id: "reports", key: "reports" },
  { id: "help", key: "help" },
];

const state = {
  lang: localStorage.getItem("lang") || DATA.lang_default || "en",
  page: "today",
  compareMode: "year",
  compareMonth: "01",
  compareYear: null,
};

const t = (path) => {
  const bundle = DATA.i18n[state.lang] || {};
  return path.split(".").reduce((acc, key) => (acc ? acc[key] : null), bundle) || "";
};

const gloss = (key) => (DATA.i18n[state.lang]?.glossary || {})[key];

function setLang(lang) {
  state.lang = lang;
  localStorage.setItem("lang", lang);
  render();
}

function setPage(id) {
  state.page = id;
  render();
}

function navBar() {
  const nav = document.getElementById("nav");
  nav.innerHTML = "";
  navItems.forEach((item) => {
    const btn = document.createElement("button");
    btn.textContent = t(`nav.${item.key}`) || item.key;
    if (state.page === item.id) btn.classList.add("active");
    btn.onclick = () => setPage(item.id);
    nav.appendChild(btn);
  });
  document.querySelectorAll(".lang button").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.lang === state.lang);
  });
}

function infoButton(metric) {
  return `<span class=\"info\" data-metric=\"${metric}\">ⓘ</span>`;
}

function formatNum(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(val)) return "-";
  return Number(val).toFixed(digits);
}

function latestMonth() {
  const months = DATA.ndvi_analytics?.farm_series?.month || [];
  return months.length ? months[months.length - 1] : null;
}

function todayPage() {
  const health = DATA.ndvi_analytics?.farm_health_score ?? "-";
  const actions = DATA.actions?.top_3 || [];
  const latest = latestMonth();
  const thumbs = DATA.thumbnails || {};
  const thumb = latest && thumbs[latest] ? thumbs[latest] : "";
  const forecast = DATA.forecast?.daily || {};
  const days = forecast?.time || [];

  const forecastHtml = days.slice(0, 7).map((d, i) => {
    const tempMax = forecast?.temperature_2m_max?.[i];
    const rain = forecast?.precipitation_sum?.[i];
    return `<div class=\"day\"><div class=\"badge\">${d}</div><div><strong>${formatNum(tempMax, 0)}°C</strong></div><div>${formatNum(rain, 1)} mm</div></div>`;
  }).join("") || `<div class=\"day\">${t("messages.no_data")}</div>`;

  const actionsHtml = actions.length
    ? `<ol>${actions.map(a => `<li>${state.lang === "ta" ? a.action_ta : a.action_en}</li>`).join("")}</ol>`
    : `<div>${t("actions.no_action")}</div>`;

  return `
    <div>
      <h1 class=\"page-title\">${t("pages.today.title")}</h1>
      <p class=\"page-sub\">${t("pages.today.subtitle")}</p>
      <div class=\"grid grid-3\">
        <div class=\"card kpi\">
          <div class=\"label\">${t("metrics.farm_health")}</div>
          <div class=\"value\">${health}</div>
          <div class=\"unit\">/100 ${infoButton("farm_health_score")}</div>
        </div>
        <div class=\"card actions\">
          <h3>${t("nav.today")}</h3>
          ${actionsHtml}
        </div>
        <div class=\"card\">
          <h3>${t("messages.updated")}</h3>
          <div class=\"badge\">${latest || "-"}</div>
          ${thumb ? `<img class=\"thumb\" src=\"${thumb}\" alt=\"thumbnail\"/>` : `<div class=\"badge\">${t("messages.no_data")}</div>`}
        </div>
      </div>
      <div class=\"card\" style=\"margin-top:18px;\">
        <h3>${t("metrics.rainfall_14d")} ${infoButton("rainfall")}</h3>
        <div class=\"forecast\">${forecastHtml}</div>
      </div>
    </div>
  `;
}

function comparePage() {
  const months = DATA.months || [];
  const years = Array.from(new Set(months.map(m => m.month?.slice(0,4)).filter(Boolean))).sort();
  if (!state.compareYear && years.length) state.compareYear = years[years.length - 1];
  const monthOptions = ["01","02","03","04","05","06","07","08","09","10","11","12"];

  const controls = `
    <div class=\"compare-controls\">
      <button class=\"${state.compareMode === "year" ? "primary" : "ghost"}\" id=\"mode-year\">Years</button>
      <button class=\"${state.compareMode === "month" ? "primary" : "ghost"}\" id=\"mode-month\">Months</button>
      ${state.compareMode === "year" ? `
        <select id=\"month-picker\">${monthOptions.map(m => `<option value=\"${m}\" ${m === state.compareMonth ? "selected" : ""}>${m}</option>`).join("")}</select>
      ` : `
        <select id=\"year-picker\">${years.map(y => `<option value=\"${y}\" ${y === state.compareYear ? "selected" : ""}>${y}</option>`).join("")}</select>
      `}
    </div>
  `;

  let tiles = [];
  if (state.compareMode === "year") {
    tiles = years.map(y => months.find(m => m.month === `${y}-${state.compareMonth}`)).filter(Boolean);
  } else {
    tiles = monthOptions.map(m => months.find(mm => mm.month === `${state.compareYear}-${m}`)).filter(Boolean);
  }

  const tileHtml = tiles.length
    ? tiles.map(m => `
        <div class=\"tile\">
          ${m.thumb_b64 ? `<img src=\"${m.thumb_b64}\" alt=\"${m.month}\"/>` : ""}
          <div class=\"meta\"><strong>${m.month}</strong><div>NDVI ${formatNum(m.farm_ndvi)}</div></div>
        </div>
      `).join("")
    : `<div class=\"card\">${t("messages.no_data")}</div>`;

  return `
    <div>
      <h1 class=\"page-title\">${t("pages.compare.title")}</h1>
      <p class=\"page-sub\">${t("pages.compare.subtitle")}</p>
      ${controls}
      <div class=\"grid grid-4\" style=\"margin-top:16px;\">${tileHtml}</div>
    </div>
  `;
}

function ndviPage() {
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.ndvi.title")}</h1>
      <p class=\"page-sub\">${t("pages.ndvi.subtitle")}</p>
      <div class=\"card\">
        <canvas id=\"ndvi-chart\" class=\"chart\"></canvas>
      </div>
      <div class=\"grid grid-2\" style=\"margin-top:18px;\">
        <div class=\"card\">
          <h3>Seasonal heatmap</h3>
          <div id=\"heatmap\"></div>
        </div>
        <div class=\"card\">
          <h3>Distribution</h3>
          <canvas id=\"dist-chart\" class=\"chart\"></canvas>
        </div>
      </div>
    </div>
  `;
}

function climatePage() {
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.climate.title")}</h1>
      <p class=\"page-sub\">${t("pages.climate.subtitle")}</p>
      <div class=\"grid grid-2\">
        <div class=\"card\"><canvas id=\"climate-chart\" class=\"chart\"></canvas></div>
        <div class=\"card\">
          <div class=\"metric\"><strong>${t("metrics.rainfall_14d")}</strong><span>${formatNum(DATA.climate?.recent?.rainfall_mm || 0)} mm ${infoButton("rainfall")}</span></div>
          <div class=\"metric\"><strong>${t("metrics.et0_14d")}</strong><span>${formatNum(DATA.climate?.recent?.et0_mm || 0)} mm ${infoButton("et0")}</span></div>
          <div class=\"metric\"><strong>${t("metrics.ndwi")}</strong><span>${formatNum(DATA.climate?.recent?.ndwi || 0)} ${infoButton("ndwi")}</span></div>
          <div class=\"metric\"><strong>${t("metrics.ndvi")}</strong><span>${formatNum(DATA.climate?.recent?.ndvi || 0)} ${infoButton("ndvi")}</span></div>
        </div>
      </div>
    </div>
  `;
}

function landPage() {
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.land.title")}</h1>
      <p class=\"page-sub\">${t("pages.land.subtitle")}</p>
      <div class=\"grid grid-2\">
        <div class=\"card\"><div id=\"map\"></div></div>
        <div class=\"card\">
          <h3>${t("metrics.tree_count")} ${infoButton("tree_count")}</h3>
          <div id=\"trees-list\"></div>
          <div style=\"margin-top:12px;\">
            <a href=\"../dashboard/editor.html\" target=\"_blank\">${t("messages.open_editor")}</a>
          </div>
        </div>
      </div>
    </div>
  `;
}

function benchmarkPage() {
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.benchmark.title")}</h1>
      <p class=\"page-sub\">${t("pages.benchmark.subtitle")}</p>
      <div class=\"grid grid-2\">
        <div class=\"card\"><canvas id=\"bench-chart\" class=\"chart\"></canvas></div>
        <div class=\"card\">
          <div class=\"metric\"><strong>Latest percentile</strong><span>${formatNum(DATA.benchmark?.latest_percentile || 0, 1)}% ${infoButton("ndvi")}</span></div>
          <div class=\"metric\"><strong>Latest delta</strong><span>${formatNum(DATA.benchmark?.latest_delta || 0)} ${infoButton("ndvi")}</span></div>
          <div class=\"badge\">${DATA.benchmark?.latest_month || "-"}</div>
        </div>
      </div>
    </div>
  `;
}

function reportsPage() {
  const reports = DATA.reports || [];
  const reportHtml = reports.length
    ? reports.map(r => `<div class=\"report-link\"><span>${r.name}</span><a href=\"${r.path}\">Download</a></div>`).join("")
    : `<div>${t("messages.no_data")}</div>`;
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.reports.title")}</h1>
      <p class=\"page-sub\">${t("pages.reports.subtitle")}</p>
      <div class=\"card\">
        <div class=\"metric\"><strong>${t("messages.generate_pdf")}</strong><span><code>python3 scripts/14_generate_health_pdf.py</code></span></div>
      </div>
      <div class=\"card\" style=\"margin-top:18px;\">
        ${reportHtml}
      </div>
    </div>
  `;
}

function helpPage() {
  const glossary = DATA.i18n[state.lang]?.glossary || {};
  const cards = Object.keys(glossary).map((key) => {
    const g = glossary[key];
    const buckets = g.buckets.map(b => `
      <div class=\"bucket\">
        <div>${b.range}</div>
        <div><span class=\"swatch\" style=\"background:${b.color_hex}\"></span> ${b.label}</div>
        <div>${b.meaning}</div>
        <div>${b.action}</div>
      </div>
    `).join("");
    return `<div class=\"card\"><h3>${g.name}</h3><p>${g.long}</p>${buckets}</div>`;
  }).join("");
  return `
    <div>
      <h1 class=\"page-title\">${t("pages.help.title")}</h1>
      <p class=\"page-sub\">${t("pages.help.subtitle")}</p>
      <div class=\"grid grid-2\">${cards}</div>
    </div>
  `;
}

function renderPage() {
  switch (state.page) {
    case "today": return todayPage();
    case "compare": return comparePage();
    case "ndvi": return ndviPage();
    case "climate": return climatePage();
    case "land": return landPage();
    case "benchmark": return benchmarkPage();
    case "reports": return reportsPage();
    case "help": return helpPage();
    default: return todayPage();
  }
}

function render() {
  navBar();
  const page = document.getElementById("page");
  page.innerHTML = renderPage();

  const modeYear = document.getElementById("mode-year");
  const modeMonth = document.getElementById("mode-month");
  if (modeYear) modeYear.onclick = () => { state.compareMode = "year"; render(); };
  if (modeMonth) modeMonth.onclick = () => { state.compareMode = "month"; render(); };

  const monthPicker = document.getElementById("month-picker");
  if (monthPicker) monthPicker.onchange = (e) => { state.compareMonth = e.target.value; render(); };

  const yearPicker = document.getElementById("year-picker");
  if (yearPicker) yearPicker.onchange = (e) => { state.compareYear = e.target.value; render(); };

  if (state.page === "ndvi") {
    renderNdviCharts();
  }
  if (state.page === "climate") {
    renderClimateChart();
  }
  if (state.page === "land") {
    renderLandMap();
  }
  if (state.page === "benchmark") {
    renderBenchmarkChart();
  }
}

function renderNdviCharts() {
  const ctx = document.getElementById("ndvi-chart");
  if (!ctx) return;
  const farm = DATA.ndvi_analytics?.farm_series || { month: [], ndvi: [] };
  const datasets = [
    { label: "Farm", data: farm.ndvi, borderColor: "#0b61d6", backgroundColor: "rgba(11,97,214,0.2)", tension: 0.3 }
  ];
  const blocks = DATA.ndvi_analytics?.block_series || {};
  Object.values(blocks).forEach((b) => {
    datasets.push({
      label: b.label || b.crop_type || "Block",
      data: b.ndvi,
      borderColor: "rgba(15, 23, 42, 0.3)",
      backgroundColor: "rgba(15, 23, 42, 0.08)",
      tension: 0.3,
    });
  });
  new Chart(ctx, {
    type: "line",
    data: { labels: farm.month, datasets },
    options: { responsive: true, plugins: { legend: { position: "bottom" } } }
  });

  const dist = document.getElementById("dist-chart");
  if (dist && DATA.ndvi_analytics?.distribution) {
    const first = Object.values(DATA.ndvi_analytics.distribution)[0];
    if (first) {
      new Chart(dist, {
        type: "bar",
        data: { labels: first.bins || [], datasets: [{ label: "NDVI", data: first.counts || [], backgroundColor: "#0e3a7a" }] },
        options: { responsive: true, plugins: { legend: { display: false } } }
      });
    }
  }

  const heat = document.getElementById("heatmap");
  if (heat) {
    const months = DATA.months || [];
    const byYear = {};
    months.forEach(m => {
      const y = m.month.slice(0,4);
      const mo = m.month.slice(5,7);
      byYear[y] = byYear[y] || {};
      byYear[y][mo] = m.farm_ndvi;
    });
    const years = Object.keys(byYear).sort();
    const moList = ["01","02","03","04","05","06","07","08","09","10","11","12"];
    let html = "";
    years.forEach(y => {
      html += `<div style=\"display:grid;grid-template-columns:40px repeat(12,1fr);gap:2px;margin-bottom:4px;\">`;
      html += `<div class=\"badge\">${y}</div>`;
      moList.forEach(mo => {
        const v = byYear[y][mo];
        const color = v === undefined ? "#e2e8f0" : `rgba(11,97,214,${0.2 + Math.min(0.8, Math.max(0, v))})`;
        html += `<div class=\"bucket\" style=\"background:${color};height:18px;border-radius:3px;\"></div>`;
      });
      html += "</div>";
    });
    heat.innerHTML = html || "<div>No heatmap data.</div>";
  }
}

function renderClimateChart() {
  const ctx = document.getElementById("climate-chart");
  if (!ctx) return;
  const monthly = DATA.climate?.monthly || {};
  const labels = Object.keys(monthly).sort();
  const rainfall = labels.map(k => monthly[k]?.precipitation_sum || 0);
  const temp = labels.map(k => monthly[k]?.temperature_2m_mean || 0);
  new Chart(ctx, {
    type: "line",
    data: { labels, datasets: [
      { label: "Rainfall", data: rainfall, borderColor: "#0b61d6", yAxisID: "y" },
      { label: "Temp", data: temp, borderColor: "#f4a259", yAxisID: "y1" },
    ]},
    options: { responsive: true, scales: { y: { position: "left" }, y1: { position: "right" } } }
  });
}

function renderLandMap() {
  const mapEl = document.getElementById("map");
  if (!mapEl) return;
  const map = L.map(mapEl).setView(DATA.farm_center, 17);
  L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 22, attribution: "Esri World Imagery" }
  ).addTo(map);

  if (DATA.boundary?.features) {
    L.geoJSON(DATA.boundary, { style: { color: "#0b61d6", weight: 2, fillOpacity: 0.05 } }).addTo(map);
  }
  if (DATA.blocks?.features) {
    L.geoJSON(DATA.blocks, { style: { color: "#0e3a7a", weight: 1, fillOpacity: 0.12 } }).addTo(map);
  }
  // Tree markers — hidden by default, toggled via layer control
  const treesLayer = DATA.trees_geojson?.features
    ? L.geoJSON(DATA.trees_geojson, {
        pointToLayer: (_, latlng) => L.circleMarker(latlng, {
          radius: 4, color: "#1b9c85", fillColor: "#1b9c85",
          fillOpacity: 0.6, weight: 1
        })
      })
    : null;

  // Layer control (satellite base is already added; overlays are optional)
  const overlays = {};
  if (treesLayer) overlays[`🌴 Tree peaks (${DATA.trees_geojson.features.length})`] = treesLayer;
  L.control.layers(null, overlays, { collapsed: false }).addTo(map);
  // treesLayer intentionally NOT added to map — user enables via layer control

  const list = document.getElementById("trees-list");
  if (list) {
    const blocks = DATA.trees?.blocks || DATA.trees || {};
    const entries = Object.entries(blocks);
    const items = entries.map(([id, b]) => {
      return `<div class=\"metric\"><strong>${b.label || `Block ${id}`}</strong><span>${b.count || 0} trees</span></div>`;
    }).join("");
    list.innerHTML = items || `<div>${t("messages.no_data")}</div>`;
  }
}

function renderBenchmarkChart() {
  const ctx = document.getElementById("bench-chart");
  if (!ctx) return;
  const series = DATA.benchmark?.series || [];
  const labels = series.map(s => s.month);
  const farm = series.map(s => s.farm_ndvi);
  const neigh = series.map(s => s.neighbour_mean_ndvi);
  new Chart(ctx, {
    type: "line",
    data: { labels, datasets: [
      { label: "Farm", data: farm, borderColor: "#0b61d6", tension: 0.3 },
      { label: "Neighbour", data: neigh, borderColor: "#1b9c85", tension: 0.3 },
    ]},
    options: { responsive: true, plugins: { legend: { position: "bottom" } } }
  });
}

function openGlossary(metric) {
  const g = gloss(metric);
  if (!g) return;
  const modal = document.getElementById("modal");
  const body = document.getElementById("modal-body");
  const buckets = g.buckets.map(b => `
    <div class=\"bucket\">
      <div>${b.range}</div>
      <div><span class=\"swatch\" style=\"background:${b.color_hex}\"></span> ${b.label}</div>
      <div>${b.meaning}</div>
      <div>${b.action}</div>
    </div>
  `).join("");
  body.innerHTML = `<h3>${g.name}</h3><p>${g.long}</p>${buckets}`;
  modal.classList.add("show");
}

function setupModal() {
  document.body.addEventListener("click", (e) => {
    const target = e.target.closest(".info");
    if (target) {
      openGlossary(target.dataset.metric);
    }
    if (e.target.id === "modal" || e.target.id === "modal-close") {
      document.getElementById("modal").classList.remove("show");
    }
  });
}

function initLangButtons() {
  document.querySelectorAll(".lang button").forEach((btn) => {
    btn.onclick = () => setLang(btn.dataset.lang);
  });
}

render();
setupModal();
initLangButtons();
"""


def main() -> int:
    data = gather_data()
    data_json = json.dumps(data, ensure_ascii=False)

    html = f"""<!doctype html>
<html lang=\"{LANG_DEFAULT}\">
<head>
<meta charset=\"utf-8\" />
<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\" />
<title>Kaduveti Farm - Dashboard</title>
<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">
<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>
<link href=\"https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap\" rel=\"stylesheet\">
<link rel=\"stylesheet\" href=\"https://unpkg.com/leaflet@1.9.4/dist/leaflet.css\" crossorigin=\"\" />
<script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.4.4\"></script>
<script src=\"https://unpkg.com/leaflet@1.9.4/dist/leaflet.js\" crossorigin=\"\"></script>
<style>{CSS}</style>
</head>
<body>
<header>
  <div class=\"topbar\">
    <div class=\"brand\">Kaduveti<span>Farm Intelligence</span></div>
    <nav id=\"nav\"></nav>
    <div class=\"lang\">
      <button data-lang=\"en\">EN</button>
      <button data-lang=\"ta\">தமிழ்</button>
    </div>
  </div>
</header>
<main id=\"page\"></main>
<div id=\"modal\" class=\"modal\">
  <div class=\"modal-card\">
    <div style=\"display:flex;justify-content:space-between;align-items:center;\">
      <strong>Info</strong>
      <button id=\"modal-close\" class=\"ghost\" style=\"border:1px solid var(--line);padding:6px 8px;border-radius:6px;cursor:pointer;\">Close</button>
    </div>
    <div id=\"modal-body\" style=\"margin-top:12px;\"></div>
  </div>
</div>
<script>const FARM_DATA = {data_json};</script>
<script>{JS}</script>
</body>
</html>"""

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
