# Testing — Kaduveti Farm

**Mapped:** 2026-05-10
**Focus:** quality (testing portion — written inline after parallel mapper hit Anthropic rate limit before completing TESTING.md)
**Repo root:** `/Users/sanathbs/03_Dev_Lab/projects/Personal/kaduveti`

---

## Summary

**There is no formal test suite in this project.** No `pytest`, `unittest`, or any other test framework is installed or configured. No `tests/` directory, no `conftest.py`, no `pytest.ini`, no `tox.ini`, no `.pre-commit-config.yaml`, no `.github/workflows/`. Quality is enforced by two **validation scripts** that act as runtime self-checks rather than unit tests.

This is signal, not failure: the project is a single-farm geospatial analysis pipeline run by hand, where the "test" is whether the generated maps and reports look correct on inspection. As the project grows toward composite-metric scoring and a unified dashboard, this gap becomes load-bearing.

## Framework

| Tool | Status | Notes |
|---|---|---|
| pytest | **not installed** | Not in `requirements.txt` |
| unittest | not used | No `test_*.py` or `*_test.py` files in repo (matches in `.venv/` are vendored library tests, not ours) |
| Hypothesis | not used | — |
| coverage.py | not used | No `.coveragerc` |
| pre-commit | not configured | No hook config |
| CI (GitHub Actions / GitLab / etc.) | none | No `.github/workflows/`, no `.gitlab-ci.yml` |
| Pre-deploy validation | manual | Open `outputs/index.html` and visually inspect |

## What stands in for tests

### 1. `scripts/01_validate.py` — Topology / area validation

Acts as a pipeline gate after data ingest. Documented in README:
- Geometry validity (no self-intersections)
- Crop blocks contained within farm boundary
- No overlaps between blocks
- Area consistency (block sum vs. boundary)

Output goes to `outputs/validation_report.md`. Failing checks are reported in markdown but **do not halt downstream scripts** — the pipeline keeps running on dirty data. There is no `assert` / `sys.exit(1)` exit-code contract for CI.

### 2. `scripts/validate_i18n.py` — Translation completeness

Validates the `i18n/` translation files. Likely checks key parity between locales and reports missing translations. Same loose contract — informational, not blocking.

### 3. The `outputs/` showcase — `outputs/index.html`

Functions as a manual smoke-test surface. After running the Makefile targets, the user opens `outputs/index.html` and visually verifies that maps, charts, and PDFs rendered. No automated screenshot diff.

## Coverage

Effectively **zero automated coverage**. No mocking, no fixtures, no integration tests, no end-to-end tests. The numbered pipeline scripts (`02_compute_areas.py` through `15_build_dashboard_v2.py`) have no tests at all — bugs are surfaced by output inspection or by the next script in the chain failing.

**Risk hot-spots with no test coverage:**
- `06_env_profile.py`, `07_fetch_timeseries.py`, `09_fetch_climate_daily.py` — external API calls (Open-Meteo, NASA POWER, ISRIC SoilGrids) with **silent fallback to "static data"** if the API is down. A test would catch silent fallback regressions; today, you only notice when env values look wrong on the dashboard.
- `13_run_rules_engine.py` — interprets 8 YAML rule files (`anomaly`, `drought`, `harvest`, `heat_stress`, `irrigation`, `pests`, `sowing`, `benchmark`). YAML schema is not validated. A typo in a rule key fails at runtime, possibly silently.
- `11_count_trees.py`, `10_compute_ndvi_analytics.py` — numeric pipelines with NaN-handling assumptions and no regression checks against known-good fixtures.
- Folium / Chart.js dashboard rendering — no headless browser test, no visual regression.

## What "good" would look like for this codebase

Not a recommendation, just a spec:

1. **Pytest scaffold** — `tests/` directory, `pytest` + `pytest-cov` in `requirements-dev.txt`.
2. **Fixture GeoJSON** — frozen `tests/fixtures/farm_boundary.geojson` with known areas; `02_compute_areas.py` regression test asserts computed area within ±0.1 ha.
3. **Rule YAML schema test** — `tests/test_rules_schema.py` validates each `rules/*.yaml` against a Pydantic model so a typo fails CI, not silently at runtime.
4. **API fallback assertion** — `test_env_profile_fallback.py` mocks the Open-Meteo failure path and asserts the fallback marker (`source: static`) lands in `env_profile.json`, not silently overwritten.
5. **Validation script exit codes** — make `01_validate.py` and `validate_i18n.py` `sys.exit(1)` on hard failures so they can gate `make all`.
6. **Snapshot test for dashboard** — Playwright headless run of `outputs/dashboard.html` with screenshot diff for the three main panels.

## Recommendations for the upcoming work

- The composite-metric phase (Plant Health Index, Water Status, Yield Outlook) **should ship with unit tests** — the formulas will be reused, regressed, and explained to non-developers, so a frozen test of "given these NDVI/NDWI inputs, score = X" prevents later metric drift.
- The unified dashboard phase **should add a Playwright smoke check** — verify the page renders without console errors, the map mounts, and the i18n toggle flips text. This is roughly 30 lines of test code and is worth more than any other testing investment in this repo.
- The temporal NDVI pipeline **should pin a fixture month of Sentinel-2 imagery** so cloud-mask regressions are caught before they hit live runs.

---

*Last updated: 2026-05-10 (initial mapping; written inline by orchestrator after rate-limit interruption of parallel mapper).*
