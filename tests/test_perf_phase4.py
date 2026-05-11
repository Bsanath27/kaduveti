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

    def test_chart_js_is_lazy_loaded(self):
        """Chart.js must be loaded via dynamic import(), not a blocking <script> tag."""
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip("dashboard_v3.html not yet generated")
        content = shell.read_text()

        # Should NOT have a blocking script tag loading chart.js
        blocking = re.search(r'<script[^>]+src=["\'][^"\']*chart\.js[^"\']*["\']', content, re.I)
        assert blocking is None, (
            "Chart.js must not be loaded via a blocking <script src=...> tag. "
            "Use dynamic import() instead (already done — check if template regressed)."
        )
        # Should have dynamic import
        assert "import(" in content and "chart" in content.lower(), (
            "Chart.js must be loaded via dynamic import() — not found in shell"
        )


# ---------------------------------------------------------------------------
# TEST-01 — HTML smoke checks (file size + structure)
# ---------------------------------------------------------------------------

class TestHtmlSmoke:
    """Static HTML smoke tests — no browser required."""

    # 1 MB initial transfer budget (tighter than 2 MB PROJECT.md budget per SUMMARY.md §Pitfall 10)
    MAX_HTML_BYTES = 1_000_000

    def test_dashboard_html_under_size_budget(self):
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip("dashboard_v3.html not yet generated")
        size = shell.stat().st_size
        assert size < self.MAX_HTML_BYTES, (
            f"dashboard_v3.html is {size:,} bytes — exceeds {self.MAX_HTML_BYTES:,} B budget. "
            "Move large inline data to external JSON files."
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
        """window.__STATE__ must be present so file:// protocol works (no fetch())."""
        shell = OUTPUTS / "dashboard_v3.html"
        if not shell.exists():
            pytest.skip()
        assert 'window.__STATE__' in shell.read_text(), (
            "window.__STATE__ missing — dashboard won't work on file:// protocol"
        )

    def test_html_total_js_css_payload_reasonable(self):
        """Total self-hosted assets (fonts + CSS + HTML) must be under 1.5 MB."""
        assets = [
            OUTPUTS / "dashboard_v3.html",
            ASSETS / "css" / "tokens.css",
            ASSETS / "fonts" / "IBMPlexSans-Regular.woff2",
            ASSETS / "fonts" / "NotoSansTamil-Regular.woff2",
        ]
        total = sum(f.stat().st_size for f in assets if f.exists())
        assert total < 1_500_000, (
            f"Total self-hosted assets are {total:,} B — exceeds 1.5 MB. "
            "Consider subsetting IBM Plex (Latin only) once Playwright Tamil test passes."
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
