#!/usr/bin/env python3
"""15_build_dashboard_v2.py — emit outputs/dashboard.html (Swiss design)."""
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
        items.append({"name": p.name, "path": f"outputs/health-cards/{p.name}"})
    return items


def compute_trends(months: list[dict]) -> list[dict]:
    """Compute 3/6/12-month moving averages and trend direction for NDVI."""
    if not months:
        return []

    trends = []
    for i, m in enumerate(months):
        month_str = m.get("month", "")
        ndvi = m.get("farm_ndvi")
        if ndvi is None:
            continue

        # Calculate SMA-3 (3-month moving average)
        sma_3 = None
        if i >= 2:
            sma_3 = (months[i-2].get("farm_ndvi", 0) +
                    months[i-1].get("farm_ndvi", 0) +
                    ndvi) / 3.0

        # Calculate SMA-6 (6-month moving average)
        sma_6 = None
        if i >= 5:
            sma_6 = sum(months[j].get("farm_ndvi", 0) for j in range(i-5, i+1)) / 6.0

        # Calculate SMA-12 (12-month moving average)
        sma_12 = None
        if i >= 11:
            sma_12 = sum(months[j].get("farm_ndvi", 0) for j in range(i-11, i+1)) / 12.0

        # Determine trend direction
        trend_direction = "flat"
        trend_magnitude = 0.0
        trend_confidence = 0.0

        if sma_3 is not None and sma_6 is not None:
            trend_magnitude = ((sma_3 - sma_6) / sma_6) * 100.0 if sma_6 > 0 else 0.0
            if trend_magnitude > 1:
                trend_direction = "up"
                trend_confidence = min(abs(trend_magnitude) / 10, 1.0)
            elif trend_magnitude < -1:
                trend_direction = "down"
                trend_confidence = min(abs(trend_magnitude) / 10, 1.0)
            else:
                trend_direction = "flat"
                trend_confidence = 0.5

        trend_record = {
            "month": month_str,
            "ndvi": round(ndvi, 4),
            "sma_3": round(sma_3, 4) if sma_3 is not None else None,
            "sma_6": round(sma_6, 4) if sma_6 is not None else None,
            "sma_12": round(sma_12, 4) if sma_12 is not None else None,
            "trend_direction": trend_direction,
            "trend_magnitude": round(trend_magnitude, 2),
            "trend_confidence": round(trend_confidence, 2),
        }
        trends.append(trend_record)

    # Save trend analysis data
    trend_file = PROCESSED / "trend_analysis.json"
    trend_file.write_text(json.dumps(trends, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ Computed {len(trends)} trend records")

    return trends


def compute_anomalies(months: list[dict]) -> list[dict]:
    """Detect anomalies using z-score > 2.0 (2 std deviations)."""
    if not months or len(months) < 5:
        return []

    # Collect all NDVI values
    ndvi_values = [m.get("farm_ndvi") for m in months if m.get("farm_ndvi") is not None]
    if len(ndvi_values) < 5:
        return []

    # Calculate mean and std dev
    mean_ndvi = sum(ndvi_values) / len(ndvi_values)
    variance = sum((x - mean_ndvi) ** 2 for x in ndvi_values) / len(ndvi_values)
    std_dev = variance ** 0.5

    if std_dev == 0:
        return []

    # Detect anomalies
    anomalies = []
    for m in months:
        month_str = m.get("month", "")
        ndvi = m.get("farm_ndvi")
        if ndvi is None:
            continue

        # Calculate z-score
        z_score = (ndvi - mean_ndvi) / std_dev if std_dev > 0 else 0.0

        # Anomaly threshold: |z| > 2.0
        if abs(z_score) > 2.0:
            # Determine severity
            abs_z = abs(z_score)
            if abs_z >= 3.0:
                severity = "critical"
            elif abs_z >= 2.5:
                severity = "major"
            else:
                severity = "minor"

            # Generate explanation
            if ndvi < mean_ndvi:
                explanation = "Unusually low NDVI (possible stress or cloud cover)"
            else:
                explanation = "Unusually high NDVI (exceptional conditions)"

            anomaly_record = {
                "date": month_str,
                "metric": "ndvi",
                "value": round(ndvi, 4),
                "mean": round(mean_ndvi, 4),
                "std_dev": round(std_dev, 4),
                "z_score": round(z_score, 2),
                "severity": severity,
                "explanation": explanation,
            }
            anomalies.append(anomaly_record)

    # Save anomalies data
    anomaly_file = PROCESSED / "anomalies.json"
    anomaly_file.write_text(json.dumps(anomalies, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ Detected {len(anomalies)} anomalies")

    return anomalies


def extract_historical_data(months: list[dict]) -> dict:
    """Extract NDVI data for 2024, 2025, 2026 for year-over-year comparison."""
    historical = {"2024": [], "2025": [], "2026": []}

    # Group months by year
    by_year = {}
    for m in months:
        month_str = m.get("month", "")
        ndvi = m.get("farm_ndvi")
        if ndvi is None or not month_str:
            continue
        year = month_str[:4]
        if year not in by_year:
            by_year[year] = []
        by_year[year].append({"month": month_str, "ndvi": round(ndvi, 4)})

    # Populate historical data
    for year in ["2024", "2025", "2026"]:
        if year in by_year:
            historical[year] = sorted(by_year[year], key=lambda x: x["month"])

    return historical


def gather_data() -> dict:
    esri_path = ROOT / "data" / "rasters" / "farm_esri.png"
    months = load_months_from_cache()
    trends = compute_trends(months)
    anomalies = compute_anomalies(months)

    # Extract historical data for 2024, 2025, 2026
    historical_data = extract_historical_data(months)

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
        "months": months,
        "trends": trends,
        "anomalies": anomalies,
        "historical": historical_data,
        "thumbnails": {p.stem: b64_image(p) for p in sorted(THUMBS.glob("*.png"))},
        "esri_base": b64_image(esri_path),
        "reports": list_health_pdfs(),
        "i18n": {
            "en": load_json(ROOT / "i18n" / "en.json"),
            "ta": load_json(ROOT / "i18n" / "ta.json"),
        },
    }


CSS = """
/* ── Tokens ─────────────────────────────────────────────────────────── */
:root {
  /* Colors — semantic palette */
  --primary:    #1d4ed8;
  --primary-dk: #1e40af;
  --success:    #059669;
  --success-dk: #047857;
  --warning:    #d97706;
  --warning-dk: #b45309;
  --danger:     #dc2626;
  --danger-dk:  #b91c1c;
  --neutral-bg: #f8fafc;
  --neutral-bg-dark: #1f2937;
  --neutral-text: #0f172a;
  --neutral-text-dark: #f0f0f0;
  --neutral-muted: #64748b;
  --neutral-border: #e2e8f0;

  /* Legacy aliases (for compatibility) */
  --ink:        #0f172a;
  --ink-2:      #334155;
  --muted:      #64748b;
  --faint:      #94a3b8;
  --line:       #e2e8f0;
  --line-2:     #cbd5e1;
  --paper:      #ffffff;
  --bg:         #f8fafc;
  --accent:     #1d4ed8;
  --accent-dim: rgba(29,78,216,0.08);
  --ok:         #059669;
  --ok-dim:     rgba(5,150,105,0.09);
  --warn:       #d97706;
  --warn-dim:   rgba(217,119,6,0.09);
  --danger:     #dc2626;
  --danger-dim: rgba(220,38,38,0.09);

  /* Typography scale (6-tier) */
  --font-display: 56px;
  --font-heading-xl: 28px;
  --font-heading: 20px;
  --font-subheading: 16px;
  --font-body: 14px;
  --font-caption: 12px;

  /* Line heights */
  --lh-display: 1.2;
  --lh-heading: 1.3;
  --lh-body: 1.6;
  --lh-caption: 1.4;

  /* Letter spacing */
  --ls-tight: -0.02em;
  --ls-normal: 0px;
  --ls-wide: 0.05em;

  /* Spacing scale (4px baseline grid) */
  --space-xs:  4px;
  --space-sm:  8px;
  --space-md:  12px;
  --space-lg:  16px;
  --space-xl:  20px;
  --space-2xl: 24px;
  --space-3xl: 32px;
  --space-4xl: 40px;
  --space-5xl: 48px;

  /* Font families */
  --mono:  "IBM Plex Mono", ui-monospace, SFMono-Regular, monospace;
  --sans:  "IBM Plex Sans", "Noto Sans Tamil", system-ui, sans-serif;
  --sans-tamil: "Noto Sans Tamil", "IBM Plex Sans", system-ui, sans-serif;

  /* Shadows */
  --shadow-sm: 0 2px 8px rgba(0,0,0,0.08);
  --shadow-md: 0 4px 12px rgba(0,0,0,0.12);
  --shadow-lg: 0 10px 24px rgba(15, 23, 42, 0.06);
}

/* ── Reset ───────────────────────────────────────────────────────────── */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; }
body {
  font-family: var(--sans);
  font-size: 14px;
  line-height: 1.55;
  color: var(--ink);
  background: var(--bg);
  -webkit-font-smoothing: antialiased;
}

/* ── Header ──────────────────────────────────────────────────────────── */
header {
  position: sticky; top: 0; z-index: 30;
  background: var(--paper);
  border-bottom: 1px solid var(--line);
}
.topbar {
  display: flex; align-items: center; gap: 16px;
  padding: 0 28px; height: 52px;
}
.brand {
  display: flex; align-items: center; gap: 10px;
  font-weight: 700; font-size: 15px; letter-spacing: -0.025em;
  color: var(--ink); text-decoration: none; flex-shrink: 0;
}
.brand-mark {
  width: 24px; height: 24px; border-radius: 6px;
  background: var(--accent);
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0;
}
.brand-mark svg { display: block; }
.brand-sub {
  font-size: 10px; letter-spacing: 0.16em;
  text-transform: uppercase; color: var(--muted);
  font-weight: 400; margin-left: 6px;
}
.topbar-spacer { flex: 1; }
.lang { display: flex; gap: 2px; }
.lang button {
  border: 1px solid var(--line); background: transparent;
  border-radius: 4px; padding: 4px 10px;
  font-size: 12px; letter-spacing: 0.04em;
  cursor: pointer; color: var(--muted); font-family: var(--sans);
  transition: background 0.12s, color 0.12s, border-color 0.12s;
}
.lang button.active {
  background: var(--ink); color: var(--paper); border-color: var(--ink);
}
.lang button:hover:not(.active) { border-color: var(--line-2); color: var(--ink-2); }

/* ── Tab Nav ─────────────────────────────────────────────────────────── */
.nav-bar {
  background: var(--paper); padding: 0 28px;
  border-top: 1px solid var(--line);
  display: flex; overflow-x: auto; scrollbar-width: none;
}
.nav-bar::-webkit-scrollbar { display: none; }
nav#nav { display: flex; gap: 0; }
nav#nav button {
  border: none; background: transparent;
  padding: 0 14px; height: 42px;
  font-size: 11px; letter-spacing: 0.09em; text-transform: uppercase;
  font-weight: 600; cursor: pointer;
  color: var(--muted); white-space: nowrap;
  position: relative; font-family: var(--sans);
  transition: color 0.12s;
}
nav#nav button::after {
  content: ''; position: absolute;
  bottom: 0; left: 14px; right: 14px; height: 2px;
  background: var(--accent);
  transform: scaleX(0);
  transition: transform 0.15s cubic-bezier(0.4,0,0.2,1);
  border-radius: 2px 2px 0 0;
}
nav#nav button.active { color: var(--ink); }
nav#nav button.active::after { transform: scaleX(1); }
nav#nav button:hover:not(.active) { color: var(--ink-2); }

/* ── Layout ──────────────────────────────────────────────────────────── */
main { max-width: 1280px; margin: 0 auto; padding: 28px; }

/* ── Page header ─────────────────────────────────────────────────────── */
.page-header { margin-bottom: 22px; }
.page-title {
  font-size: 28px; font-weight: 700;
  letter-spacing: -0.028em; line-height: 1.1;
}
.page-sub { color: var(--muted); font-size: 13px; margin-top: 4px; }

/* ── Grid ────────────────────────────────────────────────────────────── */
.grid   { display: grid; gap: 16px; }
.grid-2 { grid-template-columns: repeat(2, 1fr); }
.grid-3 { grid-template-columns: repeat(3, 1fr); }
.grid-4 { grid-template-columns: repeat(4, 1fr); }
.mt     { margin-top: 16px; }

/* ── Card ────────────────────────────────────────────────────────────── */
.card {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 8px; padding: 20px;
  box-shadow: var(--shadow-sm);
}
.card-label {
  font-size: 10px; font-weight: 700; letter-spacing: 0.12em;
  text-transform: uppercase; color: var(--muted);
  margin-bottom: 10px;
}

/* ── KPI ─────────────────────────────────────────────────────────────── */
.kpi { display: flex; flex-direction: column; gap: 6px; }
.kpi .label {
  font-size: 10px; font-weight: 700; letter-spacing: 0.12em;
  text-transform: uppercase; color: var(--muted);
}
.kpi .value {
  font-size: 56px; font-weight: 700;
  letter-spacing: -0.04em; line-height: 0.95;
  font-variant-numeric: tabular-nums; color: var(--ink);
}
.kpi .unit {
  display: flex; align-items: center; gap: 8px;
  font-size: 12px; color: var(--muted); margin-top: 4px;
}

/* ── Status pill ─────────────────────────────────────────────────────── */
.pill {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 8px; border-radius: 4px;
  font-size: 11px; font-weight: 600;
  font-family: var(--mono); letter-spacing: 0.03em;
}
.pill::before {
  content: ''; width: 6px; height: 6px;
  border-radius: 50%; flex-shrink: 0;
}
.pill-ok     { background: var(--ok-dim);     color: var(--ok);     }
.pill-ok::before { background: var(--ok); }
.pill-warn   { background: var(--warn-dim);   color: var(--warn);   }
.pill-warn::before { background: var(--warn); }
.pill-danger { background: var(--danger-dim); color: var(--danger); }
.pill-danger::before { background: var(--danger); }

/* ── Actions card ────────────────────────────────────────────────────── */
.actions { border-left: 3px solid var(--warn); background: var(--warn-dim); }
.actions ol { padding-left: 18px; margin-top: 8px; }
.actions li { margin-bottom: 6px; font-size: 14px; line-height: 1.5; }
.actions .card-label { margin-bottom: 8px; }

/* ── Metric row ──────────────────────────────────────────────────────── */
.metric {
  display: flex; align-items: center;
  justify-content: space-between; gap: 16px;
  padding: 10px 0;
  border-bottom: 1px solid var(--line); font-size: 14px;
}
.metric:last-child { border-bottom: none; }
.metric strong { font-weight: 500; color: var(--ink-2); }
.val { font-family: var(--mono); font-size: 13px; color: var(--ink); }

/* ── Info button ─────────────────────────────────────────────────────── */
.info {
  display: inline-flex; align-items: center; justify-content: center;
  width: 15px; height: 15px; border-radius: 50%;
  border: 1px solid var(--line); font-size: 9px;
  color: var(--faint); cursor: pointer;
  vertical-align: middle; margin-left: 4px;
  transition: background 0.1s, color 0.1s, border-color 0.1s;
}
.info:hover {
  background: var(--accent-dim);
  border-color: var(--accent); color: var(--accent);
}

/* ── Forecast strip ──────────────────────────────────────────────────── */
.forecast {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(88px, 1fr));
  gap: 6px; margin-top: 8px;
}
.forecast .day {
  background: var(--bg); border: 1px solid var(--line);
  border-radius: 6px; padding: 10px 8px; text-align: center;
}
.forecast .day .date {
  font-family: var(--mono); font-size: 10px;
  color: var(--muted); margin-bottom: 6px;
  display: block;
}
.forecast .day .temp {
  font-size: 22px; font-weight: 700;
  letter-spacing: -0.03em; line-height: 1;
}
.forecast .day .rain {
  font-size: 11px; color: var(--muted);
  margin-top: 4px; font-family: var(--mono);
}

/* ── Thumbnail ───────────────────────────────────────────────────────── */
.thumb {
  width: 100%; border-radius: 6px; border: 1px solid var(--line);
  aspect-ratio: 4/3; object-fit: cover; background: var(--ink);
  display: block; margin-top: 8px;
}

/* ── Compare controls ────────────────────────────────────────────────── */
.compare-controls { display: flex; align-items: center; gap: 8px; margin-bottom: 16px; }
.primary {
  background: var(--accent); color: #fff;
  border: 1px solid var(--accent); border-radius: 5px;
  padding: 6px 14px; font-size: 12px; cursor: pointer;
  font-family: var(--sans);
}
.ghost {
  background: transparent; border: 1px solid var(--line);
  border-radius: 5px; padding: 6px 14px;
  font-size: 12px; cursor: pointer; color: var(--ink-2);
  font-family: var(--sans);
}
.ghost:hover { border-color: var(--line-2); }
select {
  border: 1px solid var(--line); border-radius: 5px;
  padding: 5px 8px; font-size: 12px;
  color: var(--ink); background: var(--paper);
  font-family: var(--sans);
}

/* ── Tile grid ───────────────────────────────────────────────────────── */
.tile { border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.tile img { width: 100%; aspect-ratio: 1; object-fit: cover; display: block; }
.tile .meta { padding: 8px 10px; font-size: 12px; }
.tile .meta strong { display: block; font-weight: 500; color: var(--ink); }
.tile .meta span { color: var(--muted); font-family: var(--mono); font-size: 11px; }

/* ── Chart ───────────────────────────────────────────────────────────── */
.chart { height: 300px; }

/* ── Map ─────────────────────────────────────────────────────────────── */
#map { height: 360px; border-radius: 8px; border: 1px solid var(--line); }

/* ── Badge (inline mono) ─────────────────────────────────────────────── */
.badge { font-family: var(--mono); font-size: 11px; color: var(--muted); }

/* ── Modal ───────────────────────────────────────────────────────────── */
.modal {
  position: fixed; inset: 0;
  background: rgba(15,23,42,0.55);
  display: none; align-items: center; justify-content: center;
  padding: 24px; z-index: 50;
  backdrop-filter: blur(3px);
}
.modal.show { display: flex; }
.modal-card {
  background: var(--paper); border-radius: 10px;
  max-width: 640px; width: 100%; padding: 24px;
  box-shadow: var(--shadow-md); border: 1px solid var(--line);
}
.modal-card h3 {
  font-size: 18px; font-weight: 700; letter-spacing: -0.02em;
  margin-bottom: 6px;
}
.modal-close-row {
  display: flex; justify-content: space-between; align-items: flex-start;
  margin-bottom: 16px;
}

/* ── Bucket table ────────────────────────────────────────────────────── */
.bucket {
  display: grid;
  grid-template-columns: 70px 88px 1fr 1fr;
  gap: 8px; font-size: 12px; line-height: 1.4;
  padding: 8px 0; border-bottom: 1px solid var(--line);
  align-items: center;
}
.bucket:last-child { border-bottom: none; }
.bucket .swatch { width: 18px; height: 8px; border-radius: 2px; display: inline-block; }

/* ── Report links ────────────────────────────────────────────────────── */
.report-link {
  display: flex; justify-content: space-between; gap: 12px;
  padding: 10px 0; border-bottom: 1px solid var(--line); font-size: 14px;
}
.report-link:last-child { border-bottom: none; }
.report-link a { color: var(--accent); text-decoration: none; font-size: 12px; }

/* CCTV setup */
.camera-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.camera-tile {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 8px;
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}
.camera-preview {
  min-height: 190px;
  background:
    linear-gradient(135deg, rgba(15,23,42,0.9), rgba(51,65,85,0.9)),
    repeating-linear-gradient(45deg, rgba(255,255,255,0.04) 0 8px, transparent 8px 16px);
  display: flex;
  align-items: center;
  justify-content: center;
  color: rgba(255,255,255,0.78);
  font-family: var(--mono);
  font-size: 12px;
  position: relative;
  overflow: hidden;
}
.camera-preview img,
.camera-preview iframe {
  width: 100%;
  height: 100%;
  border: 0;
  object-fit: cover;
}
.camera-preview.has-media::before,
.camera-preview.has-media::after,
.camera-preview.has-link::before,
.camera-preview.has-link::after {
  display: none;
}
.camera-preview.has-media .camera-preview-panel {
  display: none;
}
.camera-preview-panel {
  width: 100%;
  min-height: 190px;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 10px;
  padding: 20px;
  text-align: center;
  background: linear-gradient(135deg, rgba(15,23,42,0.94), rgba(51,65,85,0.94));
}
.camera-preview-title {
  color: #fff;
  font-family: var(--sans);
  font-size: 15px;
  font-weight: 700;
}
.camera-preview-note {
  max-width: 360px;
  color: rgba(255,255,255,0.72);
  font-family: var(--sans);
  font-size: 12px;
  line-height: 1.45;
}
.camera-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}
.camera-action {
  border: 1px solid rgba(255,255,255,0.32);
  border-radius: 5px;
  color: #fff;
  background: rgba(255,255,255,0.12);
  padding: 7px 10px;
  font-family: var(--sans);
  font-size: 12px;
  text-decoration: none;
  cursor: pointer;
}
.camera-action.primary-link {
  background: var(--accent);
  border-color: var(--accent);
}
.camera-preview::before {
  content: "";
  width: 54px;
  height: 34px;
  border: 2px solid rgba(255,255,255,0.45);
  border-radius: 6px;
  position: absolute;
}
.camera-preview::after {
  content: "";
  width: 16px;
  height: 16px;
  border: 2px solid rgba(255,255,255,0.45);
  border-radius: 50%;
  position: absolute;
}
.camera-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 14px;
}
.camera-form label {
  display: grid;
  gap: 5px;
  font-size: 11px;
  color: var(--muted);
}
.camera-form input,
.camera-form select,
.camera-form textarea {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 5px;
  background: var(--paper);
  color: var(--ink);
  font-family: var(--sans);
  font-size: 13px;
  padding: 7px 8px;
}
.camera-form textarea {
  min-height: 72px;
  resize: vertical;
}
.camera-form .wide { grid-column: 1 / -1; }
.setup-checklist {
  display: grid;
  gap: 10px;
  counter-reset: checklist;
}
.setup-checklist li {
  list-style: none;
  display: grid;
  grid-template-columns: 28px 1fr;
  gap: 10px;
  align-items: start;
  font-size: 13px;
  color: var(--ink-2);
}
.setup-checklist li::before {
  counter-increment: checklist;
  content: counter(checklist);
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--accent-dim);
  color: var(--accent);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-family: var(--mono);
  font-size: 11px;
}
.status-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--faint);
  margin-right: 6px;
}
.status-dot.saved { background: var(--ok); }
.status-dot.pending { background: var(--warn); }
.status-dot.live { background: var(--accent); }
.warning-row {
  border: 1px solid rgba(217,119,6,0.22);
  background: var(--warn-dim);
  color: var(--ink-2);
  border-radius: 6px;
  padding: 12px 14px;
  font-size: 13px;
}

/* ── FEATURE 1: Tooltip System ────────────────────────────────────────── */
.tooltip {
  position: fixed;
  background: var(--ink);
  color: var(--paper);
  padding: 8px 12px;
  border-radius: 6px;
  font-size: 12px;
  z-index: 100;
  pointer-events: none;
  white-space: nowrap;
  box-shadow: 0 4px 12px rgba(0,0,0,0.25);
  animation: tooltipFadeIn 0.2s ease-out;
}
@keyframes tooltipFadeIn {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: translateY(0); }
}
.tooltip::before {
  content: '';
  position: absolute;
  bottom: -4px;
  left: 50%;
  transform: translateX(-50%);
  width: 0;
  height: 0;
  border-left: 4px solid transparent;
  border-right: 4px solid transparent;
  border-top: 4px solid var(--ink);
}

/* ── FEATURE 2: Drill-Down Tables ─────────────────────────────────────── */
.drill-down-toggle {
  background: none;
  border: none;
  color: var(--accent);
  cursor: pointer;
  padding: 4px 8px;
  font-size: 12px;
  margin-left: 8px;
  transition: transform 0.2s;
}
.drill-down-toggle.expanded {
  transform: rotate(180deg);
}
.drill-down-table {
  width: 100%;
  margin-top: 12px;
  border-collapse: collapse;
  font-size: 13px;
  animation: drillDownSlide 0.3s ease-out;
}
@keyframes drillDownSlide {
  from { opacity: 0; max-height: 0; }
  to { opacity: 1; max-height: 500px; }
}
.drill-down-table thead {
  background: var(--bg);
  border-bottom: 1px solid var(--line);
}
.drill-down-table th {
  padding: 8px 10px;
  text-align: left;
  font-weight: 600;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
}
.drill-down-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--line);
  font-family: var(--mono);
}
.drill-down-table tr[data-status="good"] { background: rgba(5,150,105,0.04); }
.drill-down-table tr[data-status="warn"] { background: rgba(217,119,6,0.04); }
.drill-down-table tr[data-status="danger"] { background: rgba(220,38,38,0.04); }
.drill-down-verdict {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 500;
}
.verdict-icon {
  display: inline-block;
  width: 16px;
  text-align: center;
}

/* ── FEATURE 3: Side-by-Side Comparison ────────────────────────────────── */
.compare-container {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  align-items: start;
}
.compare-column {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.compare-column .card {
  flex: 1;
}
.compare-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px;
  border-bottom: 2px solid var(--line);
  font-weight: 600;
  font-size: 13px;
}
.compare-header.farm { color: var(--ok); }
.compare-header.neighbor { color: var(--muted); }
.delta-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  font-family: var(--mono);
}
.delta-badge.positive { background: rgba(5,150,105,0.15); color: var(--ok); }
.delta-badge.negative { background: rgba(220,38,38,0.15); color: var(--danger); }

/* ── FEATURE 4: Mobile Touch Interactions ─────────────────────────────── */
.card, button, .metric {
  touch-action: manipulation;
}
.card {
  transition: background 0.12s, box-shadow 0.12s;
}
.card:active {
  background: var(--neutral-bg);
  box-shadow: inset 0 2px 6px rgba(0,0,0,0.08);
}
button, .primary, .ghost, nav button {
  min-height: 44px;
  min-width: 44px;
}
button, .primary, .ghost {
  transition: all 0.12s;
}
button:active, .primary:active, .ghost:active {
  transform: scale(0.98);
  opacity: 0.9;
}
.loading-spinner {
  display: inline-block;
  width: 16px;
  height: 16px;
  border: 2px solid var(--line);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

/* ── FEATURE 5: Export Button ─────────────────────────────────────────── */
.export-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: var(--paper);
  border: 1px solid var(--line);
  color: var(--ink-2);
  padding: 6px 14px;
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.12s;
}
.export-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.export-btn:active {
  background: var(--accent-dim);
}

/* ── Responsive Adjustments ──────────────────────────────────────────── */
@media (max-width: 768px) {
  .compare-container {
    grid-template-columns: 1fr;
  }
  .drill-down-table {
    font-size: 12px;
  }
  .drill-down-table th, .drill-down-table td {
    padding: 6px 8px;
  }
}

/* ── Responsive ──────────────────────────────────────────────────────── */
@media (max-width: 900px) {
  .grid-2, .grid-3, .grid-4, .camera-grid { grid-template-columns: 1fr; }
  .topbar { padding: 0 16px; }
  .nav-bar { padding: 0 16px; }
  main { padding: 16px; }
  .kpi .value { font-size: 44px; }
}
@media (max-width: 480px) {
  .brand-sub { display: none; }
  .page-title { font-size: 22px; }
}
"""


JS = """
const DATA = FARM_DATA;
const CCTV_STORAGE_KEY = "kaduveti_cctv_setup_v2";
const CCTV_DEFAULTS = [
  {
    id: "front_gate",
    label: "Front Gate",
    location: "Front gate",
    brandModel: "Hikvision",
    cameraIp: "192.168.1.2",
    nvrChannel: "CH1",
    rtspAvailable: "yes",
    onvifAvailable: "unknown",
    substreamAvailable: "yes",
    browserPreviewUrl: "http://192.168.1.2",
    snapshotUrl: "http://192.168.1.2/ISAPI/Streaming/channels/101/picture",
    notes: "HTTPS 443, RTSP 554, Server 8000, Hik-Cloud 9010, Cloud P2P 9020",
  },
  {
    id: "house_entrance",
    label: "House Entrance",
    location: "Main door",
    brandModel: "Hikvision",
    cameraIp: "192.168.1.2",
    nvrChannel: "CH2",
    rtspAvailable: "yes",
    onvifAvailable: "unknown",
    substreamAvailable: "yes",
    browserPreviewUrl: "http://192.168.1.2",
    snapshotUrl: "http://192.168.1.2/ISAPI/Streaming/channels/201/picture",
    notes: "HTTPS 443, RTSP 554, Server 8000, Hik-Cloud 9010, Cloud P2P 9020",
  },
  {
    id: "back_side",
    label: "Back Side",
    location: "Back side",
    brandModel: "Hikvision",
    cameraIp: "192.168.1.2",
    nvrChannel: "CH3",
    rtspAvailable: "yes",
    onvifAvailable: "unknown",
    substreamAvailable: "yes",
    browserPreviewUrl: "http://192.168.1.2",
    snapshotUrl: "http://192.168.1.2/ISAPI/Streaming/channels/301/picture",
    notes: "HTTPS 443, RTSP 554, Server 8000, Hik-Cloud 9010, Cloud P2P 9020",
  },
  {
    id: "hall_monitor",
    label: "Hall / Monitor",
    location: "Hall monitor",
    brandModel: "Hikvision",
    cameraIp: "192.168.1.2",
    nvrChannel: "CH4",
    rtspAvailable: "yes",
    onvifAvailable: "unknown",
    substreamAvailable: "yes",
    browserPreviewUrl: "http://192.168.1.2",
    snapshotUrl: "http://192.168.1.2/ISAPI/Streaming/channels/401/picture",
    notes: "HTTPS 443, RTSP 554, Server 8000, Hik-Cloud 9010, Cloud P2P 9020",
  },
];
const navItems = [
  { id: "cctv",      key: "cctv"      },
  { id: "today",     key: "today"     },
  { id: "compare",   key: "compare"   },
  { id: "ndvi",      key: "ndvi"      },
  { id: "climate",   key: "climate"   },
  { id: "land",      key: "land"      },
  { id: "benchmark", key: "benchmark" },
  { id: "health",    key: "health"    },
  { id: "reports",   key: "reports"   },
  { id: "help",      key: "help"      },
];

const state = {
  lang: localStorage.getItem("lang") || DATA.lang_default || "en",
  page: "cctv",
  compareMode: "year",
  compareMonth: "01",
  compareYear: null,
};

const t = (path) => {
  const bundle = DATA.i18n[state.lang] || {};
  return path.split(".").reduce((acc, key) => (acc ? acc[key] : null), bundle) || "";
};
const gloss = (key) => (DATA.i18n[state.lang]?.glossary || {})[key];

function setLang(lang) { state.lang = lang; localStorage.setItem("lang", lang); render(); }
function setPage(id)   { state.page = id; render(); }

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
  return `<span class="info" data-metric="${metric}">ⓘ</span>`;
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[ch]);
}

function formatNum(val, digits = 2) {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return Number(val).toFixed(digits);
}

function cctvText(key, fallback) {
  return t(`cctv.${key}`) || fallback;
}

function sanitizeCameraIp(value) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  try {
    const url = new URL(raw.includes("://") ? raw : `http://${raw}`);
    return url.hostname;
  } catch (_) {
    return raw.replace(/^https?:\\/\\//, "").split("/")[0];
  }
}

function cctvChannelNumber(camera) {
  const raw = String(camera.nvrChannel || "").match(/\\d+/)?.[0] || "1";
  return Math.max(1, Number(raw) || 1);
}

function hikvisionSnapshotUrl(camera) {
  const ip = sanitizeCameraIp(camera.cameraIp) || "192.168.1.2";
  const channel = cctvChannelNumber(camera);
  return `http://${ip}/ISAPI/Streaming/channels/${channel}01/picture`;
}

function hikvisionRtspUrl(camera, stream = "sub") {
  const ip = sanitizeCameraIp(camera.cameraIp) || "192.168.1.2";
  const channel = cctvChannelNumber(camera);
  const streamCode = stream === "main" ? "01" : "02";
  return `rtsp://${ip}:554/Streaming/Channels/${channel}${streamCode}`;
}

function normalizeCctvCamera(camera) {
  const normalized = { ...camera };
  normalized.cameraIp = sanitizeCameraIp(normalized.cameraIp);
  if (!normalized.browserPreviewUrl && normalized.cameraIp) {
    normalized.browserPreviewUrl = `http://${normalized.cameraIp}`;
  }
  if (!normalized.snapshotUrl && normalized.cameraIp) {
    normalized.snapshotUrl = hikvisionSnapshotUrl(normalized);
  }
  return normalized;
}

function emptyCctvCamera(seed) {
  return {
    id: seed.id,
    label: seed.label,
    location: seed.location,
    brandModel: seed.brandModel || "",
    cameraIp: seed.cameraIp || "",
    nvrChannel: seed.nvrChannel || "",
    rtspAvailable: seed.rtspAvailable || "unknown",
    onvifAvailable: seed.onvifAvailable || "unknown",
    substreamAvailable: seed.substreamAvailable || "unknown",
    browserPreviewUrl: seed.browserPreviewUrl || "",
    snapshotUrl: seed.snapshotUrl || "",
    notes: seed.notes || "",
  };
}

function loadCctvSetup() {
  let saved = [];
  try {
    saved = JSON.parse(localStorage.getItem(CCTV_STORAGE_KEY) || "[]");
  } catch (_) {
    saved = [];
  }
  const cameras = CCTV_DEFAULTS.map((seed) => {
    const base = emptyCctvCamera(seed);
    const fromStorage = saved.find((item) => item.id === seed.id) || {};
    const merged = { ...base, ...fromStorage };
    Object.keys(base).forEach((key) => {
      if (merged[key] === "" || merged[key] === null || merged[key] === undefined) {
        merged[key] = base[key];
      }
    });
    return normalizeCctvCamera(merged);
  });
  if (!Array.isArray(saved) || saved.length === 0 || JSON.stringify(saved) !== JSON.stringify(cameras)) {
    saveCctvSetup(cameras);
  }
  return cameras;
}

function saveCctvSetup(cameras) {
  localStorage.setItem(CCTV_STORAGE_KEY, JSON.stringify(cameras));
}

function saveCctvField(id, field, value) {
  const cameras = loadCctvSetup();
  const camera = cameras.find((item) => item.id === id);
  if (!camera) return;
  if (field === "cameraIp") {
    camera.cameraIp = sanitizeCameraIp(value);
    camera.browserPreviewUrl = camera.cameraIp ? `http://${camera.cameraIp}` : "";
    camera.snapshotUrl = camera.cameraIp ? hikvisionSnapshotUrl(camera) : "";
  } else {
    camera[field] = value;
  }
  saveCctvSetup(cameras);
}

function isCctvConfigured(camera) {
  return Boolean(camera.label && camera.location && camera.brandModel && camera.cameraIp && camera.nvrChannel);
}

function isCctvReady(camera) {
  return isCctvConfigured(camera) && camera.rtspAvailable === "yes" && camera.substreamAvailable === "yes";
}

function isPreviewConfigured(camera) {
  return Boolean((camera.browserPreviewUrl || "").trim() || (camera.snapshotUrl || "").trim());
}

function normalizePreviewUrl(value) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  try {
    const url = new URL(raw, window.location.href);
    if (url.protocol === "http:" || url.protocol === "https:") return url.href;
  } catch (_) {
    return "";
  }
  return "";
}

function cctvStatusMeta(camera) {
  const configuredNow = isCctvConfigured(camera);
  const readyNow = isCctvReady(camera);
  const previewNow = isPreviewConfigured(camera);
  if (readyNow && previewNow) return { dotClass: "live", text: cctvText("preview_saved", "Preview configured") };
  if (readyNow) return { dotClass: "saved", text: cctvText("waiting_backend", "Waiting for backend") };
  if (configuredNow) return { dotClass: "saved", text: cctvText("details_saved", "Details saved") };
  return { dotClass: "pending", text: cctvText("not_configured", "Not configured") };
}

function cctvSelect(id, field, value) {
  const opts = [
    ["unknown", cctvText("unknown", "Unknown")],
    ["yes", cctvText("yes", "Yes")],
    ["no", cctvText("no", "No")],
  ];
  return `<select data-cctv-id="${id}" data-cctv-field="${field}">
    ${opts.map(([val, label]) => `<option value="${val}" ${value === val ? "selected" : ""}>${label}</option>`).join("")}
  </select>`;
}

function latestMonth() {
  const months = DATA.ndvi_analytics?.farm_series?.month || [];
  return months.length ? months[months.length - 1] : null;
}

function healthPill(score) {
  const n = parseFloat(String(score)) || 0;
  const cls  = n >= 70 ? "ok"   : n >= 45 ? "warn"   : "danger";
  const text = n >= 70 ? "Good" : n >= 45 ? "Fair"   : "Poor";
  return `<span class="pill pill-${cls}">${text}</span>`;
}

function cctvStatCard(label, value, status) {
  const cls = status === "ok" ? "ok" : status === "warn" ? "warn" : "danger";
  return `<div class="card kpi">
    <div class="label">${label}</div>
    <div class="value">${value}</div>
    <div class="unit"><span class="pill pill-${cls}">${status}</span></div>
  </div>`;
}

function cctvPage() {
  const cameras = loadCctvSetup();
  const planned = cameras.length;
  const configured = cameras.filter(isCctvConfigured).length;
  const ready = cameras.filter((camera) => isCctvReady(camera) && isPreviewConfigured(camera)).length;
  const pending = Math.max(0, planned - configured);
  const checklist = [
    "check_rtsp",
    "check_nvr",
    "check_static_ip",
    "check_substream",
    "check_viewer",
    "check_power",
    "check_remote",
  ];

  const cameraTiles = cameras.map((camera) => {
    const statusMeta = cctvStatusMeta(camera);
    const safeId = escapeHtml(camera.id);
    const previewLink = normalizePreviewUrl(camera.browserPreviewUrl);
    const snapshotLink = normalizePreviewUrl(camera.snapshotUrl);
    const rtspLink = hikvisionRtspUrl(camera, "sub");
    const previewClass = snapshotLink ? "has-media" : (previewLink ? "has-link" : "");
    const openActions = `<div class="camera-actions">
      ${previewLink ? `<a class="camera-action primary-link" href="${escapeHtml(previewLink)}" target="_blank" rel="noreferrer">${cctvText("open_camera", "Open Camera")}</a>` : ""}
      ${snapshotLink ? `<a class="camera-action" href="${escapeHtml(snapshotLink)}" target="_blank" rel="noreferrer">${cctvText("open_snapshot", "Open Snapshot")}</a>` : ""}
      <button type="button" class="camera-action" data-copy-rtsp="${escapeHtml(rtspLink)}">${cctvText("copy_rtsp", "Copy RTSP")}</button>
    </div>`;
    let previewHtml = `<span>${cctvText("mock_preview", "Live preview placeholder")}</span>`;
    if (snapshotLink) {
      previewHtml = `<img src="${escapeHtml(snapshotLink)}" alt="${escapeHtml(camera.label || "Camera")}" onerror="this.closest('.camera-preview').classList.remove('has-media');this.closest('.camera-preview').classList.add('has-link');this.replaceWith(this.nextElementSibling);">
      <div class="camera-preview-panel">
        <div class="camera-preview-title">${escapeHtml(camera.label || "Camera")}</div>
        <div class="camera-preview-note">${cctvText("snapshot_login_hint", "Snapshot needs Hikvision login. Open the camera, login, then refresh this dashboard.")}</div>
        ${openActions}
      </div>`;
    } else if (previewLink) {
      previewHtml = `<div class="camera-preview-panel">
        <div class="camera-preview-title">${escapeHtml(camera.label || "Camera")}</div>
        <div class="camera-preview-note">${cctvText("iframe_blocked_hint", "Hikvision live view opens in its own page from this local dashboard.")}</div>
        ${openActions}
      </div>`;
    }
    return `<section class="camera-tile">
      <div class="camera-preview ${previewClass}">
        ${previewHtml}
      </div>
      <div style="padding:14px 14px 0;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;">
          <strong>${escapeHtml(camera.label || "Camera")}</strong>
          <span class="badge"><span class="status-dot ${statusMeta.dotClass}"></span>${statusMeta.text}</span>
        </div>
      </div>
      <div class="camera-form">
        <label>${cctvText("camera_label", "Camera label")}
          <input data-cctv-id="${safeId}" data-cctv-field="label" value="${escapeHtml(camera.label)}">
        </label>
        <label>${cctvText("location", "Location")}
          <input data-cctv-id="${safeId}" data-cctv-field="location" value="${escapeHtml(camera.location)}">
        </label>
        <label>${cctvText("brand_model", "Brand / model")}
          <input data-cctv-id="${safeId}" data-cctv-field="brandModel" value="${escapeHtml(camera.brandModel)}">
        </label>
        <label>${cctvText("camera_ip", "Camera IP")}
          <input data-cctv-id="${safeId}" data-cctv-field="cameraIp" value="${escapeHtml(camera.cameraIp)}" placeholder="192.168.1.50">
        </label>
        <label>${cctvText("nvr_channel", "NVR channel")}
          <input data-cctv-id="${safeId}" data-cctv-field="nvrChannel" value="${escapeHtml(camera.nvrChannel)}" placeholder="CH1">
        </label>
        <label>${cctvText("rtsp_available", "RTSP available")}
          ${cctvSelect(safeId, "rtspAvailable", camera.rtspAvailable)}
        </label>
        <label>${cctvText("onvif_available", "ONVIF available")}
          ${cctvSelect(safeId, "onvifAvailable", camera.onvifAvailable)}
        </label>
        <label>${cctvText("substream_available", "Substream available")}
          ${cctvSelect(safeId, "substreamAvailable", camera.substreamAvailable)}
        </label>
        <label class="wide">${cctvText("browser_preview_url", "Browser preview URL (http/https only)")}
          <input data-cctv-id="${safeId}" data-cctv-field="browserPreviewUrl" value="${escapeHtml(camera.browserPreviewUrl)}" placeholder="http://192.168.1.10:8080/live/ch1">
        </label>
        <label class="wide">${cctvText("snapshot_url", "Snapshot image URL (optional)")}
          <input data-cctv-id="${safeId}" data-cctv-field="snapshotUrl" value="${escapeHtml(camera.snapshotUrl)}" placeholder="http://192.168.1.10:8080/snapshot/ch1.jpg">
        </label>
        <label class="wide">${cctvText("notes", "Notes")}
          <textarea data-cctv-id="${safeId}" data-cctv-field="notes">${escapeHtml(camera.notes)}</textarea>
        </label>
        <div class="wide" style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="primary" data-cctv-configure="${safeId}">${cctvText("configure_button", "Configure / Save")}</button>
        </div>
      </div>
    </section>`;
  }).join("");

  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.cctv.title") || "Home CCTV Setup"}</h1>
      <p class="page-sub">${t("pages.cctv.subtitle") || "Prepare camera details for live viewing from this dashboard"}</p>
    </div>
    <div class="grid grid-4">
      ${cctvStatCard(cctvText("planned", "Cameras Planned"), planned, "ok")}
      ${cctvStatCard(cctvText("configured", "Configured"), configured, configured ? "ok" : "warn")}
      ${cctvStatCard(cctvText("pending", "Pending Details"), pending, pending ? "warn" : "ok")}
      ${cctvStatCard(cctvText("ready", "Ready for Live Feed"), ready, ready ? "ok" : "warn")}
    </div>
    <div class="warning-row mt">${cctvText("credentials_warning", "Do not store camera passwords or admin credentials here.")}</div>
    <div class="warning-row mt">${cctvText("url_warning", "Do not paste URLs containing usernames/passwords. Use credential-free viewer links only.")}</div>
    <div class="mt" style="display:flex;justify-content:flex-end;">
      <button type="button" class="ghost" id="cctv-reset-defaults">${cctvText("reset_hikvision_defaults", "Reset Hikvision defaults")}</button>
    </div>
    <div class="camera-grid mt">${cameraTiles}</div>
    <div class="card mt">
      <div class="card-label">${cctvText("installer_checklist", "Installer Checklist")}</div>
      <ol class="setup-checklist">
        ${checklist.map((key) => `<li>${cctvText(key, key)}</li>`).join("")}
      </ol>
    </div>
  `;
}

function todayPage() {
  const health  = DATA.ndvi_analytics?.farm_health_score ?? "—";
  const actions = DATA.actions?.top_3 || [];
  const latest  = latestMonth();
  const thumbs  = DATA.thumbnails || {};
  const thumb   = latest && thumbs[latest] ? thumbs[latest] : "";
  const forecast = DATA.forecast?.daily || {};
  const days    = forecast?.time || [];

  // T-000027: data age badges
  const satAge      = DATA.ndvi_analytics?.latest_month || null;
  const climateAge  = DATA.climate?.generated || null;
  const now         = new Date();
  const satStale    = satAge ? (now - new Date(satAge + "-01")) > 45 * 86400000 : false;
  const ageHtml = `<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px;">
    ${satAge    ? `<span class="badge" style="${satStale ? 'color:var(--warn);' : ''}">Satellite: ${satAge}</span>` : ""}
    ${climateAge ? `<span class="badge">Climate: ${climateAge}</span>` : ""}
  </div>`;

  const forecastHtml = days.slice(0, 7).map((d, i) => {
    const tempMax = forecast?.temperature_2m_max?.[i];
    const rain    = forecast?.precipitation_sum?.[i];
    return `<div class="day">
      <span class="date">${d.slice(5)}</span>
      <div class="temp">${formatNum(tempMax, 0)}°</div>
      <div class="rain">${formatNum(rain, 1)} mm</div>
    </div>`;
  }).join("") || `<div class="day"><span class="date">${t("messages.no_data") || "No data"}</span></div>`;

  const actionsHtml = actions.length
    ? `<ol>${actions.map(a => `<li>${state.lang === "ta" ? a.action_ta : a.action_en}</li>`).join("")}</ol>`
    : `<p style="color:var(--muted);font-size:13px;">${t("actions.no_action") || "No actions."}</p>`;

  // Trend summary (bilingual)
  const trends = DATA.trends || [];
  const latestTrend = trends.length > 0 ? trends[trends.length - 1] : null;
  let trendSummaryEn = "No trend data";
  let trendSummaryTa = "தரவு இல்லை";
  let trendArrow = "→";
  let trendColor = "var(--muted)";

  if (latestTrend) {
    const magnitude = Math.abs(latestTrend.trend_magnitude || 0);
    if (latestTrend.trend_direction === "up") {
      trendArrow = "↑";
      trendColor = "var(--ok)";
      trendSummaryEn = `NDVI ${trendArrow} ${magnitude.toFixed(1)}% from last month`;
      trendSummaryTa = `NDVI ${trendArrow} கடந்த மாதம் இருந்து ${magnitude.toFixed(1)}%`;
    } else if (latestTrend.trend_direction === "down") {
      trendArrow = "↓";
      trendColor = "var(--danger)";
      trendSummaryEn = `NDVI ${trendArrow} ${magnitude.toFixed(1)}% from last month`;
      trendSummaryTa = `NDVI ${trendArrow} கடந்த மாதம் இருந்து ${magnitude.toFixed(1)}%`;
    } else {
      trendSummaryEn = "NDVI stable from last month";
      trendSummaryTa = "NDVI கடந்த மாதம் இருந்து நிலையாக உள்ளது";
    }
  }

  const trendSummary = state.lang === "ta" ? trendSummaryTa : trendSummaryEn;

  const trendSummaryHtml = `
    <div class="card mt">
      <div class="card-label">${t("metrics.recent_trend") || "Recent Trend"}</div>
      <div class="metric">
        <strong style="color:${trendColor};font-size:16px;">${trendArrow} ${trendSummary}</strong>
        <p style="color:var(--muted);font-size:12px;margin-top:8px;">
          ${latestTrend?.sma_3 != null ? `3-month avg: ${latestTrend.sma_3.toFixed(3)} | ` : ""}
          ${latestTrend?.sma_12 != null ? `Annual baseline: ${latestTrend.sma_12.toFixed(3)}` : ""}
        </p>
      </div>
    </div>`;

  // T-000026: YoY block decline table
  const yoy = DATA.ndvi_analytics?.yoy_comparison || [];
  const yoyHtml = yoy.length ? `
    <div class="card mt">
      <div class="card-label">Block Trends — ${yoy[0]?.year || "2026"} vs ${yoy[0]?.prior_year || "2025"}</div>
      ${yoy.map(b => {
        const d  = b.delta || 0;
        const arrow = d >= 0 ? "↑" : "↓";
        const cls   = d >= 0.02 ? "ok" : d <= -0.05 ? "danger" : "warn";
        return `<div class="metric">
          <strong>${b.label}</strong>
          <span class="val" style="display:flex;align-items:center;gap:8px;">
            <span style="color:var(--${cls});font-weight:600;">${arrow} ${Math.abs(d * 100).toFixed(1)}%</span>
            <span class="badge">${b.prior_mean.toFixed(3)} → ${b.mean.toFixed(3)}</span>
          </span>
        </div>`;
      }).join("")}
    </div>` : "";

  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.today.title") || "Today"}</h1>
      <p class="page-sub">${t("pages.today.subtitle") || ""}</p>
    </div>
    ${ageHtml}
    <div class="grid grid-3">
      <div class="card kpi">
        <div class="label">${t("metrics.farm_health") || "Farm Health"} ${infoButton("farm_health_score")}</div>
        <div class="value">${health}</div>
        <div class="unit">${healthPill(health)}<span>/ 100</span></div>
      </div>
      <div class="card actions">
        <div class="card-label">${t("nav.today") || "Actions"}</div>
        ${actionsHtml}
      </div>
      <div class="card">
        <div class="card-label">${t("messages.updated") || "Last Update"}</div>
        <div class="badge" style="margin-bottom:8px;">${latest || "—"}</div>
        ${thumb ? `<img class="thumb" src="${thumb}" alt="${latest}"/>` : `<p class="badge" style="margin-top:8px;">${t("messages.no_data") || "No thumbnail yet"}</p>`}
      </div>
    </div>
    ${trendSummaryHtml}
    <div class="card mt">
      <div class="card-label">${t("metrics.rainfall_14d") || "14-Day Forecast"} ${infoButton("rainfall")}</div>
      <div class="forecast">${forecastHtml}</div>
    </div>
    ${yoyHtml}
  `;
}

function comparePage() {
  const months = DATA.months || [];
  const years  = Array.from(new Set(months.map(m => m.month?.slice(0,4)).filter(Boolean))).sort();
  if (!state.compareYear && years.length) state.compareYear = years[years.length - 1];
  const monthOptions = ["01","02","03","04","05","06","07","08","09","10","11","12"];

  const controls = `
    <div class="compare-controls">
      <button class="${state.compareMode === "year" ? "primary" : "ghost"}" id="mode-year">Years</button>
      <button class="${state.compareMode === "month" ? "primary" : "ghost"}" id="mode-month">Months</button>
      ${state.compareMode === "year"
        ? `<select id="month-picker">${monthOptions.map(m => `<option value="${m}" ${m === state.compareMonth ? "selected" : ""}>${m}</option>`).join("")}</select>`
        : `<select id="year-picker">${years.map(y => `<option value="${y}" ${y === state.compareYear ? "selected" : ""}>${y}</option>`).join("")}</select>`}
    </div>
  `;

  let tiles = state.compareMode === "year"
    ? years.map(y => months.find(m => m.month === `${y}-${state.compareMonth}`)).filter(Boolean)
    : monthOptions.map(m => months.find(mm => mm.month === `${state.compareYear}-${m}`)).filter(Boolean);

  const esri = DATA.esri_base || "";
  const tileHtml = tiles.length
    ? tiles.map(m => {
        const ndvi = m.farm_ndvi;
        const cls  = ndvi >= 0.6 ? "#059669" : ndvi >= 0.4 ? "#d97706" : "#dc2626";
        const bg   = esri
          ? `<img src="${esri}" alt="farm" style="width:100%;aspect-ratio:1;object-fit:cover;display:block;"/>`
          : (m.thumb_b64 ? `<img src="${m.thumb_b64}" alt="${m.month}" style="width:100%;aspect-ratio:1;object-fit:cover;display:block;"/>` : "");
        return `<div class="tile" style="position:relative;">
          ${bg}
          <div style="position:absolute;top:6px;right:6px;background:rgba(15,23,42,0.72);color:#fff;font-family:var(--mono);font-size:11px;padding:3px 7px;border-radius:4px;">NDVI ${formatNum(ndvi)}</div>
          <div style="position:absolute;bottom:0;left:0;right:0;height:4px;background:${cls};"></div>
          <div class="meta"><strong>${m.month}</strong><span style="color:${cls};font-weight:600;">▰ ${formatNum(ndvi)}</span></div>
        </div>`;
      }).join("")
    : `<div class="card">${t("messages.no_data") || "No data"}</div>`;

  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.compare.title") || "Compare"}</h1>
      <p class="page-sub">${t("pages.compare.subtitle") || ""}</p>
    </div>
    ${controls}
    <div class="grid grid-4">${tileHtml}</div>
  `;
}

function ndviPage() {
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.ndvi.title") || "NDVI"}</h1>
      <p class="page-sub">${t("pages.ndvi.subtitle") || ""}</p>
    </div>
    <div class="card"><canvas id="ndvi-chart" class="chart"></canvas></div>
    <div class="card">
      <div class="card-label">Historical Year-over-Year (2024-2026)</div>
      <canvas id="historical-chart" class="chart"></canvas>
    </div>
    <div class="grid grid-2 mt">
      <div class="card">
        <div class="card-label">Seasonal Heatmap</div>
        <div id="heatmap"></div>
      </div>
      <div class="card">
        <div class="card-label">Distribution</div>
        <canvas id="dist-chart" class="chart"></canvas>
      </div>
    </div>
  `;
}

function climatePage() {
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.climate.title") || "Climate"}</h1>
      <p class="page-sub">${t("pages.climate.subtitle") || ""}</p>
    </div>
    <div class="grid grid-2">
      <div class="card"><canvas id="climate-chart" class="chart"></canvas></div>
      <div class="card">
        <div class="card-label">Last 30 Days</div>
        <div class="metric"><strong>Rainfall ${infoButton("rainfall")}</strong><span class="val">${formatNum(DATA.climate?.recent?.precipitation_sum, 1)} mm</span></div>
        <div class="metric"><strong>ET₀ ${infoButton("et0")}</strong><span class="val">${formatNum(DATA.climate?.recent?.et0_fao_evapotranspiration, 1)} mm</span></div>
        <div class="metric"><strong>Soil moisture</strong><span class="val">${formatNum(DATA.climate?.recent?.soil_moisture_0_to_10cm_mean != null ? DATA.climate.recent.soil_moisture_0_to_10cm_mean * 100 : null, 1)} %</span></div>
        <div class="metric"><strong>Wind max</strong><span class="val">${formatNum(DATA.climate?.recent?.wind_speed_10m_max, 1)} km/h</span></div>
        <div class="metric"><strong>Mean temp</strong><span class="val">${formatNum(DATA.climate?.recent?.temperature_2m_mean, 1)} °C</span></div>
      </div>
    </div>
  `;
}

function landPage() {
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.land.title") || "Land & Trees"}</h1>
      <p class="page-sub">${t("pages.land.subtitle") || ""}</p>
    </div>
    <div class="grid grid-2">
      <div class="card"><div id="map"></div></div>
      <div class="card">
        <div class="card-label">${t("metrics.tree_count") || "Tree Count"} ${infoButton("tree_count")}</div>
        <div id="trees-list" style="margin-top:4px;"></div>
        <div style="margin-top:16px; padding-top:12px; border-top:1px solid var(--line);">
          <a href="../dashboard/editor.html" target="_blank" style="color:var(--accent);font-size:13px;">${t("messages.open_editor") || "Open polygon editor →"}</a>
        </div>
      </div>
    </div>
  `;
}

function benchmarkPage() {
  const hasBenchmark = (DATA.benchmark?.series?.length || 0) > 0;

  // T-000029: seasonal-position fallback when neighbour data unavailable
  if (!hasBenchmark) {
    const bl    = DATA.ndvi_analytics?.seasonal_baseline?.farm || {};
    const fseries = DATA.ndvi_analytics?.farm_series || { month: [], ndvi: [] };
    const curNDVI = fseries.ndvi.length ? fseries.ndvi[fseries.ndvi.length - 1] : null;
    const curMo   = fseries.month.length ? fseries.month[fseries.month.length - 1] : null;
    const mo      = curMo ? curMo.slice(5, 7) : null;
    const b       = mo ? bl[mo] : null;

    let statsHtml = "";
    if (b && curNDVI !== null) {
      const z   = (curNDVI - b.mean) / (b.std || 0.001);
      const pct = Math.round(Math.min(99, Math.max(1, 50 + z * 34)));
      const cls = pct >= 70 ? "ok" : pct >= 40 ? "warn" : "danger";
      statsHtml = `
        <div class="metric"><strong>Current NDVI (${curMo})</strong><span class="val">${curNDVI.toFixed(4)}</span></div>
        <div class="metric"><strong>${mo} 5yr mean</strong><span class="val">${b.mean.toFixed(3)} ± ${b.std.toFixed(3)}</span></div>
        <div class="metric"><strong>Z-score vs season</strong><span class="val">${z >= 0 ? "+" : ""}${z.toFixed(2)}</span></div>
        <div class="metric"><strong>Historical percentile</strong><span class="val"><span class="pill pill-${cls}">${pct}th pct</span></span></div>`;
    } else {
      statsHtml = `<p class="badge">No baseline data</p>`;
    }

    return `
      <div class="page-header">
        <h1 class="page-title">${t("pages.benchmark.title") || "Benchmark"}</h1>
        <p class="page-sub">Neighbour scenes unavailable — showing farm position vs its own 5-year seasonal baseline.</p>
      </div>
      <div class="grid grid-2">
        <div class="card"><canvas id="bench-chart" class="chart"></canvas></div>
        <div class="card">
          <div class="card-label">Seasonal Position</div>
          ${statsHtml}
        </div>
      </div>`;
  }

  const pct   = formatNum(DATA.benchmark?.latest_percentile, 1);
  const delta = formatNum(DATA.benchmark?.latest_delta);
  const month = DATA.benchmark?.latest_month || "—";
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.benchmark.title") || "Benchmark"}</h1>
      <p class="page-sub">${t("pages.benchmark.subtitle") || ""}</p>
    </div>
    <div class="grid grid-2">
      <div class="card"><canvas id="bench-chart" class="chart"></canvas></div>
      <div class="card">
        <div class="card-label">vs. 2 km Neighbour</div>
        <div class="metric"><strong>Latest percentile ${infoButton("ndvi")}</strong><span class="val">${pct}%</span></div>
        <div class="metric"><strong>NDVI delta ${infoButton("ndvi")}</strong><span class="val">${delta}</span></div>
        <div class="metric"><strong>Month</strong><span class="badge">${month}</span></div>
      </div>
    </div>
  `;
}

function reportsPage() {
  const reports = DATA.reports || [];
  const reportHtml = reports.length
    ? reports.map(r => `<div class="report-link"><span>${r.name}</span><a href="${r.path}">Download</a></div>`).join("")
    : `<p style="color:var(--muted);font-size:13px;">${t("messages.no_data") || "No reports yet."}</p>`;
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.reports.title") || "Reports"}</h1>
      <p class="page-sub">${t("pages.reports.subtitle") || ""}</p>
    </div>
    <div class="card">
      <div class="card-label">Generate PDF</div>
      <div class="metric"><strong>${t("messages.generate_pdf") || "Run"}</strong><span class="val" style="font-size:12px;">python3 scripts/14_generate_health_pdf.py</span></div>
    </div>
    <div class="card mt">${reportHtml}</div>
  `;
}

function healthPage() {
  // Composite metrics placeholders for Phase 3
  const placeholders = [
    {
      id: "phi",
      name_en: "Plant Health Index",
      name_ta: "தாவர ஆரோக்கிய குறியீடு",
      short_en: "PHI",
      short_ta: "PHI",
      description_en: "Composite metric combining NDVI, stress indicators, and phenology",
      description_ta: "NDVI, மன அழுத்த குறிகாட்டிகள் மற்றும் பினோலஜி ஆகியவற்றை இணைத்த கலவை மெட்ரிக்",
    },
    {
      id: "wsi",
      name_en: "Water Status Index",
      name_ta: "நீர் நிலை குறியீடு",
      short_en: "WSI",
      short_ta: "WSI",
      description_en: "Derived from rainfall, soil moisture, and NDWI time series",
      description_ta: "மழைப்பொழிவு, மண்ணின் ஈரப்பதம் மற்றும் NDWI நேரத் தொடர் மூலம் பெறப்படுகிறது",
    },
    {
      id: "yield",
      name_en: "Yield Outlook",
      name_ta: "விளைச்சல் முன்னறிவிப்பு",
      short_en: "Yield",
      short_ta: "விளைச்சல்",
      description_en: "Estimated yield range [min-max] based on phenology and climate",
      description_ta: "பினோலஜி மற்றும் காலநிலை அடிப்படையில் மதிப்பிடப்பட்ட விளைச்சல் வரம்பு",
    },
  ];

  const cards = placeholders.map(p => {
    const name = state.lang === "ta" ? p.name_ta : p.name_en;
    const description = state.lang === "ta" ? p.description_ta : p.description_en;
    return `
      <div class="card" style="opacity:0.6;border:2px dashed var(--line);">
        <div class="card-label" style="display:flex;align-items:center;gap:8px;">
          <span style="font-size:24px;">⏳</span>
          ${name}
        </div>
        <p style="color:var(--muted);font-size:13px;margin-bottom:12px;">${description}</p>
        <div style="background:var(--bg);padding:12px;border-radius:6px;border:1px solid var(--line);">
          <div style="color:var(--muted);font-size:12px;font-family:var(--mono);">
            Coming in Phase 3
          </div>
          <div style="margin-top:8px;font-size:11px;color:var(--faint);">
            ${state.lang === "ta" ? "Phase 3 இல் உள்ளடக்கம் வரும்" : "Content coming in Phase 3"}
          </div>
        </div>
      </div>`;
  }).join("");

  return `
    <div class="page-header">
      <h1 class="page-title">${state.lang === "ta" ? "ஆரோக்கியம்" : "Health"}</h1>
      <p class="page-sub">${state.lang === "ta" ? "கூட்டு மெட்ரிக்குகள் மற்றும் செளகர்யங்கள்" : "Composite metrics and insights"}</p>
    </div>
    <!-- Phase 3: Composite metrics will render here with real data, drill-down tables, and trend sparklines -->
    <div class="grid grid-3">${cards}</div>
    <div class="card mt" style="background:var(--bg);border:1px solid var(--line);">
      <div class="card-label">${state.lang === "ta" ? "தரவு संरचना" : "Data Structure"}</div>
      <div style="font-family:var(--mono);font-size:11px;overflow-x:auto;color:var(--ink-2);">
        <pre style="margin:0;padding:8px;background:var(--paper);border-radius:4px;overflow-x:auto;">
{
  "metric": "phi|wsi|yield",
  "status": "coming_soon",
  "phase": 3,
  "inputs": ["ndvi", "stress_indicators", "phenology"],
  "rules_fired": [...],
  "lineage": "Phase 3: rules engine output"
}</pre>
      </div>
    </div>
  `;
}

function helpPage() {
  const glossary = DATA.i18n[state.lang]?.glossary || {};
  const cards = Object.keys(glossary).map((key) => {
    const g = glossary[key];
    const buckets = g.buckets.map(b => `
      <div class="bucket">
        <div>${b.range}</div>
        <div><span class="swatch" style="background:${b.color_hex}"></span> ${b.label}</div>
        <div>${b.meaning}</div>
        <div>${b.action}</div>
      </div>`).join("");
    return `<div class="card"><div class="card-label">${g.name}</div><p style="color:var(--ink-2);font-size:13px;margin-bottom:14px;">${g.long}</p>${buckets}</div>`;
  }).join("");
  return `
    <div class="page-header">
      <h1 class="page-title">${t("pages.help.title") || "Help"}</h1>
      <p class="page-sub">${t("pages.help.subtitle") || ""}</p>
    </div>
    <div class="grid grid-2">${cards}</div>
  `;
}

function renderPage() {
  switch (state.page) {
    case "cctv":      return cctvPage();
    case "today":     return todayPage();
    case "compare":   return comparePage();
    case "ndvi":      return ndviPage();
    case "climate":   return climatePage();
    case "land":      return landPage();
    case "benchmark": return benchmarkPage();
    case "health":    return healthPage();
    case "reports":   return reportsPage();
    case "help":      return helpPage();
    default:          return cctvPage();
  }
}

function setupCctvInputs() {
  function updateTileStatus(tile, cameraId) {
    const badge = tile?.querySelector(".badge");
    if (!badge) return;
    const camera = loadCctvSetup().find((item) => item.id === cameraId);
    const statusMeta = cctvStatusMeta(camera || {});
    badge.innerHTML = `<span class="status-dot ${statusMeta.dotClass}"></span>${statusMeta.text}`;
  }

  const resetDefaults = document.getElementById("cctv-reset-defaults");
  if (resetDefaults) {
    resetDefaults.onclick = () => {
      const defaults = CCTV_DEFAULTS.map((seed) => normalizeCctvCamera(emptyCctvCamera(seed)));
      saveCctvSetup(defaults);
      render();
    };
  }

  document.querySelectorAll("[data-cctv-field]").forEach((el) => {
    const save = () => {
      saveCctvField(el.dataset.cctvId, el.dataset.cctvField, el.value);
      const tile = el.closest(".camera-tile");
      updateTileStatus(tile, el.dataset.cctvId);
    };
    el.onchange = save;
    if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") el.oninput = save;
  });

  document.querySelectorAll("[data-cctv-configure]").forEach((btn) => {
    btn.onclick = () => {
      const cameraId = btn.dataset.cctvConfigure;
      const tile = btn.closest(".camera-tile");
      if (!tile) return;
      tile.querySelectorAll("[data-cctv-field]").forEach((field) => {
        saveCctvField(field.dataset.cctvId, field.dataset.cctvField, field.value);
      });
      updateTileStatus(tile, cameraId);
      render();
    };
  });

  document.querySelectorAll("[data-copy-rtsp]").forEach((btn) => {
    btn.onclick = async () => {
      const rtsp = btn.dataset.copyRtsp;
      try {
        await navigator.clipboard.writeText(rtsp);
        btn.textContent = cctvText("copied", "Copied");
      } catch (_) {
        window.prompt(cctvText("copy_rtsp", "Copy RTSP"), rtsp);
      }
    };
  });
}

/* ── FEATURE 1: Tooltip System ────────────────────────────────────────── */
let tooltipTimeout;
function showTooltip(element, content, event) {
  clearTimeout(tooltipTimeout);
  const existing = document.querySelector('.tooltip');
  if (existing) existing.remove();

  const tooltip = document.createElement('div');
  tooltip.className = 'tooltip';
  tooltip.textContent = content;
  document.body.appendChild(tooltip);

  const rect = element.getBoundingClientRect();
  tooltip.style.left = (rect.left + rect.width / 2 - tooltip.offsetWidth / 2) + 'px';
  tooltip.style.top = (rect.top - tooltip.offsetHeight - 8) + 'px';
}
function hideTooltip() {
  tooltipTimeout = setTimeout(() => {
    const tooltip = document.querySelector('.tooltip');
    if (tooltip) tooltip.remove();
  }, 100);
}
function setupTooltips() {
  document.querySelectorAll('[data-tooltip]').forEach((el) => {
    el.addEventListener('mouseenter', () => {
      tooltipTimeout = setTimeout(() => showTooltip(el, el.dataset.tooltip), 200);
    });
    el.addEventListener('mouseleave', hideTooltip);
    el.addEventListener('touchstart', () => {
      tooltipTimeout = setTimeout(() => showTooltip(el, el.dataset.tooltip), 500);
    }, { passive: true });
    el.addEventListener('touchend', hideTooltip, { passive: true });
  });
}

/* ── FEATURE 2: Drill-Down Tables ─────────────────────────────────────── */
function toggleDrillDown(button) {
  const card = button.closest('.card');
  const table = card?.querySelector('.drill-down-table');
  if (!table) return;

  button.classList.toggle('expanded');
  table.style.display = table.style.display === 'none' ? 'table' : 'none';
}
function setupDrillDowns() {
  document.querySelectorAll('.drill-down-toggle').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      toggleDrillDown(btn);
    });
  });
}

/* ── FEATURE 4: Mobile Touch Interactions ─────────────────────────────── */
function setupTouchInteractions() {
  let touchStartX = 0;
  let touchStartY = 0;

  document.addEventListener('touchstart', (e) => {
    touchStartX = e.touches[0].clientX;
    touchStartY = e.touches[0].clientY;
  }, { passive: true });

  document.addEventListener('touchend', (e) => {
    const touchEndX = e.changedTouches[0].clientX;
    const touchEndY = e.changedTouches[0].clientY;
    const deltaX = touchEndX - touchStartX;
    const deltaY = touchEndY - touchStartY;

    if (Math.abs(deltaX) > Math.abs(deltaY) && Math.abs(deltaX) > 50) {
      if (deltaX > 0 && state.page !== navItems[0].id) {
        const currentIdx = navItems.findIndex(n => n.id === state.page);
        if (currentIdx > 0) setPage(navItems[currentIdx - 1].id);
      } else if (deltaX < 0 && state.page !== navItems[navItems.length - 1].id) {
        const currentIdx = navItems.findIndex(n => n.id === state.page);
        if (currentIdx < navItems.length - 1) setPage(navItems[currentIdx + 1].id);
      }
    }
  }, { passive: true });

  document.querySelectorAll('button, .card').forEach((el) => {
    el.addEventListener('touchstart', () => el.style.opacity = '0.7', { passive: true });
    el.addEventListener('touchend', () => el.style.opacity = '1', { passive: true });
  });
}

/* ── FEATURE 5: Export Data as CSV ────────────────────────────────────── */
function exportDataAsCSV() {
  const timestamp = new Date().toISOString().split('T')[0];
  const farmName = 'Kaduveti Farm';
  let csvContent = `Farm Export - ${farmName}\\nDate: ${new Date().toLocaleString()}\\n\\n`;
  csvContent += 'Date,Metric,Value,Unit,Status\\n';

  const metrics = [
    { name: 'NDVI', value: DATA.ndvi_analytics?.current_ndvi, unit: 'index', status: 'Data' },
    { name: 'Rainfall (30d)', value: DATA.climate?.recent?.precipitation_sum, unit: 'mm', status: 'Data' },
    { name: 'Soil Moisture', value: DATA.climate?.recent?.soil_moisture_0_to_10cm_mean, unit: '%', status: 'Data' },
    { name: 'Temperature', value: DATA.climate?.recent?.temperature_2m_mean, unit: '°C', status: 'Data' },
  ];

  const today = new Date().toISOString().split('T')[0];
  metrics.forEach(m => {
    const val = m.value != null ? m.value.toFixed(2) : 'N/A';
    csvContent += `${today},${m.name},${val},${m.unit},${m.status}\\n`;
  });

  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const link = document.createElement('a');
  link.setAttribute('href', URL.createObjectURL(blob));
  link.setAttribute('download', `kaduveti_export_${timestamp}.csv`);
  link.style.visibility = 'hidden';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}
function setupExportButton() {
  const exportBtn = document.querySelector('.export-btn');
  if (exportBtn) {
    exportBtn.addEventListener('click', exportDataAsCSV);
  }
}

function render() {
  navBar();
  const page = document.getElementById("page");
  page.innerHTML = renderPage();
  // Initialize all interactive features
  setTimeout(() => {
    setupTooltips();
    setupDrillDowns();
    setupTouchInteractions();
    setupExportButton();
    setupCctvInputs();
  }, 0);

  const modeYear  = document.getElementById("mode-year");
  const modeMonth = document.getElementById("mode-month");
  if (modeYear)  modeYear.onclick  = () => { state.compareMode = "year";  render(); };
  if (modeMonth) modeMonth.onclick = () => { state.compareMode = "month"; render(); };

  const monthPicker = document.getElementById("month-picker");
  if (monthPicker) monthPicker.onchange = (e) => { state.compareMonth = e.target.value; render(); };
  const yearPicker  = document.getElementById("year-picker");
  if (yearPicker)  yearPicker.onchange  = (e) => { state.compareYear  = e.target.value; render(); };

  if (state.page === "ndvi")      renderNdviCharts();
  if (state.page === "climate")   renderClimateChart();
  if (state.page === "land")      renderLandMap();
  if (state.page === "benchmark") renderBenchmarkChart();
  if (state.page === "cctv")      setupCctvInputs();
}

/* ── Chart renderers ──────────────────────────────────────────────── */
const CHART_DEFAULTS = {
  responsive: true,
  plugins: { legend: { position: "bottom", labels: { font: { size: 11 }, usePointStyle: true } } },
  scales: { x: { ticks: { font: { size: 10 } } }, y: { ticks: { font: { size: 10 } } } }
};

function renderNdviCharts() {
  const ctx  = document.getElementById("ndvi-chart");
  if (!ctx) return;
  const farm = DATA.ndvi_analytics?.farm_series || { month: [], ndvi: [] };
  const datasets = [
    { label: "Farm", data: farm.ndvi, borderColor: "#1d4ed8", backgroundColor: "rgba(29,78,216,0.12)", tension: 0.35, borderWidth: 2, pointRadius: 3 }
  ];
  const blocks = DATA.ndvi_analytics?.block_series || {};
  Object.values(blocks).forEach((b, i) => {
    const hue = (i * 60 + 160) % 360;
    datasets.push({
      label: b.label || b.crop_type || "Block",
      data: b.ndvi,
      borderColor: `hsl(${hue},50%,50%)`,
      backgroundColor: `hsla(${hue},50%,50%,0.1)`,
      tension: 0.35, borderWidth: 1.5, pointRadius: 2,
    });
  });

  // T-000028: seasonal baseline dashed line
  const baseline = DATA.ndvi_analytics?.seasonal_baseline?.farm || {};
  const baselineMeans = farm.month.map(m => baseline[m.slice(5, 7)]?.mean ?? null);
  if (baselineMeans.some(v => v !== null)) {
    datasets.push({
      label: "5yr seasonal avg",
      data: baselineMeans,
      borderColor: "rgba(15,23,42,0.30)",
      borderDash: [5, 3],
      borderWidth: 1.5,
      pointRadius: 0,
      fill: false,
      tension: 0.3,
    });
  }

  // Trend lines (3/6/12-month moving averages)
  const trends = DATA.trends || [];
  if (trends.length > 0) {
    const sma3Data = trends.map(t => t.sma_3);
    const sma6Data = trends.map(t => t.sma_6);
    const sma12Data = trends.map(t => t.sma_12);

    datasets.push({
      label: "SMA-3 (3-month)",
      data: sma3Data,
      borderColor: "#f97316",
      borderDash: [5, 5],
      borderWidth: 1.5,
      pointRadius: 0,
      fill: false,
      tension: 0.3,
      opacity: 0.7,
    });
    datasets.push({
      label: "SMA-12 (annual)",
      data: sma12Data,
      borderColor: "rgba(100,116,139,0.5)",
      borderDash: [5, 5],
      borderWidth: 1.5,
      pointRadius: 0,
      fill: false,
      tension: 0.3,
      opacity: 0.7,
    });
  }

  // Anomaly markers
  const anomalies = DATA.anomalies || [];
  if (anomalies.length > 0) {
    // Create a mapping of month to anomaly info
    const anomalyMap = {};
    anomalies.forEach(a => {
      anomalyMap[a.date] = a;
    });

    // Add anomaly dataset with custom point styling
    const anomalyData = farm.month.map(m => {
      const anom = anomalyMap[m];
      return anom ? anom.value : null;
    });

    datasets.push({
      label: "Anomalies (z > 2.0)",
      data: anomalyData,
      borderColor: "#dc2626",
      backgroundColor: "#fca5a5",
      borderWidth: 2,
      pointRadius: 5,
      pointStyle: 'circle',
      fill: false,
      tension: 0.3,
      showLine: false,
      borderDash: undefined,
    });
  }

  const chartOptions = {
    ...CHART_DEFAULTS,
    plugins: {
      ...CHART_DEFAULTS.plugins,
      tooltip: {
        enabled: true,
        callbacks: {
          afterLabel: function(context) {
            if (context.datasetIndex === datasets.length - 1 && anomalies.length > 0) {
              const month = farm.month[context.dataIndex];
              const anom = anomalies.find(a => a.date === month);
              if (anom) {
                return `Severity: ${anom.severity}\nZ-score: ${anom.z_score}\n${anom.explanation}`;
              }
            }
            return '';
          }
        }
      }
    }
  };

  new Chart(ctx, { type: "line", data: { labels: farm.month, datasets }, options: chartOptions });

  const dist = document.getElementById("dist-chart");
  if (dist && DATA.ndvi_analytics?.distribution) {
    const first = Object.values(DATA.ndvi_analytics.distribution)[0];
    if (first) {
      new Chart(dist, {
        type: "bar",
        data: { labels: first.bins || [], datasets: [{ label: "NDVI", data: first.counts || [], backgroundColor: "rgba(29,78,216,0.6)", borderColor: "#1d4ed8", borderWidth: 1 }] },
        options: { ...CHART_DEFAULTS, plugins: { legend: { display: false } } }
      });
    }
  }

  const heat = document.getElementById("heatmap");
  if (heat) {
    const months = DATA.months || [];
    const byYear = {};
    months.forEach(m => {
      const y = m.month.slice(0,4), mo = m.month.slice(5,7);
      byYear[y] = byYear[y] || {};
      byYear[y][mo] = m.farm_ndvi;
    });
    const years  = Object.keys(byYear).sort();
    const moList = ["01","02","03","04","05","06","07","08","09","10","11","12"];
    let html = `<div style="display:grid;grid-template-columns:36px repeat(12,1fr);gap:2px;margin-bottom:6px;">
      <div></div>${moList.map(m => `<div style="font-size:9px;font-family:var(--mono);color:var(--muted);text-align:center;">${m}</div>`).join("")}
    </div>`;
    years.forEach(y => {
      html += `<div style="display:grid;grid-template-columns:36px repeat(12,1fr);gap:2px;margin-bottom:2px;">`;
      html += `<div style="font-size:10px;font-family:var(--mono);color:var(--muted);line-height:18px;">${y}</div>`;
      moList.forEach(mo => {
        const v = byYear[y][mo];
        const bg = v === undefined ? "#f1f5f9" : `rgba(29,78,216,${0.1 + Math.min(0.85, Math.max(0, v * 0.85))})`;
        html += `<div style="background:${bg};height:18px;border-radius:2px;" title="${y}-${mo}: ${v !== undefined ? v.toFixed(3) : 'n/a'}"></div>`;
      });
      html += "</div>";
    });
    heat.innerHTML = html || `<p class="badge">No data</p>`;
  }

  // Render historical year-over-year chart
  renderHistoricalChart();
}

function renderHistoricalChart() {
  const ctx = document.getElementById("historical-chart");
  if (!ctx) return;

  const historical = DATA.historical || { "2024": [], "2025": [], "2026": [] };
  const years = ["2024", "2025", "2026"];
  const colors = ["rgba(100,116,139,0.6)", "rgba(156,163,175,0.7)", "#1d4ed8"];
  const borderWidths = [1.5, 1.5, 2];
  const pointRadii = [1, 1, 2];

  // Extract all unique months from all years
  const allMonths = new Set();
  years.forEach(y => {
    (historical[y] || []).forEach(m => {
      allMonths.add(m.month.slice(5, 7));
    });
  });
  const sortedMonths = Array.from(allMonths).sort();

  const datasets = years.map((year, idx) => {
    const yearData = historical[year] || [];
    const dataMap = Object.fromEntries(yearData.map(m => [m.month.slice(5, 7), m.ndvi]));
    const ndviValues = sortedMonths.map(mo => dataMap[mo] ?? null);

    return {
      label: year,
      data: ndviValues,
      borderColor: colors[idx],
      backgroundColor: colors[idx].replace(/[\\d.]+\\)/, (d) => `${parseFloat(d) * 0.15})`),
      tension: 0.35,
      borderWidth: borderWidths[idx],
      pointRadius: pointRadii[idx],
      fill: false,
    };
  });

  // Month labels (Jan-Dec)
  const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const labels = sortedMonths.map(m => monthNames[parseInt(m) - 1] || m);

  new Chart(ctx, {
    type: "line",
    data: { labels, datasets },
    options: { ...CHART_DEFAULTS, plugins: { legend: { position: "top", labels: { font: { size: 12 }, usePointStyle: true } } } }
  });
}

function renderClimateChart() {
  const ctx = document.getElementById("climate-chart");
  if (!ctx) return;
  const monthly  = DATA.climate?.monthly || {};
  const labels   = Object.keys(monthly).sort();
  const rainfall = labels.map(k => monthly[k]?.precipitation_sum || 0);
  const temp     = labels.map(k => monthly[k]?.temperature_2m_mean || 0);
  new Chart(ctx, {
    type: "line",
    data: { labels, datasets: [
      { label: "Rainfall (mm)", data: rainfall, borderColor: "#1d4ed8", backgroundColor: "rgba(29,78,216,0.1)", yAxisID: "y", tension: 0.3, borderWidth: 2 },
      { label: "Temp (°C)",     data: temp,     borderColor: "#d97706", backgroundColor: "rgba(217,119,6,0.1)",  yAxisID: "y1", tension: 0.3, borderWidth: 2 },
    ]},
    options: { ...CHART_DEFAULTS, scales: {
      x:  { ticks: { font: { size: 10 } } },
      y:  { position: "left",  ticks: { font: { size: 10 } } },
      y1: { position: "right", ticks: { font: { size: 10 } }, grid: { drawOnChartArea: false } }
    }}
  });
}

function renderLandMap() {
  const mapEl = document.getElementById("map");
  if (!mapEl) return;
  const map = L.map(mapEl).setView(DATA.farm_center, 17);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 22, attribution: "Esri World Imagery"
  }).addTo(map);
  if (DATA.boundary?.features) {
    L.geoJSON(DATA.boundary, { style: { color: "#1d4ed8", weight: 2, fillOpacity: 0.05 } }).addTo(map);
  }
  if (DATA.blocks?.features) {
    L.geoJSON(DATA.blocks, { style: { color: "#0e3a7a", weight: 1, fillOpacity: 0.12 } }).addTo(map);
  }
  const treesLayer = DATA.trees_geojson?.features
    ? L.geoJSON(DATA.trees_geojson, {
        pointToLayer: (_, latlng) => L.circleMarker(latlng, {
          radius: 4, color: "#059669", fillColor: "#059669", fillOpacity: 0.6, weight: 1
        })
      })
    : null;
  const overlays = {};
  if (treesLayer) overlays[`🌴 Tree peaks (${DATA.trees_geojson.features.length})`] = treesLayer;
  L.control.layers(null, overlays, { collapsed: false }).addTo(map);

  const list = document.getElementById("trees-list");
  if (list) {
    const blocks  = DATA.trees?.blocks || DATA.trees || {};
    const entries = Object.entries(blocks);
    list.innerHTML = entries.length
      ? entries.map(([id, b]) => `<div class="metric"><strong>${b.label || `Block ${id}`}</strong><span class="val">${b.count || 0} trees</span></div>`).join("")
      : `<p class="badge">${t("messages.no_data") || "No data"}</p>`;
  }
}

function renderBenchmarkChart() {
  const ctx = document.getElementById("bench-chart");
  if (!ctx) return;
  const series = DATA.benchmark?.series || [];

  if (!series.length) {
    // T-000029 fallback: farm NDVI vs 5yr seasonal average (last 24 months)
    const fseries = DATA.ndvi_analytics?.farm_series || { month: [], ndvi: [] };
    const baseline = DATA.ndvi_analytics?.seasonal_baseline?.farm || {};
    const n = Math.min(24, fseries.month.length);
    const recentMonths = fseries.month.slice(-n);
    const recentNDVI   = fseries.ndvi.slice(-n);
    const avgLine      = recentMonths.map(m => baseline[m.slice(5, 7)]?.mean ?? null);
    new Chart(ctx, {
      type: "line",
      data: { labels: recentMonths, datasets: [
        { label: "Farm NDVI",       data: recentNDVI, borderColor: "#1d4ed8", backgroundColor: "rgba(29,78,216,0.1)", tension: 0.3, borderWidth: 2, pointRadius: 3 },
        { label: "5yr seasonal avg", data: avgLine,   borderColor: "rgba(15,23,42,0.30)", borderDash: [5,3], tension: 0.3, borderWidth: 1.5, pointRadius: 0, fill: false },
      ]},
      options: CHART_DEFAULTS
    });
    return;
  }

  const labels = series.map(s => s.month);
  const farm   = series.map(s => s.farm_ndvi);
  const neigh  = series.map(s => s.neighbour_mean_ndvi);
  new Chart(ctx, {
    type: "line",
    data: { labels, datasets: [
      { label: "Farm",      data: farm,  borderColor: "#1d4ed8", backgroundColor: "rgba(29,78,216,0.1)", tension: 0.3, borderWidth: 2 },
      { label: "Neighbour", data: neigh, borderColor: "#059669", backgroundColor: "rgba(5,150,105,0.1)",  tension: 0.3, borderWidth: 2 },
    ]},
    options: CHART_DEFAULTS
  });
}

/* ── Modal ─────────────────────────────────────────────────────────── */
function openGlossary(metric) {
  const g = gloss(metric);
  if (!g) return;
  const modal = document.getElementById("modal");
  const body  = document.getElementById("modal-body");
  const buckets = g.buckets.map(b => `
    <div class="bucket">
      <div>${b.range}</div>
      <div><span class="swatch" style="background:${b.color_hex}"></span> ${b.label}</div>
      <div>${b.meaning}</div>
      <div>${b.action}</div>
    </div>`).join("");
  body.innerHTML = `
    <div class="modal-close-row">
      <div><h3>${g.name}</h3><p style="color:var(--muted);font-size:13px;margin-top:2px;">${g.long}</p></div>
      <button id="modal-close" class="ghost" style="flex-shrink:0;margin-left:16px;">Close</button>
    </div>
    <div style="border-top:1px solid var(--line);padding-top:12px;">${buckets}</div>
  `;
  modal.classList.add("show");
}

function setupModal() {
  document.body.addEventListener("click", (e) => {
    const target = e.target.closest(".info");
    if (target) openGlossary(target.dataset.metric);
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

    brand_svg = (
        '<svg width="12" height="12" viewBox="0 0 12 12" fill="none">'
        '<rect x="1" y="1" width="4" height="4" fill="white" opacity="0.9"/>'
        '<rect x="7" y="1" width="4" height="4" fill="white" opacity="0.6"/>'
        '<rect x="1" y="7" width="4" height="4" fill="white" opacity="0.6"/>'
        '<rect x="7" y="7" width="4" height="4" fill="white" opacity="0.9"/>'
        '</svg>'
    )

    html = f"""<!doctype html>
<html lang="{LANG_DEFAULT}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Kaduveti Farm — Dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="" />
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4"></script>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>
<style>{CSS}</style>
</head>
<body>
<header>
  <div class="topbar">
    <div class="brand">
      <span class="brand-mark">{brand_svg}</span>
      Kaduveti
      <span class="brand-sub">Farm Intelligence</span>
    </div>
    <div class="topbar-spacer"></div>
    <div class="lang">
      <button data-lang="en">EN</button>
      <button data-lang="ta">தமிழ்</button>
    </div>
  </div>
  <div class="nav-bar"><nav id="nav"></nav></div>
</header>
<main id="page"></main>
<div id="modal" class="modal">
  <div class="modal-card">
    <div id="modal-body"></div>
  </div>
</div>
<script>const FARM_DATA = {data_json};</script>
<script>{JS}</script>
</body>
</html>"""

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"✓ Built {OUT} ({len(html):,} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
