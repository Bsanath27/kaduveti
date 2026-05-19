PYTHON ?= python3

.PHONY: help setup lock validate core analytics rules dashboard report build serve all run clean

help:
	@echo "Kaduveti pipeline targets:"
	@echo "  make setup      - install pinned Python dependencies via uv pip sync"
	@echo "  make lock       - regenerate requirements.lock via uv pip compile"
	@echo "  make validate   - run geometry/i18n/config validation"
	@echo "  make core       - build base geospatial outputs"
	@echo "  make analytics  - build climate/ndvi/tree/benchmark analytics"
	@echo "  make rules      - run rules engine"
	@echo "  make dashboard  - build dashboard.html"
	@echo "  make report     - generate health PDF fallback mode"
	@echo "  make build      - run full pipeline build"
	@echo "  make serve      - start local interactive web app"
	@echo "  make all        - build + serve web app"
	@echo "  make run        - alias for all (build + serve)"
	@echo "  make clean      - remove generated processed/dashboard artifacts"

setup:
	@command -v uv >/dev/null 2>&1 || $(PYTHON) -m pip install uv
	uv pip sync requirements.lock

lock:
	uv pip compile requirements.in --generate-hashes -o requirements.lock
	@echo "✓ requirements.lock updated"

validate:
	$(PYTHON) scripts/config.py && \
	$(PYTHON) scripts/validate_i18n.py && \
	$(PYTHON) scripts/01_validate.py || true

core:
	$(PYTHON) scripts/02_compute_areas.py
	$(PYTHON) scripts/03_make_folium_map.py
	$(PYTHON) scripts/05_make_pdf_map.py
	$(PYTHON) scripts/06_env_profile.py

analytics:
	$(PYTHON) scripts/09_fetch_climate_daily.py
	$(PYTHON) scripts/10_compute_ndvi_analytics.py
	$(PYTHON) scripts/11_count_trees.py
	$(PYTHON) scripts/12_neighbor_benchmark.py

rules:
	$(PYTHON) scripts/13_run_rules_engine.py

dashboard:
	$(PYTHON) scripts/16_build_dashboard_v3.py

report:
	$(PYTHON) scripts/14_generate_health_pdf.py --lang both --no-llm || true

build: validate core analytics rules dashboard report

serve:
	$(PYTHON) scripts/run_app.py --host 127.0.0.1 --port 8090

all: build serve

run: all

clean:
	rm -f outputs/dashboard.html
	rm -f data/processed/actions.json data/processed/benchmark.json data/processed/ndvi_analytics.json data/processed/trees_summary.json data/processed/trees.geojson data/processed/climate_summary.json
