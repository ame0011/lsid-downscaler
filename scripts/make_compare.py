"""Generate comparison images of bicubic and LSID downscaling results.

The bicubic baseline is computed in linear RGB space (same input and color
space as the LSID processing) so the side-by-side comparison isolates the
LSID algorithm from the color-space processing.

Also writes the LSID reference outputs (`results/out_lsid_s4.png`,
`results/out_lsid_s8.png`), which double as golden files for the LSID path.
"""
from PIL import Image, ImageDraw
import numpy as np

from lsid_downscaler import load_image, lsid_downscale, save_image, srgb_from_linear


def bicubic_linear(linear, size):
    """Bicubic resize in linear RGB space.

    linear: float64 (H, W, C) array in [0, 255].
    Returns an sRGB-encoded RGB Image of the given size.

    Each channel is resized as a float32 ("F") image. PIL resizes 8-bit images
    through a quantized input, and linear-light values leave only 13 levels for
    the whole sRGB 0-63 range, which blurs the dark areas of the baseline while
    the LSID path works on floats. Overshoot is left in place and clamped only
    when encoding to sRGB, as real resizers do.
    """
    resized = np.stack(
        [
            np.asarray(
                Image.fromarray(
                    linear[..., c].astype(np.float32), mode="F"
                ).resize(size, Image.BICUBIC),
                dtype=np.float64,
            )
            for c in range(linear.shape[2])
        ],
        axis=2,
    )
    srgb = srgb_from_linear(np.clip(resized, 0.0, 255.0) / 255.0) * 255.0
    return Image.fromarray(np.clip(np.round(srgb), 0, 255).astype(np.uint8))


def lsid_reference(linear, profile, scale, out_path):
    """Downscale with LSID at the given scale, save it, and return the saved image."""
    out = lsid_downscale(linear, scale, verbose=False)
    save_image(out, out_path, profile)
    print("saved", out_path, (out.shape[1], out.shape[0]))
    return Image.open(out_path)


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
    linear, profile = load_image("testsets/test_input.png")  # same linear input as the LSID path
    lsid4 = lsid_reference(linear, profile, 4, "results/out_lsid_s4.png")
    lsid8 = lsid_reference(linear, profile, 8, "results/out_lsid_s8.png")

    # the bicubic baseline is resized to the LSID output size
    bic4 = bicubic_linear(linear, lsid4.size)
    bic8 = bicubic_linear(linear, lsid8.size)

    side_by_side([bic4, lsid4], ["Bicubic 4x (linear)", "LSID 4x (alpha=5, K=3)"], "results/compare_s4.png", scale=2)
    side_by_side([bic8, lsid8], ["Bicubic 8x (linear)", "LSID 8x (alpha=5, K=3)"], "results/compare_s8.png", scale=4)
    print("done")


if __name__ == "__main__":
    main()
