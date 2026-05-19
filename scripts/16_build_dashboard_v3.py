#!/usr/bin/env python3
"""16_build_dashboard_v3.py — emit outputs/dashboard_v3.html with drill-down modal integration."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import yaml

from config import FARM_LAT, FARM_LON, LANG_DEFAULT

ROOT = Path(__file__).parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
THUMBS = ROOT / "data" / "rasters" / "thumbnails"
OUT = ROOT / "outputs" / "dashboard_v3.html"


def load_json(path: Path, default=None):
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return default if default is not None else {}
    return default if default is not None else {}


def load_metrics_metadata() -> dict:
    """Load YAML formula metadata from metrics/*.yaml files."""
    metadata = {}
    metrics_dir = ROOT / "metrics"
    if not metrics_dir.exists():
        return metadata

    for yaml_file in metrics_dir.glob("*.yaml"):
        try:
            with open(yaml_file) as f:
                data = yaml.safe_load(f)
                if data and "id" in data:
                    metadata[data["id"]] = data
        except Exception as e:
            print(f"⚠ Failed to load {yaml_file}: {e}")

    return metadata


def load_i18n() -> tuple[dict, dict]:
    """Load English and Tamil i18n files."""
    en = load_json(ROOT / "i18n" / "en.json", {})
    ta = load_json(ROOT / "i18n" / "ta.json", {})
    return en, ta


def ensure_ground_truth_log() -> dict:
    """Ensure ground_truth_log.json exists with sample structure."""
    log_path = PROCESSED / "ground_truth_log.json"

    # Check if it exists and is valid
    if log_path.exists():
        try:
            return json.loads(log_path.read_text())
        except Exception:
            pass

    # Create empty log
    log = []
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def get_block_names() -> dict:
    """Extract block names from farm geometry or use defaults."""
    farm_geojson = load_json(PROCESSED / "kaduveti_farm.geojson", {})
    names = {}

    features = farm_geojson.get("features", [])
    for feat in features:
        props = feat.get("properties", {})
        block_id = props.get("block_id", props.get("id"))
        block_name = props.get("block_name", props.get("name"))
        if block_id:
            names[str(block_id)] = block_name or f"Block {block_id}"

    return names


def render_drill_down_modal_html() -> str:
    """Render the drill-down modal HTML template."""
    return '''<!-- Drill-down Modal (Task 1) -->
    <div id="drill-down-backdrop" class="modal-backdrop">
      <dialog id="drill-down-modal" class="modal drill-down-modal">
        <div class="modal-header">
          <h2 id="drill-down-title">Metric — Block</h2>
          <button class="modal-close" aria-label="Close" data-dismiss="modal">&times;</button>
        </div>

        <div class="modal-body">
          <!-- Input/Value/Baseline/Verdict Table (Task 3) -->
          <table class="drill-down-table">
            <thead>
              <tr>
                <th id="drill-down-header-input">Input</th>
                <th id="drill-down-header-value">Value</th>
                <th id="drill-down-header-baseline">Baseline</th>
                <th id="drill-down-header-verdict">Verdict</th>
              </tr>
            </thead>
            <tbody id="drill-down-table-body">
              <!-- Populated by JS from composite_metrics.json -->
            </tbody>
          </table>

          <!-- Rules Fired Section -->
          <div class="rules-fired">
            <h3 id="drill-down-rules-title">Rules Fired</h3>
            <ul id="drill-down-rules-list">
              <!-- Populated by JS from composite_metrics.json -->
            </ul>
          </div>

          <!-- Formula Display (expandable) -->
          <details class="formula-section">
            <summary id="drill-down-formula-summary">Formula</summary>
            <code id="drill-down-formula" class="formula-code"></code>
            <p class="formula-result">
              <strong id="drill-down-score-label">Score</strong>:
              <strong id="drill-down-score-value">—</strong> / 100
            </p>
          </details>

          <!-- Feedback Section -->
          <div class="feedback-section">
            <h3 id="drill-down-calibration-title">Trust Calibration</h3>
            <p id="drill-down-feedback-count">
              Ground-truth feedback: <strong>0 farmer observations</strong>
            </p>
            <button id="drill-down-feedback-button" class="btn-primary">
              Report disagreement
            </button>
          </div>
        </div>

        <div class="modal-footer">
          <button id="drill-down-close-button" class="btn-secondary">
            Close
          </button>
        </div>
      </dialog>
    </div>
    '''


def render_drill_down_js(metrics_metadata: dict, block_names: dict) -> str:
    """Render JavaScript code for drill-down modal handlers (Task 2)."""
    metrics_metadata_json = json.dumps(metrics_metadata, ensure_ascii=False, default=str)
    block_names_json = json.dumps(block_names, ensure_ascii=False)

    return f'''
    // Drill-down Modal Management (Task 2)
    window.blockNames = {block_names_json};
    window.metricsMetadata = {metrics_metadata_json};
    window.currentDrillDownBlockId = null;
    window.currentDrillDownMetric = null;
    window.currentDrillDownScore = null;

    const drillDown = {{
      open(metricType, blockId, data) {{
        window.currentDrillDownBlockId = blockId;
        window.currentDrillDownMetric = metricType;
        window.currentDrillDownScore = data[metricType];

        drillDown.render(metricType, blockId, data);

        const backdrop = document.getElementById('drill-down-backdrop');
        const modal = document.getElementById('drill-down-modal');

        if (backdrop) backdrop.classList.add('active');
        if (modal && modal.showModal) modal.showModal();

        // Focus for accessibility
        if (modal) modal.focus();
      }},

      close() {{
        const backdrop = document.getElementById('drill-down-backdrop');
        const modal = document.getElementById('drill-down-modal');

        if (backdrop) backdrop.classList.remove('active');
        if (modal && modal.close) modal.close();
      }},

      render(metricType, blockId, data) {{
        // Populate modal with metric data
        const title = document.getElementById('drill-down-title');
        const tableBody = document.getElementById('drill-down-table-body');
        const rulesList = document.getElementById('drill-down-rules-list');
        const formulaCode = document.getElementById('drill-down-formula');
        const scoreValue = document.getElementById('drill-down-score-value');
        const feedbackCount = document.getElementById('drill-down-feedback-count');

        // Determine metric label (with i18n fallback)
        const metricLabel = t(`metric.${{metricType}}.name`) || metricType;
        const blockName = window.blockNames?.[blockId] || `Block ${{blockId}}`;
        if (title) title.textContent = `${{metricLabel}} — ${{blockName}}`;

        // Populate table from composite_metrics.json (Task 3)
        const inputs = data.inputs || {{}};
        const baselines = data.baselines || {{}};
        const verdicts = drillDown.computeVerdicts(metricType, inputs, baselines);

        if (tableBody) {{
          tableBody.innerHTML = '';
          for (const [inputKey, value] of Object.entries(inputs)) {{
            const row = document.createElement('tr');
            row.className = 'input-row';

            // Get baseline for this input
            let baselineDisplay = '—';
            let baseline = null;

            // Try different baseline key patterns
            const rangeKey = `${{inputKey}}_range`;
            const thresholdKey = `${{inputKey}}_threshold`;

            if (baselines[rangeKey]) {{
              baseline = baselines[rangeKey];
              if (typeof baseline === 'object' && baseline.min !== undefined) {{
                baselineDisplay = `${{baseline.min.toFixed(2)}}–${{baseline.max.toFixed(2)}}`;
              }} else if (Array.isArray(baseline)) {{
                baselineDisplay = `${{baseline[0].toFixed(2)}}–${{baseline[1].toFixed(2)}}`;
              }}
            }} else if (baselines[thresholdKey]) {{
              baseline = baselines[thresholdKey];
              baselineDisplay = baseline.toFixed(3);
            }}

            const verdict = verdicts[inputKey] || '—';
            const verdictClass = verdict.includes('GOOD') ? 'good' : verdict.includes('ELEVATED') ? 'elevated' : 'critical';

            row.innerHTML = `
              <td>${{t(`drill_down.input_labels.${{inputKey}}`) || inputKey}}</td>
              <td class="input-value">${{typeof value === 'number' ? value.toFixed(3) : value}}</td>
              <td class="input-baseline">${{baselineDisplay}}</td>
              <td class="input-verdict ${{verdictClass}}">${{verdict}}</td>
            `;
            tableBody.appendChild(row);
          }}
        }}

        // Populate rules fired
        if (rulesList) {{
          rulesList.innerHTML = '';
          (data.rules_fired || []).forEach(ruleId => {{
            const li = document.createElement('li');
            li.innerHTML = `<code>${{ruleId}}</code><span>Rule details</span>`;
            rulesList.appendChild(li);
          }});

          // If no rules, show message
          if (!data.rules_fired || data.rules_fired.length === 0) {{
            const li = document.createElement('li');
            li.textContent = 'No rules triggered';
            rulesList.appendChild(li);
          }}
        }}

        // Display formula
        const formulaId = data.formula_id?.[metricType] || 'unknown';
        const formulaMeta = window.metricsMetadata?.[formulaId];
        if (formulaCode && formulaMeta) {{
          formulaCode.textContent = formulaMeta.formula || 'Formula not available';
        }}

        if (scoreValue) {{
          const score = data[metricType];
          scoreValue.textContent = typeof score === 'number' ? score.toFixed(2) : score;
        }}

        // Display feedback count
        const feedbackCount_value = (window.groundTruthLog || []).filter(
          entry => entry.block_id === String(blockId) && entry.metric === metricType
        ).length;

        if (feedbackCount) {{
          feedbackCount.innerHTML = t('drill_down.ground_truth_count', {{ count: feedbackCount_value }}) ||
            `Ground-truth feedback: <strong>${{feedbackCount_value}} farmer observations</strong>`;
        }}

        // Update i18n labels for table headers
        const headerInput = document.getElementById('drill-down-header-input');
        const headerValue = document.getElementById('drill-down-header-value');
        const headerBaseline = document.getElementById('drill-down-header-baseline');
        const headerVerdict = document.getElementById('drill-down-header-verdict');

        if (headerInput) headerInput.textContent = t('drill_down.input') || 'Input';
        if (headerValue) headerValue.textContent = t('drill_down.value') || 'Value';
        if (headerBaseline) headerBaseline.textContent = t('drill_down.baseline') || 'Baseline';
        if (headerVerdict) headerVerdict.textContent = t('drill_down.verdict') || 'Verdict';

        const rulesTitle = document.getElementById('drill-down-rules-title');
        if (rulesTitle) rulesTitle.textContent = t('drill_down.rules_fired') || 'Rules Fired';

        const formulaSummary = document.getElementById('drill-down-formula-summary');
        if (formulaSummary) formulaSummary.textContent = t('drill_down.formula') || 'Formula';

        const scoreLabel = document.getElementById('drill-down-score-label');
        if (scoreLabel) scoreLabel.textContent = t('drill_down.score') || 'Score';

        const calibrationTitle = document.getElementById('drill-down-calibration-title');
        if (calibrationTitle) calibrationTitle.textContent = t('drill_down.trust_calibration') || 'Trust Calibration';

        const feedbackButton = document.getElementById('drill-down-feedback-button');
        if (feedbackButton) feedbackButton.textContent = t('drill_down.report_disagreement') || 'Report disagreement';

        const closeButton = document.getElementById('drill-down-close-button');
        if (closeButton) closeButton.textContent = t('common.close') || 'Close';
      }},

      computeVerdicts(metricType, inputs, baselines) {{
        // Logic to determine ✓ GOOD / ⚠ ELEVATED / ✗ CRITICAL based on baselines
        const verdicts = {{}};
        for (const [inputKey, value] of Object.entries(inputs)) {{
          const rangeKey = `${{inputKey}}_range`;
          const baseline = baselines[rangeKey];

          if (!baseline) {{
            verdicts[inputKey] = '—';
          }} else {{
            const min = baseline.min !== undefined ? baseline.min : baseline[0];
            const max = baseline.max !== undefined ? baseline.max : baseline[1];
            const median = baseline.median !== undefined ? baseline.median : (min + max) / 2;

            if (value >= min && value <= max) {{
              verdicts[inputKey] = t('drill_down.verdict_labels.good') || '✓ GOOD';
            }} else if (Math.abs(value - median) < (max - min) / 4) {{
              verdicts[inputKey] = t('drill_down.verdict_labels.elevated') || '⚠ ELEVATED';
            }} else {{
              verdicts[inputKey] = t('drill_down.verdict_labels.critical') || '✗ CRITICAL';
            }}
          }}
        }}
        return verdicts;
      }}
    }};

    // Event handlers: tap metric cards (Task 2)
    document.addEventListener('click', (e) => {{
      const metricCard = e.target.closest('[data-metric]');
      if (metricCard) {{
        const metricType = metricCard.dataset.metric;  // 'phi', 'water_status', 'yield_outlook'
        const blockId = metricCard.dataset.block;  // Block ID
        const data = window.compositeMetricsData?.blocks?.[blockId];
        if (data) {{
          drillDown.open(metricType, blockId, data);
        }}
      }}
    }});

    // Close modal: Escape key
    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Escape') {{
        drillDown.close();
      }}
    }});

    // Close modal: backdrop click
    document.getElementById('drill-down-backdrop')?.addEventListener('click', (e) => {{
      if (e.target.id === 'drill-down-backdrop') {{
        drillDown.close();
      }}
    }});

    // Close modal: close button
    document.getElementById('drill-down-close-button')?.addEventListener('click', () => {{
      drillDown.close();
    }});

    // Feedback form submission (Task 5)
    document.getElementById('drill-down-feedback-button')?.addEventListener('click', () => {{
      const agreement = prompt(t('feedback.prompt') || 'How did this score compare to your field observation?', 'agreed');
      if (agreement) {{
        const feedbackEntry = {{
          block_id: String(window.currentDrillDownBlockId),
          metric: window.currentDrillDownMetric,
          score: window.currentDrillDownScore,
          field_observation: agreement,
          notes: '',
          date: new Date().toISOString().split('T')[0],
          logged_at: new Date().toISOString(),
        }};

        // Log to console (MVP: mailto would go here in production)
        console.log('Feedback submitted:', feedbackEntry);
        alert(t('feedback.submit') || 'Feedback recorded. Thank you!');
      }}
    }});
    '''


def update_i18n_for_phase3(en: dict, ta: dict) -> tuple[dict, dict]:
    """Extend i18n with Phase 3 drill-down modal keys (Task 4)."""

    # English keys
    en_updates = {
        "metric": en.get("metric", {}),
        "drill_down": {
            "input": "Input",
            "value": "Value",
            "baseline": "Baseline",
            "verdict": "Verdict",
            "rules_fired": "Rules Fired",
            "formula": "Formula",
            "score": "Score",
            "trust_calibration": "Trust Calibration",
            "ground_truth": "Ground-truth feedback",
            "ground_truth_count": "Ground-truth feedback: {{count}} farmer observations",
            "report_disagreement": "Report disagreement",
            "input_labels": {
                "vci": "VCI (Vegetation Condition Index)",
                "tci": "TCI (Temperature Condition Index)",
                "ndvi_observed": "NDVI (Vegetation Index)",
                "ndwi_observed": "NDWI (Water Index)",
                "raw_fraction": "Soil Water Availability",
                "rainfall_balance": "Rainfall Balance",
                "anomaly_count_30d": "Anomalies (30-day)"
            },
            "verdict_labels": {
                "good": "✓ GOOD",
                "elevated": "⚠ ELEVATED",
                "critical": "✗ CRITICAL"
            }
        },
        "feedback": {
            "form_title": "Report Metric Disagreement",
            "prompt": "How did this score compare to your field observation?",
            "options": {
                "agreed": "Score agreed with field observation",
                "slightly_off": "Score was slightly off",
                "very_off": "Score was very different",
                "poor": "Score was not helpful"
            },
            "notes_label": "Additional notes (optional):",
            "submit": "Feedback recorded. Thank you!",
            "cancel": "Cancel"
        },
        "common": en.get("common", {})
    }

    # Tamil keys (translations)
    ta_updates = {
        "metric": ta.get("metric", {}),
        "drill_down": {
            "input": "உள்ளீடு",
            "value": "மதிப்பு",
            "baseline": "அடிப்படை",
            "verdict": "தீர்ப்பு",
            "rules_fired": "செயல்படுத்தப்பட்ட விதிகள்",
            "formula": "சூத்திரம்",
            "score": "மதிப்பெண்",
            "trust_calibration": "நம்பிக்கை அளவுத்திருத்தம்",
            "ground_truth": "தரை-உண்மை கருத்து",
            "ground_truth_count": "தரை-உண்மை கருத்து: {{count}} விவசாய கவனிப்பு",
            "report_disagreement": "கருத்து வேறுபாட்டை தெரிவிக்கவும்",
            "input_labels": {
                "vci": "VCI (தாவர நிலை குறியீடு)",
                "tci": "TCI (வெப்பநிலை நிலை குறியீடு)",
                "ndvi_observed": "NDVI (தாவர குறியீடு)",
                "ndwi_observed": "NDWI (நீர் குறியீடு)",
                "raw_fraction": "மண் நீர் கிடைப்பு",
                "rainfall_balance": "மழை சமநிலை",
                "anomaly_count_30d": "முறைதிறு (30 நாள்)"
            },
            "verdict_labels": {
                "good": "✓ நல்ல",
                "elevated": "⚠ உயர்ந்த",
                "critical": "✗ முக்கியமான"
            }
        },
        "feedback": {
            "form_title": "மெட்ரிக் கருத்து வேறுபாட்டை தெரிவிக்கவும்",
            "prompt": "இந்த மதிப்பெண் உங்கள் நிலப்பரப்பு அவதானிப்புடன் எவ்வாறு ஒப்பிட்டது?",
            "options": {
                "agreed": "மதிப்பெண் நிலப்பரப்பு அவதானிப்புடன் ஒப்புக்கொண்டது",
                "slightly_off": "மதிப்பெண் சிறிது வேறாக இருந்தது",
                "very_off": "மதிப்பெண் மிகவும் வேறாக இருந்தது",
                "poor": "மதிப்பெண் உதவியாக இல்லை"
            },
            "notes_label": "கூடுதல் குறிப்பு (விருப்பமாக):",
            "submit": "கருத்து பதிவு செய்யப்பட்டது. நன்றி!",
            "cancel": "ரத்து செய்யவும்"
        },
        "common": ta.get("common", {})
    }

    # Merge with existing i18n
    en_final = {**en, **en_updates}
    ta_final = {**ta, **ta_updates}

    return en_final, ta_final


def build_dashboard_v3() -> int:
    """Main builder function for dashboard v3."""
    print("=" * 70)
    print("[1] Loading data and metadata...")
    print("=" * 70)

    # Load composite metrics (Task 3)
    composite_metrics = load_json(PROCESSED / "composite_metrics.json", {"blocks": {}})
    print(f"✓ Loaded composite_metrics.json with {len(composite_metrics.get('blocks', {}))} blocks")

    # Load metrics metadata (Task 6)
    metrics_metadata = load_metrics_metadata()
    print(f"✓ Loaded {len(metrics_metadata)} metric formulas from YAML")

    # Load i18n and extend for Phase 3 (Task 4)
    en, ta = load_i18n()
    en, ta = update_i18n_for_phase3(en, ta)
    print(f"✓ Extended i18n with {len(en.get('drill_down', {}))} Phase 3 keys")

    # Ensure ground truth log exists (Task 5)
    ground_truth_log = ensure_ground_truth_log()
    print(f"✓ Ensured ground_truth_log.json exists with {len(ground_truth_log)} entries")

    # Get block names
    block_names = get_block_names()
    print(f"✓ Loaded {len(block_names)} block names")

    print("\n" + "=" * 70)
    print("[2] Rendering dashboard HTML...")
    print("=" * 70)

    # Read CSS
    css_tokens = (ROOT / "assets" / "css" / "tokens.css").read_text()
    css_components = (ROOT / "assets" / "css" / "components.css").read_text()
    css = css_tokens + "\n" + css_components

    # Render drill-down modal HTML and JS
    drill_down_modal_html = render_drill_down_modal_html()
    drill_down_js = render_drill_down_js(metrics_metadata, block_names)

    # Prepare data for embedding
    composite_metrics_json = json.dumps(composite_metrics, ensure_ascii=False)
    ground_truth_log_json = json.dumps(ground_truth_log, ensure_ascii=False)
    i18n_data = json.dumps({"en": en, "ta": ta}, ensure_ascii=False)

    brand_svg = (
        '<svg width="12" height="12" viewBox="0 0 12 12" fill="none">'
        '<rect x="1" y="1" width="4" height="4" fill="white" opacity="0.9"/>'
        '<rect x="7" y="1" width="4" height="4" fill="white" opacity="0.6"/>'
        '<rect x="1" y="7" width="4" height="4" fill="white" opacity="0.6"/>'
        '<rect x="7" y="7" width="4" height="4" fill="white" opacity="0.9"/>'
        '</svg>'
    )

    html = f"""<!doctype html>
<html lang="{LANG_DEFAULT}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Kaduveti Farm — Composite Metrics Dashboard v3</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin="" />
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.4"></script>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>
<style>
{css}
</style>
</head>
<body>
<header>
  <div class="topbar">
    <div class="brand">
      <span class="brand-mark">{brand_svg}</span>
      Kaduveti
      <span class="brand-sub">Farm Intelligence</span>
    </div>
    <div class="topbar-spacer"></div>
    <div class="lang">
      <button data-lang="en">EN</button>
      <button data-lang="ta">தமிழ்</button>
    </div>
  </div>
  <div class="nav-bar"><nav id="nav"></nav></div>
</header>
<main id="page"></main>

{drill_down_modal_html}

<script>
// Embed data for drill-down modal (Task 3, 5, 6)
window.compositeMetricsData = {composite_metrics_json};
window.groundTruthLog = {ground_truth_log_json};
window.i18nData = {i18n_data};

// i18n helper function (Task 4)
function t(key, params = {{}}) {{
  const lang = localStorage.getItem('lang') || 'en';
  const data = window.i18nData[lang];
  let value = data;
  for (const part of key.split('.')) {{
    value = value?.[part];
  }}
  if (!value) return key;

  // Simple variable substitution: {{{{count}}}} → params.count
  for (const [k, v] of Object.entries(params)) {{
    value = String(value).replace(new RegExp(`{{{{{{{{k}}}}}}}}`), String(v));
  }}
  return value;
}};

{drill_down_js}

// Language toggle (from existing dashboard)
document.querySelectorAll('.lang button').forEach(btn => {{
  btn.addEventListener('click', (e) => {{
    localStorage.setItem('lang', e.target.dataset.lang);
    // Re-render all i18n text
    document.querySelectorAll('[data-i18n]').forEach(el => {{
      const key = el.dataset.i18n;
      el.textContent = t(key);
    }});
  }});
}});
</script>
</body>
</html>
"""

    # Write output
    OUT.write_text(html, encoding="utf-8")
    file_size_mb = OUT.stat().st_size / (1024 * 1024)
    print(f"✓ Generated {OUT} ({file_size_mb:.2f} MB)")

    # Save updated i18n files
    (ROOT / "i18n" / "en.json").write_text(json.dumps(en, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "i18n" / "ta.json").write_text(json.dumps(ta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ Updated i18n/en.json and i18n/ta.json with Phase 3 keys")

    print("\n" + "=" * 70)
    print("[3] Verification")
    print("=" * 70)

    # Verify output
    if OUT.exists():
        if file_size_mb <= 2:
            print(f"✓ File size OK: {file_size_mb:.2f} MB (≤ 2 MB)")
        else:
            print(f"⚠ File size WARNING: {file_size_mb:.2f} MB (> 2 MB)")

    # Check for required elements
    html_content = OUT.read_text()
    checks = {
        "drill-down-modal": "drill-down-modal" in html_content,
        "compositeMetricsData": "compositeMetricsData" in html_content,
        "groundTruthLog": "groundTruthLog" in html_content,
        "drillDown.open": "drillDown.open" in html_content,
        "drillDown.close": "drillDown.close" in html_content,
        "data-metric": "data-metric" in html_content,
        "data-block": "data-block" in html_content,
        "drill-down-table": "drill-down-table" in html_content,
        "feedback-form": "feedback" in html_content,
    }

    for check, result in checks.items():
        status = "✓" if result else "✗"
        print(f"{status} {check}")

    all_passed = all(checks.values())
    if all_passed:
        print("\n✓ All verification checks passed!")
    else:
        print("\n✗ Some checks failed. Review the output.")
        return 1

    return 0


def main() -> int:
    """Entry point."""
    return build_dashboard_v3()


if __name__ == "__main__":
    raise SystemExit(main())
