---
phase: 00-reproducibility-source-hardening
plan: "03"
subsystem: sentinel2-stac-ingest
tags: [repro, stac, schema-validation, provenance, pydantic]
dependency_graph:
  requires:
    - config/sources.yaml
    - scripts/schemas.py (SourcesConfig already present)
  provides:
    - scripts/07_fetch_timeseries.py: pinned STAC collection + provenance fields + STAC response validation
    - scripts/04_pixel_analysis.py: pinned STAC collection
    - scripts/schemas.py: STACAsset, STACItemProperties, STACItemAssets models
  affects:
    - data/processed/monthly/*.json (new fields: source, fetched_at, schema_version, api_version)
tech_stack:
  added: []
  patterns:
    - Pydantic ConfigDict + Field(alias=...) for non-identifier STAC property keys
    - RuntimeError wrapper for ValidationError at external API trust boundary
key_files:
  created: []
  modified:
    - scripts/07_fetch_timeseries.py
    - scripts/04_pixel_analysis.py
    - scripts/schemas.py
decisions:
  - "Raise RuntimeError (not re-raise ValidationError) on STAC schema drift — pydantic v2 ValidationError cannot be constructed with a plain string message; RuntimeError carries the detail and propagates as non-zero exit"
  - "Apply provenance fields to all three write paths (ok, no_scene, download_failed) so every monthly JSON is traceable regardless of outcome"
  - "pystac Asset objects expose .href; convert to plain dict {k: {'href': v.href}} before passing to STACItemAssets to bridge pystac and Pydantic"
metrics:
  duration: "2m 21s"
  completed: "2026-05-12T18:55:11Z"
  tasks_completed: 2
  files_modified: 3
---

# Phase 00 Plan 03: STAC Collection Pin + Schema Validation + Provenance Summary

Pin `07_fetch_timeseries.py` and `04_pixel_analysis.py` to `sentinel-2-c1-l2a` via `config/sources.yaml`, add `STACItemProperties`/`STACItemAssets` Pydantic models to `schemas.py`, validate the first matching STAC item before band consumption, and stamp every monthly output JSON with provenance fields.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Load STAC collection from sources.yaml + add provenance to monthly JSON | c2158f7 | scripts/07_fetch_timeseries.py, scripts/04_pixel_analysis.py |
| 2 | Add STACItemProperties/STACItemAssets models + wire STAC validation | d3b58d5 | scripts/schemas.py, scripts/07_fetch_timeseries.py |

## What Was Built

### Task 1 — Collection pin + provenance (c2158f7)

**`scripts/07_fetch_timeseries.py`:**
- Added `import yaml` and `from schemas import SourcesConfig, STACItemProperties, STACItemAssets`
- Loads `config/sources.yaml` at module level; constructs `SourcesConfig` (validates collection ID against `VALID_SENTINEL2_COLLECTIONS`)
- `STAC_URL`, `COLLECTION`, `CLOUD_MAX` now read from config rather than hardcoded
- All three monthly JSON write paths (`ok`, `no_scene`, `download_failed`) stamped with `source`, `fetched_at`, `schema_version`, `api_version`

**`scripts/04_pixel_analysis.py`:**
- Added `import yaml` and `from schemas import SourcesConfig`
- Loads `config/sources.yaml`; `COLLECTION` replaced by `_sources_cfg_04.sentinel2_collection`

### Task 2 — STAC response schema models + validation (d3b58d5)

**`scripts/schemas.py`:**
- Added `ConfigDict`, `ValidationError` to pydantic imports
- Added three new models: `STACAsset(href)`, `STACItemProperties(datetime, cloud_cover via eo:cloud_cover alias, optional platform)`, `STACItemAssets(red, nir, green, blue required; scl optional)`

**`scripts/07_fetch_timeseries.py`:**
- In `search_best_scene()`, after selecting best scene: validates `best.properties` against `STACItemProperties` and `best.assets` (converted from pystac Asset objects) against `STACItemAssets`
- `ValidationError` is caught and re-raised as `RuntimeError` with actionable message; `RuntimeError` propagates past the broad `except Exception` to abort the pipeline

## Verification Results

All 5 overall checks passed:
1. No hardcoded `COLLECTION = "sentinel-2-l2a"` assignments in either script
2. All three files parse without syntax errors
3. `SourcesConfig` validates `sentinel-2-c1-l2a` correctly
4. `STACItemProperties`/`STACItemAssets` validate valid inputs and raise `ValidationError` for missing `blue` band or missing `eo:cloud_cover`
5. `fetched_at` present in 3 write paths in `07_fetch_timeseries.py`

## Deviations from Plan

### Auto-adjusted Issues

**1. [Rule 1 - Bug] RuntimeError instead of ValidationError for schema drift message**
- **Found during:** Task 2
- **Issue:** Plan specified `raise ValidationError(f"STAC item schema changed...")` but pydantic v2 `ValidationError` cannot be instantiated with a plain string message — it requires `errors` list and `model` class
- **Fix:** Catch `ValidationError`, then raise `RuntimeError` with the detail string; re-raise guard added to propagate `RuntimeError` past the broad `except Exception` block
- **Files modified:** `scripts/07_fetch_timeseries.py`
- **Commit:** d3b58d5

## Developer Note — Cache Invalidation Required

**Action required:** Existing `data/processed/monthly/*.json` files were computed against `sentinel-2-l2a` (legacy pre-Collection-1 collection). Delete the monthly cache and re-run `07_fetch_timeseries.py` to rebuild with Collection-1 harmonized data. This ensures all downstream NDVI values are consistent with the 2022-01-25 reflectance offset fix.

```bash
rm data/processed/monthly/*.json
python3 scripts/07_fetch_timeseries.py
```

## Known Stubs

None — all changes are functional plumbing, no placeholder values in data paths.

## Threat Surface Scan

No new network endpoints, auth paths, or schema changes at trust boundaries beyond what the plan's threat model covers. The STAC validation guard at `search_best_scene()` closes T-00-03-04 and T-00-03-05. `SourcesConfig.validate_collection` closes T-00-03-01.

## Self-Check: PASSED

- scripts/07_fetch_timeseries.py exists and modified: confirmed (committed c2158f7, d3b58d5)
- scripts/04_pixel_analysis.py exists and modified: confirmed (committed c2158f7)
- scripts/schemas.py exists and modified: confirmed (committed d3b58d5)
- Commits c2158f7 and d3b58d5 exist in git log: confirmed
- All verification checks passed
