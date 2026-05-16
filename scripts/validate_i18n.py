#!/usr/bin/env python3
"""Validate i18n bundles have identical key paths."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
I18N_DIR = ROOT / "i18n"


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def collect_paths(obj, prefix="") -> set[str]:
    paths = set()
    if isinstance(obj, dict):
        for key, val in obj.items():
            new_prefix = f"{prefix}.{key}" if prefix else key
            paths.add(new_prefix)
            paths |= collect_paths(val, new_prefix)
    elif isinstance(obj, list):
        for idx, val in enumerate(obj):
            new_prefix = f"{prefix}[{idx}]"
            paths.add(new_prefix)
            paths |= collect_paths(val, new_prefix)
    return paths


def main() -> int:
    en_path = I18N_DIR / "en.json"
    ta_path = I18N_DIR / "ta.json"
    if not en_path.exists() or not ta_path.exists():
        print("✗ Missing i18n files")
        return 1

    en = load_json(en_path)
    ta = load_json(ta_path)

    en_paths = collect_paths(en)
    ta_paths = collect_paths(ta)

    missing_in_ta = sorted(en_paths - ta_paths)
    missing_in_en = sorted(ta_paths - en_paths)

    if missing_in_ta or missing_in_en:
        if missing_in_ta:
            print("✗ Missing in ta.json:")
            for p in missing_in_ta:
                print(f"  - {p}")
        if missing_in_en:
            print("✗ Missing in en.json:")
            for p in missing_in_en:
                print(f"  - {p}")
        return 1

    print(f"✓ i18n bundles match ({len(en_paths)} keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
