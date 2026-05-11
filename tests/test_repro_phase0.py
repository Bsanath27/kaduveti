"""
Phase 0 — Reproducibility & Source Hardening
TDD tests written BEFORE implementation.

RED → GREEN order:
  REPRO-06: validation scripts exit non-zero on hard failures
  REPRO-04: Pydantic schemas reject bad API responses
  REPRO-05: every output JSON carries provenance metadata
  REPRO-07: google-genai migration (import sanity)
"""

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


# ---------------------------------------------------------------------------
# REPRO-06 — validation scripts exit non-zero on hard failures
# ---------------------------------------------------------------------------

class TestValidationExitCodes:
    """01_validate.py and validate_i18n.py must exit 1 on hard failures."""

    def test_validate_py_exits_nonzero_on_containment_failures(self):
        """01_validate.py must exit non-zero when crop blocks extend outside boundary.

        The real farm data has Blocks 0 and 1 extending outside the boundary —
        a hard failure that should gate the Makefile.
        """
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "01_validate.py")],
            capture_output=True,
            timeout=60,
        )
        # The test data has containment failures — script must exit 1
        assert result.returncode != 0, (
            "01_validate.py must exit non-zero when crop blocks extend outside the "
            f"farm boundary, but exited 0. "
            f"stdout={result.stdout.decode()[-500:]!r}"
        )

    def test_validate_i18n_exits_zero_when_bundles_match(self):
        """validate_i18n.py must exit 0 when i18n bundles are consistent."""
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate_i18n.py")],
            capture_output=True,
            timeout=30,
        )
        # i18n dir exists and bundles match — expect clean exit
        assert result.returncode == 0, (
            "validate_i18n.py exited non-zero on valid bundles. "
            f"stderr={result.stderr.decode()!r}"
        )


# ---------------------------------------------------------------------------
# REPRO-04 — Pydantic schemas at every API boundary
# ---------------------------------------------------------------------------

class TestApiSchemas:
    """schemas.py must define Pydantic models for key API responses."""

    def test_schemas_module_importable(self):
        """scripts/schemas.py must exist and import cleanly."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "schemas", ROOT / "scripts" / "schemas.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # raises ImportError / SyntaxError if broken

    def test_open_meteo_schema_rejects_missing_temperature(self):
        """OpenMeteoHourly must reject payloads without temperature_2m."""
        from pydantic import ValidationError
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "schemas", ROOT / "scripts" / "schemas.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with pytest.raises(ValidationError):
            mod.OpenMeteoCurrentWeather.model_validate({
                # missing temperature_2m
                "windspeed_10m": 5.0,
                "time": "2026-05-10T12:00",
            })

    def test_open_meteo_schema_accepts_valid_payload(self):
        """OpenMeteoCurrentWeather must accept a valid payload."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "schemas", ROOT / "scripts" / "schemas.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        obj = mod.OpenMeteoCurrentWeather.model_validate({
            "temperature_2m": 32.1,
            "windspeed_10m": 5.0,
            "weathercode": 0,
            "time": "2026-05-10T12:00",
        })
        assert obj.temperature_2m == pytest.approx(32.1)

    def test_sources_config_schema_rejects_unknown_stac_collection(self):
        """SourcesConfig must reject an unknown STAC collection name."""
        from pydantic import ValidationError
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "schemas", ROOT / "scripts" / "schemas.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with pytest.raises((ValidationError, ValueError)):
            mod.SourcesConfig.model_validate({
                "sentinel2_collection": "invalid-collection-name",
                "nasa_power_api_version": "v2",
                "soilgrids_api_version": "v2.0",
            })


# ---------------------------------------------------------------------------
# REPRO-05 — every output JSON carries provenance metadata
# ---------------------------------------------------------------------------

class TestProvenanceMetadata:
    """Provenance keys must appear in env_profile.json and similar outputs."""

    REQUIRED_PROVENANCE_KEYS = {"source", "fetched_at", "schema_version"}

    def test_env_profile_json_has_provenance(self):
        """outputs/env_profile.json must carry source, fetched_at, schema_version."""
        env_json = ROOT / "outputs" / "env_profile.json"
        if not env_json.exists():
            pytest.skip("env_profile.json not yet generated — run 06_env_profile.py first")

        data = json.loads(env_json.read_text())
        missing = self.REQUIRED_PROVENANCE_KEYS - set(data.keys())
        assert not missing, (
            f"env_profile.json is missing provenance keys: {missing}"
        )

    def test_provenance_source_is_valid_enum(self):
        """source field must be one of live_api | fallback_static | cached."""
        env_json = ROOT / "outputs" / "env_profile.json"
        if not env_json.exists():
            pytest.skip("env_profile.json not yet generated")

        data = json.loads(env_json.read_text())
        allowed = {"live_api", "fallback_static", "cached"}
        assert data.get("source") in allowed, (
            f"source={data.get('source')!r} is not one of {allowed}"
        )


# ---------------------------------------------------------------------------
# REPRO-07 — google-genai (not google-generativeai) is the import
# ---------------------------------------------------------------------------

class TestGoogleGenAIMigration:
    """google-generativeai must be replaced by google-genai."""

    def test_scripts_do_not_import_deprecated_package(self):
        """No script in scripts/ should import google.generativeai."""
        scripts = list((ROOT / "scripts").glob("*.py"))
        violators = []
        for script in scripts:
            src = script.read_text(errors="replace")
            if "google.generativeai" in src or "import google.generativeai" in src:
                violators.append(script.name)
        assert not violators, (
            f"These scripts still import deprecated google.generativeai: {violators}. "
            "Migrate to 'import google.genai as genai'."
        )
