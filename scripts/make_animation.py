"""Generate an animated WebP comparing several images, one frame each.

Each frame shows one input image for 1 second with a label bar at the
bottom; labels default to the file name and can be overridden per frame
with --label. Animated WebP requires all frames to share the same
dimensions, so frames of differing sizes are rejected. The output loops
infinitely.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONT_PATH = ROOT / "fonts" / "Roboto-Bold.ttf"

DURATION_MS = 1000
BAR_HEIGHT = 48
BACKGROUND = (25, 25, 25)
FOREGROUND = (255, 255, 255)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Generate an animated WebP comparing the given images")
    ap.add_argument("inputs", nargs="+", help="input image paths, one per frame, in order")
    ap.add_argument("--label", "-l", action="append",
                    help="frame label, repeat once per input (default: file name)")
    ap.add_argument("--output", "-o", required=True, help="output WebP path")
    args = ap.parse_args()

    if args.label is not None and len(args.label) != len(args.inputs):
        ap.error(f"--label takes one label per input ({len(args.inputs)} inputs, {len(args.label)} labels given)")

    return args


def load_font(size: int = 28) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    if not FONT_PATH.exists():
        raise SystemExit(f"font not found: {FONT_PATH}\nrun `mise run fonts` to download it")
    return ImageFont.truetype(FONT_PATH, size)


def make_frame(image: Image.Image, label: str, font: ImageFont.ImageFont | ImageFont.FreeTypeFont) -> Image.Image:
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
    args = parse_args()
    labels = args.label if args.label is not None else [Path(path).stem for path in args.inputs]

    images = [Image.open(path).convert("RGB") for path in args.inputs]
    if len({image.size for image in images}) > 1:
        details = "\n".join(f"  {path}: {image.size[0]}x{image.size[1]}" for path, image in zip(args.inputs, images))
        raise SystemExit(f"all frames must have the same dimensions, but the inputs differ:\n{details}")

    font = load_font()
    frames = [make_frame(image, label, font) for image, label in zip(images, labels)]

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        output,
        format="WEBP",
        save_all=True,
        append_images=frames[1:],
        duration=DURATION_MS,
        loop=0,
        lossless=True,
        quality=100,
        method=6,
    )

    size = output.stat().st_size
    print(f"saved {output} ({frames[0].size[0]}x{frames[0].size[1]}, {len(frames)} frames, {size} bytes)")


if __name__ == "__main__":
    main()
