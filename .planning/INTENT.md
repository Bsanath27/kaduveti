# Kaduveti — Project Intent (handoff doc)

**Created:** 2026-05-10
**Status:** Mid-flight `/gsd-new-project`. Codebase map committed; awaiting research → requirements → roadmap.

## What was already decided in this session

- Repo just `git init`'d (branch `main`, commit `86f4845` is the codebase map).
- Brownfield: 26-acre farm geospatial analytics. 15 numbered Python scripts, Folium + Leaflet + Chart.js dashboard, 8 rule YAMLs, health-card PDF.
- `.planning/codebase/` already populated with STACK / INTEGRATIONS / ARCHITECTURE / STRUCTURE / CONVENTIONS / TESTING / CONCERNS (~1,500 lines).
- `.gitignore` updated to exclude `.venv/`, `__pycache__/`, `.DS_Store`, etc.

## Priority improvement axes (locked decisions)

User explicitly selected these three axes for the new milestone:

1. **Research pipeline** — move from snapshot NDVI/NDWI to a temporal Sentinel-2 time-series pipeline with cloud masking and anomaly detection driven by the existing `rules/*.yaml` files (anomaly, drought, harvest, heat_stress, irrigation, pests, sowing, benchmark).
2. **Website UI** — unify `outputs/index.html` and `outputs/dashboard.html` into a single shell. Lift the inline `:root` CSS tokens into a real design-system file shared with `templates/health_card.{css,html}`. Wire up the Tamil/English i18n toggle that already lives in `i18n/`.
3. **Composite metrics** — three explainable scores per block, each backed by rule YAMLs with drill-down:
   - **Plant Health Index** — NDVI + NDWI + anomaly count
   - **Water Status** — NDWI + soil + 7-day rainfall vs. ET
   - **Yield Outlook** — rolling NDVI integral vs. neighbor benchmark

Performance work (font self-hosting, vector tiles, Chart.js lazy-load) folds in opportunistically — not its own phase.

## Out of scope for this milestone

- Tree-counting expansion (`11_count_trees.py` stays as-is)
- Multi-farm support
- User-auth / multi-tenant
- Mobile-app build (web-only static deploy)

## Target users / deploy

- Farm owner + agronomists
- Static-HTML deploy (no backend server beyond data-fetch scripts run from a laptop or cron)
- Tamil + English audience

## Resume instructions for next session

When resuming `/gsd-new-project` after the rate-limit window:

1. Init query will see `has_codebase_map: true` — skip brownfield mapping offer (already done).
2. Skip the deep-questioning interactive loop; this INTENT.md is the equivalent of a PRD.
3. Suggested invocation: `/gsd-new-project --auto @.planning/INTENT.md` to skip questioning and run config → research → requirements → roadmap with auto-approval.
4. Configure GSD with: mode=YOLO, granularity=Coarse, parallelization=true, commit_docs=true, model_profile=balanced, research=yes, plan_check=yes, verifier=yes.
5. Domain research (Step 6) should focus on: temporal NDVI / Sentinel-2 cloud-masking practices; static-site design-system patterns for geospatial dashboards; composite agronomic indices (PHI / water status / yield outlook) — what's used in industry, what gotchas.
6. Roadmapper should produce 3–5 coarse phases tracking the three axes above. The composite-metric phase should declare unit-test deliverables (the gap flagged in `TESTING.md`).

## State checklist

- [x] git initialized
- [x] `.gitignore` covers Python venv + caches
- [x] Codebase map written + committed
- [ ] `.planning/config.json`
- [ ] `.planning/PROJECT.md`
- [ ] `.planning/research/{STACK,FEATURES,ARCHITECTURE,PITFALLS,SUMMARY}.md`
- [ ] `.planning/REQUIREMENTS.md`
- [ ] `.planning/ROADMAP.md`
- [ ] `.planning/STATE.md`
- [ ] `CLAUDE.md` (project guide)

## Why this paused

Anthropic API hit a parallel-tool-use rate limit during the codebase-mapper fan-out (4 sub-agents × 15–44 tool uses). Limit window resets 6:10pm IST 2026-05-10. Resume needs 4 more parallel sub-agents (researchers) plus 2 sequential (synthesizer, roadmapper) — must wait or run inline.
