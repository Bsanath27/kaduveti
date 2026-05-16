#!/usr/bin/env python3
"""10_compute_ndvi_analytics.py — phenology, anomalies, YoY, distributions."""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent.parent
MONTHLY_DIR = ROOT / "data" / "processed" / "monthly"
OUT = ROOT / "data" / "processed" / "ndvi_analytics.json"


def load_months() -> list[dict]:
    months = []
    if not MONTHLY_DIR.exists():
        return months
    for p in sorted(MONTHLY_DIR.glob("*.json")):
        try:
            obj = json.loads(p.read_text())
        except Exception:
            continue
        if obj.get("status") == "ok" and obj.get("farm_ndvi") is not None:
            months.append(obj)
    return months


def rolling_mean(values: list[float], window: int) -> list[float]:
    out = []
    for i in range(len(values)):
        lo = max(0, i - window + 1)
        sub = [v for v in values[lo : i + 1] if v is not None]
        out.append(round(sum(sub) / len(sub), 4) if sub else None)
    return out


def farm_series(months: list[dict]) -> dict:
    months_sorted = sorted(months, key=lambda x: x["month"])
    labels = [m["month"] for m in months_sorted]
    ndvi = [m["farm_ndvi"] for m in months_sorted]
    return {
        "month": labels,
        "ndvi": ndvi,
        "rolling_3m": rolling_mean(ndvi, 3),
        "rolling_12m": rolling_mean(ndvi, 12),
    }


def block_series(months: list[dict]) -> dict:
    by_block = defaultdict(lambda: {"month": [], "ndvi": [], "label": None, "crop_type": None})
    for m in sorted(months, key=lambda x: x["month"]):
        for bs in m.get("block_stats", []):
            key = str(bs.get("block"))
            d = by_block[key]
            d["month"].append(m["month"])
            d["ndvi"].append(bs.get("mean"))
            d["label"] = bs.get("label")
            d["crop_type"] = bs.get("crop_type")
    out = {}
    for k, d in by_block.items():
        out[k] = {
            "label": d["label"],
            "crop_type": d["crop_type"],
            "month": d["month"],
            "ndvi": d["ndvi"],
            "rolling_3m": rolling_mean(d["ndvi"], 3),
            "rolling_12m": rolling_mean(d["ndvi"], 12),
        }
    return out


def baseline_for_series(series: dict) -> dict:
    by_m = defaultdict(list)
    for ym, v in zip(series["month"], series["ndvi"]):
        if v is None:
            continue
        by_m[ym[5:7]].append(v)
    out = {}
    for m, vals in by_m.items():
        if len(vals) >= 2:
            out[m] = {
                "mean": round(statistics.mean(vals), 4),
                "std": round(statistics.pstdev(vals), 4),
                "n": len(vals),
            }
        else:
            out[m] = {
                "mean": round(vals[0], 4) if vals else None,
                "std": 0.0,
                "n": len(vals),
            }
    return out


def anomalies_for_series(series: dict, baseline: dict, scope_label: str) -> list[dict]:
    out = []
    for ym, v in zip(series["month"], series["ndvi"]):
        if v is None:
            continue
        b = baseline.get(ym[5:7])
        if not b or b.get("std") in (0, None):
            continue
        z = (v - b["mean"]) / b["std"]
        if abs(z) >= 2.0:
            out.append({
                "month": ym,
                "scope": scope_label,
                "ndvi": round(v, 4),
                "baseline_mean": b["mean"],
                "z_score": round(z, 2),
                "kind": "low" if z < 0 else "high",
            })
    return out


def phenology_for_year_block(months: list[str], ndvi: list[float], year: str) -> dict:
    pairs = [(m, v) for m, v in zip(months, ndvi) if m.startswith(year) and v is not None]
    if len(pairs) < 6:
        return {}
    pairs.sort()
    vals = [v for _, v in pairs]
    mlist = [m[5:7] for m, _ in pairs]
    peak_i = int(np.argmax(vals))
    peak_v = float(vals[peak_i])
    peak_m = mlist[peak_i]

    green_up = None
    for i in range(peak_i, 0, -1):
        if vals[i] - vals[i - 1] > 0.05:
            green_up = mlist[i - 1]
            break

    senescence = None
    for i in range(peak_i + 1, len(vals)):
        if peak_v - vals[i] > 0.1:
            senescence = mlist[i]
            break

    return {
        "year": year,
        "peak_month": peak_m,
        "peak_value": round(peak_v, 4),
        "green_up_month": green_up,
        "senescence_month": senescence,
    }


def all_phenology(blocks: dict) -> dict:
    out = {}
    for bid, b in blocks.items():
        years = sorted(set(m[:4] for m in b["month"]))
        out[bid] = {"label": b["label"], "crop_type": b["crop_type"], "years": []}
        for y in years:
            ph = phenology_for_year_block(b["month"], b["ndvi"], y)
            if ph:
                out[bid]["years"].append(ph)
    return out


def year_means(series: dict) -> dict:
    by_year = defaultdict(list)
    for ym, v in zip(series["month"], series["ndvi"]):
        if v is None:
            continue
        by_year[ym[:4]].append(v)
    return {y: sum(vals) / len(vals) for y, vals in by_year.items() if vals}


def yoy_comparison(blocks: dict) -> list[dict]:
    out = []
    for bid, b in blocks.items():
        means = year_means(b)
        years = sorted(means.keys())
        if len(years) < 2:
            continue
        latest = years[-1]
        prior = years[-2]
        out.append({
            "block": bid,
            "label": b["label"],
            "crop_type": b["crop_type"],
            "year": latest,
            "prior_year": prior,
            "mean": round(means[latest], 4),
            "prior_mean": round(means[prior], 4),
            "delta": round(means[latest] - means[prior], 4),
        })
    return out


def distributions(blocks: dict) -> dict:
    out = {}
    bins = np.linspace(-0.2, 1.0, 11)
    for bid, b in blocks.items():
        vals = [v for v in b["ndvi"] if v is not None]
        if not vals:
            continue
        counts, edges = np.histogram(vals, bins=bins)
        out[bid] = {
            "label": b["label"],
            "crop_type": b["crop_type"],
            "bins": [round(float(x), 2) for x in edges[:-1]],
            "counts": counts.tolist(),
        }
    return out


def farm_health_score(farm: dict, baseline: dict, anomalies: list[dict]) -> dict:
    months = farm["month"]
    ndvi = farm["ndvi"]
    if not months:
        return {"score": None, "latest_month": None, "z_score": None}

    latest_month = months[-1]
    latest_ndvi = ndvi[-1]
    b = baseline.get(latest_month[5:7], {"mean": latest_ndvi, "std": 0})
    z = 0.0
    if b.get("std"):
        z = (latest_ndvi - b["mean"]) / b["std"]

    roll = farm.get("rolling_3m", [])
    trend = 0.0
    if len(roll) >= 6 and roll[-1] is not None and roll[-4] is not None:
        trend = roll[-1] - roll[-4]

    recent_anoms = [a for a in anomalies if a.get("month") >= latest_month[:4] + "-01"]
    penalty = len(recent_anoms) * 2.5

    score = 60 + (z * 12) + (trend * 100) - penalty
    score = max(0, min(100, round(score)))

    return {"score": score, "latest_month": latest_month, "z_score": round(z, 2)}


def main() -> int:
    months = load_months()
    if not months:
        print("No monthly cache found.")
        return 1

    farm = farm_series(months)
    blocks = block_series(months)

    farm_baseline = baseline_for_series(farm)
    block_baseline = {bid: baseline_for_series(b) for bid, b in blocks.items()}

    anomalies = []
    anomalies += anomalies_for_series(farm, farm_baseline, "farm")
    for bid, b in blocks.items():
        anomalies += anomalies_for_series(b, block_baseline.get(bid, {}), f"block:{bid}")

    phenology = all_phenology(blocks)
    yoy = yoy_comparison(blocks)
    dist = distributions(blocks)
    health = farm_health_score(farm, farm_baseline, anomalies)

    out = {
        "farm_series": farm,
        "block_series": blocks,
        "seasonal_baseline": {
            "farm": farm_baseline,
            "blocks": block_baseline,
        },
        "anomalies": anomalies,
        "phenology": phenology,
        "yoy_comparison": yoy,
        "distribution": dist,
        "farm_health_score": health.get("score"),
        "farm_ndvi_z_score": health.get("z_score"),
        "latest_month": health.get("latest_month"),
    }

    OUT.write_text(json.dumps(out, indent=2))
    print(f"✓ NDVI analytics written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
