#!/usr/bin/env python3
"""Enhance existing satellite thumbnails in-place — T-000030.

Applies PIL UnsharpMask + contrast boost + upscale to 640×640.
No Sentinel-2 re-download needed; works on existing PNGs.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

THUMBS = Path(__file__).parent.parent / "data" / "rasters" / "thumbnails"
TARGET_SIZE = (640, 640)


def enhance(src: Path) -> None:
    img = Image.open(src).convert("RGB")

    # Upscale with high-quality resampling first
    if img.size != TARGET_SIZE:
        img = img.resize(TARGET_SIZE, Image.LANCZOS)

    # Unsharp mask — brings out vegetation edge detail
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=160, threshold=2))

    # Modest contrast boost — satellite true-colour is often flat
    img = ImageEnhance.Contrast(img).enhance(1.18)

    # Slight colour saturation boost so green vs bare soil reads clearly
    img = ImageEnhance.Color(img).enhance(1.20)

    img.save(src, format="PNG", optimize=True)


def main() -> int:
    pngs = sorted(THUMBS.glob("*.png"))
    if not pngs:
        print("⚠  No thumbnails found in", THUMBS)
        return 1

    print(f"Enhancing {len(pngs)} thumbnails → {TARGET_SIZE[0]}×{TARGET_SIZE[1]} px …")
    for p in pngs:
        enhance(p)
        print(f"  ✓ {p.name}")

    print(f"\n✓ Done — {len(pngs)} files updated in {THUMBS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
