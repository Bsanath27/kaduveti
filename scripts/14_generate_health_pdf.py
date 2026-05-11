#!/usr/bin/env python3
"""14_generate_health_pdf.py — One-page bilingual Farm Health PDF (Gemini + WeasyPrint)."""
from __future__ import annotations

import argparse
import base64
import json
import sys
from datetime import date
from pathlib import Path

from jinja2 import Template

sys.path.insert(0, str(Path(__file__).parent))
from config import GEMINI_API_KEY, GEMINI_MODEL, FARM_LAT, FARM_LON

ROOT = Path(__file__).parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
THUMB_DIR = ROOT / "data" / "rasters" / "thumbnails"
TEMPLATES = ROOT / "templates"
OUT_DIR = ROOT / "outputs" / "health-cards"
CLIMATE_DIR = ROOT / "data" / "climate"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default=None):
    if path.exists():
        return json.loads(path.read_text())
    return default if default is not None else {}


def latest_thumbnail() -> Path | None:
    files = sorted(THUMB_DIR.glob("*.png"))
    return files[-1] if files else None


def thumbnail_data_uri(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def build_prompt(ctx: dict) -> str:
    return f"""You are an agronomy assistant writing a 1-paragraph Farm Health update for a non-technical farming family in rural Tamil Nadu, India.

CONSTRAINTS
- Use plain spoken language. No NDVI numbers in prose; refer to vegetation health instead.
- Output STRICT JSON with the keys below; no markdown, no preamble.
- Tamil text MUST be in native Tamil script (தமிழ்), not Tanglish.
- Keep narrative_* under 75 words each.
- key_observations: 3 short factual bullets (<=12 words each), bilingual pairs.

FARM CONTEXT
- Location: Sirkazhi, Nagappattinam, Tamil Nadu (lat {FARM_LAT}, lon {FARM_LON})
- Latest month: {ctx.get('latest_month')}
- Farm health score: {ctx.get('health_score')}/100
- Forecast next 14 days: rainfall {ctx.get('rain_14d')}mm, ET0 {ctx.get('et0_14d')}mm, max temp {ctx.get('max_temp')}degC, max humidity {ctx.get('max_humidity')}%
- Top recommended actions:
{json.dumps(ctx.get('top_3', []), indent=2, ensure_ascii=False)}
- Per-block status:
{json.dumps(ctx.get('blocks', []), indent=2, ensure_ascii=False)}

OUTPUT JSON SHAPE
{{
  "headline_en": "<6-10 word headline>",
  "headline_ta": "<6-10 சொல் தலைப்பு>",
  "narrative_en": "<<=75 words>",
  "narrative_ta": "<<=75 சொற்கள்>",
  "key_observations": [
    {{"en": "...", "ta": "..."}},
    {{"en": "...", "ta": "..."}},
    {{"en": "...", "ta": "..."}}
  ]
}}
"""


def call_llm(prompt: str) -> dict:
    if not GEMINI_API_KEY:
        raise RuntimeError("No GEMINI_API_KEY")
    import google.genai as genai

    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=genai.types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    return json.loads(response.text.strip())


def fallback_narrative(ctx: dict) -> dict:
    actions = ctx.get("top_3", [])
    obs = []
    for a in actions[:3]:
        obs.append({"en": a.get("action_en", ""), "ta": a.get("action_ta", "")})
    while len(obs) < 3:
        obs.append({"en": "", "ta": ""})
    return {
        "headline_en": "Farm health snapshot",
        "headline_ta": "பண்ணை நலன் சுருக்கம்",
        "narrative_en": f"Farm health score is {ctx.get('health_score', '—')}/100 for {ctx.get('latest_month','')}. Review the recommended actions on this card.",
        "narrative_ta": f"{ctx.get('latest_month','')} மாதத்திற்கான பண்ணை நலன் மதிப்பெண் {ctx.get('health_score','—')}/100. கீழே உள்ள பரிந்துரைகளைப் பார்க்கவும்.",
        "key_observations": obs,
        "_fallback": True,
    }


def classify_ndvi(val: float | None) -> str:
    if val is None:
        return "#94a3b8"
    if val >= 0.6:
        return "#1b9c85"
    if val >= 0.4:
        return "#7cb342"
    if val >= 0.2:
        return "#f4a259"
    return "#d72638"


def build_context(month_filter: str | None) -> dict:
    ndvi = load_json(PROCESSED_DIR / "ndvi_analytics.json")
    actions = load_json(PROCESSED_DIR / "actions.json")
    climate = load_json(PROCESSED_DIR / "climate_summary.json")
    benchmark = load_json(PROCESSED_DIR / "benchmark.json")
    trees = load_json(PROCESSED_DIR / "trees_summary.json")
    forecast = load_json(CLIMATE_DIR / "forecast_14d.json")

    farm_series = ndvi.get("farm_series", {})
    months = farm_series.get("month", [])
    if month_filter and month_filter in months:
        idx = months.index(month_filter)
    else:
        idx = len(months) - 1 if months else None

    farm_ndvi = farm_series.get("ndvi", [])[idx] if idx is not None else None

    blocks = []
    for bid, bs in (ndvi.get("block_series") or {}).items():
        ndvi_vals = bs.get("ndvi", [])
        val = ndvi_vals[idx] if idx is not None and idx < len(ndvi_vals) else None
        blocks.append({
            "id": bid,
            "label": bs.get("label"),
            "crop_type": bs.get("crop_type"),
            "ndvi": val,
            "color": classify_ndvi(val),
            "tree_count": (trees.get("blocks", {}).get(bid) or {}).get("count"),
        })

    daily = forecast.get("daily", {})
    rain_14d = sum([x for x in (daily.get("precipitation_sum") or []) if x is not None])
    et0_14d = sum([x for x in (daily.get("et0_fao_evapotranspiration") or []) if x is not None])
    temp_max = max(daily.get("temperature_2m_max") or [None])
    humid_max = max(daily.get("relative_humidity_2m_mean") or [None])

    return {
        "latest_month": months[idx] if idx is not None and months else None,
        "farm_ndvi": farm_ndvi,
        "health_score": ndvi.get("farm_health_score"),
        "blocks": blocks,
        "top_3": actions.get("top_3", []),
        "benchmark": benchmark,
        "climate": climate,
        "rain_14d": round(rain_14d, 1),
        "et0_14d": round(et0_14d, 1),
        "max_temp": round(temp_max, 1) if temp_max is not None else None,
        "max_humidity": round(humid_max, 1) if humid_max is not None else None,
        "forecast": daily,
    }


def render_pdf(payload: dict, lang: str, out_path: Path, dual: bool = False) -> None:
    try:
        from weasyprint import HTML, CSS
    except Exception as exc:
        raise RuntimeError(
            "WeasyPrint runtime dependencies are unavailable. Install system libraries for Pango/Cairo."
        ) from exc

    html_tpl = Template((TEMPLATES / "health_card.html").read_text())
    css_text = (TEMPLATES / "health_card.css").read_text()

    if dual:
        headline = f"{payload['headline_en']} / {payload['headline_ta']}"
        narrative = payload["narrative_en"]
        narrative_alt = payload["narrative_ta"]
        subhead = "Farm health update / பண்ணை நலன் புதுப்பிப்பு"
    else:
        headline = payload["headline_en"] if lang == "en" else payload["headline_ta"]
        narrative = payload["narrative_en"] if lang == "en" else payload["narrative_ta"]
        narrative_alt = ""
        subhead = "Farm health update" if lang == "en" else "பண்ணை நலன் புதுப்பிப்பு"

    observations = []
    for obs in payload.get("key_observations", []):
        if dual:
            observations.append(f"{obs['en']} / {obs['ta']}")
        else:
            observations.append(obs["en"] if lang == "en" else obs["ta"])

    data = payload["context"]

    weather = []
    times = data["forecast"].get("time", [])[:4]
    temps = data["forecast"].get("temperature_2m_max", [])
    rains = data["forecast"].get("precipitation_sum", [])
    for i, t in enumerate(times):
        weather.append({
            "date": t,
            "temp": round(temps[i], 0) if i < len(temps) and temps[i] is not None else "-",
            "rain": round(rains[i], 1) if i < len(rains) and rains[i] is not None else "-",
        })

    actions = []
    for a in data.get("top_3", []):
        if dual:
            actions.append(f"{a['action_en']} / {a['action_ta']}")
        else:
            actions.append(a["action_en"] if lang == "en" else a["action_ta"])

    html = html_tpl.render(
        css=css_text,
        lang=lang,
        headline=headline,
        subhead=subhead,
        location="Sirkazhi, Nagappattinam, Tamil Nadu",
        generated=date.today().isoformat(),
        health_score=data.get("health_score", "-"),
        latest_month=data.get("latest_month", "-"),
        thumbnail=data.get("thumbnail", ""),
        blocks=data.get("blocks", []),
        actions=actions if actions else ["No actions today"],
        et0_14d=data.get("et0_14d", "-"),
        rain_14d=data.get("rain_14d", "-"),
        narrative=narrative,
        narrative_alt=narrative_alt,
        observations=observations,
        weather=weather,
        banner=data.get("banner"),
    )

    HTML(string=html, base_url=str(ROOT)).write_pdf(out_path, stylesheets=[CSS(string=css_text)])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", dest="month", default=None)
    parser.add_argument("--lang", dest="lang", choices=["both", "en", "ta"], default="both")
    parser.add_argument("--out", dest="out", default=None)
    parser.add_argument("--no-llm", action="store_true", help="Skip Gemini call and use fallback narrative.")
    args = parser.parse_args()

    ctx = build_context(args.month)
    ctx["thumbnail"] = thumbnail_data_uri(latest_thumbnail())

    payload = None
    banner = None
    if args.no_llm:
        payload = fallback_narrative(ctx)
        banner = "LLM skipped — fallback narrative used"
    else:
        try:
            resp = call_llm(build_prompt(ctx))
            payload = resp
        except Exception:
            payload = fallback_narrative(ctx)
            banner = "LLM unavailable — fallback narrative used"

    payload["context"] = {
        **ctx,
        "banner": banner,
    }

    if args.out:
        out_path = Path(args.out)
    else:
        out_path = OUT_DIR / f"health_{date.today().isoformat()}.pdf"

    try:
        if args.lang == "both":
            render_pdf(payload, "en", out_path, dual=True)
        else:
            render_pdf(payload, args.lang, out_path, dual=False)
    except RuntimeError as exc:
        print(f"✗ {exc}")
        return 2

    if out_path.exists():
        size_kb = out_path.stat().st_size / 1024
        print(f"✓ PDF written: {out_path} ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
