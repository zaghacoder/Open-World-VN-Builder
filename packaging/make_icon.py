"""Generate the Open World VN Builder application icon (requires Pillow)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps" / "studio" / "assets"


def make(size: int) -> Image.Image:
    scale = size / 512
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (int(24 * scale), int(24 * scale), int(488 * scale), int(488 * scale)),
        radius=int(108 * scale),
        fill=(13, 17, 23, 255),
        outline=(56, 189, 248, 255),
        width=max(2, int(12 * scale)),
    )
    # Horizon and sun.
    draw.rectangle(
        (int(96 * scale), int(258 * scale), int(416 * scale), int(270 * scale)),
        fill=(250, 204, 21, 255),
    )
    draw.ellipse(
        (int(196 * scale), int(142 * scale), int(316 * scale), int(262 * scale)),
        fill=(250, 204, 21, 255),
    )
    draw.rectangle(
        (int(96 * scale), int(264 * scale), int(416 * scale), int(272 * scale)),
        fill=(13, 17, 23, 255),
    )
    # Two waves.
    points_a = [
        (int(92 * scale), int(340 * scale)),
        (int(160 * scale), int(316 * scale)),
        (int(228 * scale), int(340 * scale)),
        (int(296 * scale), int(316 * scale)),
        (int(364 * scale), int(340 * scale)),
        (int(420 * scale), int(324 * scale)),
    ]
    points_b = [
        (int(120 * scale), int(398 * scale)),
        (int(188 * scale), int(374 * scale)),
        (int(256 * scale), int(398 * scale)),
        (int(324 * scale), int(374 * scale)),
        (int(392 * scale), int(398 * scale)),
    ]
    draw.line(points_a, fill=(56, 189, 248, 255), width=max(2, int(18 * scale)), joint="curve")
    draw.line(points_b, fill=(148, 233, 255, 255), width=max(2, int(12 * scale)), joint="curve")
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    large = make(512)
    large.save(OUT / "icon.png")
    large.save(
        OUT / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"wrote {OUT / 'icon.ico'}")


if __name__ == "__main__":
    main()
