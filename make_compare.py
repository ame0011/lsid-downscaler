"""Generate comparison images of bicubic and LSID downscaling results.

The bicubic baseline is computed in linear RGB space (same input and color
space as the LSID processing) so the side-by-side comparison isolates the
LSID algorithm from the color-space processing.
"""
from PIL import Image, ImageDraw
import numpy as np

from lsid_downscaler import load_image, srgb_from_linear


def bicubic_linear(linear, size):
    """Bicubic resize in linear RGB space.

    linear: float64 (H, W, C) array in [0, 255].
    Returns an sRGB-encoded RGB Image of the given size.
    """
    lin8 = np.clip(np.round(linear), 0, 255).astype(np.uint8)
    resized = Image.fromarray(lin8).resize(size, Image.BICUBIC)
    srgb = srgb_from_linear(np.asarray(resized, dtype=np.float64) / 255.0) * 255.0
    return Image.fromarray(np.clip(np.round(srgb), 0, 255).astype(np.uint8))


def side_by_side(imgs, labels, out_path, scale=4):
    # upscale each small image for display
    panels = []
    for im, lab in zip(imgs, labels):
        w, h = im.size
        disp = im.resize((w * scale, h * scale), Image.NEAREST)
        # add label bar
        bar = Image.new("RGB", (disp.size[0], 28), (25, 25, 25))
        d = ImageDraw.Draw(bar)
        d.text((8, 6), lab, fill=(255, 255, 255))
        panels.append((disp, bar))
    W = sum(p[0].size[0] for p in panels) + 10 * len(panels)
    H = max(p[0].size[1] for p in panels) + 28
    canvas = Image.new("RGB", (W, H), (40, 40, 40))
    x = 10
    for disp, bar in panels:
        canvas.paste(bar, (x, 0))
        canvas.paste(disp, (x, 28))
        x += disp.size[0] + 10
    canvas.save(out_path)
    print("saved", out_path, canvas.size)


def main():
    linear, _ = load_image("testsets/test_input.png")  # same linear input as the LSID path
    lsid4 = Image.open("results/out_lsid_s4.png")
    lsid8 = Image.open("results/out_lsid_s8.png")

    bic4 = bicubic_linear(linear, (192, 256))
    bic8 = bicubic_linear(linear, (96, 128))

    side_by_side([bic4, lsid4], ["Bicubic 4x (linear)", "LSID 4x (alpha=5, K=3)"], "results/compare_s4.png", scale=2)
    side_by_side([bic8, lsid8], ["Bicubic 8x (linear)", "LSID 8x (alpha=5, K=3)"], "results/compare_s8.png", scale=4)
    print("done")


if __name__ == "__main__":
    main()
