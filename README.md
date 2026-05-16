# Kaduveti Farm — Geospatial Analysis Project

**Location:** Sirkazhi, Nagappattinam, Tamil Nadu, India  
**Farm Size:** 26.21 acres (10.61 ha)  
**Coordinates:** 11.317°N, 79.888°E

---

## 📁 Project Structure

```
kaduveti/
├── data/
│   ├── raw/                    # Original GeoJSON layers (EPSG:4326)
│   │   ├── farm_boundary.geojson
│   │   ├── crop_blocks.geojson
│   │   └── features_point.geojson
│   └── processed/              # GEE-ready unified output
│       └── kaduveti_farm.geojson
├── scripts/                    # Python analysis scripts
│   ├── 01_validate.py
│   ├── 02_compute_areas.py
│   ├── 03_make_folium_map.py
│   ├── 05_make_pdf_map.py
│   └── 06_env_profile.py
├── outputs/                    # Generated reports & maps
│   ├── index.html              # 🎯 START HERE — showcase of all outputs
│   ├── validation_report.md    # Topology & area validation
│   ├── kaduveti_map.html       # Interactive satellite map
│   ├── kaduveti_farm_map.pdf   # Printable A4 cartographic map
│   ├── env_report.md           # Weather & agronomic profile
│   └── env_profile.json        # Machine-readable env data
├── tickets/                    # Muon tickets for tasks
│   ├── T-000001.md             # Assign crop types
│   ├── T-000002.md             # Validation script ✓
│   ├── T-000003.md             # GEE output ✓
│   ├── T-000004.md             # Folium map ✓
│   ├── T-000005.md             # Pixel analysis (TODO)
│   ├── T-000006.md             # PDF map ✓
│   └── T-000007.md             # Env profile ✓
├── muontickets/                # Muon tickets submodule
└── README.md                   # This file
```

---

## 🚀 Quick Start

### Configure Environment
```bash
# Copy env template and add your keys
cp .env.example .env
```

### View All Outputs
```bash
# Open the interactive showcase
open outputs/index.html
```

### View Interactive Map
```bash
# Open the Folium map in a browser
open outputs/kaduveti_map.html
```

### Download PDF for Printing
```bash
# A4 landscape, 300 DPI, ready to print
open outputs/kaduveti_farm_map.pdf
```

### Import GeoJSON to Google Earth Engine
```bash
# The processed GeoJSON has all features with computed areas
cat data/processed/kaduveti_farm.geojson
```

---

## 📊 Generated Outputs

| Output | Type | Purpose | Status |
|--------|------|---------|--------|
| **index.html** | HTML | Interactive showcase of all outputs | ✓ |
| **validation_report.md** | Markdown | Topology & area consistency checks | ✓ |
| **kaduveti_map.html** | Interactive HTML | Explore farm on satellite basemap | ✓ |
| **kaduveti_farm_map.pdf** | PDF (300 DPI) | Print-ready A4 landscape map | ✓ |
| **kaduveti_farm.geojson** | GeoJSON | GEE-ready unified feature collection | ✓ |
| **env_report.md** | Markdown | Weather, climate, soil, agronomic context | ✓ |
| **env_profile.json** | JSON | Machine-readable environmental data | ✓ |

---

## 🔧 Scripts Reference

### 01_validate.py
**Purpose:** Validate all GeoJSON layers, check topology, compute areas  
**Input:** Raw GeoJSON files  
**Output:** validation_report.md  
**Run:** `python3 scripts/01_validate.py`

```
Checks:
✓ Geometry validity (no self-intersections)
✓ Crop blocks contained within farm boundary
✓ No overlaps between blocks
✓ Area consistency (block sum vs boundary)
```

### 02_compute_areas.py
**Purpose:** Compute UTM-projected areas, merge into GEE-ready GeoJSON  
**Input:** All raw/*.geojson files  
**Output:** data/processed/kaduveti_farm.geojson  
**Run:** `python3 scripts/02_compute_areas.py`

```
Adds to each feature:
- area_m2: area in square meters
- area_ha: area in hectares
- area_acres: area in acres
- layer: source layer name
```

### 03_make_folium_map.py
**Purpose:** Create interactive map with satellite basemap, layer toggle, popups  
**Input:** Raw GeoJSON files  
**Output:** outputs/kaduveti_map.html  
**Run:** `python3 scripts/03_make_folium_map.py`

```
Features:
✓ Esri World Imagery basemap
✓ Layer control (farm_boundary, crop_blocks, features_point)
✓ Clickable popups showing crop type & area
✓ Color-coded by crop type
✓ Measure tool for on-map distance/area
```

### 05_make_pdf_map.py
**Purpose:** Generate print-ready A4 landscape PDF with cartographic elements  
**Input:** Raw GeoJSON files, basemap imagery  
**Output:** outputs/kaduveti_farm_map.pdf  
**Run:** `python3 scripts/05_make_pdf_map.py`

```
Includes:
✓ Satellite basemap (contextily)
✓ North arrow (top-right)
✓ Scale bar (bottom-left, 200m)
✓ Legend (crop types with colors)
✓ Title block (farm name, location, date)
✓ 300 DPI (print quality)
```

### 06_env_profile.py
**Purpose:** Fetch weather, climate, soil data; generate environmental report  
**Input:** Farm coordinates (hardcoded)  
**Output:** outputs/env_report.md, outputs/env_profile.json  
**Run:** `python3 scripts/06_env_profile.py`

```
Data sources (all free, no API keys):
- Current weather & 7-day forecast: Open-Meteo API
- Climate normals: NASA POWER API (fallback: static data)
- Soil profile: ISRIC SoilGrids (fallback: static data)
- Agronomic context: Hardcoded Tamil Nadu data
```

---

## 📋 Tickets & Status

| Ticket | Task | Status | Dependencies |
|--------|------|--------|---|
| T-000001 | Assign crop types to 3 blocks | ⏳ Pending user input | — |
| T-000002 | Validation script | ✓ Complete | — |
| T-000003 | GEE-ready output | ✓ Complete | T-000002 |
| T-000004 | Interactive Folium map | ✓ Complete | T-000003 |
| T-000005 | Pixel-level Sentinel-2 analysis | ⏳ Ready (requires Sonnet) | T-000003 |
| T-000006 | Printable PDF map | ✓ Complete | T-000003 |
| T-000007 | Environmental profile | ✓ Complete | T-000003 |

**Next:** Assign crop types in T-000001, then run validation to confirm.

---

## 🌾 Farm Breakdown

| Block | Current Label | Size | Crop Type | Status |
|-------|---|---|---|---|
| Block 0 | 01_house | 10.98 ac (4.44 ha) | **unspecified** | ⏳ Awaiting assignment |
| Block 1 | 02-temple | 11.83 ac (4.79 ha) | **unspecified** | ⏳ Awaiting assignment |
| Block 2 | 03-rice | 3.49 ac (1.41 ha) | **unspecified** | ⏳ Awaiting assignment |
| **TOTAL** | — | **26.21 acres** | — | — |

---

## 🛰️ How to Use Outputs

### For Family Members (Non-Technical)
→ Open `outputs/kaduveti_farm_map.pdf`, print on A4 landscape paper.

### For GIS Work (QGIS, ArcGIS)
→ Import `data/raw/*.geojson` or `data/processed/kaduveti_farm.geojson`

### For Remote Sensing Analysis (Google Earth Engine)
→ Import `data/processed/kaduveti_farm.geojson` as an Asset; run pixel-level analysis (T-000005)

### For Web Mapping / Dashboards
→ Use `outputs/kaduveti_map.html` as-is (self-contained, works offline)  
→ Or embed `data/processed/kaduveti_farm.geojson` in any Leaflet/Mapbox app

### For Irrigation Planning
→ Check `outputs/env_report.md` for ET₀ and rainfall data

---

## ⚙️ Dependencies

**Python Packages:**
- `geopandas` — GIS vector operations
- `folium` — Interactive maps
- `matplotlib` — Plotting (PDF generation)
- `contextily` — Basemap tiles
- `tabulate` — Pretty tables
- `shapely` — Geometry validation

**External Data Sources (free, no keys):**
- Open-Meteo API — weather & climate
- NASA POWER — historical climate normals
- ISRIC SoilGrids — soil properties
- Esri World Imagery — satellite basemap

---

## 📝 Notes

- **Crop Type Assignment:** Blocks currently labeled as "unspecified". User to specify crop_type in T-000001.
- **Validation Warnings:** Minor overlaps detected (0.3% area difference) — expected during manual digitization. Fix by adjusting boundaries in QGIS if needed.
- **Environmental Data:** NASA POWER & ISRIC APIs had intermittent failures; static agronomic data is included as fallback.
- **Pixel Analysis (T-000005):** Requires Sonnet model for robust GEE authentication & rasterio integration. Haiku suitable for Tasks 2–7.

---

## 🎯 Future Enhancements

1. **NDVI Time Series** — monthly Sentinel-2 composites to track crop health
2. **Irrigation Deficit** — compare ET₀ vs rainfall for scheduling
3. **Soil Moisture (NDWI)** — detect water-stressed zones
4. **Land Cover Clustering** — auto-classify paddy vs mango vs urban
5. **Yield Proxy** — correlate NDVI peak with harvest records

---

**Project managed via muontickets.** See `tickets/` for detailed task specs.  
**Data & outputs ready for sharing with family, agronomists, or GIS professionals.**
