---
phase: 00-reproducibility-source-hardening
plan: 02
subsystem: api
tags: [pydantic, open-meteo, nasa-power, soilgrids, provenance, validation]

# Dependency graph
requires:
  - phase: 00-reproducibility-source-hardening
    provides: scripts/schemas.py — Pydantic models OpenMeteoResponse, NasaPowerResponse, SoilGridsResponse, OpenMeteoForecastDaily

provides:
  - 06_env_profile.py with per-function source tracking (_sources list) and Pydantic boundary validation
  - 09_fetch_climate_daily.py with OpenMeteoForecastDaily validation in fetch_forecast() and shape check in fetch_year()
  - Both scripts emit fallback_static source when static data is used (REPRO-05 fix)
  - Both scripts abort loudly (re-raise ValidationError) on schema drift (REPRO-04)

affects: [dashboard, rules-engine, health-pdf]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Per-function source accumulator pattern: _sources list threaded through fetch helpers, set profile['source'] at end of main()"
    - "ValidationError re-raise pattern: except ValidationError: raise — schema drift aborts pipeline, not silently falls back"
    - "Lightweight shape check for historical payloads where full Pydantic model is too strict"

key-files:
  created:
    - scripts/09_fetch_climate_daily.py
  modified:
    - scripts/06_env_profile.py

key-decisions:
  - "ValidationError on schema drift is NOT swallowed alongside network errors — separate except clauses ensure network failures still cache-fall-back but schema failures abort"
  - "Per-function _sources list (not a global flag) makes source attribution composable and testable"
  - "09_fetch_climate_daily.py was untracked in git; brought into worktree as new tracked file with all required modifications"

patterns-established:
  - "Fetcher boundary validation: validate API response with Pydantic model immediately after network fetch, before any processing or disk write"
  - "Provenance fields: every climate/env JSON output carries source, fetched_at, schema_version, api_version at top level"

requirements-completed: [REPRO-04, REPRO-05]

# Metrics
duration: 15min
completed: 2026-05-13
---

# Phase 00 Plan 02: Pydantic Schema Wiring & Provenance Hardening Summary

**Pydantic boundary validation wired into 06_env_profile.py and 09_fetch_climate_daily.py — schema drift now aborts loudly and fallback_static source is written correctly when APIs fail**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-05-13T00:00:00Z
- **Completed:** 2026-05-13T00:15:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `06_env_profile.py` now imports `OpenMeteoResponse`, `NasaPowerResponse`, `SoilGridsResponse` and validates every API response at the fetch boundary; `ValidationError` propagates up (not swallowed)
- Fixed the REPRO-05 silent provenance bug: `profile["source"]` is now set AFTER all fetch calls using a `_sources` accumulator; previously it was hardcoded to `"live_api"` at the top of `main()` even when every API failed
- `09_fetch_climate_daily.py` validates the 14-day forecast payload with `OpenMeteoForecastDaily` before writing to disk; schema drift causes non-zero exit rather than silent stale-cache fallback
- Added provenance fields (`source`, `fetched_at`, `schema_version`, `api_version`) to `climate_summary.json` output
- Added lightweight shape check in `fetch_year()` for historical Open-Meteo archive payloads (checks `daily.time` key exists)

## Task Commits

1. **Task 1: Wire Pydantic schemas and fix provenance in 06_env_profile.py** - `f65bccf` (feat)
2. **Task 2: Wire Pydantic validation into 09_fetch_climate_daily.py** - `eaa3510` (feat)

**Plan metadata:** see final commit (docs)

## Files Created/Modified

- `scripts/06_env_profile.py` — Added schemas import, `_sources` list, Pydantic validation at each fetch boundary, provenance fix
- `scripts/09_fetch_climate_daily.py` — Created (was untracked in git); added Pydantic validation in `fetch_forecast()`, shape check in `fetch_year()`, provenance fields in `climate_summary.json`

## Decisions Made

- `ValidationError` is caught in a separate `except` clause before the broad `except Exception` so network/IO failures still fall back to cache but schema drift does not
- Used per-function `_sources: list` parameter (not a module-level flag) so source attribution is explicit and future tests can verify per-function behavior
- `09_fetch_climate_daily.py` used a lightweight dict-shape check (not full Pydantic) in `fetch_year()` because historical rows use a superset of variables that would fail `OpenMeteoForecastDaily` validation on partial responses

## Deviations from Plan

None - plan executed exactly as written. One minor discovery: `09_fetch_climate_daily.py` was present in the working tree but not tracked in git. Brought it in as a new tracked file in this worktree with all required modifications applied.

## Issues Encountered

None - both files parsed cleanly and all acceptance criteria verified before committing.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Plans 00-03 and 00-04 can proceed: REPRO-04 and REPRO-05 requirements are now satisfied
- Dashboard and rules engine consume `env_profile.json` and `climate_summary.json` — both now carry `source` field; downstream can show "stale data" badge when `source == "fallback_static"`

---
*Phase: 00-reproducibility-source-hardening*
*Completed: 2026-05-13*
