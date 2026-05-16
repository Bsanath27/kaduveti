#!/usr/bin/env python3
"""
13_run_rules_engine.py

Rule schema (YAML, under top-level `rules:` list):

  - id: irrigation_deficit_high
    priority: 80
    severity: warn          # info | advice | warn | alert
    scope: block            # farm | block
    when:
      crop_is: paddy
      forecast.water_deficit_mm_14d: { gt: 30 }
    narrative_en: "Paddy field {label} is short {deficit} mm of water in the next 2 weeks."
    narrative_ta: "{label} நெல் வயலில் அடுத்த 2 வாரங்களுக்கு {deficit}மிமீ தண்ணீர் பற்றாக்குறை உள்ளது."
    action_en:    "Irrigate paddy: ~{deficit}mm shortfall over 14 days"
    action_ta:    "நெல் வயலுக்கு நீர் பாய்ச்சவும்: 14 நாட்களில் {deficit}மிமீ பற்றாக்குறை"
    evidence: ["forecast.precipitation_sum", "forecast.et0_fao_evapotranspiration"]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
RULES_DIR = ROOT / "rules"
PROCESSED_DIR = ROOT / "data" / "processed"
CLIMATE_DIR = ROOT / "data" / "climate"
OUTPUTS_DIR = ROOT / "outputs"

SEVERITY_RANK = {"alert": 0, "warn": 1, "advice": 2, "info": 3}


class SafeFormat(dict):
    def __missing__(self, key):
        return f"{{{key}}}"


def load_json(path: Path, default=None):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return default if default is not None else {}
    return default if default is not None else {}


def get_value(ctx: dict, path: str):
    cur = ctx
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def eval_condition(value, expr) -> bool:
    if isinstance(expr, dict):
        for op, target in expr.items():
            if op == "gt" and not (value is not None and value > target):
                return False
            if op == "gte" and not (value is not None and value >= target):
                return False
            if op == "lt" and not (value is not None and value < target):
                return False
            if op == "lte" and not (value is not None and value <= target):
                return False
            if op == "eq" and not (value == target):
                return False
            if op == "in" and not (value in target):
                return False
            if op == "between":
                lo, hi = target
                if not (value is not None and lo <= value <= hi):
                    return False
        return True
    return value == expr


def crop_matches(crop_type: str, desired: str) -> bool:
    if not crop_type:
        return False
    crop_type = crop_type.lower()
    desired = desired.lower()
    mapping = {
        "paddy": {"paddy", "paddy_field"},
        "mango": {"mango", "mango_orchard", "orchard_mixed"},
        "coconut": {"coconut", "coconut_plantation"},
        "homestead": {"homestead", "house"},
        "temple": {"temple"},
    }
    if desired in mapping:
        return crop_type in mapping[desired]
    return crop_type == desired


def evaluate_when(when: dict, ctx: dict, block: dict | None) -> bool:
    if "any" in when:
        return any(evaluate_when(cond, ctx, block) for cond in when["any"])

    for key, expr in when.items():
        if key == "crop_is":
            if not block or not crop_matches(block.get("crop_type", ""), expr):
                return False
            continue
        if key.startswith("block."):
            value = get_value({"block": block or {}}, key)
        else:
            value = get_value(ctx, key)
        if not eval_condition(value, expr):
            return False
    return True


def format_rule_text(template: str, fmt: dict) -> str:
    if not template:
        return ""
    return template.format_map(SafeFormat(fmt))


def build_context() -> dict:
    ndvi = load_json(PROCESSED_DIR / "ndvi_analytics.json")
    climate = load_json(PROCESSED_DIR / "climate_summary.json")
    forecast = load_json(CLIMATE_DIR / "forecast_14d.json")
    benchmark = load_json(PROCESSED_DIR / "benchmark.json")
    env = load_json(OUTPUTS_DIR / "env_profile.json")

    farm_series = ndvi.get("farm_series", {})
    months = farm_series.get("month", [])
    latest_month = months[-1] if months else None
    latest_ndvi = farm_series.get("ndvi", [])[-1] if months else None

    daily = forecast.get("daily", {})
    rain_14d = sum([x for x in (daily.get("precipitation_sum") or []) if x is not None])
    et0_14d = sum([x for x in (daily.get("et0_fao_evapotranspiration") or []) if x is not None])
    water_deficit = et0_14d - rain_14d

    temp_max = max(daily.get("temperature_2m_max") or [None])
    temp_min = min(daily.get("temperature_2m_min") or [None])
    humidity_max = max(daily.get("relative_humidity_2m_mean") or [None])

    anomalies = ndvi.get("anomalies", [])
    latest_anoms = [a for a in anomalies if latest_month and a.get("month") == latest_month]
    latest_kind = latest_anoms[0]["kind"] if latest_anoms else None

    blocks = []
    block_series = ndvi.get("block_series", {})
    for bid, b in block_series.items():
        ndvi_vals = b.get("ndvi", [])
        roll3 = b.get("rolling_3m", [])
        latest = ndvi_vals[-1] if ndvi_vals else None
        trend = None
        if len(roll3) >= 6 and roll3[-1] is not None and roll3[-4] is not None:
            trend = round(roll3[-1] - roll3[-4], 4)
        blocks.append({
            "id": bid,
            "label": b.get("label"),
            "crop_type": b.get("crop_type"),
            "ndvi": latest,
            "ndvi_trend": trend,
        })

    ctx = {
        "farm": {
            "latest_month": latest_month,
            "ndvi": latest_ndvi,
            "health_score": ndvi.get("farm_health_score"),
        },
        "blocks": blocks,
        "forecast": {
            "rainfall_14d_mm": round(rain_14d, 2),
            "et0_14d_mm": round(et0_14d, 2),
            "water_deficit_mm_14d": round(water_deficit, 2),
            "max_temp_c": temp_max,
            "min_temp_c": temp_min,
            "max_humidity_pct": humidity_max,
        },
        "climate": {
            "spi_3m": climate.get("spi_3m"),
        },
        "benchmark": {
            "latest_percentile": benchmark.get("latest_percentile"),
            "latest_delta": benchmark.get("latest_delta"),
        },
        "anomalies": {
            "count": len(anomalies),
            "latest_kind": latest_kind,
        },
        "soil": env.get("data", {}).get("soil_profile", {}),
    }
    return ctx


def load_rules() -> list[dict]:
    rules = []
    for p in sorted(RULES_DIR.glob("*.yaml")):
        data = yaml.safe_load(p.read_text()) or {}
        rules.extend(data.get("rules", []))
    return rules


def run_engine(ctx: dict, rules: list[dict]) -> list[dict]:
    fired = []
    for rule in rules:
        scope = rule.get("scope", "farm")
        when = rule.get("when", {})

        if scope == "block":
            for block in ctx.get("blocks", []):
                if not evaluate_when(when, ctx, block):
                    continue
                fmt = {
                    "label": block.get("label"),
                    "crop": block.get("crop_type"),
                    "deficit": round(ctx["forecast"]["water_deficit_mm_14d"], 1),
                    "rain": round(ctx["forecast"]["rainfall_14d_mm"], 1),
                    "et0": round(ctx["forecast"]["et0_14d_mm"], 1),
                    "max_temp": ctx["forecast"]["max_temp_c"],
                    "min_temp": ctx["forecast"]["min_temp_c"],
                    "max_humidity": ctx["forecast"]["max_humidity_pct"],
                    "spi": ctx["climate"]["spi_3m"],
                    "percentile": ctx["benchmark"]["latest_percentile"],
                    "delta": ctx["benchmark"]["latest_delta"],
                }
                fired.append({
                    "id": rule.get("id"),
                    "priority": rule.get("priority", 0),
                    "severity": rule.get("severity", "info"),
                    "scope": block.get("id"),
                    "narrative_en": format_rule_text(rule.get("narrative_en", ""), fmt),
                    "narrative_ta": format_rule_text(rule.get("narrative_ta", ""), fmt),
                    "action_en": format_rule_text(rule.get("action_en", ""), fmt),
                    "action_ta": format_rule_text(rule.get("action_ta", ""), fmt),
                    "evidence": rule.get("evidence", []),
                })
        else:
            if not evaluate_when(when, ctx, None):
                continue
            fmt = {
                "label": "Farm",
                "deficit": round(ctx["forecast"]["water_deficit_mm_14d"], 1),
                "rain": round(ctx["forecast"]["rainfall_14d_mm"], 1),
                "et0": round(ctx["forecast"]["et0_14d_mm"], 1),
                "max_temp": ctx["forecast"]["max_temp_c"],
                "min_temp": ctx["forecast"]["min_temp_c"],
                "max_humidity": ctx["forecast"]["max_humidity_pct"],
                "spi": ctx["climate"]["spi_3m"],
                "percentile": ctx["benchmark"]["latest_percentile"],
                "delta": ctx["benchmark"]["latest_delta"],
            }
            fired.append({
                "id": rule.get("id"),
                "priority": rule.get("priority", 0),
                "severity": rule.get("severity", "info"),
                "scope": "farm",
                "narrative_en": format_rule_text(rule.get("narrative_en", ""), fmt),
                "narrative_ta": format_rule_text(rule.get("narrative_ta", ""), fmt),
                "action_en": format_rule_text(rule.get("action_en", ""), fmt),
                "action_ta": format_rule_text(rule.get("action_ta", ""), fmt),
                "evidence": rule.get("evidence", []),
            })

    fired.sort(key=lambda r: (SEVERITY_RANK.get(r["severity"], 9), -r["priority"]))
    return fired


def build_narratives(fired: list[dict]) -> dict:
    by_block = defaultdict(list)
    for f in fired:
        if f["scope"] == "farm":
            continue
        by_block[f["scope"]].append(f)

    out = {}
    for bid, items in by_block.items():
        en = " ".join([i["narrative_en"] for i in items if i["narrative_en"]])
        ta = " ".join([i["narrative_ta"] for i in items if i["narrative_ta"]])
        out[bid] = {"en": en, "ta": ta}
    return out


def dry_run() -> int:
    ctx = {
        "blocks": [
            {"id": "0", "label": "Paddy A", "crop_type": "paddy_field", "ndvi": 0.6, "ndvi_trend": -0.1},
            {"id": "1", "label": "Mango B", "crop_type": "mango_orchard", "ndvi": 0.55, "ndvi_trend": 0.02},
        ],
        "forecast": {
            "rainfall_14d_mm": 12,
            "et0_14d_mm": 80,
            "water_deficit_mm_14d": 68,
            "max_temp_c": 39,
            "min_temp_c": 24,
            "max_humidity_pct": 88,
        },
        "climate": {"spi_3m": -1.7},
        "benchmark": {"latest_percentile": 18, "latest_delta": -0.12},
        "anomalies": {"count": 2, "latest_kind": "low"},
    }
    rules = load_rules()
    fired = run_engine(ctx, rules)
    print(json.dumps(fired[:5], indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        return dry_run()

    ctx = build_context()
    rules = load_rules()
    fired = run_engine(ctx, rules)

    actions = {
        "generated": date.today().isoformat(),
        "top_3": fired[:3],
        "all_fired": fired,
        "narratives_by_block": build_narratives(fired),
    }

    out = PROCESSED_DIR / "actions.json"
    out.write_text(json.dumps(actions, indent=2, ensure_ascii=False))
    print(f"✓ Actions written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
