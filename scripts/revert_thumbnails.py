#!/usr/bin/env python3
"""Revert over-processed thumbnails to original soft 320×320 appearance."""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageEnhance, ImageFilter

THUMBS = Path(__file__).parent.parent / "data" / "rasters" / "thumbnails"

def revert(src: Path) -> None:
    img = Image.open(src).convert("RGB")
    # Undo colour saturation boost
    img = ImageEnhance.Color(img).enhance(1.0 / 1.20)
    # Undo contrast boost
    img = ImageEnhance.Contrast(img).enhance(1.0 / 1.18)
    # Counteract unsharp mask with a soft Gaussian blur
    img = img.filter(ImageFilter.GaussianBlur(radius=1.0))
    # Downscale back to 320×320 — same as original pipeline
    img = img.resize((320, 320), Image.LANCZOS)
    img.save(src, format="PNG", optimize=True)

def main() -> int:
    pngs = sorted(THUMBS.glob("*.png"))
    print(f"Reverting {len(pngs)} thumbnails to 320×320 …")
    for p in pngs:
        revert(p)
        print(f"  ✓ {p.name}")
    print(f"\n✓ Done")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
