#!/usr/bin/env python3
"""
08_build_dashboard.py
Generates outputs/dashboard.html — Swiss-style, self-contained, multi-page.
Reads all collected data and embeds it as JS; no server required.
"""
import json, base64
from pathlib import Path
from datetime import datetime

PROCESSED  = Path(__file__).parent.parent / "data" / "processed"
THUMB_DIR  = Path(__file__).parent.parent / "data" / "rasters" / "thumbnails"
OUTPUTS    = Path(__file__).parent.parent / "outputs"

def load_json(p):
    try:
        with open(p) as f: return json.load(f)
    except: return {}

def thumb_to_b64(month_label):
    p = THUMB_DIR / f"{month_label}.png"
    if p.exists():
        return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()
    return ""

def load_months_from_cache():
    """Read cached per-month JSONs directly — works even mid-fetch."""
    monthly_dir = PROCESSED / "monthly"
    months = []
    for p in sorted(monthly_dir.glob("*.json")):
        try:
            with open(p) as f:
                months.append(json.load(f))
        except:
            pass
    return months

def build():
    ts_master = load_json(PROCESSED / "ndvi_timeseries.json")
    env  = load_json(OUTPUTS   / "env_profile.json")
    ndvi_now = load_json(OUTPUTS / "ndvi_stats.json")

    # Use cached monthly files directly (available mid-fetch)
    cached_months = load_months_from_cache()
    master_months = ts_master.get("months", [])
    months = cached_months if len(cached_months) > len(master_months) else master_months
    ok_months = [m for m in months if m.get("status") == "ok"]

    # Embed thumbnails (b64) for history page
    for m in months:
        if m.get("status") == "ok":
            m["thumb_b64"] = thumb_to_b64(m["month"])

    # Build block series for chart
    blocks = {}
    for m in ok_months:
        for bs in m.get("block_stats", []):
            lbl = bs["label"]
            if lbl not in blocks:
                blocks[lbl] = {"label": lbl, "crop_type": bs["crop_type"], "data": []}
            blocks[lbl]["data"].append({
                "x": m["month"], "y": bs["mean"], "cloud": m.get("cloud_cover", 99)
            })

    # Farm-level series
    farm_series = [{"x": m["month"], "y": m["farm_ndvi"], "cloud": m.get("cloud_cover", 99)}
                   for m in ok_months]

    # Seasonal heatmap: months[year][month_num] = ndvi
    heatmap = {}
    for m in ok_months:
        y, mo = m["month"].split("-")
        heatmap.setdefault(y, {})[mo] = m["farm_ndvi"]

    cw = env.get("data", {}).get("current_weather", {})
    fc = env.get("data", {}).get("forecast_7day", {})
    cn = env.get("data", {}).get("climate_normals", {})
    sp = env.get("data", {}).get("soil_profile", {})
    ac = env.get("data", {}).get("agronomic_context", {})

    meta = {
        'farm': ts_master.get('farm','Kaduveti Farm'),
        'location': ts_master.get('location','Sirkazhi, Nagappattinam, Tamil Nadu'),
        'lat': ts_master.get('lat', 11.317),
        'lon': ts_master.get('lon', 79.888),
        'generated': ts_master.get('generated', datetime.now().isoformat()),
        'ok_months': len(ok_months),
        'total_months': len(months),
    }
    DATA_JS = f"const FARM_DATA = {json.dumps({'timeseries': months, 'farm_series': farm_series, 'block_series': list(blocks.values()), 'heatmap': heatmap, 'ndvi_now': ndvi_now, 'env': {'weather': cw, 'forecast': fc, 'climate': cn, 'soil': sp, 'agro': ac}, 'meta': meta}, separators=(',',':'))};"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kaduveti Farm — Intelligence Platform</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<script>{DATA_JS}</script>
<style>
*,*::before,*::after{{box-sizing:border-box;margin:0;padding:0}}
:root{{
  --black:#111111;--white:#ffffff;--grey-50:#f7f7f5;--grey-100:#edede9;
  --grey-200:#d9d9d4;--grey-400:#9b9b96;--grey-600:#6b6b66;
  --green-900:#1b4332;--green-700:#2d6a4f;--green-500:#52b788;
  --green-200:#b7e4c7;--green-50:#d8f3dc;
  --amber:#c47d18;--red:#c62828;--blue:#1565c0;
  --font:'Inter',system-ui,sans-serif;
  --r:4px;--shadow:0 1px 3px rgba(0,0,0,.08),0 1px 2px rgba(0,0,0,.04);
  --shadow-md:0 4px 12px rgba(0,0,0,.08);
}}
html{{font-size:14px;line-height:1.5}}
body{{font-family:var(--font);color:var(--black);background:var(--grey-50);min-height:100vh}}

/* NAV */
nav{{
  position:fixed;top:0;left:0;right:0;z-index:100;
  background:var(--green-900);color:white;
  display:flex;align-items:stretch;height:52px;
  border-bottom:1px solid var(--green-700);
}}
.nav-brand{{
  display:flex;align-items:center;gap:10px;
  padding:0 24px;border-right:1px solid var(--green-700);
  font-weight:600;font-size:13px;letter-spacing:.02em;white-space:nowrap;
}}
.nav-brand span{{font-weight:300;opacity:.7;font-size:11px;padding-left:4px;border-left:1px solid rgba(255,255,255,.2);margin-left:4px}}
.nav-tabs{{display:flex;gap:0}}
.nav-tab{{
  padding:0 20px;cursor:pointer;font-size:12px;font-weight:500;
  letter-spacing:.06em;text-transform:uppercase;opacity:.6;
  border:none;background:none;color:white;height:52px;
  border-bottom:2px solid transparent;transition:opacity .15s,border-color .15s;
}}
.nav-tab:hover{{opacity:.9}}
.nav-tab.active{{opacity:1;border-bottom-color:var(--green-200)}}
.nav-right{{margin-left:auto;display:flex;align-items:center;padding:0 20px;
  font-size:11px;opacity:.5;letter-spacing:.03em}}

/* LAYOUT */
.page{{display:none;padding:72px 0 40px}}
.page.active{{display:block}}
.container{{max-width:1280px;margin:0 auto;padding:0 32px}}
section{{margin-bottom:40px}}

/* TYPOGRAPHY */
.section-label{{
  font-size:10px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;
  color:var(--grey-600);padding-bottom:12px;border-bottom:1px solid var(--grey-200);
  margin-bottom:20px;
}}
h2{{font-size:22px;font-weight:600;letter-spacing:-.02em;color:var(--black);margin-bottom:4px}}
h3{{font-size:15px;font-weight:600;color:var(--black);margin-bottom:2px}}
p.muted{{font-size:12px;color:var(--grey-600)}}

/* KPI GRID */
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1px;background:var(--grey-200);border:1px solid var(--grey-200);border-radius:var(--r);overflow:hidden;margin-bottom:32px}}
.kpi{{background:white;padding:20px 18px}}
.kpi-label{{font-size:10px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--grey-600);margin-bottom:8px}}
.kpi-value{{font-size:28px;font-weight:700;letter-spacing:-.03em;line-height:1;color:var(--black)}}
.kpi-unit{{font-size:13px;font-weight:400;color:var(--grey-600);margin-left:2px}}
.kpi-delta{{font-size:11px;margin-top:6px;color:var(--grey-600)}}
.kpi-delta.up{{color:var(--green-700)}}
.kpi-delta.down{{color:var(--red)}}

/* CARDS */
.card{{background:white;border:1px solid var(--grey-200);border-radius:var(--r);padding:20px;box-shadow:var(--shadow)}}
.card-header{{margin-bottom:16px}}
.grid-2{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.grid-3{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}}
.grid-4{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}}

/* CHARTS */
.chart-wrap{{position:relative;width:100%;height:320px}}
.chart-wrap.tall{{height:420px}}
.chart-wrap.short{{height:240px}}

/* BLOCK BADGES */
.block-list{{display:flex;flex-direction:column;gap:10px}}
.block-item{{
  display:flex;align-items:center;gap:12px;padding:12px 14px;
  background:var(--grey-50);border-radius:var(--r);border-left:3px solid var(--green-500);
}}
.block-item.homestead{{border-left-color:#9b59b6}}
.block-item.temple{{border-left-color:#3498db}}
.block-item.paddy_field{{border-left-color:#2ecc71}}
.block-name{{flex:1;font-size:13px;font-weight:500}}
.block-type{{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:var(--grey-600);display:block}}
.ndvi-badge{{
  font-size:12px;font-weight:700;padding:4px 10px;border-radius:20px;
  background:var(--green-50);color:var(--green-700);letter-spacing:.02em;
}}
.ndvi-badge.excellent{{background:var(--green-50);color:var(--green-700)}}
.ndvi-badge.good{{background:#e8f5e9;color:#388e3c}}
.ndvi-badge.fair{{background:#fff8e1;color:#f57c00}}
.ndvi-badge.poor{{background:#fce4ec;color:var(--red)}}

/* WEATHER STRIP */
.weather-strip{{display:flex;gap:0;background:white;border:1px solid var(--grey-200);border-radius:var(--r);overflow:hidden}}
.weather-day{{
  flex:1;padding:14px 10px;text-align:center;border-right:1px solid var(--grey-200);
  font-size:11px;
}}
.weather-day:last-child{{border-right:none}}
.weather-day .date{{font-weight:600;color:var(--grey-600);letter-spacing:.04em;margin-bottom:8px}}
.weather-day .temp{{font-size:15px;font-weight:700;margin-bottom:2px}}
.weather-day .rain{{color:var(--blue);font-weight:500}}
.weather-day .et{{color:var(--amber);font-size:10px;margin-top:4px}}

/* SOIL TABLE */
.soil-table{{width:100%;border-collapse:collapse;font-size:12px}}
.soil-table th{{
  text-align:left;font-size:10px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;
  color:var(--grey-600);padding:8px 12px;border-bottom:2px solid var(--grey-200);
}}
.soil-table td{{padding:9px 12px;border-bottom:1px solid var(--grey-100)}}
.soil-table tr:last-child td{{border-bottom:none}}
.soil-table tr:hover td{{background:var(--grey-50)}}

/* SEASONAL HEATMAP */
.heatmap-grid{{display:grid;gap:2px;margin-top:8px}}
.hm-cell{{
  height:28px;border-radius:2px;display:flex;align-items:center;justify-content:center;
  font-size:9px;font-weight:600;color:white;cursor:default;transition:opacity .1s;
}}
.hm-cell:hover{{opacity:.8}}
.hm-labels{{display:grid;gap:2px;font-size:10px;color:var(--grey-600);font-weight:500}}
.hm-wrap{{display:flex;gap:8px;align-items:start}}
.hm-year-labels{{display:flex;flex-direction:column;gap:2px;padding-top:0}}
.hm-year-label{{height:28px;display:flex;align-items:center;font-size:10px;font-weight:600;
  color:var(--grey-600);white-space:nowrap}}

/* HISTORY PAGE */
.timeline-ctrl{{
  display:flex;align-items:center;gap:16px;padding:16px 0;
  border-bottom:1px solid var(--grey-200);margin-bottom:20px;
}}
.timeline-slider{{flex:1;accent-color:var(--green-700)}}
.timeline-label{{font-size:13px;font-weight:600;min-width:80px}}
.play-btn{{
  padding:7px 16px;background:var(--green-900);color:white;border:none;
  border-radius:var(--r);font-size:12px;font-weight:600;cursor:pointer;letter-spacing:.04em;
}}
.history-viewer{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.sat-panel{{position:relative;background:var(--black);border-radius:var(--r);overflow:hidden;aspect-ratio:1}}
.sat-panel img{{width:100%;height:100%;object-fit:cover}}
.sat-panel .panel-label{{
  position:absolute;bottom:10px;left:10px;background:rgba(0,0,0,.65);color:white;
  font-size:11px;font-weight:600;padding:4px 10px;border-radius:20px;letter-spacing:.04em;
}}
.sat-panel .no-data{{
  display:flex;align-items:center;justify-content:center;height:100%;
  color:var(--grey-400);font-size:12px;
}}
.month-stats{{display:flex;flex-direction:column;gap:10px}}
.stat-row{{display:flex;justify-content:space-between;align-items:center;
  padding:9px 0;border-bottom:1px solid var(--grey-100)}}
.stat-row:last-child{{border-bottom:none}}
.stat-label{{font-size:12px;color:var(--grey-600)}}
.stat-val{{font-size:13px;font-weight:600}}

/* NDVI TIMELINE DOT-STRIP */
.dot-strip{{display:flex;gap:2px;overflow-x:auto;padding:8px 0}}
.dot{{
  flex-shrink:0;width:10px;height:10px;border-radius:50%;cursor:pointer;
  transition:transform .1s;border:1px solid rgba(0,0,0,.1);
}}
.dot:hover{{transform:scale(1.5)}}
.dot.active-dot{{outline:2px solid var(--black);outline-offset:1px}}

/* REPORTS PAGE */
.report-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}}
.report-card{{
  background:white;border:1px solid var(--grey-200);border-radius:var(--r);
  padding:20px;display:flex;flex-direction:column;gap:12px;
}}
.report-card h3{{font-size:14px}}
.report-card p{{font-size:12px;color:var(--grey-600);line-height:1.6}}
.report-status{{display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:600}}
.status-ok::before{{content:'';width:6px;height:6px;border-radius:50%;background:var(--green-500);display:inline-block}}
.status-warn::before{{content:'';width:6px;height:6px;border-radius:50%;background:var(--amber);display:inline-block}}
.download-btn{{
  margin-top:auto;padding:8px 14px;border:1px solid var(--grey-200);border-radius:var(--r);
  font-size:12px;font-weight:600;cursor:pointer;text-decoration:none;text-align:center;
  color:var(--black);background:white;display:block;transition:background .15s;
}}
.download-btn:hover{{background:var(--grey-50)}}

/* ANALYSIS PAGE */
.control-bar{{display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap}}
.pill{{
  padding:5px 12px;border-radius:20px;font-size:11px;font-weight:600;cursor:pointer;
  border:1px solid var(--grey-200);background:white;color:var(--grey-600);
  letter-spacing:.04em;transition:all .15s;
}}
.pill.active{{background:var(--green-900);color:white;border-color:var(--green-900)}}

/* UTILITY */
.badge{{
  display:inline-block;padding:2px 8px;border-radius:20px;
  font-size:10px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;
}}
.badge.ok{{background:var(--green-50);color:var(--green-700)}}
.badge.warn{{background:#fff8e1;color:#f57c00}}
.divider{{height:1px;background:var(--grey-200);margin:24px 0}}
</style>
</head>
<body>

<nav>
  <div class="nav-brand">
    🌾 Kaduveti Farm<span>Sirkazhi · Nagappattinam</span>
  </div>
  <div class="nav-tabs">
    <button class="nav-tab active" onclick="showPage('overview',this)">Overview</button>
    <button class="nav-tab" onclick="showPage('analysis',this)">NDVI Analysis</button>
    <button class="nav-tab" onclick="showPage('history',this)">History</button>
    <button class="nav-tab" onclick="showPage('reports',this)">Reports</button>
  </div>
  <div class="nav-right" id="nav-meta"></div>
</nav>

<!-- ═══════════════════════════════════ OVERVIEW ═══════════════════════════════════ -->
<div id="page-overview" class="page active">
<div class="container">

  <section style="padding-top:8px">
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:20px">
      <div><h2>Farm Overview</h2><p class="muted" id="meta-sub"></p></div>
      <div style="font-size:11px;color:var(--grey-600)" id="last-updated"></div>
    </div>

    <div class="kpi-grid" id="kpi-grid"></div>

    <div class="grid-2" style="margin-bottom:16px">
      <div class="card">
        <div class="card-header">
          <div class="section-label">Crop Blocks — Current NDVI</div>
        </div>
        <div class="block-list" id="block-list"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div class="section-label">Current Weather &amp; 7-Day Forecast</div>
        </div>
        <div id="current-weather" style="margin-bottom:16px;font-size:13px"></div>
        <div class="weather-strip" id="weather-strip"></div>
      </div>
    </div>

    <div class="grid-3">
      <div class="card" style="grid-column:span 2">
        <div class="card-header"><div class="section-label">NDVI Trend — Last 24 Months</div></div>
        <div class="chart-wrap short"><canvas id="chart-mini-trend"></canvas></div>
      </div>
      <div class="card">
        <div class="card-header"><div class="section-label">Soil Profile</div></div>
        <div id="soil-summary" style="font-size:12px;line-height:1.8;color:var(--grey-600)"></div>
      </div>
    </div>
  </section>

</div>
</div>

<!-- ═══════════════════════════════════ ANALYSIS ════════════════════════════════════ -->
<div id="page-analysis" class="page">
<div class="container">

  <section style="padding-top:8px">
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:20px">
      <div><h2>NDVI Analysis</h2><p class="muted">5-year pixel-level vegetation health from Sentinel-2 L2A</p></div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-header">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <div class="section-label" style="margin-bottom:0">Monthly NDVI — Per Block + Farm Average</div>
          <div class="control-bar" style="margin-bottom:0">
            <div class="pill active" onclick="toggleSeries(this,'all')">All</div>
            <div class="pill" onclick="toggleSeries(this,'farm')">Farm avg</div>
          </div>
        </div>
      </div>
      <div class="chart-wrap tall" style="margin-top:12px"><canvas id="chart-timeseries"></canvas></div>
    </div>

    <div class="grid-2" style="margin-bottom:16px">
      <div class="card">
        <div class="card-header"><div class="section-label">Seasonal Pattern — NDVI Heatmap (Year × Month)</div></div>
        <div id="heatmap-container"></div>
      </div>
      <div class="card">
        <div class="card-header"><div class="section-label">Per-Block Annual Averages</div></div>
        <div class="chart-wrap" style="height:280px"><canvas id="chart-block-annual"></canvas></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="section-label">Farm-Level Monthly Stats Table</div></div>
      <div style="overflow-x:auto"><table class="soil-table" id="stats-table"></table></div>
    </div>
  </section>

</div>
</div>

<!-- ═══════════════════════════════════ HISTORY ════════════════════════════════════ -->
<div id="page-history" class="page">
<div class="container">

  <section style="padding-top:8px">
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:16px">
      <div><h2>Historical Imagery</h2><p class="muted">Sentinel-2 true-color + NDVI — monthly satellite view</p></div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="timeline-ctrl">
        <button class="play-btn" id="play-btn" onclick="togglePlay()">▶ Play</button>
        <input type="range" class="timeline-slider" id="timeline-slider" min="0" value="0">
        <span class="timeline-label" id="timeline-label">—</span>
      </div>
      <div class="dot-strip" id="dot-strip"></div>
    </div>

    <div class="history-viewer" style="margin-bottom:16px">
      <div>
        <div class="section-label">Satellite View</div>
        <div class="sat-panel" id="sat-panel">
          <div class="no-data">Select a month above</div>
        </div>
      </div>
      <div>
        <div class="section-label">Month Stats</div>
        <div class="card" style="height:100%">
          <div class="month-stats" id="month-stats"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="section-label">Full Timeline — NDVI Dots</div></div>
      <div class="chart-wrap short"><canvas id="chart-history-line"></canvas></div>
    </div>
  </section>

</div>
</div>

<!-- ═══════════════════════════════════ REPORTS ════════════════════════════════════ -->
<div id="page-reports" class="page">
<div class="container">

  <section style="padding-top:8px">
    <div style="margin-bottom:20px">
      <h2>Reports &amp; Data</h2>
      <p class="muted">Generated outputs — open or download for sharing</p>
    </div>

    <div class="report-grid" id="report-grid"></div>

    <div class="divider"></div>

    <div class="section-label">Environmental Data — Live Fetch</div>
    <div class="grid-2">
      <div class="card">
        <div class="card-header"><div class="section-label" style="border:none;margin-bottom:8px;padding-bottom:0">Climate Normals (30-year monthly)</div></div>
        <div style="overflow-x:auto"><table class="soil-table" id="climate-table"></table></div>
      </div>
      <div class="card">
        <div class="card-header"><div class="section-label" style="border:none;margin-bottom:8px;padding-bottom:0">Soil Profile — Nagappattinam District</div></div>
        <table class="soil-table" id="soil-table"></table>
        <div style="margin-top:12px;font-size:11px;color:var(--grey-600)" id="soil-interp"></div>
      </div>
    </div>
  </section>

</div>
</div>

<script>
// ─────────────────── ROUTING ───────────────────
function showPage(id, btn) {{
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.getElementById('page-' + id).classList.add('active');
  if (btn) btn.classList.add('active');
  if (id === 'history' && !historyReady) buildHistory();
  if (id === 'analysis' && !analysisReady) buildAnalysis();
  if (id === 'reports' && !reportsReady) buildReports();
}}

// ─────────────────── COLORS ───────────────────
const BLOCK_COLORS = {{
  'homestead':  '#9b59b6',
  'temple':     '#3498db',
  'paddy_field':'#27ae60',
  'default':    '#52b788',
}};
const MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

function ndviColor(v) {{
  if (v === null || isNaN(v)) return '#e0e0e0';
  if (v >= 0.6) return '#1b4332';
  if (v >= 0.45) return '#2d6a4f';
  if (v >= 0.3) return '#52b788';
  if (v >= 0.15) return '#b7e4c7';
  if (v >= 0) return '#f5cba7';
  return '#e74c3c';
}}
function ndviLabel(v) {{
  if (v === null || isNaN(v)) return '—';
  if (v >= 0.6) return 'Excellent';
  if (v >= 0.4) return 'Good';
  if (v >= 0.2) return 'Fair';
  return 'Poor';
}}

// ─────────────────── OVERVIEW ───────────────────
function buildOverview() {{
  const meta = FARM_DATA.meta;
  const now  = FARM_DATA.ndvi_now;
  const env  = FARM_DATA.env;
  const ts   = FARM_DATA.farm_series;

  document.getElementById('meta-sub').textContent =
    meta.location + ' · ' + meta.ok_months + ' months of satellite data';
  document.getElementById('last-updated').textContent =
    'Updated ' + (meta.generated ? meta.generated.slice(0,10) : '—');
  document.getElementById('nav-meta').textContent =
    meta.ok_months + ' scenes · 5-yr archive';

  // KPIs
  const latestNDVI = ts.length ? ts[ts.length-1].y : null;
  const prevNDVI   = ts.length > 1 ? ts[ts.length-2].y : null;
  const delta      = latestNDVI && prevNDVI ? (latestNDVI - prevNDVI) : null;
  const cw = env.weather || {{}};
  const kpis = [
    {{label:'Farm Area', value:'26.21', unit:'acres'}},
    {{label:'Total Blocks', value:'3', unit:''}},
    {{label:'Latest NDVI', value: latestNDVI ? latestNDVI.toFixed(3) : '—', unit:'',
      delta: delta ? (delta >= 0 ? '↑' : '↓') + ' ' + Math.abs(delta).toFixed(3) + ' vs prev month' : '',
      up: delta >= 0}},
    {{label:'Temperature', value: cw.temperature_2m ?? '—', unit:'°C'}},
    {{label:'Humidity', value: cw.relative_humidity_2m ?? '—', unit:'%'}},
    {{label:'Wind', value: cw.wind_speed_10m ?? '—', unit:'m/s'}},
    {{label:'Data Months', value: meta.ok_months, unit:''}},
  ];
  const grid = document.getElementById('kpi-grid');
  kpis.forEach(k => {{
    const d = document.createElement('div');
    d.className = 'kpi';
    d.innerHTML = `<div class="kpi-label">${{k.label}}</div>
      <div class="kpi-value">${{k.value}}<span class="kpi-unit">${{k.unit}}</span></div>
      ${{k.delta ? `<div class="kpi-delta ${{k.up?'up':'down'}}">${{k.delta}}</div>` : ''}}`;
    grid.appendChild(d);
  }});

  // Block list
  const blocks = FARM_DATA.ndvi_now.block_stats || [];
  const bl = document.getElementById('block-list');
  blocks.forEach(b => {{
    const health = ndviLabel(b.ndvi_mean);
    bl.innerHTML += `<div class="block-item ${{b.crop_type}}">
      <div><div class="block-name">${{b.label}}</div>
        <span class="block-type">${{b.crop_type.replace('_',' ')}}</span></div>
      <div class="ndvi-badge ${{health.toLowerCase()}}">${{b.ndvi_mean?.toFixed(3)}} · ${{health}}</div>
    </div>`;
  }});

  // Weather
  const cwd = env.weather || {{}};
  document.getElementById('current-weather').innerHTML =
    `<div style="display:flex;gap:24px">
      <div><span style="font-size:28px;font-weight:700">${{cwd.temperature_2m ?? '—'}}°</span><span style="color:var(--grey-600);font-size:12px"> C</span></div>
      <div style="font-size:12px;color:var(--grey-600);line-height:1.9">
        Humidity: <b>${{cwd.relative_humidity_2m ?? '—'}}%</b><br>
        Wind: <b>${{cwd.wind_speed_10m ?? '—'}} m/s</b><br>
        UV: <b>${{cwd.uv_index ?? '—'}}</b>
      </div>
    </div>`;

  const fc = env.forecast || {{}};
  const ws = document.getElementById('weather-strip');
  if (fc.time) {{
    fc.time.slice(0,7).forEach((d,i) => {{
      ws.innerHTML += `<div class="weather-day">
        <div class="date">${{d.slice(5)}}</div>
        <div class="temp">${{fc.temperature_2m_max[i]}}°/${{fc.temperature_2m_min[i]}}°</div>
        <div class="rain">💧 ${{fc.precipitation_sum[i]}}mm</div>
        <div class="et">ET₀ ${{fc.et0_fao_evapotranspiration[i].toFixed(1)}}</div>
      </div>`;
    }});
  }}

  // Soil summary
  const sp = env.soil || {{}};
  const layers = sp.layers || [];
  const soilEl = document.getElementById('soil-summary');
  if (layers.length) {{
    soilEl.innerHTML = layers.slice(0,2).map(l =>
      `<div style="padding:6px 0;border-bottom:1px solid var(--grey-100)">
        <b style="color:var(--black)">${{l.depth}}</b><br>
        Clay ${{l.clay_pct}}% · Sand ${{l.sand_pct}}% · pH ${{l.ph}}<br>
        SOC: ${{l.soc_g_kg}} g/kg
      </div>`
    ).join('') + `<div style="margin-top:8px;font-size:11px">${{sp.interpretation?.paddy || ''}}</div>`;
  }} else {{
    soilEl.textContent = 'Fluvio-marine deltaic alluvium, fine loamy, calcareous — Cauvery Delta Zone';
  }}

  // Mini trend chart (last 24 months)
  const last24 = ts.slice(-24);
  new Chart(document.getElementById('chart-mini-trend'), {{
    type: 'line',
    data: {{
      labels: last24.map(d => d.x.slice(2)),
      datasets: [{{
        data: last24.map(d => d.y),
        borderColor: '#2d6a4f', borderWidth: 2, tension: 0.4,
        fill: true, backgroundColor: 'rgba(45,106,79,0.06)',
        pointRadius: 2, pointHoverRadius: 4,
      }}]
    }},
    options: {{
      responsive:true, maintainAspectRatio:false,
      plugins:{{ legend:{{display:false}}, tooltip:{{ callbacks:{{ label: c => ' NDVI ' + c.parsed.y.toFixed(3) }} }} }},
      scales:{{
        x:{{ grid:{{display:false}}, ticks:{{font:{{size:10}}, maxTicksLimit:8}} }},
        y:{{ min:0, max:1, grid:{{color:'#edede9'}}, ticks:{{font:{{size:10}}, stepSize:0.2}} }},
      }}
    }}
  }});
}}

// ─────────────────── ANALYSIS ───────────────────
let analysisReady = false;
function buildAnalysis() {{
  if (analysisReady) return;
  analysisReady = true;

  const allTs = FARM_DATA.farm_series;
  const blocks = FARM_DATA.block_series;

  // Time series chart
  const datasets = [{{
    label: 'Farm Average',
    data: allTs.map(d => ({{x: d.x, y: d.y}})),
    borderColor: '#111', borderWidth: 2.5, tension: 0.4,
    fill: false, pointRadius: 2, borderDash: [4,2],
  }}];
  blocks.forEach(b => {{
    datasets.push({{
      label: b.label,
      data: b.data.map(d => ({{x: d.x, y: d.y}})),
      borderColor: BLOCK_COLORS[b.crop_type] || BLOCK_COLORS.default,
      borderWidth: 1.8, tension: 0.4, fill: false, pointRadius: 1.5,
    }});
  }});

  new Chart(document.getElementById('chart-timeseries'), {{
    type: 'line',
    data: {{ datasets }},
    options: {{
      responsive:true, maintainAspectRatio:false,
      parsing: false,
      plugins:{{
        legend:{{ position:'bottom', labels:{{boxWidth:12, font:{{size:11}}}} }},
        tooltip:{{ callbacks:{{ label: c => ' ' + c.dataset.label + ': ' + c.parsed.y.toFixed(3) }} }},
      }},
      scales:{{
        x:{{ type:'category', grid:{{display:false}}, ticks:{{font:{{size:10}}, maxTicksLimit:16}} }},
        y:{{ min:0, max:1, grid:{{color:'#edede9'}}, ticks:{{font:{{size:10}}, stepSize:0.2}} }},
      }}
    }}
  }});

  // Seasonal heatmap
  const hm = FARM_DATA.heatmap;
  const years = Object.keys(hm).sort();
  const months = ['01','02','03','04','05','06','07','08','09','10','11','12'];
  const container = document.getElementById('heatmap-container');

  // Month header
  const monthHeader = document.createElement('div');
  monthHeader.style.cssText = 'display:flex;gap:2px;padding-left:44px;margin-bottom:2px';
  months.forEach(m => {{
    const el = document.createElement('div');
    el.style.cssText = 'flex:1;text-align:center;font-size:9px;font-weight:600;color:#6b6b66;text-transform:uppercase';
    el.textContent = MONTH_NAMES[parseInt(m)-1].slice(0,1);
    monthHeader.appendChild(el);
  }});
  container.appendChild(monthHeader);

  years.forEach(yr => {{
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:2px;margin-bottom:2px;align-items:center';
    const lbl = document.createElement('div');
    lbl.style.cssText = 'width:40px;font-size:10px;font-weight:600;color:#6b6b66;text-align:right;padding-right:4px;flex-shrink:0';
    lbl.textContent = yr;
    row.appendChild(lbl);
    months.forEach(mo => {{
      const cell = document.createElement('div');
      cell.className = 'hm-cell';
      cell.style.flex = '1';
      const v = hm[yr]?.[mo];
      cell.style.background = v != null ? ndviColor(v) : '#edede9';
      cell.title = yr + '-' + mo + (v != null ? ' · NDVI ' + v.toFixed(3) : ' · no data');
      if (v != null && v > 0.45) cell.textContent = v.toFixed(2);
      row.appendChild(cell);
    }});
    container.appendChild(row);
  }});

  // Block annual averages
  const annualData = {{}};
  blocks.forEach(b => {{
    const byYear = {{}};
    b.data.forEach(d => {{
      const yr = d.x.slice(0,4);
      if (!byYear[yr]) byYear[yr] = [];
      byYear[yr].push(d.y);
    }});
    annualData[b.label] = {{}};
    Object.keys(byYear).forEach(yr => {{
      const vals = byYear[yr];
      annualData[b.label][yr] = vals.reduce((a,v)=>a+v,0)/vals.length;
    }});
  }});
  const annualYears = [...new Set(blocks.flatMap(b => Object.keys(annualData[b.label])))].sort();
  new Chart(document.getElementById('chart-block-annual'), {{
    type: 'bar',
    data: {{
      labels: annualYears,
      datasets: blocks.map(b => ({{
        label: b.label,
        data: annualYears.map(yr => annualData[b.label][yr]?.toFixed(3) ?? null),
        backgroundColor: BLOCK_COLORS[b.crop_type] || BLOCK_COLORS.default,
      }}))
    }},
    options: {{
      responsive:true, maintainAspectRatio:false,
      plugins:{{ legend:{{ position:'bottom', labels:{{boxWidth:12, font:{{size:11}}}} }} }},
      scales:{{
        x:{{ grid:{{display:false}}, ticks:{{font:{{size:10}}}} }},
        y:{{ min:0, max:1, grid:{{color:'#edede9'}}, ticks:{{font:{{size:10}}, stepSize:0.2}} }},
      }}
    }}
  }});

  // Stats table
  const tbl = document.getElementById('stats-table');
  tbl.innerHTML = '<thead><tr><th>Month</th><th>Farm NDVI</th><th>Cloud %</th><th>Scene</th></tr></thead>';
  const tbody = document.createElement('tbody');
  FARM_DATA.timeseries.filter(m => m.status === 'ok').slice(-24).forEach(m => {{
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${{m.month}}</td>
      <td><span style="font-weight:600;color:${{ndviColor(m.farm_ndvi)}}">${{m.farm_ndvi?.toFixed(3)}}</span></td>
      <td>${{m.cloud_cover?.toFixed(1) ?? '—'}}%</td>
      <td style="font-size:10px;color:#6b6b66">${{m.scene_id?.slice(0,20) ?? '—'}}</td>`;
    tbody.appendChild(tr);
  }});
  tbl.appendChild(tbody);
}}

// ─────────────────── HISTORY ───────────────────
let historyReady = false, playInterval = null, currentIdx = 0;
const okMonths = FARM_DATA.timeseries.filter(m => m.status === 'ok');

function buildHistory() {{
  if (historyReady) return;
  historyReady = true;

  const slider = document.getElementById('timeline-slider');
  slider.max = okMonths.length - 1;
  slider.addEventListener('input', e => showMonth(parseInt(e.target.value)));

  // Dot strip
  const strip = document.getElementById('dot-strip');
  okMonths.forEach((m, i) => {{
    const dot = document.createElement('div');
    dot.className = 'dot';
    dot.style.background = ndviColor(m.farm_ndvi);
    dot.title = m.month + ' · NDVI ' + (m.farm_ndvi?.toFixed(3) ?? '—');
    dot.onclick = () => {{ document.getElementById('timeline-slider').value = i; showMonth(i); }};
    dot.id = 'dot-' + i;
    strip.appendChild(dot);
  }});

  // History line chart
  new Chart(document.getElementById('chart-history-line'), {{
    type: 'line',
    data: {{
      labels: okMonths.map(m => m.month.slice(2)),
      datasets: [{{
        data: okMonths.map(m => m.farm_ndvi),
        borderColor: '#2d6a4f', borderWidth: 1.5, tension: 0.4, fill: false, pointRadius: 0,
      }}]
    }},
    options: {{
      responsive:true, maintainAspectRatio:false,
      plugins:{{ legend:{{display:false}} }},
      scales:{{
        x:{{ grid:{{display:false}}, ticks:{{font:{{size:9}}, maxTicksLimit:20}} }},
        y:{{ min:0, max:1, grid:{{color:'#edede9'}}, ticks:{{font:{{size:10}}}} }},
      }}
    }}
  }});

  showMonth(okMonths.length - 1);
}}

function showMonth(i) {{
  currentIdx = i;
  document.getElementById('timeline-slider').value = i;
  document.querySelectorAll('.dot').forEach((d,j) => d.classList.toggle('active-dot', j===i));
  const m = okMonths[i];
  document.getElementById('timeline-label').textContent = m.month;

  // Satellite image
  const panel = document.getElementById('sat-panel');
  if (m.thumb_b64) {{
    panel.innerHTML = `<img src="${{m.thumb_b64}}" alt="Sentinel-2 ${{m.month}}">
      <div class="panel-label">${{m.month}} · Sentinel-2 True Color</div>`;
  }} else {{
    panel.innerHTML = `<div class="no-data">No imagery — cloud ${{m.cloud_cover?.toFixed(0)}}%</div>`;
  }}

  // Stats
  const stats = document.getElementById('month-stats');
  const blocks = m.block_stats || [];
  stats.innerHTML = `
    <div class="stat-row"><span class="stat-label">Month</span><span class="stat-val">${{m.month}}</span></div>
    <div class="stat-row"><span class="stat-label">Farm NDVI</span>
      <span class="stat-val" style="color:${{ndviColor(m.farm_ndvi)}}">${{m.farm_ndvi?.toFixed(4) ?? '—'}} · ${{ndviLabel(m.farm_ndvi)}}</span></div>
    <div class="stat-row"><span class="stat-label">Farm NDWI</span><span class="stat-val">${{m.farm_ndwi?.toFixed(3) ?? '—'}}</span></div>
    <div class="stat-row"><span class="stat-label">Cloud cover</span><span class="stat-val">${{m.cloud_cover?.toFixed(1) ?? '—'}}%</span></div>
    <div class="stat-row"><span class="stat-label">Scene</span><span class="stat-val" style="font-size:11px">${{m.scene_date ?? '—'}}</span></div>
    <div style="margin-top:12px;border-top:1px solid var(--grey-200);padding-top:12px">
      <div class="section-label" style="border:none;margin-bottom:8px">Block NDVI</div>
      ${{blocks.map(b => `<div class="stat-row">
        <span class="stat-label">${{b.label}}</span>
        <span class="stat-val" style="color:${{BLOCK_COLORS[b.crop_type] || '#52b788'}}">${{b.mean?.toFixed(3)}}</span>
      </div>`).join('')}}
    </div>`;
}}

function togglePlay() {{
  const btn = document.getElementById('play-btn');
  if (playInterval) {{
    clearInterval(playInterval); playInterval = null; btn.textContent = '▶ Play';
  }} else {{
    btn.textContent = '⏸ Pause';
    playInterval = setInterval(() => {{
      const next = (currentIdx + 1) % okMonths.length;
      showMonth(next);
      if (next === okMonths.length - 1) {{ clearInterval(playInterval); playInterval = null; btn.textContent = '▶ Play'; }}
    }}, 600);
  }}
}}

// ─────────────────── REPORTS ───────────────────
let reportsReady = false;
function buildReports() {{
  if (reportsReady) return;
  reportsReady = true;

  const reports = [
    {{title:'Validation Report', desc:'Topology, containment, overlap, and area consistency checks across all GeoJSON layers.', file:'validation_report.md', status:'ok'}},
    {{title:'Interactive Map', desc:'Folium satellite map with layer toggle, clickable popups, and measure tool.', file:'kaduveti_map.html', status:'ok'}},
    {{title:'Printable PDF Map', desc:'A4 landscape cartographic map with north arrow, scale bar, and legend.', file:'kaduveti_farm_map.pdf', status:'ok'}},
    {{title:'NDVI Heatmap', desc:'Sentinel-2 NDVI + NDWI side-by-side heatmap (Dec 2025).', file:'ndvi_ndwi_heatmap.png', status:'ok'}},
    {{title:'Block Stats Chart', desc:'Per-block NDVI bar chart with statistics table.', file:'block_ndvi_stats.png', status:'ok'}},
    {{title:'Environmental Profile', desc:'Current weather, 7-day forecast, climate normals, soil profile, agro-climatic context.', file:'env_report.md', status:'ok'}},
    {{title:'GEE-Ready GeoJSON', desc:'Unified FeatureCollection with area fields, ready for Google Earth Engine.', file:'../data/processed/kaduveti_farm.geojson', status:'ok'}},
  ];
  const grid = document.getElementById('report-grid');
  reports.forEach(r => {{
    grid.innerHTML += `<div class="report-card">
      <h3>${{r.title}}</h3>
      <p>${{r.desc}}</p>
      <div class="report-status status-${{r.status}}">${{r.status === 'ok' ? 'Complete' : 'Warning'}}</div>
      <a href="${{r.file}}" class="download-btn" target="_blank">Open / Download</a>
    </div>`;
  }});

  // Climate table
  const cn = FARM_DATA.env.climate || {{}};
  const months_abbr = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec','Ann'];
  const vars = {{
    'T2M_MAX': 'Max Temp (°C)',
    'T2M_MIN': 'Min Temp (°C)',
    'RH2M': 'Humidity (%)',
    'PRECTOTCORR': 'Rainfall (mm)',
    'ALLSKY_SFC_SW_DWN': 'Solar Rad',
  }};
  const ctbl = document.getElementById('climate-table');
  ctbl.innerHTML = '<thead><tr><th>Variable</th>' + months_abbr.map(m=>`<th>${{m}}</th>`).join('') + '</tr></thead>';
  const ctbody = document.createElement('tbody');
  Object.entries(vars).forEach(([key, label]) => {{
    if (!cn[key]) return;
    const tr = document.createElement('tr');
    const monthKeys = ['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC','ANN'];
    tr.innerHTML = `<td><b>${{label}}</b></td>` + monthKeys.map(mk => `<td>${{cn[key][mk] ?? '—'}}</td>`).join('');
    ctbody.appendChild(tr);
  }});
  ctbl.appendChild(ctbody);

  // Soil table
  const sp = FARM_DATA.env.soil || {{}};
  const layers = sp.layers || [];
  const stbl = document.getElementById('soil-table');
  stbl.innerHTML = '<thead><tr><th>Depth</th><th>Clay%</th><th>Sand%</th><th>Silt%</th><th>pH</th><th>SOC g/kg</th><th>Bulk Density</th></tr></thead>';
  const stbody = document.createElement('tbody');
  layers.forEach(l => {{
    const tr = document.createElement('tr');
    tr.innerHTML = `<td>${{l.depth}}</td><td>${{l.clay_pct}}</td><td>${{l.sand_pct}}</td><td>${{l.silt_pct}}</td><td>${{l.ph}}</td><td>${{l.soc_g_kg}}</td><td>${{l.bulk_density}}</td>`;
    stbody.appendChild(tr);
  }});
  stbl.appendChild(stbody);

  const interp = sp.interpretation || {{}};
  document.getElementById('soil-interp').innerHTML = Object.entries(interp)
    .map(([k,v]) => `<b>${{k.replace(/_/g,' ')}}:</b> ${{v}}<br>`).join('');
}}

// ─────────────────── SERIES TOGGLE ───────────────────
function toggleSeries(el, mode) {{
  document.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
  el.classList.add('active');
}}

// ─────────────────── INIT ───────────────────
buildOverview();
</script>
</body>
</html>"""

    out = OUTPUTS / "dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"✓ Dashboard: {out}")
    print(f"  Pages: Overview | NDVI Analysis | History | Reports")
    months_ok = len(ok_months)
    print(f"  Time series: {months_ok} months loaded")
    print(f"  Thumbnails: {len(list(THUMB_DIR.glob('*.png')))} satellite images")

if __name__ == "__main__":
    build()
