"""Generate an animated WebP comparing downscaling results in docs/images.

Each frame shows one algorithm result for 1 second with a label bar at the
bottom. The output loops infinitely.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent
IMAGES_DIR = ROOT / "docs" / "images"
FONT_PATH = ROOT / "fonts" / "Roboto-Bold.ttf"

FRAMES = [
    ("店内-ewarobidoux.webp", "EWA Robidoux"),
    ("店内-ewalanczos.webp", "EWA Lanczos"),
    ("店内-lsid.webp", "LSID"),
]

OUTPUT = IMAGES_DIR / "店内-compare.webp"
DURATION_MS = 1000
BAR_HEIGHT = 48
BACKGROUND = (25, 25, 25)
FOREGROUND = (255, 255, 255)


def load_font(size: int = 28) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    if not FONT_PATH.exists():
        raise SystemExit(f"font not found: {FONT_PATH}\nrun `mise run fonts` to download it")
    return ImageFont.truetype(FONT_PATH, size)


def make_frame(image_path: Path, label: str, font: ImageFont.ImageFont | ImageFont.FreeTypeFont) -> Image.Image:
    image = Image.open(image_path).convert("RGB")
    width, height = image.size

    canvas = Image.new("RGB", (width, height + BAR_HEIGHT), BACKGROUND)
    canvas.paste(image, (0, 0))

    draw = ImageDraw.Draw(canvas)
    bbox = draw.textbbox((0, 0), label, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (width - text_width) // 2 - bbox[0]
    y = height + (BAR_HEIGHT - text_height) // 2 - bbox[1]
    draw.text((x, y), label, fill=FOREGROUND, font=font)

    return canvas


def main() -> None:
    font = load_font()
    frames = [make_frame(IMAGES_DIR / filename, label, font) for filename, label in FRAMES]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUTPUT,
        format="WEBP",
        save_all=True,
        append_images=frames[1:],
        duration=DURATION_MS,
        loop=0,
        lossless=True,
        quality=100,
        method=6,
    )

    size = OUTPUT.stat().st_size
    print(f"saved {OUTPUT} ({frames[0].size[0]}x{frames[0].size[1]}, {len(frames)} frames, {size} bytes)")


if __name__ == "__main__":
    main()
