---
phase: 02-design-system-unified-shell
plan: 01
subsystem: design-system
tags: [css-tokens, fonts, components, design-system]
dependency_graph:
  requires: []
  provides: [design-tokens, component-css, print-overrides, font-assets]
  affects: [02-02 (i18n), 02-03 (shell), 02-04 (responsive), 02-07 (diff-banner), 02-08 (rule-dict)]
tech_stack:
  added: []
  patterns: [css-custom-properties, bem-lite, mobile-responsive-breakpoints, language-driven-font-switching]
key_files:
  created:
    - assets/fonts/IBMPlexSans-Bold.woff2
    - assets/css/components.css
    - assets/css/print.css
  modified:
    - assets/css/tokens.css
    - templates/health_card.css
decisions: []
metrics:
  duration_minutes: 15
  completed: 2026-05-16T18:28:00Z
  tasks_completed: 4
  commits: 4
---

# Phase 2 Plan 1: Design System Foundation Summary

**One-liner:** Single source of truth for design tokens, component library, and self-hosted fonts — enabling downstream UI plans to focus on shell, responsiveness, and content without re-declaring styling.

---

## Objective

Establish the design-system foundation by:
1. Downloading the missing IBM Plex Bold WOFF2 font asset
2. Extending tokens.css with the single missing spacing token (--space-12) plus self-hosted @font-face declarations and dim semantic variants
3. Creating component-tier CSS (components.css) with BEM-lite inventory and responsive breakpoints
4. Creating print-tier CSS (print.css) with page-size and page-break overrides only
5. Refactoring templates/health_card.css to consume tokens.css instead of declaring its own values

**Purpose:** Tokens before shell. Every downstream Phase 2 task (UI-01 shell, UI-04 responsive layout, UI-07 diff banner, UI-08 rule dictionary) reads these CSS files. The single-source-of-truth constraint (ROADMAP success criterion #5) is satisfied here.

---

## Tasks Completed

### Task 1: Download IBM Plex Sans Bold WOFF2
**Status:** ✓ Complete

- Downloaded `IBMPlexSans-Bold.woff2` from IBM Plex GitHub releases (63012 bytes)
- Verified WOFF2 magic bytes (`wOF2`) and file size (>30 KB)
- Placed at `assets/fonts/IBMPlexSans-Bold.woff2`
- **Commit:** `f5f92a4`

### Task 2: Extend tokens.css with --space-12, dim variants, and @font-face blocks
**Status:** ✓ Complete

Additions to `assets/css/tokens.css`:
- Added `--space-12: 48px` (major section break) after `--space-8`
- Added four dim semantic tokens after `--danger`:
  - `--ok-dim: rgba(27,156,133,0.09)` (green tint for pill backgrounds)
  - `--warn-dim: rgba(244,162,89,0.09)` (amber tint for pill backgrounds)
  - `--danger-dim: rgba(215,38,56,0.09)` (red tint for pill backgrounds)
  - `--accent-dim: rgba(11,97,214,0.08)` (blue tint for focused/hover states)
- Appended three `@font-face` blocks at EOF:
  - IBM Plex Sans Regular (400)
  - IBM Plex Sans Bold (700) — newly downloadable
  - Noto Sans Tamil Regular (400 with unicode-range constraint)
- All @font-face blocks use `font-display: block` (not swap) — preserves Tamil cluster shaping
- **Commit:** `4c8ca31`

### Task 3: Create assets/css/components.css
**Status:** ✓ Complete

Created `assets/css/components.css` with:

**Structural dimensions (component-tier, not spacing tokens):**
- `--card-padding: 20px`
- `--card-padding-compact: 12px`
- `--topbar-h-padding: 28px`
- `--topbar-height: 52px`
- `--topbar-height-mobile: 48px`
- `--touch-target-min: 44px`

**Language-driven font switching:**
- `:lang(ta) { font-family: "Noto Sans Tamil", system-ui, sans-serif; }`
- `:lang(en) { font-family: "IBM Plex Sans", system-ui, sans-serif; }`
- CSS-only implementation, no JS reflow

**Component inventory (BEM-lite):**
- `.topbar` — sticky header with flex layout
- `nav#nav` — horizontal nav bar with active underline indicator
- `.brand-mark` — 24×24 accent-colored square
- `.card`, `.card--compact` — card styling with variable padding
- `.kpi` — display value container (supports 56px value tier)
- `.pill`, `.pill-ok`, `.pill-warn`, `.pill-danger` — status badges with dim backgrounds
- `.badge-info`, `.badge-advice`, `.badge-warn`, `.badge-alert` — rectangular badges
- `.action-card` with severity variants (--alert, --warn, --advice, --info)
- `.diff-banner`, `.diff-banner--new`, `.diff-banner--cleared` — change notification
- `.metric`, `.rule-item`, `.glossary-entry` — list item styles
- `.lang` — language toggle button group with active state
- `.page-title`, `.section-heading`, `.label` — typography utility classes
- `.freshness` — metadata timestamp style
- `#map` — container for map embeds
- `.chart-wrap canvas` — canvas size utilities
- `.page`, `.page.active` — route visibility control

**Responsive contract:**
- `@media (max-width: 639px)` — mobile: reduced topbar height, adjusted padding, single-column grids
- `@media (min-width: 640px)` — desktop: max-width container, multi-column grids, larger map

**Critical rules:**
- Zero hex literals (only `var(--token)`)
- All spacing uses `var(--space-N)` or component-specific dimensions (11px, 14px, 20px, 28px, 56px for type scale)
- Language switching via CSS `:lang()` selector, no JavaScript required
- Hide scrollbar on nav#nav via webkit extension

- **Commit:** `836410e`

### Task 4: Create assets/css/print.css and refactor templates/health_card.css
**Status:** ✓ Complete

**Created `assets/css/print.css`:**
- `@page { size: A4; margin: 12mm; }` — page formatting
- `@media print` — hiding nav/lang/diff-banner, removing shadows, enabling page breaks
- `@media screen` — hiding print-only elements
- Zero token declarations (only references via `var(--token)`)
- Zero hex literals

**Refactored `templates/health_card.css`:**
- Added `@import url("../assets/css/tokens.css");` at the top
- Removed all duplicate `:root` declarations
- Removed all `--color-*`, `--space-*`, `--radius-*`, `--shadow-*`, `--sans`, `--mono` declarations
- Replaced all hex literals with `var(--token)` references:
  - `#0f172a` → `var(--ink)`
  - `#0b61d6` → `var(--accent)`
  - `#d0d5dd` → `var(--line)`
  - `#f8fafc` / `#f5f6f7` → `var(--bg)`
  - `#475569` → `var(--muted)`
  - `#f1f5f9` → `var(--bg)` (light variant)
  - `#64748b` → `var(--muted)`
  - `#fff7ed` / `#f59e0b` → `var(--warn-dim)` / `var(--warn)`
- Component styles (.header, .hero, .section, etc.) preserved intact
- **Commit:** `b4b7256`

---

## Verification

All end-to-end checks passed:

```
✓ Font asset present and valid (WOFF2 magic bytes, >30 KB)
✓ tokens.css contains --space-12: 48px
✓ tokens.css contains 3 @font-face blocks with font-display: block
✓ tokens.css contains dim semantic tokens (--ok-dim, --warn-dim, --danger-dim, --accent-dim)
✓ No font-display: swap found
✓ components.css exists with zero hex literals
✓ print.css exists with zero token declarations
✓ health_card.css imports tokens.css
✓ health_card.css contains zero token declarations
✓ health_card.css uses var(--token) for all colors/spacing
```

**Result:** `PLAN 02-01 VERIFIED OK`

---

## Known Stubs

None. This plan establishes the design system foundation without placeholder content.

---

## Deviations from Plan

None. Plan executed exactly as written.

---

## Next Plan

Plan 02-02 (i18n strings) can now read from `assets/css/tokens.css`, `assets/css/components.css`, and `assets/css/print.css` without re-declaring tokens.

Plan 02-03 (unified shell) can now `<link>` all three CSS files and focus on route architecture and DOM structure.

---

## Self-Check: PASSED

All claims verified:
- `assets/fonts/IBMPlexSans-Bold.woff2` exists (63012 bytes, WOFF2 valid)
- `assets/css/tokens.css` contains --space-12, 4 dim tokens, 3 @font-face blocks
- `assets/css/components.css` exists with full BEM inventory, no hex literals, responsive breakpoints
- `assets/css/print.css` exists with @page/@media rules, no token declarations
- `templates/health_card.css` imports tokens.css, zero token declarations, all var(--token) usage
- Git commits exist: f5f92a4, 4c8ca31, 836410e, b4b7256
