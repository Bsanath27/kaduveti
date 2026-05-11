"""
Phase 2 — Design System + Unified Shell
TDD tests written BEFORE implementation.

Tests the static file contracts:
  UI-01: unified dashboard.html has hash routes
  UI-02: tokens.css defines required CSS custom properties
  UI-03: i18n toggle present and reads i18n/*.json
  UI-05: fonts are self-hosted (no CDN font URLs)
  UI-07: action-card section present
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
ASSETS_DIR = ROOT / "assets"
OUTPUTS_DIR = ROOT / "outputs"
I18N_DIR = ROOT / "i18n"


# ---------------------------------------------------------------------------
# UI-02 — design tokens CSS file
# ---------------------------------------------------------------------------

class TestDesignTokens:
    """assets/css/tokens.css must define the required CSS custom properties."""

    REQUIRED_TOKENS = [
        "--ink",
        "--muted",
        "--line",
        "--paper",
        "--bg",
        "--accent",
        "--ok",
        "--warn",
        "--danger",
        "--sans",
        "--mono",
    ]

    def test_tokens_css_exists(self):
        tokens = ASSETS_DIR / "css" / "tokens.css"
        assert tokens.exists(), (
            f"assets/css/tokens.css does not exist. Create it with CSS custom properties."
        )

    def test_tokens_css_defines_all_required_properties(self):
        tokens = ASSETS_DIR / "css" / "tokens.css"
        if not tokens.exists():
            pytest.skip("tokens.css not yet created")
        content = tokens.read_text()
        missing = [t for t in self.REQUIRED_TOKENS if t not in content]
        assert not missing, (
            f"tokens.css is missing required custom properties: {missing}"
        )

    def test_tokens_css_uses_root_selector(self):
        tokens = ASSETS_DIR / "css" / "tokens.css"
        if not tokens.exists():
            pytest.skip("tokens.css not yet created")
        assert ":root" in tokens.read_text(), (
            "tokens.css must define variables on :root selector"
        )


# ---------------------------------------------------------------------------
# UI-01 — unified shell HTML
# ---------------------------------------------------------------------------

class TestUnifiedShell:
    """outputs/dashboard_v3.html (or outputs/index_v3.html) is the unified shell."""

    def _get_shell(self) -> Path:
        """Find the unified shell — prefer dashboard.html updated for v3."""
        candidates = [
            OUTPUTS_DIR / "dashboard_v3.html",
            ROOT / "outputs" / "dashboard_v3.html",
        ]
        for c in candidates:
            if c.exists():
                return c
        pytest.fail(
            "Unified shell not found. Expected outputs/dashboard_v3.html. "
            "Run scripts/15_build_dashboard_v3.py to generate it."
        )

    def test_shell_exists(self):
        self._get_shell()

    def test_shell_has_tab_navigation(self):
        """Shell must have tab/section navigation (hash routes or button-based)."""
        shell = self._get_shell()
        content = shell.read_text(errors="ignore")
        has_hash  = '#today' in content or '#temporal' in content
        has_nav   = '<nav' in content or 'nav button' in content
        assert has_hash or has_nav, "Shell must have tab/section navigation"

    def test_shell_has_i18n_toggle(self):
        """Shell must have a Tamil/English language toggle."""
        shell = self._get_shell()
        content = shell.read_text(errors="ignore")
        # Original dashboard uses data-lang; scaffold used data-i18n
        has_toggle = 'data-i18n' in content or 'data-lang' in content or 'setLang' in content
        assert has_toggle, "Shell must have an i18n toggle"

    def test_shell_links_tokens_css(self):
        shell = self._get_shell()
        content = shell.read_text()
        assert 'tokens.css' in content, (
            "Shell must link assets/css/tokens.css (shared design tokens)"
        )

    def test_shell_does_not_use_cdn_fonts(self):
        shell = self._get_shell()
        content = shell.read_text()
        cdn_patterns = ["fonts.googleapis.com", "fonts.gstatic.com", "use.typekit.net"]
        for pattern in cdn_patterns:
            assert pattern not in content, (
                f"Shell must NOT load fonts from CDN ({pattern}). "
                "Self-host in assets/fonts/ instead (UI-05)."
            )

    def test_shell_has_lang_attribute(self):
        shell = self._get_shell()
        content = shell.read_text()
        assert 'lang=' in content, "Shell must have lang attribute on <html>"


# ---------------------------------------------------------------------------
# UI-03 — i18n toggle loads translations from i18n/*.json
# ---------------------------------------------------------------------------

class TestI18nToggle:
    """i18n/*.json translation files must exist with matching keys."""

    def test_i18n_en_json_exists(self):
        en = I18N_DIR / "en.json"
        assert en.exists(), f"i18n/en.json missing — create English translation file"

    def test_i18n_ta_json_exists(self):
        ta = I18N_DIR / "ta.json"
        assert ta.exists(), f"i18n/ta.json missing — create Tamil translation file"

    def test_i18n_bundles_have_matching_keys(self):
        en = I18N_DIR / "en.json"
        ta = I18N_DIR / "ta.json"
        if not en.exists() or not ta.exists():
            pytest.skip("i18n files not yet created")

        en_data = json.loads(en.read_text())
        ta_data = json.loads(ta.read_text())

        def _flat_keys(d, prefix=""):
            keys = set()
            for k, v in d.items():
                full = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    keys |= _flat_keys(v, full)
                else:
                    keys.add(full)
            return keys

        en_keys = _flat_keys(en_data)
        ta_keys = _flat_keys(ta_data)
        only_en = en_keys - ta_keys
        only_ta = ta_keys - en_keys

        assert not only_en, f"Keys in en.json missing from ta.json: {sorted(only_en)[:10]}"
        assert not only_ta, f"Keys in ta.json missing from en.json: {sorted(only_ta)[:10]}"


# ---------------------------------------------------------------------------
# UI-05 — self-hosted fonts in assets/fonts/
# ---------------------------------------------------------------------------

class TestSelfHostedFonts:
    """Required WOFF2 font files must exist in assets/fonts/."""

    REQUIRED_FONTS = [
        "IBMPlexSans-Regular.woff2",
        "NotoSansTamil-Regular.woff2",
    ]

    def test_fonts_directory_exists(self):
        assert (ASSETS_DIR / "fonts").exists(), (
            "assets/fonts/ directory missing. Download and self-host IBM Plex + Noto Sans Tamil."
        )

    def test_required_font_files_exist(self):
        fonts_dir = ASSETS_DIR / "fonts"
        if not fonts_dir.exists():
            pytest.skip("assets/fonts/ not yet created")
        missing = [f for f in self.REQUIRED_FONTS if not (fonts_dir / f).exists()]
        assert not missing, (
            f"Missing required font WOFF2 files in assets/fonts/: {missing}"
        )


# ---------------------------------------------------------------------------
# UI-07 — action-card section
# ---------------------------------------------------------------------------

class TestActionCards:
    """The unified shell must surface the action-card section."""

    def test_action_cards_section_present_in_shell(self):
        shell = OUTPUTS_DIR / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip("dashboard_v3.html not yet generated")
        content = shell.read_text()
        assert 'action' in content.lower(), (
            "Unified shell must include an action-cards section surfacing actions.json"
        )
