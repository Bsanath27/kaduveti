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


# Placeholder for runtime JS — filled in by task 2
RUNTIME_JS = ""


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
