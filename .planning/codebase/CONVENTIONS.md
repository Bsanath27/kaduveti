# Coding Conventions

**Analysis Date:** 2026-05-10

## Overview

Kaduveti Farm is a small data-pipeline project: a numbered Python script chain (`scripts/01_*.py` → `scripts/15_*.py`) plus a static, single-file dashboard (`outputs/dashboard.html`). Conventions are informal but consistent — there is no enforced linter or formatter, but recurring patterns across scripts make the de-facto style clear.

## Naming Patterns

### Script Files (the dominant convention)

Numbered, two-digit prefix with snake_case action name:

```
scripts/01_validate.py
scripts/02_compute_areas.py
scripts/03_make_folium_map.py
scripts/04_pixel_analysis.py
scripts/05_make_pdf_map.py
scripts/06_env_profile.py
scripts/07_fetch_timeseries.py
scripts/08_build_dashboard.py
scripts/09_fetch_climate_daily.py
scripts/10_compute_ndvi_analytics.py
scripts/11_count_trees.py
scripts/12_neighbor_benchmark.py
scripts/13_run_rules_engine.py
scripts/14_generate_health_pdf.py
scripts/15_build_dashboard_v2.py
```

**Rules:**
- Two-digit zero-padded prefix (`01_`, `02_`, …, `15_`) — defines pipeline order, mirrored in `Makefile` targets.
- Verb-led action name (`compute_`, `make_`, `fetch_`, `build_`, `run_`, `count_`, `generate_`).
- Snake_case throughout (`compute_ndvi_analytics`, not `computeNDVIAnalytics`).
- When iterating on a script, append `_v2` rather than mutating the original (see `08_build_dashboard.py` vs `15_build_dashboard_v2.py`).

### Non-numbered Helper Scripts

Plain snake_case, no prefix:
- `scripts/config.py` — runtime config loader
- `scripts/run_app.py` — local web server entry point
- `scripts/validate_i18n.py` — i18n bundle checker
- `scripts/ingest_editor_geojson.py` — manual ingest helper

These are utilities invoked outside the numbered pipeline (directly, or from `Makefile` targets like `validate` and `serve`).

### Functions and Variables

- **Functions:** snake_case, verb-led (`load_geojson`, `check_validity`, `fetch_year`, `compute_block_stats`, `make_rgb_thumbnail`).
- **Module-level constants:** UPPER_SNAKE_CASE (`STAC_URL`, `CLOUD_MAX`, `START_YEAR`, `RAW_DIR`, `DAILY_VARS`, `SUM_VARS`).
- **Path constants** are computed at module top from `Path(__file__).parent.parent` and end in `_DIR` (`RAW_DIR`, `OUTPUT_DIR`, `PROCESSED_DIR`, `MONTHLY_DIR`, `THUMB_DIR`, `CLIMATE_DIR`).
- **Local variables:** snake_case, often very short for tight numeric loops (`y`, `m`, `r`, `g`, `b`, `idx`, `gdf`, `prof`, `aoi_bbox`).
- **Private helpers:** leading underscore (`_mask` in `scripts/config.py:41`).

### Type Hints

Mixed. Newer scripts (`config.py`, `09_fetch_climate_daily.py`, `validate_i18n.py`, `run_app.py`) opt into PEP 563 with `from __future__ import annotations` and use modern hints (`list[dict]`, `set[str]`, `str | None`). Older scripts (`01_validate.py`, `02_compute_areas.py`, `03_make_folium_map.py`) have **no type hints at all**.

**When adding new code:** add `from __future__ import annotations` and use modern syntax — that is the direction the codebase is moving.

## Code Style

### Formatting

- **No formatter configured** — no `pyproject.toml`, no `.editorconfig`, no `black`/`ruff` config files.
- De-facto: 4-space indent, ~100-char soft line limit (some lines run longer where readable), double-quoted strings throughout.
- Aligned assignments appear in some scripts for visual clarity (e.g. `scripts/07_fetch_timeseries.py:28-34` aligns the `STAC_URL`/`COLLECTION`/`CLOUD_MAX` block by `=`).

### Linting

- **No linter configured.** No `.flake8`, no `ruff.toml`, no `mypy.ini`.
- PEP 8 is followed loosely: snake_case, UPPER_SNAKE constants, module docstrings, two blank lines between top-level defs (mostly).

### File Header Convention

Every executable script starts with:

```python
#!/usr/bin/env python3
"""<one-line or block description, often prefixed with the filename or a ticket id>"""
from __future__ import annotations  # newer scripts only
```

Two header styles coexist:

1. **Filename-prefixed one-liner** (newer, preferred):
   ```python
   """09_fetch_climate_daily.py — 10-year daily climate history + 14-day forecast."""
   ```
2. **Ticket-id block docstring** (older):
   ```python
   """
   T-000002: Validation script for farm GeoJSON layers.
   Checks topology, containment, overlaps, and computes area summary.
   """
   ```

`scripts/config.py` is the lone exception with no shebang (it is imported, never executed).

## Import Organization

Observed order across scripts:

1. `__future__` imports.
2. Stdlib (`json`, `sys`, `csv`, `urllib.parse`, `urllib.request`, `pathlib.Path`, `datetime`, `collections.defaultdict`).
3. `sys.path.insert(0, str(Path(__file__).parent))` — required because `scripts/` is not a package; this lets sibling scripts `from config import …`.
4. Local config import (`from config import OPEN_METEO_BASE, FARM_LAT, FARM_LON, …`).
5. Third-party scientific stack (`numpy`, `geopandas`, `rasterio`, `shapely`, `PIL`, `matplotlib`).

Example (`scripts/09_fetch_climate_daily.py:1-15`):

```python
#!/usr/bin/env python3
"""09_fetch_climate_daily.py — 10-year daily climate history + 14-day forecast."""
from __future__ import annotations

import csv
import json
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import OPEN_METEO_BASE, OPEN_METEO_ARCHIVE, FARM_LAT, FARM_LON
```

**No path aliases**, no namespace packages. The `sys.path.insert` shim is the project's import contract — keep it when adding new scripts that use `config`.

## How `scripts/config.py` is Used

`scripts/config.py` is the single source of truth for environment-driven configuration. It:

1. Loads `.env` from project root via `python-dotenv` at import time (`scripts/config.py:8-11`).
2. Exposes typed module-level constants with safe defaults (`FARM_LAT`, `FARM_LON`, `OPEN_METEO_BASE`, `STAC_URL`, `GEMINI_API_KEY`, `LANG_DEFAULT`, etc.).
3. Provides `require(key)` (`scripts/config.py:33-38`) for must-be-set keys — raises `RuntimeError` with a helpful message rather than failing later with a confusing API error.
4. Provides `_mask` + `summary()` (`scripts/config.py:41-59`) so `python scripts/config.py` prints a redacted snapshot of current config — used by `make validate` as the first step (`Makefile:24`).

**Convention for new scripts that need env vars:**

```python
sys.path.insert(0, str(Path(__file__).parent))
from config import FARM_LAT, FARM_LON, GEMINI_API_KEY  # named imports only
```

Never call `os.getenv` directly in pipeline scripts — add the key to `config.py` with a default and import it. This keeps `summary()` complete and `.env` discoverable.

**Bypass cases (existing technical debt):**
- `scripts/07_fetch_timeseries.py:28` hardcodes `STAC_URL` instead of importing from `config.py`. New scripts should not copy this pattern.

## Error Handling

Pattern by script category:

### Validation scripts — **fail loud, exit non-zero**

`scripts/01_validate.py:47-49` — load failures abort immediately:
```python
except Exception as e:
    print(f"✗ Error loading GeoJSON: {e}")
    sys.exit(1)
```

End of run sets exit code by overall success (`scripts/01_validate.py:128-153`):
```python
if all_valid and not overlaps_found and area_diff_pct < 5:
    print("✓ VALIDATION PASSED")
    status = 0
else:
    print("⚠ VALIDATION WITH WARNINGS")
    status = 1
sys.exit(status)
```

`scripts/validate_i18n.py:33-61` follows the same shape: `main() -> int` returns `0`/`1`, dispatched via `raise SystemExit(main())`.

### Fetch scripts — **fall back to cache, never crash mid-pipeline**

Network calls are wrapped in `try/except Exception` and degrade to whatever is on disk:

`scripts/09_fetch_climate_daily.py:90-96`:
```python
try:
    with urllib.request.urlopen(url, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
except Exception:
    if cached_rows:
        return cached_rows, "cache"
    raise
```

`scripts/09_fetch_climate_daily.py:122-130` (forecast):
```python
try:
    with urllib.request.urlopen(url, timeout=30) as resp:
        payload = json.loads(resp.read().decode())
    out.write_text(json.dumps(payload, indent=2))
    return payload
except Exception:
    if out.exists():
        return json.loads(out.read_text())
    return {"status": "unavailable", "daily": {}}
```

`scripts/07_fetch_timeseries.py:67-83` similarly returns `None` on STAC errors, and the caller writes a `{"status": "no_scene"}` cache marker so the month is not retried forever.

### Per-feature loops — **swallow, continue**

When iterating geometries or rasters, individual feature failures are silenced with `except Exception: pass` to keep the batch alive (`scripts/07_fetch_timeseries.py:134-135`, `scripts/12_neighbor_benchmark.py:51`, `scripts/11_count_trees.py:60`).

### Anti-pattern to avoid

`scripts/08_build_dashboard.py:18` and `:34` use bare `except:` clauses (`except: return {}`). The newer `scripts/15_build_dashboard_v2.py` does not — prefer `except Exception:` at minimum, and ideally name the specific exception.

### Standard exit conventions

- All scripts end with `if __name__ == "__main__": main()` or `raise SystemExit(main())`.
- Newer scripts return `int` from `main()` and use `raise SystemExit(main())`; older scripts call `main()` directly and `sys.exit(...)` inside.
- Exit code `0` = success, `1` = warnings/failure. Non-zero exits propagate through `make build` to fail CI-style invocations.

## Logging

**There is no logging framework.** All scripts use `print()` directly to stdout. The project does not import `logging`.

### `print()` Conventions

A consistent visual vocabulary appears across every script:

- `✓` = success line
- `⚠` = warning (non-fatal)
- `✗` = error / failure
- `="*70` (70-char `=` rule) = section header banner
- `-"*70` (70-char `-` rule) = subsection separator
- `[N] Section Name` = numbered phases inside a script (`scripts/01_validate.py:56,69,80,96`)

Standard report block:
```python
print("\n" + "="*70)
print("KADUVETI FARM VALIDATION REPORT")
print("="*70 + "\n")
```

Progress is hand-rolled with `print(..., end=" ", flush=True)` for inline status (`scripts/07_fetch_timeseries.py:233`).

**When adding new scripts:** keep this vocabulary. The dashboard build and `make build` rely on humans visually scanning these symbols.

## Comments

- Module docstrings are mandatory (one-liner or block — see "File Header Convention" above).
- Function docstrings are short (one line) and present on most public helpers (`load_geojson`, `check_validity`, `require`, `summary`, `make_rgb_thumbnail`).
- Inline `# comments` explain non-obvious geo/sci choices (e.g. `# > 1 m² is significant` at `scripts/01_validate.py:88`, `# generous — monsoon months get cloudy` at `scripts/07_fetch_timeseries.py:30`).
- No JSDoc/Sphinx-style structured docstrings; no `:param:`/`:return:` blocks.

## Function Design

- **Size:** helpers stay under ~40 lines; `main()` functions are the long ones (50–250 lines) and act as procedural drivers.
- **Parameters:** positional, named when there are more than 2–3. Defaults used for tunable knobs (`def make_rgb_thumbnail(r, g, b, out_path, size=(320, 320))`).
- **Returns:** prefer `dict` payloads with stable keys (`{"month": ..., "status": ..., "farm_ndvi": ...}`) — these are persisted directly as JSON cache, so key names are de-facto schema. Don't rename them casually.
- **Side effects:** scripts freely write to `data/processed/`, `data/climate/`, `data/rasters/thumbnails/`, and `outputs/`. Output paths are always derived from `ROOT = Path(__file__).parent.parent`, never hardcoded relative.

## Module Design

- **No package structure.** `scripts/` is a flat directory; `sys.path.insert` makes `from config import …` work.
- **No `__init__.py`** anywhere in the project (verified via `find`).
- **No barrel files / re-exports.** Each script is standalone and runnable directly via `python scripts/NN_name.py`.
- Pipeline composition lives in `Makefile` targets (`validate`, `core`, `analytics`, `rules`, `dashboard`, `report`, `build`), not in Python.

## i18n Approach

Translation bundles live as flat JSON files in `i18n/`:

- `i18n/en.json` (435 lines)
- `i18n/ta.json` (435 lines, Tamil — the default per `LANG_DEFAULT=ta`)

**Structure:** nested object keyed by feature area:

```json
{
  "nav":     { "today": "Today", "compare": "Compare", ... },
  "actions": { "irrigate_paddy": "Irrigate paddy fields", ... },
  "metrics": { "farm_health": "Farm Health", ... },
  "pages":   { "today": { "title": "...", "subtitle": "..." }, ... }
}
```

**Key invariant:** `en.json` and `ta.json` MUST have identical key paths. This is enforced by `scripts/validate_i18n.py`, which walks both trees, collects dotted paths, and exits non-zero on any divergence.

**Default language:** `ta` (Tamil), set by `LANG_DEFAULT` in `scripts/config.py:30` and reflected in `outputs/dashboard.html` as `<html lang="ta">`.

**Dashboard runtime:** the bundles are inlined into the generated dashboard by `scripts/15_build_dashboard_v2.py` as a `DATA.i18n` object, and a JS `setLang(lang)` function swaps strings client-side. There is no `data-i18n="..."` attribute pattern — translations are looked up imperatively via `bundle.<section>.<key>` and `gloss(key)` helpers.

**Workflow when adding a string:**
1. Add the key to `i18n/en.json` and `i18n/ta.json` at the same path.
2. Run `make validate` (or `python scripts/validate_i18n.py` directly) — it will fail if you missed one bundle.
3. Reference the key in the dashboard template inside `scripts/15_build_dashboard_v2.py`.

## Dashboard CSS Conventions (`outputs/dashboard.html`)

The dashboard is a single self-contained HTML file (~775 lines) emitted by `scripts/15_build_dashboard_v2.py`. CSS lives in one inline `<style>` block.

### Design tokens via CSS custom properties

All theme values live in `:root` and are referenced via `var(--token)` — never hardcoded:

```css
:root {
  --ink: #0f172a;        /* primary text */
  --muted: #667085;      /* secondary text */
  --line: #d0d5dd;       /* borders */
  --paper: #ffffff;      /* card surface */
  --bg: #f5f6f7;         /* page background */
  --accent: #0b61d6;     /* brand blue */
  --accent-2: #0e3a7a;   /* darker brand */
  --ok: #1b9c85;         /* success green */
  --warn: #f4a259;       /* warning orange */
  --danger: #d72638;     /* error red */
  --mono: "IBM Plex Mono", ui-monospace, monospace;
  --sans: "IBM Plex Sans", "Noto Sans Tamil", sans-serif;
}
```

**Rules:**
- Always use `var(--token)` in component styles. Hex literals appear only inside `:root` and a small handful of overrides (`#fef5ea` actions tint at line 153).
- Tamil rendering is supported by listing `"Noto Sans Tamil"` in `--sans` — do not remove it.
- Status colors (`--ok`/`--warn`/`--danger`) are reused for chart strokes, badges, and KPI accents — keep semantics consistent.

### Layout primitives

- Class-based, BEM-lite naming: `.card`, `.kpi`, `.kpi .value`, `.kpi .label`, `.metric`, `.tile`, `.tile img`, `.tile .meta`, `.forecast .day`, `.compare-controls`.
- Grid utilities: `.grid`, `.grid-2`, `.grid-3`, `.grid-4` (fixed-column variants); responsive grids use `repeat(auto-fit, minmax(120px, 1fr))`.
- Pill buttons: `border-radius: 999px` on `nav button`, `.primary`, `.ghost`.
- Cards have a standard chrome: `background: var(--paper); border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);` plus a subtle `fadeUp` keyframe entrance animation.

### Typography

- `font-family: var(--sans)` on `body`, `var(--mono)` on `.badge` and code-like values.
- Uppercase + letter-spacing for labels: `text-transform: uppercase; letter-spacing: 0.08em;` on `.kpi .label`, nav buttons.
- Negative letter-spacing on display values: `letter-spacing: -0.02em;` on `.brand` and `.kpi .value`.

### External dependencies (CDN-loaded)

- Google Fonts: `IBM Plex Sans`, `IBM Plex Mono`.
- `leaflet@1.9.4` (CSS + JS) for maps.
- `chart.js@4.4.4` for charts.

These are loaded from CDN in the `<head>` of `outputs/dashboard.html`. There is no bundler — keep new dependencies CDN-friendly or inline them.
