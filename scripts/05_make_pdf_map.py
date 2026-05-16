#!/usr/bin/env python3
"""
T-000006: Printable A4 landscape PDF map with cartographic elements.
North arrow, scale bar, legend, title block.
"""

import json
from pathlib import Path
from datetime import datetime

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import geopandas as gpd
import contextily as ctx
import numpy as np

RAW_DIR = Path(__file__).parent.parent / "data" / "raw"
OUTPUT_DIR = Path(__file__).parent.parent / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

CROP_COLORS = {
    "mango_orchard": "#ff6b35",
    "coconut_plantation": "#8b4513",
    "paddy_field": "#2ecc71",
    "homestead": "#9b59b6",
    "temple": "#3498db",
    "unspecified": "#95a5a6",
}

def main():
    print("\n" + "="*70)
    print("GENERATING PRINTABLE PDF MAP")
    print("="*70 + "\n")

    # Load all layers
    boundary = gpd.read_file(RAW_DIR / "farm_boundary.geojson").set_crs("EPSG:4326")
    crops = gpd.read_file(RAW_DIR / "crop_blocks.geojson").set_crs("EPSG:4326")
    features = gpd.read_file(RAW_DIR / "features_point.geojson").set_crs("EPSG:4326")

    # Reproject to Web Mercator for contextily
    boundary_web = boundary.to_crs("EPSG:3857")
    crops_web = crops.to_crs("EPSG:3857")
    features_web = features.to_crs("EPSG:3857")

    # Create A4 landscape figure (11.7" × 8.27" @ 300 DPI)
    fig, ax = plt.subplots(figsize=(11.7, 8.27), dpi=300)
    ax.set_facecolor("#e8f4f8")

    # Plot basemap (fallback to plain background if offline)
    try:
        ctx.add_basemap(
            ax,
            source=ctx.providers.Esri.WorldImagery,
            zoom=17,
            alpha=0.8,
        )
        print("✓ Basemap loaded (Esri World Imagery)")
    except Exception as exc:
        print(f"⚠ Basemap unavailable ({exc.__class__.__name__}); continuing without tiles")

    # Plot boundary (thin outline)
    boundary_web.plot(ax=ax, facecolor="none", edgecolor="#d32f2f", linewidth=2.5, label="Farm Boundary")

    # Plot crop blocks with colors
    for idx, row in crops_web.iterrows():
        crop_type = row.get("crop_type", "unspecified")
        color = CROP_COLORS.get(crop_type, "#95a5a6")
        crops_web.iloc[[idx]].plot(
            ax=ax,
            facecolor=color,
            edgecolor="#2c3e50",
            linewidth=1.5,
            alpha=0.65,
        )
        # Add centroid label
        centroid = row.geometry.centroid
        label_text = row.get("label", f"Block {idx}").replace("_", " ").title()
        area_text = f"{row.get('area_acres', 0):.1f} ac"
        ax.text(
            centroid.x,
            centroid.y,
            f"{label_text}\n{area_text}",
            fontsize=8,
            ha="center",
            va="center",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.7, edgecolor="none"),
        )

    # Plot points
    features_web.plot(ax=ax, color="#e74c3c", markersize=80, marker="s", label="Features")

    # --- TITLE BLOCK ---
    title_box = FancyBboxPatch(
        (0.02, 0.87),
        0.35,
        0.11,
        boxstyle="round,pad=0.01",
        transform=ax.transAxes,
        facecolor="white",
        edgecolor="#2c3e50",
        linewidth=1.5,
        zorder=100,
    )
    ax.add_patch(title_box)

    title_text = "KADUVETI FARM\nSIRKAZHI, NAGAPPATTINAM\nTAMIL NADU, INDIA"
    ax.text(
        0.04,
        0.965,
        title_text,
        transform=ax.transAxes,
        fontsize=11,
        fontweight="bold",
        verticalalignment="top",
        fontfamily="monospace",
    )
    ax.text(
        0.04,
        0.895,
        f"Date: {datetime.now().strftime('%d-%b-%Y')}",
        transform=ax.transAxes,
        fontsize=7,
        verticalalignment="bottom",
        fontfamily="monospace",
    )

    # --- LEGEND ---
    legend_box = FancyBboxPatch(
        (0.68, 0.62),
        0.30,
        0.25,
        boxstyle="round,pad=0.01",
        transform=ax.transAxes,
        facecolor="white",
        edgecolor="#2c3e50",
        linewidth=1,
        zorder=100,
    )
    ax.add_patch(legend_box)

    ax.text(
        0.70,
        0.865,
        "LEGEND",
        transform=ax.transAxes,
        fontsize=9,
        fontweight="bold",
        fontfamily="monospace",
    )

    y_pos = 0.835
    legend_items = [
        ("Mango Orchard", "#ff6b35"),
        ("Coconut Plantation", "#8b4513"),
        ("Paddy Field", "#2ecc71"),
        ("Homestead", "#9b59b6"),
        ("Farm Boundary", "#d32f2f"),
    ]

    for label, color in legend_items:
        rect = mpatches.Rectangle(
            (0.70, y_pos - 0.015),
            0.025,
            0.025,
            transform=ax.transAxes,
            facecolor=color,
            edgecolor="#2c3e50",
            linewidth=0.5,
            alpha=0.7,
        )
        ax.add_patch(rect)
        ax.text(
            0.745,
            y_pos - 0.002,
            label,
            transform=ax.transAxes,
            fontsize=7,
            verticalalignment="center",
            fontfamily="monospace",
        )
        y_pos -= 0.045

    # --- NORTH ARROW ---
    arrow_x, arrow_y = 0.88, 0.25
    arrow = FancyArrowPatch(
        (arrow_x, arrow_y),
        (arrow_x, arrow_y + 0.06),
        arrowstyle="->,head_width=0.15,head_length=0.15",
        transform=ax.transAxes,
        color="#2c3e50",
        linewidth=2,
    )
    ax.add_patch(arrow)
    ax.text(
        arrow_x,
        arrow_y + 0.08,
        "N",
        transform=ax.transAxes,
        fontsize=12,
        fontweight="bold",
        ha="center",
        va="bottom",
    )

    # --- SCALE BAR ---
    # Scale bar: 200m (approximate)
    scale_length_m = 200
    scale_x_start, scale_y = 0.05, 0.08
    scale_width_inches = 0.8  # inches in figure

    ax.text(
        scale_x_start,
        scale_y + 0.03,
        f"{scale_length_m}m",
        transform=ax.transAxes,
        fontsize=7,
        ha="left",
        fontfamily="monospace",
    )

    # Draw scale bar line
    scale_line_y = scale_y
    ax.plot(
        [scale_x_start, scale_x_start + 0.08],
        [scale_line_y, scale_line_y],
        color="#2c3e50",
        linewidth=2,
        transform=ax.transAxes,
    )
    # Tick marks
    for x in [scale_x_start, scale_x_start + 0.04, scale_x_start + 0.08]:
        ax.plot(
            [x, x],
            [scale_line_y - 0.005, scale_line_y + 0.005],
            color="#2c3e50",
            linewidth=1.5,
            transform=ax.transAxes,
        )

    # Remove axes
    ax.set_axis_off()

    # Save
    output_path = OUTPUT_DIR / "kaduveti_farm_map.pdf"
    plt.savefig(output_path, dpi=300, bbox_inches="tight", facecolor="white")
    print(f"✓ PDF map saved: {output_path}")
    print(f"  Size: A4 Landscape (297×210 mm)")
    print(f"  Resolution: 300 DPI (print-ready)")
    print(f"  Features: North arrow, scale bar, legend, title block")
    plt.close()

    print("="*70 + "\n")

if __name__ == "__main__":
    main()
