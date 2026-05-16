#!/usr/bin/env python3
"""
T-000004: Interactive Folium map with satellite basemap, layer controls, popups.
Output: HTML file for viewing in browser.
"""

import json
from pathlib import Path

import folium
from folium import plugins
import geopandas as gpd

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

# Color scheme by crop type
CROP_COLORS = {
    "mango_orchard": "#ff6b35",
    "coconut_plantation": "#8b4513",
    "paddy_field": "#2ecc71",
    "homestead": "#9b59b6",
    "temple": "#3498db",
    "unspecified": "#95a5a6",
    "fallow": "#f39c12",
}

def style_function(feature):
    """Style function for GeoJSON polygons."""
    crop_type = feature["properties"].get("crop_type", "unspecified")
    return {
        "fillColor": CROP_COLORS.get(crop_type, "#95a5a6"),
        "color": "#2c3e50",
        "weight": 2,
        "opacity": 0.8,
        "fillOpacity": 0.6,
    }

def popup_function(feature):
    """Create HTML popup for feature."""
    props = feature["properties"]
    crop_type = props.get("crop_type", "Unknown")
    area_acres = props.get("area_acres", props.get("area", "—"))
    label = props.get("label", props.get("name", "Feature"))

    html = f"""
    <div style="font-family: sans-serif; width: 200px;">
        <h4 style="margin: 5px 0; color: #2c3e50;">{label}</h4>
        <hr style="margin: 8px 0;">
        <table style="width: 100%; font-size: 12px;">
            <tr><td><b>Crop Type:</b></td><td>{crop_type}</td></tr>
            <tr><td><b>Area:</b></td><td>{area_acres} acres</td></tr>
            <tr><td><b>Layer:</b></td><td>{props.get('layer', '—')}</td></tr>
        </table>
    </div>
    """
    return folium.Popup(html, max_width=250)

def main():
    print("\n" + "="*70)
    print("GENERATING INTERACTIVE FOLIUM MAP")
    print("="*70 + "\n")

    # Load boundary to get center
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson")
    boundary = boundary.set_crs("EPSG:4326")
    center = [boundary.geometry.centroid.y.mean(), boundary.geometry.centroid.x.mean()]
    print(f"Farm center: {center[0]:.6f}°N, {center[1]:.6f}°E")

    # Create map
    m = folium.Map(
        location=center,
        zoom_start=16,
        tiles="OpenStreetMap",
    )

    # Add satellite basemap
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri",
        name="Satellite",
        overlay=False,
        control=True,
    ).add_to(m)

    # Load and add layers
    layers_to_add = ["farm_boundary", "crop_blocks", "features_point"]
    for layer_name in layers_to_add:
        layer_path = RAW_DIR / f"{layer_name}.geojson"
        if not layer_path.exists():
            print(f"⚠ {layer_name}.geojson not found, skipping")
            continue

        print(f"Adding layer: {layer_name}")
        gdf = gpd.read_file(layer_path)

        # Read raw GeoJSON for styling
        with open(layer_path) as f:
            gj = json.load(f)

        # Add polygons
        if layer_name in ["farm_boundary", "crop_blocks"]:
            fg = folium.FeatureGroup(name=layer_name.replace("_", " ").title())
            for feature in gj["features"]:
                folium.GeoJson(
                    feature,
                    style_function=style_function,
                    popup=popup_function(feature),
                    tooltip=feature["properties"].get("label") or feature["properties"].get("name", ""),
                ).add_to(fg)
            fg.add_to(m)

        # Add points
        elif layer_name == "features_point":
            fg = folium.FeatureGroup(name="Points of Interest")
            for feature in gj["features"]:
                coords = feature["geometry"]["coordinates"]
                props = feature["properties"]
                folium.CircleMarker(
                    location=[coords[1], coords[0]],
                    radius=8,
                    popup=folium.Popup(
                        f"<b>{props.get('name', 'Point')}</b><br>{props.get('feat_type', '')}",
                        max_width=150,
                    ),
                    color="#e74c3c",
                    fill=True,
                    fillColor="#e74c3c",
                    fillOpacity=0.7,
                ).add_to(fg)
            fg.add_to(m)

    # Add layer control
    folium.LayerControl(collapsed=False).add_to(m)

    # Add scale
    plugins.MeasureControl().add_to(m)

    # Add north arrow
    plugins.FloatImage(
        "data:image/svg+xml;utf8,<svg width='40' height='40' xmlns='http://www.w3.org/2000/svg'><path d='M20,5 L20,35 M15,25 L20,35 L25,25' stroke='black' fill='none' stroke-width='2'/></svg>",
        bottom=50,
        right=10,
    ).add_to(m)

    # Save
    output_path = OUTPUT_DIR / "kaduveti_map.html"
    m.save(str(output_path))
    print(f"\n✓ Map saved: {output_path}")
    print(f"  Open in browser to view interactive map")
    print(f"  Features: Satellite basemap, layer toggle, clickable popups, measure tool")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
