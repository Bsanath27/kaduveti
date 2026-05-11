"""
UI-01..08: Build unified static-HTML dashboard shell (v3).

Collapses outputs/index.html (showcase) + outputs/dashboard.html (live) into
one hash-routed shell. Reads pre-built state from data/processed/*.json and
inlines it as window.__STATE__ so file:// works without fetch().

Routes: #today | #temporal | #blocks/<id> | #health/<metric>
"""

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUTPUTS = ROOT / "outputs"
PROCESSED = ROOT / "data" / "processed"


def load_state() -> dict:
    """Load all pre-built state from data/processed/ into a single dict."""
    state: dict = {"generated_at": datetime.now().isoformat()}

    for key, fname in [
        ("env_profile", "env_profile.json"),
        ("ndvi_stats", "ndvi_stats.json"),
        ("composite_metrics", "composite_metrics.json"),
    ]:
        fpath = PROCESSED / fname
        if not fpath.exists():
            # Also check outputs/ (legacy location)
            fpath = OUTPUTS / fname
        if fpath.exists():
            state[key] = json.loads(fpath.read_text())

    # Trajectories (TEMPO-07)
    scenes_dir = PROCESSED / "scenes"
    if scenes_dir.exists():
        scenes = []
        for f in sorted(scenes_dir.glob("*.json")):
            scenes.append(json.loads(f.read_text()))
        state["scenes"] = scenes

    return state


def build() -> None:
    state = load_state()

    # Load i18n bundles
    i18n_dir = ROOT / "i18n"
    i18n: dict = {}
    for lang_file in i18n_dir.glob("*.json"):
        lang = lang_file.stem
        i18n[lang] = json.loads(lang_file.read_text())

    state_json = json.dumps(state, indent=None, separators=(",", ":"))
    i18n_json = json.dumps(i18n, indent=None, separators=(",", ":"))

    html = f"""<!doctype html>
<html lang="ta" data-lang="ta">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Kaduveti Farm — Dashboard</title>

<!-- Self-hosted fonts (UI-05): no CDN dependency, works offline -->
<style>
@font-face {{
  font-family: "IBM Plex Sans";
  font-style: normal;
  font-weight: 400;
  font-display: block;
  src: url("../assets/fonts/IBMPlexSans-Regular.woff2") format("woff2");
}}
@font-face {{
  font-family: "Noto Sans Tamil";
  font-style: normal;
  font-weight: 400;
  font-display: block;
  /* Full un-subsetted WOFF2 — preserves dlng/slng OT metadata for Tamil cluster shaping */
  unicode-range: U+0B80-U+0BFF, U+200C-U+200D, U+25CC, U+0020-U+007E;
  src: url("../assets/fonts/NotoSansTamil-Regular.woff2") format("woff2");
}}
</style>

<!-- Design system tokens (UI-02): shared with health-card PDF template -->
<link rel="stylesheet" href="../assets/css/tokens.css" />

<style>
/* Base reset */
*, *::before, *::after {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: var(--sans);
  color: var(--ink);
  background: var(--bg);
  line-height: 1.5;
}}

/* ── Header ─────────────────────────────────────────────────────── */
.topbar {{
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; gap: var(--space-4);
  padding: var(--space-3) var(--space-6);
  background: var(--paper);
  border-bottom: 1px solid var(--line);
}}
.brand {{
  font-weight: 700; font-size: 18px; letter-spacing: -0.02em;
  flex: 1;
}}
.lang-toggle {{
  display: flex; gap: var(--space-2);
}}
.lang-btn {{
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line); border-radius: var(--radius-sm);
  background: transparent; cursor: pointer; font-size: 13px;
  color: var(--muted); transition: all var(--transition-fast);
}}
.lang-btn.active, .lang-btn:hover {{
  background: var(--accent); color: var(--paper); border-color: var(--accent);
}}

/* ── Navigation tabs ─────────────────────────────────────────────── */
.nav-tabs {{
  display: flex; gap: 0;
  border-bottom: 1px solid var(--line);
  background: var(--paper);
  padding: 0 var(--space-6);
  overflow-x: auto;
}}
.nav-tab {{
  padding: var(--space-3) var(--space-4);
  text-decoration: none; color: var(--muted);
  border-bottom: 2px solid transparent;
  white-space: nowrap; font-size: 14px;
  transition: all var(--transition-fast);
}}
.nav-tab:hover, .nav-tab.active {{
  color: var(--accent); border-bottom-color: var(--accent);
}}

/* ── Content panels ──────────────────────────────────────────────── */
.panel {{ display: none; padding: var(--space-6); max-width: 1200px; margin: 0 auto; }}
.panel.active {{ display: block; }}

/* ── Cards ───────────────────────────────────────────────────────── */
.card {{
  background: var(--paper); border: 1px solid var(--line);
  border-radius: var(--radius-md); padding: var(--space-4);
  box-shadow: var(--shadow-sm); margin-bottom: var(--space-4);
}}
.card-title {{ font-weight: 600; margin-bottom: var(--space-2); }}

/* ── Action cards (UI-07) ────────────────────────────────────────── */
.action-cards {{ display: grid; gap: var(--space-3); }}
.action-card {{
  background: var(--paper); border-left: 4px solid var(--warn);
  border-radius: var(--radius-sm); padding: var(--space-3) var(--space-4);
  box-shadow: var(--shadow-sm);
}}
.action-card.high {{ border-left-color: var(--danger); }}
.action-card.low  {{ border-left-color: var(--ok); }}

/* ── Status badges ───────────────────────────────────────────────── */
.badge {{
  display: inline-block; font-size: 11px; font-weight: 600;
  padding: 2px 8px; border-radius: 99px; text-transform: uppercase;
  letter-spacing: 0.05em;
}}
.badge-ok     {{ background: color-mix(in srgb, var(--ok) 15%, transparent);     color: var(--ok); }}
.badge-warn   {{ background: color-mix(in srgb, var(--warn) 15%, transparent);   color: var(--warn); }}
.badge-danger {{ background: color-mix(in srgb, var(--danger) 15%, transparent); color: var(--danger); }}

/* ── Mobile responsive (UI-04) ───────────────────────────────────── */
@media (max-width: 640px) {{
  .topbar {{ padding: var(--space-2) var(--space-3); }}
  .panel  {{ padding: var(--space-3); }}
  .brand  {{ font-size: 16px; }}
}}
</style>
</head>

<body>

<!-- ── Header ─────────────────────────────────────────────────────── -->
<header>
  <div class="topbar">
    <div class="brand" data-i18n="brand.name">Kaduveti Farm</div>
    <div class="lang-toggle" role="group" aria-label="Language toggle">
      <button class="lang-btn" data-lang-switch="ta" aria-pressed="true">தமிழ்</button>
      <button class="lang-btn" data-lang-switch="en" aria-pressed="false">EN</button>
    </div>
  </div>

  <!-- Hash-route navigation (UI-01) -->
  <nav class="nav-tabs" role="tablist">
    <a href="#today"    class="nav-tab" role="tab" data-i18n="nav.today">Today</a>
    <a href="#temporal" class="nav-tab" role="tab" data-i18n="nav.temporal">Trends</a>
    <a href="#blocks"   class="nav-tab" role="tab" data-i18n="nav.blocks">Blocks</a>
    <a href="#health"   class="nav-tab" role="tab" data-i18n="nav.health">Health</a>
  </nav>
</header>

<!-- ── Panels ─────────────────────────────────────────────────────── -->

<main>

  <!-- #today — action cards + current metrics (UI-07) -->
  <section id="today" class="panel">
    <h2 data-i18n="today.title">Today's Overview</h2>
    <div class="action-cards" id="action-cards-container">
      <!-- Populated by JS from window.__STATE__.env_profile -->
      <div class="card">
        <div class="card-title" data-i18n="today.loading">Loading...</div>
      </div>
    </div>
  </section>

  <!-- #temporal — NDVI/NDWI trajectories -->
  <section id="temporal" class="panel">
    <h2 data-i18n="temporal.title">Vegetation Trends</h2>
    <div class="card" id="temporal-chart-container">
      <div class="card-title" data-i18n="temporal.chart_label">NDVI Time Series</div>
      <canvas id="temporal-chart" style="max-height:320px"></canvas>
    </div>
    <p class="muted" data-i18n="temporal.smoothing_note">
      Solid line: Savitzky-Golay smoothed. Dots: raw observations. Rule engine uses raw only.
    </p>
  </section>

  <!-- #blocks — per-block details -->
  <section id="blocks" class="panel">
    <h2 data-i18n="blocks.title">Block Details</h2>
    <div id="blocks-container"></div>
  </section>

  <!-- #health — composite metric drill-down (METRIC-05) -->
  <section id="health" class="panel">
    <h2 data-i18n="health.title">Farm Health Scores</h2>
    <div id="health-scores-container"></div>
  </section>

</main>

<!-- ── State (inlined to work on file://) ─────────────────────────── -->
<script>window.__STATE__ = {state_json};</script>
<script>window.__I18N__ = {i18n_json};</script>

<!-- ── Runtime JS ─────────────────────────────────────────────────── -->
<script>
// i18n runtime toggle (UI-03)
(function() {{
  const STORAGE_KEY = 'kaduveti_lang';
  const DEFAULT_LANG = 'ta';

  function getLang() {{
    return localStorage.getItem(STORAGE_KEY) || DEFAULT_LANG;
  }}

  function applyLang(lang) {{
    const translations = window.__I18N__[lang] || {{}};
    document.documentElement.lang = lang;

    // Flat key lookup (supports nested keys via dot notation)
    function get(obj, keyPath) {{
      return keyPath.split('.').reduce((o, k) => (o && o[k] !== undefined ? o[k] : null), obj);
    }}

    document.querySelectorAll('[data-i18n]').forEach(el => {{
      const key = el.getAttribute('data-i18n');
      const value = get(translations, key);
      if (value) el.textContent = value;
    }});

    // Update toggle button states
    document.querySelectorAll('[data-lang-switch]').forEach(btn => {{
      btn.classList.toggle('active', btn.getAttribute('data-lang-switch') === lang);
      btn.setAttribute('aria-pressed', btn.getAttribute('data-lang-switch') === lang);
    }});

    localStorage.setItem(STORAGE_KEY, lang);
  }}

  // Wire up toggle buttons
  document.querySelectorAll('[data-lang-switch]').forEach(btn => {{
    btn.addEventListener('click', () => applyLang(btn.getAttribute('data-lang-switch')));
  }});

  // Hash-route router (UI-01)
  function route() {{
    const hash = location.hash.split('/')[0] || '#today';
    document.querySelectorAll('.panel').forEach(p => {{
      p.classList.toggle('active', '#' + p.id === hash);
    }});
    document.querySelectorAll('.nav-tab').forEach(a => {{
      a.classList.toggle('active', a.getAttribute('href').split('/')[0] === hash);
    }});
  }}

  window.addEventListener('hashchange', route);

  // Populate action cards from state
  function renderActionCards() {{
    const container = document.getElementById('action-cards-container');
    if (!container) return;
    const profile = (window.__STATE__ || {{}}).env_profile;
    if (!profile) return;

    const weather = (profile.data || {{}}).current_weather || {{}};
    const cards = [
      {{
        severity: 'low',
        title_key: 'today.weather',
        detail: `${{weather.temperature_2m || '--'}}°C, RH ${{weather.relative_humidity_2m || '--'}}%`
      }}
    ];

    container.innerHTML = cards.map(c => `
      <div class="action-card ${{c.severity}}">
        <div class="card-title" data-i18n="${{c.title_key}}">${{c.title_key}}</div>
        <p>${{c.detail}}</p>
      </div>
    `).join('');
  }}

  // Init
  document.addEventListener('DOMContentLoaded', () => {{
    applyLang(getLang());
    route();
    renderActionCards();
  }});
}})();

// Lazy-load Chart.js only on #temporal tab (PERF-02)
let chartLoaded = false;
window.addEventListener('hashchange', () => {{
  if (location.hash === '#temporal' && !chartLoaded) {{
    chartLoaded = true;
    import('https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js')
      .catch(() => console.warn('chart.js unavailable — offline mode'));
  }}
}});

// Register service worker for offline tile cache (PERF-02)
if ('serviceWorker' in navigator) {{
  navigator.serviceWorker.register('../assets/js/sw.js')
    .catch(() => {{}});  // silent fail on file://
}}
</script>

</body>
</html>
"""

    out = OUTPUTS / "dashboard_v3.html"
    out.write_text(html, encoding="utf-8")
    print(f"✓ Built unified shell: {out} ({len(html):,} chars)")


if __name__ == "__main__":
    build()
