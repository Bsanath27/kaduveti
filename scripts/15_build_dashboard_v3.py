#!/usr/bin/env python3
"""15_build_dashboard_v3.py — emit outputs/dashboard_v3.html (UI-01..08 unified shell).

Sibling of 15_build_dashboard_v2.py. Generates a single static HTML file with
hash routing, Tamil/English toggle, self-hosted fonts (linked via tokens.css),
diff banner, rule dictionary, and glossary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from config import FARM_LAT, FARM_LON, LANG_DEFAULT

ROOT = Path(__file__).parent.parent
PROCESSED = ROOT / "data" / "processed"
RULES_DIR = ROOT / "rules"
I18N_DIR = ROOT / "i18n"
OUT = ROOT / "outputs" / "dashboard_v3.html"


def load_json(path: Path, default=None):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return default if default is not None else {}
    return default if default is not None else {}


def load_yaml(path: Path, default=None):
    if path.exists():
        try:
            return yaml.safe_load(path.read_text())
        except Exception:
            return default if default is not None else {}
    return default if default is not None else {}


def collect_rules() -> list[dict]:
    """Flatten every rules/*.yaml into a single list; tag each rule with source_file."""
    out: list[dict] = []
    for p in sorted(RULES_DIR.glob("*.yaml")):
        data = load_yaml(p, {"rules": []})
        for rule in data.get("rules", []) or []:
            r = dict(rule)
            r["source_file"] = p.name
            out.append(r)
    # Sort priority desc, filename asc
    out.sort(key=lambda r: (-int(r.get("priority", 0)), r.get("source_file", "")))
    return out


def collect_runs(actions: list) -> list[dict]:
    """Extract the two most-recent fetched_at timestamps for the diff banner.

    actions is the list inside data/processed/actions.json. Each action may carry
    its own fetched_at field; we also peek at the file mtime as a fallback.
    """
    # Group action ids by fetched_at
    by_ts: dict[str, list] = {}
    for a in actions if isinstance(actions, list) else []:
        ts = a.get("fetched_at") or a.get("ts") or ""
        if not ts:
            continue
        by_ts.setdefault(ts, []).append(a.get("id") or a.get("rule_id") or "")
    runs = [{"fetched_at": ts, "action_ids": ids} for ts, ids in sorted(by_ts.items(), reverse=True)]
    return runs[:2]


def gather_state() -> dict:
    actions_data = load_json(PROCESSED / "actions.json", default=[])
    # actions.json may be a list or a dict with 'actions' key — normalise to list
    if isinstance(actions_data, dict):
        actions_list = actions_data.get("actions") or []
    else:
        actions_list = actions_data
    return {
        "farm_center": [FARM_LAT, FARM_LON],
        "lang_default": LANG_DEFAULT,
        "actions": actions_list,
        "runs": collect_runs(actions_list),
        "rules": collect_rules(),
        "glossary": load_yaml(ROOT / "glossary.yaml", {"terms": []}),
        "i18n": {
            "en": load_json(I18N_DIR / "en.json", {}),
            "ta": load_json(I18N_DIR / "ta.json", {}),
        },
    }


# Runtime JS with router, language toggle, and page renderers
RUNTIME_JS = r"""
function getLang() {
  var stored = localStorage.getItem('kaduveti_lang');
  if (stored === 'en' || stored === 'ta') return stored;
  return window.__LANG_DEFAULT__ || 'ta';
}

function setLang(lang) {
  localStorage.setItem('kaduveti_lang', lang);
  document.documentElement.lang = lang;
  document.body.dataset.lang = lang;
  applyI18n(lang);
  // Update toggle visual state
  document.querySelectorAll('.lang button[data-lang]').forEach(function (b) {
    if (b.dataset.lang === lang) b.classList.add('active');
    else b.classList.remove('active');
  });
}

function applyI18n(lang) {
  var dict = (window.__I18N__ && window.__I18N__[lang]) || {};
  function lookup(path) {
    return path.split('.').reduce(function (acc, k) { return acc && acc[k]; }, dict);
  }
  document.querySelectorAll('[data-i18n]').forEach(function (el) {
    var v = lookup(el.dataset.i18n);
    if (typeof v === 'string') el.textContent = v;
  });
}

document.querySelectorAll('.lang button[data-lang]').forEach(function (b) {
  b.addEventListener('click', function () { setLang(b.dataset.lang); });
});

// Hash router
var ROUTES = ['today', 'temporal', 'blocks', 'health', 'rules', 'glossary'];

function currentRoute() {
  var h = (location.hash || '#today').slice(1);
  // Match #blocks/<id> and #health/<metric>
  var base = h.split('/')[0];
  return ROUTES.indexOf(base) >= 0 ? base : 'today';
}

function router() {
  var r = currentRoute();
  document.querySelectorAll('.page').forEach(function (p) {
    p.classList.toggle('active', p.dataset.route === r);
  });
  document.querySelectorAll('nav#nav button[data-route]').forEach(function (b) {
    b.classList.toggle('active', b.dataset.route === r);
  });
  // Trigger per-route renderer
  var fn = window['render_' + r];
  if (typeof fn === 'function') fn(location.hash.slice(1));
}

window.addEventListener('hashchange', router);
document.querySelectorAll('nav#nav button[data-route]').forEach(function (b) {
  b.addEventListener('click', function () { location.hash = '#' + b.dataset.route; });
});

// Action cards (UI-07) — render on #today
function severityClass(sev) {
  if (sev === 'alert') return 'action-card--alert';
  if (sev === 'warn') return 'action-card--warn';
  if (sev === 'advice') return 'action-card--advice';
  return 'action-card--info';
}

function severityOrder(sev) {
  return { alert: 0, warn: 1, advice: 2, info: 3 }[sev] != null
    ? { alert: 0, warn: 1, advice: 2, info: 3 }[sev] : 4;
}

window.render_today = function () {
  var lang = getLang();
  var actions = (window.__STATE__ && window.__STATE__.actions) || [];
  var container = document.querySelector('.page[data-route="today"] .page-content');
  if (!container) return;
  if (!actions.length) {
    var dict = window.__I18N__[lang].empty.today_no_actions;
    container.innerHTML =
      '<div class="card"><h2 class="section-heading">' + dict.heading + '</h2><p>' + dict.body + '</p></div>';
    return;
  }
  // Sort by severity (alert first) then priority desc
  var sorted = actions.slice().sort(function (a, b) {
    var s = severityOrder(a.severity) - severityOrder(b.severity);
    if (s !== 0) return s;
    return (b.priority || 0) - (a.priority || 0);
  });
  container.innerHTML = sorted.map(function (a) {
    var narrative = (lang === 'ta' ? a.narrative_ta : a.narrative_en) || a.narrative_en || '';
    var action = (lang === 'ta' ? a.action_ta : a.action_en) || a.action_en || '';
    var sevLabel = window.__I18N__[lang].severity[a.severity] || a.severity;
    return (
      '<article class="action-card ' + severityClass(a.severity) + '">' +
      '  <div class="pill pill-' + (a.severity === 'alert' ? 'danger' : a.severity === 'warn' || a.severity === 'advice' ? 'warn' : 'ok') + '">' + sevLabel + '</div>' +
      '  <h3 class="section-heading">' + narrative + '</h3>' +
      '  <p>' + action + '</p>' +
      '</article>'
    );
  }).join('');
};

// Diff banner (UI-07)
function renderDiffBanner() {
  var lang = getLang();
  var banner = document.getElementById('diff-banner');
  if (!banner) return;
  var runs = (window.__STATE__ && window.__STATE__.runs) || [];
  if (runs.length < 2) { banner.hidden = true; return; }
  var latest = runs[0], prev = runs[1];
  if (latest.fetched_at === prev.fetched_at) { banner.hidden = true; return; }
  var latestSet = new Set(latest.action_ids || []);
  var prevSet = new Set(prev.action_ids || []);
  var newIds = [].slice.call(latestSet).filter(function (id) { return !prevSet.has(id); });
  var clearedIds = [].slice.call(prevSet).filter(function (id) { return !latestSet.has(id); });
  if (!newIds.length && !clearedIds.length) {
    banner.hidden = true;
    return;
  }
  banner.hidden = false;
  banner.classList.remove('diff-banner--new', 'diff-banner--cleared');
  var tmpl;
  if (newIds.length) {
    banner.classList.add('diff-banner--new');
    tmpl = window.__I18N__[lang].diff.new
      .replace('{count}', newIds.length).replace('{date}', prev.fetched_at);
  } else {
    banner.classList.add('diff-banner--cleared');
    tmpl = window.__I18N__[lang].diff.cleared
      .replace('{count}', clearedIds.length).replace('{date}', prev.fetched_at);
  }
  banner.textContent = tmpl;
}

// Rule dictionary (UI-08) — render on #rules
function severityBadgeClass(sev) {
  if (sev === 'alert') return 'badge-alert';
  if (sev === 'warn') return 'badge-warn';
  if (sev === 'advice') return 'badge-advice';
  return 'badge-info';
}

window.render_rules = function () {
  var lang = getLang();
  var rules = window.__RULES__ || [];
  var container = document.querySelector('.page[data-route="rules"] .page-content');
  if (!container) return;
  if (!rules.length) {
    var dict = window.__I18N__[lang].empty.rules_no_yaml;
    container.innerHTML =
      '<div class="card"><h2 class="section-heading">' + dict.heading + '</h2><p>' + dict.body + '</p></div>';
    return;
  }
  var sevLabels = window.__I18N__[lang].severity || {};
  container.innerHTML = '<div class="card">' + rules.map(function (r) {
    var narrative = (lang === 'ta' ? r.narrative_ta : r.narrative_en) || r.narrative_en || '';
    var action = (lang === 'ta' ? r.action_ta : r.action_en) || r.action_en || '';
    var ev = (r.evidence || []).map(function (e) { return '<code>' + e + '</code>'; }).join(', ');
    return (
      '<div class="rule-item">' +
      '  <div><span class="' + severityBadgeClass(r.severity) + '">' + (sevLabels[r.severity] || r.severity) + '</span>' +
      '    <strong>' + (r.id || '') + '</strong>' +
      '    <span class="freshness">' + (r.source_file || '') + '#' + (r.id || '') + '</span></div>' +
      '  <div>' + narrative + '</div>' +
      '  <div><em>→</em> ' + action + '</div>' +
      '  <div class="freshness">Evidence: ' + ev + '</div>' +
      '</div>'
    );
  }).join('') + '</div>';
};

// Glossary (UI-06 rendering) — render on #glossary
window.render_glossary = function () {
  var lang = getLang();
  var terms = (window.__GLOSSARY__ && window.__GLOSSARY__.terms) || [];
  var container = document.querySelector('.page[data-route="glossary"] .page-content');
  if (!container) return;
  container.innerHTML = '<div class="card">' + terms.map(function (t) {
    var def = lang === 'ta' ? t.definition_ta : t.definition_en;
    return (
      '<div class="glossary-entry">' +
      '  <h3 class="section-heading"><bdi>' + (t.tamil || '') + '</bdi> · <span class="label">' + (t.phonetic || '') + '</span></h3>' +
      '  <p><strong>' + (t.english || '') + '</strong> — ' + (def || '') + '</p>' +
      '  <p class="freshness">' + (t.source_rule || '') + '</p>' +
      '</div>'
    );
  }).join('') + '</div>';
};

// Drill-down placeholder (UI-01 Phase 2 scope) — #health/<metric> route
window.render_health = function (hash) {
  var lang = getLang();
  var metric = hash.split('/')[1] || '';
  var container = document.querySelector('.page[data-route="health"] .page-content');
  if (!container) return;
  container.innerHTML =
    '<div class="card">' +
    '  <h2 class="section-heading">' + (window.__I18N__[lang].pages.health.title) + ' — ' + metric + '</h2>' +
    '  <p>' + window.__I18N__[lang].pages.health.subtitle + '</p>' +
    '  <p class="freshness">Phase 3 will populate the input table, baselines, and the rules that fired.</p>' +
    '</div>';
};

// Temporal + blocks placeholders (content lands in Phase 3 + Phase 1)
window.render_temporal = function () {
  var lang = getLang();
  var container = document.querySelector('.page[data-route="temporal"] .page-content');
  if (!container) return;
  var dict = window.__I18N__[lang].empty.temporal_no_trajectory;
  container.innerHTML = '<div class="card"><h2 class="section-heading">' + dict.heading + '</h2><p>' + dict.body + '</p></div>';
};

window.render_blocks = function () {
  var container = document.querySelector('.page[data-route="blocks"] .page-content');
  if (!container) return;
  container.innerHTML = '<div class="card"><p>Block detail (Phase 3 content).</p></div>';
};

// Map ↔ Chart custom event bridge (UI-01 cross-highlight stub)
document.addEventListener('kaduveti:block-hover', function (e) {
  // Forward to any registered handlers (no-op in Phase 2)
});

// Boot sequence
document.addEventListener('DOMContentLoaded', function () {
  setLang(getLang());            // applies i18n + active class
  renderDiffBanner();
  if (!location.hash) location.hash = '#today';
  else router();
});
"""


def render(state: dict) -> str:
    """Render the full HTML document with embedded state."""
    state_json = json.dumps(state, ensure_ascii=False, default=str)

    return f"""<!DOCTYPE html>
<html lang="ta">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Kaduveti Farm — Dashboard</title>
  <link rel="stylesheet" href="../assets/css/tokens.css">
  <link rel="stylesheet" href="../assets/css/components.css">
  <link rel="stylesheet" href="../assets/css/print.css" media="print">
</head>
<body data-lang="ta">
  <header class="topbar">
    <span class="brand-mark">K</span>
    <span style="font-weight: 600;">Kaduveti Farm</span>
    <div style="flex: 1;"></div>
    <div class="lang">
      <button data-lang="ta">தமிழ்</button>
      <button data-lang="en">English</button>
    </div>
  </header>

  <nav id="nav">
    <button data-route="today" data-i18n="nav.today">Today</button>
    <button data-route="temporal" data-i18n="nav.temporal">Temporal</button>
    <button data-route="blocks" data-i18n="nav.blocks">Blocks</button>
    <button data-route="health" data-i18n="nav.health">Health</button>
    <button data-route="rules" data-i18n="nav.rules">Rules</button>
    <button data-route="glossary" data-i18n="nav.glossary">Glossary</button>
  </nav>

  <div class="diff-banner" id="diff-banner" hidden></div>

  <main>
    <section class="page" data-route="today">
      <h1 class="page-title" data-i18n="pages.today.title">Your farm today</h1>
      <p class="label" data-i18n="pages.today.subtitle">Live conditions and recommended actions</p>
      <div class="page-content"></div>
    </section>

    <section class="page" data-route="temporal">
      <h1 class="page-title" data-i18n="pages.temporal.title">Temporal</h1>
      <p class="label" data-i18n="pages.temporal.subtitle">Temporal data</p>
      <div class="page-content"></div>
    </section>

    <section class="page" data-route="blocks">
      <h1 class="page-title" data-i18n="pages.blocks.title">Blocks</h1>
      <p class="label" data-i18n="pages.blocks.subtitle">Block details</p>
      <div class="page-content"></div>
    </section>

    <section class="page" data-route="health">
      <h1 class="page-title" data-i18n="pages.health.title">Health</h1>
      <p class="label" data-i18n="pages.health.subtitle">Farm health metrics</p>
      <div class="page-content"></div>
    </section>

    <section class="page" data-route="rules">
      <h1 class="page-title" data-i18n="pages.rules.title">Rules</h1>
      <p class="label" data-i18n="pages.rules.subtitle">Rule dictionary</p>
      <div class="page-content"></div>
    </section>

    <section class="page" data-route="glossary">
      <h1 class="page-title" data-i18n="pages.glossary.title">Glossary</h1>
      <p class="label" data-i18n="pages.glossary.subtitle">Term definitions</p>
      <div class="page-content"></div>
    </section>
  </main>

  <script id="kaduveti-state" type="application/json">{state_json}</script>
  <script>
    (function () {{
      var raw = document.getElementById('kaduveti-state').textContent;
      var s = JSON.parse(raw);
      window.__STATE__   = {{ actions: s.actions, runs: s.runs, farm_center: s.farm_center }};
      window.__I18N__    = s.i18n;
      window.__GLOSSARY__= s.glossary;
      window.__RULES__   = s.rules;
      window.__LANG_DEFAULT__ = s.lang_default || 'ta';
    }})();
  </script>
  <script>{RUNTIME_JS}</script>
</body>
</html>
"""


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    state = gather_state()
    html = render(state)
    OUT.write_text(html, encoding="utf-8")
    print(f"✓ wrote {OUT.relative_to(ROOT)}  ({len(html)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
