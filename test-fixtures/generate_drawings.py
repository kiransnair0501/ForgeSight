from __future__ import annotations

import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).parent
OUTPUT = ROOT / "engineering-drawings"


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default()
    navy = (24, 39, 52)
    teal = (15, 118, 110)
    gray = (115, 130, 140)

    for index in range(1, 9):
        image = Image.new("RGB", (1600, 1100), "white")
        drawing = ImageDraw.Draw(image)
        x = 95 + index * 5
        y = 90 + index * 3
        width = 1030 - index * 12
        height = 660 - index * 8

        drawing.rectangle((x, y, x + width, y + height), outline=navy, width=5)
        drawing.line((x + width // 2, y - 35, x + width // 2, y + height + 35), fill=gray, width=2)
        drawing.line((x - 35, y + height // 2, x + width + 35, y + height // 2), fill=gray, width=2)
        drawing.ellipse((x + 260 + index * 4, y + 180, x + 410 + index * 4, y + 330), outline=navy, width=5)
        drawing.ellipse((x + 660 - index * 3, y + 190, x + 790 - index * 3, y + 320), outline=navy, width=5)
        drawing.rounded_rectangle((x + 420, y + 430, x + 690, y + 535), radius=15, outline=navy, width=5)
        drawing.line((x + 260, y + 255, x + 130, y + 255), fill=navy, width=3)
        drawing.line((x + 410 + index * 4, y + 255, x + 610, y + 255), fill=navy, width=3)
        drawing.line((x + 790 - index * 3, y + 255, x + 930, y + 255), fill=navy, width=3)
        drawing.text((x + 20, y + 20), f"PART-{index:03d} / REV {chr(64 + index)}", fill=teal, font=font)
        drawing.text((x + 20, y + height - 35), f"MATERIAL: ALUMINUM 6061    SCALE: 1:{index + 1}", fill=gray, font=font)

        block_x, block_y = 1190, 790
        drawing.rectangle((block_x, block_y, 1510, 1000), outline=navy, width=3)
        drawing.line((block_x, block_y + 42, 1510, block_y + 42), fill=navy, width=2)
        drawing.line((block_x, block_y + 88, 1510, block_y + 88), fill=navy, width=2)
        drawing.text((block_x + 15, block_y + 14), "ENGINEERING DRAWING", fill=navy, font=font)
        drawing.text((block_x + 15, block_y + 58), f"DWG-{2026 + index:04d}", fill=teal, font=font)
        drawing.text((block_x + 15, block_y + 104), f"LOT TEST {index}", fill=gray, font=font)
        drawing.text((block_x + 15, block_y + 150), "UNITS: mm", fill=gray, font=font)
        drawing.text((block_x + 15, block_y + 196), "TOL: +/- 0.10", fill=gray, font=font)
        image.save(OUTPUT / f"bracket_variant_{index:02d}.png", dpi=(150, 150))

    archive = ROOT / "engineering-drawing-test-pack.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for image_path in sorted(OUTPUT.glob("*.png")):
            zip_file.write(image_path, image_path.name)
    print(f"Created {len(list(OUTPUT.glob('*.png')))} drawings and {archive}")


if __name__ == "__main__":
    main()
