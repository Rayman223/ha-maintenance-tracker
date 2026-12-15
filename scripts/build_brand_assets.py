#!/usr/bin/env python3
"""Generate the Appliance Care icon for the Marketplace and README.

Usage: ``python scripts/build_brand_assets.py``
Install Pillow with ``python -m pip install -r requirements-brand.txt`` in a
separate virtual environment.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT / "custom_components" / "appliance_care" / "brand"

BACKGROUND = "#132D3F"
APPLIANCE = "#F5FAFC"
ACCENT = "#67E8BE"


def _draw(size: int) -> Image.Image:
    """Draw a front-loading appliance with a maintenance check badge."""
    # Compose at four times the standard size for antialiased edges in both exports.
    scale = 4
    canvas = 256 * scale
    image = Image.new("RGBA", (canvas, canvas))
    draw = ImageDraw.Draw(image)

    def coords(*values: int) -> tuple[int, ...]:
        return tuple(value * scale for value in values)

    draw.rounded_rectangle(
        (0, 0, canvas - 1, canvas - 1), radius=56 * scale, fill=BACKGROUND
    )
    draw.rounded_rectangle(coords(53, 38, 182, 203), radius=22 * scale, fill=APPLIANCE)
    draw.rectangle(coords(53, 78, 182, 85), fill=BACKGROUND)
    draw.rounded_rectangle(coords(71, 54, 105, 64), radius=5 * scale, fill=BACKGROUND)
    draw.ellipse(coords(146, 52, 159, 65), fill=BACKGROUND)
    draw.ellipse(coords(77, 97, 158, 178), fill=BACKGROUND)
    draw.ellipse(coords(89, 109, 146, 166), fill=ACCENT)

    # The dark border keeps the badge distinct where it overlaps the appliance.
    draw.ellipse(coords(136, 136, 231, 231), fill=BACKGROUND)
    draw.ellipse(coords(146, 146, 221, 221), fill=ACCENT)
    check = [(167, 183), (179, 195), (200, 173)]
    draw.line([coords(x, y) for x, y in check], fill=BACKGROUND, width=11 * scale)
    for x, y in check:
        draw.ellipse(coords(x - 5, y - 5, x + 5, y + 5), fill=BACKGROUND)

    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    """Write icon.png and icon@2x.png."""
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    for size, name in ((256, "icon.png"), (512, "icon@2x.png")):
        target = BRAND_DIR / name
        _draw(size).save(target, "PNG", optimize=True)
        print(f"Wrote {target.relative_to(ROOT)} ({size}x{size})")


if __name__ == "__main__":
    main()
