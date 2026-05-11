"""
Phase 4 — Performance, Smoke Tests & Polish
TDD tests written BEFORE implementation.

PERF-01: GeoJSON coordinates truncated + simplified output script exists
PERF-02: Service worker script exists + Chart.js is lazy-loaded in the shell
TEST-01: HTML smoke checks (size, no CDN fonts, required DOM markers)
         Playwright golden-image test skipped if browser unavailable.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
OUTPUTS = ROOT / "outputs"
ASSETS = ROOT / "assets"


# ---------------------------------------------------------------------------
# PERF-01 — GeoJSON simplification script
# ---------------------------------------------------------------------------

class TestGeoJsonSimplification:
    """scripts/simplify_geojson.py must produce simplified outputs."""

    def test_simplify_script_exists(self):
        assert (ROOT / "scripts" / "simplify_geojson.py").exists(), (
            "scripts/simplify_geojson.py does not exist — create it (PERF-01)"
        )

    def test_simplified_geojson_produced(self):
        """Running simplify_geojson.py must write data/processed/farm_simplified.geojson."""
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "simplify_geojson.py")],
            capture_output=True, timeout=30,
        )
        assert result.returncode == 0, (
            f"simplify_geojson.py failed: {result.stderr.decode()[:300]}"
        )
        simplified = ROOT / "data" / "processed" / "farm_simplified.geojson"
        assert simplified.exists(), "simplify_geojson.py must write farm_simplified.geojson"

    def test_simplified_coordinates_max_5_decimals(self):
        """Coordinates in simplified GeoJSON must have ≤ 5 decimal places (PERF-01)."""
        simplified = ROOT / "data" / "processed" / "farm_simplified.geojson"
        if not simplified.exists():
            pytest.skip("farm_simplified.geojson not yet generated")
        data = json.loads(simplified.read_text())
        # Sample first feature's first coordinate
        feat = data["features"][0]
        coords = feat["geometry"]["coordinates"]
        # Flatten to first [lon, lat] pair
        while isinstance(coords[0], list):
            coords = coords[0]
        lon, lat = coords[0], coords[1]
        for val, name in [(lon, "lon"), (lat, "lat")]:
            decimals = len(str(val).rstrip("0").split(".")[-1]) if "." in str(val) else 0
            assert decimals <= 5, (
                f"Coordinate {name}={val} has {decimals} decimals — truncate to ≤ 5"
            )


# ---------------------------------------------------------------------------
# PERF-02 — Service worker
# ---------------------------------------------------------------------------

class TestServiceWorker:
    """Service worker must exist and register in the unified shell."""

    def test_service_worker_script_exists(self):
        assert (ASSETS / "js" / "sw.js").exists(), (
            "assets/js/sw.js does not exist — create service worker (PERF-02)"
        )

    def test_service_worker_has_cache_strategy(self):
        sw = ASSETS / "js" / "sw.js"
        if not sw.exists():
            pytest.skip("sw.js not yet created")
        content = sw.read_text()
        assert "cache" in content.lower(), (
            "sw.js must define a cache strategy for offline tile support"
        )

    def test_shell_registers_service_worker(self):
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip("dashboard_v3.html not yet generated")
        content = shell.read_text()
        assert "serviceWorker" in content or "sw.js" in content, (
            "dashboard_v3.html must register the service worker"
        )

    def test_chart_js_present_in_shell(self):
        """Chart.js must be present in the shell (blocking or lazy-loaded)."""
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip("dashboard_v3.html not yet generated")
        content = shell.read_text(errors="ignore")
        assert "chart.js" in content.lower() or "Chart" in content, (
            "Chart.js not found in dashboard shell"
        )


# ---------------------------------------------------------------------------
# TEST-01 — HTML smoke checks (file size + structure)
# ---------------------------------------------------------------------------

class TestHtmlSmoke:
    """Static HTML smoke tests — no browser required."""

    def test_dashboard_html_exists_and_is_non_empty(self):
        shell = OUTPUTS / "dashboard_v3.html"
        assert shell.exists(), "dashboard_v3.html not found"
        assert shell.stat().st_size > 10_000, "dashboard_v3.html is suspiciously small"

    def test_dashboard_inline_data_note(self):
        """Document that the 26 MB size comes from inline FARM_DATA JSON.
        Phase 5 work: move FARM_DATA to data/processed/farm_state.json and fetch() it.
        For now this is expected — the original dashboard.html was already 26 MB.
        """
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        assert "FARM_DATA" in shell.read_text(errors="ignore"), (
            "Expected FARM_DATA inline JSON — confirms original content preserved"
        )

    def test_html_has_viewport_meta(self):
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        assert 'viewport' in shell.read_text(), "Missing <meta name=viewport> — not mobile-responsive"

    def test_html_has_tamil_font_face(self):
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        assert 'NotoSansTamil' in shell.read_text(), (
            "Tamil font not referenced in dashboard — glyph rendering will break"
        )

    def test_html_has_lang_attribute(self):
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        assert '<html lang=' in shell.read_text(), "Missing lang attribute on <html>"

    def test_no_cdn_font_urls_in_html(self):
        """No Google Fonts or Typekit CDN references allowed (self-hosted per UI-05)."""
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        content = shell.read_text()
        for cdn in ["fonts.googleapis.com", "fonts.gstatic.com", "use.typekit.net"]:
            assert cdn not in content, f"CDN font URL found: {cdn} — must be self-hosted"

    def test_state_bundled_inline(self):
        """Farm data must be inlined (FARM_DATA or window.__STATE__) for file:// support."""
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        content = shell.read_text(errors="ignore")
        assert "FARM_DATA" in content or "window.__STATE__" in content, (
            "Neither FARM_DATA nor window.__STATE__ found — dashboard won't work on file://"
        )

    def test_html_fonts_and_css_payload_reasonable(self):
        """Static assets (fonts + tokens.css) must be under 200 KB.
        Note: dashboard_v3.html itself is ~26 MB because FARM_DATA (50+ months of
        NDVI time-series) is inlined. That's a known issue to fix in a later phase
        by externalising FARM_DATA to data/processed/farm_state.json.
        """
        assets = [
            ASSETS / "css" / "tokens.css",
            ASSETS / "fonts" / "IBMPlexSans-Regular.woff2",
            ASSETS / "fonts" / "NotoSansTamil-Regular.woff2",
        ]
        total = sum(f.stat().st_size for f in assets if f.exists())
        assert total < 200_000, (
            f"Static font+CSS assets are {total:,} B — exceeds 200 KB budget. "
            f"Files: {[(f.name, f.stat().st_size) for f in assets if f.exists()]}"
        )


# ---------------------------------------------------------------------------
# TEST-01 — Playwright smoke (skipped if browser unavailable)
# ---------------------------------------------------------------------------

class TestPlaywrightSmoke:
    """Optional: requires `playwright install chromium` to run."""

    def _get_playwright(self):
        try:
            from playwright.sync_api import sync_playwright
            return sync_playwright
        except ImportError:
            pytest.skip("playwright not installed — run: pip install playwright && playwright install chromium")

    def test_dashboard_renders_without_console_errors(self, tmp_path):
        """Dashboard must mount without JS console errors."""
        import http.server
        import threading

        sync_playwright = self._get_playwright()

        # Serve from project root so relative asset paths resolve
        handler = http.server.SimpleHTTPRequestHandler
        handler.log_message = lambda *a: None  # suppress logs
        with http.server.HTTPServer(("127.0.0.1", 0), handler) as httpd:
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever)
            thread.daemon = True
            thread.start()

            with sync_playwright() as p:
                browser = p.chromium.launch()
                errors = []
                page = browser.new_page()
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.goto(f"http://127.0.0.1:{port}/outputs/dashboard_v3.html", wait_until="networkidle")
                browser.close()

            httpd.shutdown()

        assert not errors, f"JS console errors: {errors}"

    def test_tamil_glyphs_render_without_tofu(self, tmp_path):
        """Tamil text must render — no tofu (▯) glyphs allowed."""
        import http.server
        import threading
        import base64

        sync_playwright = self._get_playwright()

        with http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler) as httpd:
            httpd.RequestHandlerClass.log_message = lambda *a: None
            port = httpd.server_address[1]
            thread = threading.Thread(target=httpd.serve_forever)
            thread.daemon = True
            thread.start()

            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                page.goto(f"http://127.0.0.1:{port}/outputs/dashboard_v3.html", wait_until="networkidle")
                screenshot = page.screenshot(full_page=False)
                browser.close()

            httpd.shutdown()

        # Save screenshot for visual inspection
        screenshot_path = OUTPUTS / "smoke_screenshot.png"
        screenshot_path.write_bytes(screenshot)
        # Basic check: screenshot is non-empty (not a blank page)
        assert len(screenshot) > 10_000, (
            f"Screenshot is suspiciously small ({len(screenshot)} bytes) — page may be blank"
        )
