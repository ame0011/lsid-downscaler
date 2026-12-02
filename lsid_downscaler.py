#!/usr/bin/env python3
"""LSID (Large Scale Image Downscaling) - reference implementation.

Based on the paper:
  "High-Quality and Large-Scale Image Downscaling for Modern Display Devices"
  Suvrojit Mitra, G B Kevin Arjun, Sanjay Ghosh (IIT Kharagpur)
  arXiv:2510.24334v1, Oct 2025

Pipeline (per paper Section III):
  1. Guide image G: uniform average filter with a (2n+1)x(2n+1) kernel on the
     input, then subsample at the centre of every n x n block, where
     n = ceil(scale) is the integer block size (Section IV-D takes the ceiling
     of a non-integer factor as the neighborhood). The output size is
     round(H/scale) x round(W/scale), which matches the dimensions of the
     paper's non-integer figures (2040x1152 -> 233x132 at 8.75, 215x121 at 9.5).
     The filtered values are averaged in linear light and only quantized to 8-bit
     integers in the display domain when used as co-occurrence lookup keys.
  2. Co-occurrence profile learning: for each channel, build a 256x256 matrix
     C(a, b) = number of times intensity pair (a, b) occurs within the K-neighborhood
     S(i) = i + [-K, K]^2 of any pixel. Normalize by max(C) -> Cnorm in [0, 1].
  3. Co-occurrence guided kernel filtering: for each output pixel p, weight every
     input pixel j in the n x n window mapped to p by
         w_j = exp(alpha * Cnorm(G8(p), I8(j)))
     where G8 and I8 are the guide and input values quantized to 8-bit display
     intensities, and set J(p) = sum(w_j * I(j)) / sum(w_j) with I(j) the
     linear-light value being averaged.

Color handling:
  - Image processing is performed in linear RGB (per ImageMagick's guidance that
    downscaling should be done in linear RGB to avoid gamma artifacts).
  - Input: if an ICC profile is embedded, it is used to convert to sRGB
    (ImageCms.profileToProfile, PERCEPTUAL intent); otherwise the image is
    assumed to be sRGB. The pixel values are then linearized with the sRGB
    transfer function (EOTF) and converted to a float64 array on a 0-255 scale.
  - Output: the linear result is converted back to sRGB (ETRF) and, if the
    input had an ICC profile, converted to that color space and the original
    profile is embedded in the output. If the input had no profile, the output
    is saved without one (assumed sRGB on display).
  - The co-occurrence matrix is defined on 8-bit intensity values, so the lookup
    keys (the guide value and each input pixel's value) are quantized in the
    display domain rather than in linear light. Quantizing linear values collapses
    the shadow range -- sRGB 0-63 fits into only 14 linear integers -- which
    flattens the co-occurrence rows and degrades the filter toward a box average
    in dark areas. The weighted average itself stays in linear light.

Note on interpretation:
  - The paper does not give an exact pseudocode for the (2n+1)-kernel guide image
    (the phrase "non-overlapping regions" is ambiguous). We apply the uniform
    average filter to the whole input and sample it at the centre of each
    n x n block. Sampling at the block's top-left corner instead would make
    G(p) describe a region shifted (n-1)/2 pixels up-left of the block it
    weights.
  - Non-integer scale is only described in one sentence (Section IV-D: "first
    selecting the neighborhood using ceiling value of the non-integer factor and
    then adapting the scheme of co-occurrence guided kernel filtering"), with no
    pseudocode. We take n = ceil(scale) as the window size and anchor output
    pixel p at round(p * scale) in the input. Consecutive windows then overlap by
    about n - scale pixels (0 overlap when scale is an integer), and border
    windows are clamped rather than dropped, so no input pixel is discarded.
    For an integer scale the anchors are exactly p * scale, so behaviour is
    identical to the s x s block partition.
  - Color images are processed per channel (co-occurrence matrices computed per
    channel, as the algorithm is defined for scalar intensity).
"""
import argparse
import io
import math
import time

import numpy as np
from PIL import Image, ImageCms
from scipy.ndimage import uniform_filter


def srgb_to_linear(v):
    """sRGB transfer function (EOTF). v is in [0, 1]."""
    return np.where(v < 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def srgb_from_linear(v):
    """sRGB inverse transfer function (ETRF). v is in [0, 1]."""
    return np.where(v < 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)


def quantize_intensity(linear):
    """Quantize linear-light values (0-255 scale) to 8-bit display intensities.

    These are the integer keys the co-occurrence matrix is indexed by, and the
    matrix is defined on 8-bit intensity values, so the conversion to the display
    domain happens before rounding. See the module docstring for why quantizing in
    linear light is wrong.
    """
    srgb = srgb_from_linear(np.clip(linear, 0.0, 255.0) / 255.0) * 255.0
    return np.clip(np.round(srgb), 0, 255).astype(np.int32)


def profile_from_bytes(icc):
    """Open an ICC profile given as raw bytes (ImageCms needs a file-like object)."""
    return ImageCms.getOpenProfile(io.BytesIO(icc))


def load_image(path):
    """Load an image and convert it to linear RGB.

    Returns (linear, original_profile):
      linear: float64 array of shape (H, W, C), linear RGB values on a 0-255 scale
      original_profile: bytes of the input's embedded ICC profile, or None
    """
    img = Image.open(path)
    icc = img.info.get("icc_profile")
    srgb_profile = ImageCms.createProfile("sRGB")
    if icc is not None:
        try:
            input_profile = profile_from_bytes(icc)
            img = ImageCms.profileToProfile(
                img, input_profile, srgb_profile, outputMode="RGB"
            )
            original_profile = icc
        except (ImageCms.PyCMSError, OSError) as e:
            print(f"warning: could not convert embedded profile to sRGB ({e}); assuming sRGB")
            if img.mode != "RGB":
                img = img.convert("RGB")
            original_profile = None
    else:
        if img.mode != "RGB":
            img = img.convert("RGB")
        original_profile = None
    arr = np.asarray(img, dtype=np.float64) / 255.0
    linear = srgb_to_linear(arr) * 255.0
    return linear, original_profile


def cooccurrence_matrix(ch_i, K):
    """256x256 co-occurrence matrix for one channel of quantized 8-bit intensities.

    ch_i is an int array of 0-255 display-domain values, i.e. the output of
    quantize_intensity().
    """
    H, W = ch_i.shape
    C = np.zeros((256, 256), dtype=np.int64)
    for dy in range(-K, K + 1):
        for dx in range(-K, K + 1):
            y0 = max(0, -dy)
            x0 = max(0, -dx)
            y1 = min(H, H - dy)
            x1 = min(W, W - dx)
            a = ch_i[y0:y1, x0:x1].reshape(-1)
            b = ch_i[y0 + dy:y1 + dy, x0 + dx:x1 + dx].reshape(-1)
            idx = a * 256 + b
            C += np.bincount(idx, minlength=65536).reshape(256, 256)
    mx = C.max()
    if mx == 0:
        return np.zeros_like(C, dtype=np.float64)
    return C / mx


def block_starts(count, size, scale, n):
    """First input pixel of the n x n window that feeds output pixel p.

    Output pixel p covers the fractional footprint [p*scale, (p+1)*scale), so its
    window is anchored at round(p*scale). Anchoring at p*scale (the window's top
    edge) instead would describe a region centred (n-1)//2 pixels up-left of that
    window, pulling the neighbouring window's content into the weights. The last
    windows are clamped so they stay inside the image; for an integer scale the
    anchors are exactly p*scale.
    """
    starts = np.floor(np.arange(count, dtype=np.float64) * scale + 0.5).astype(np.int64)
    return np.clip(starts, 0, size - n)


def guide_image(img, n, row_start, col_start):
    """Uniform average filter with (2n+1) kernel, sampled at each window's centre.

    The output pixel is built from the n x n window starting at (row_start[p],
    col_start[p]), so the guide pixel that weights it must come from the same
    window. Sampling at off + start keeps the guide aligned, apart from a
    residual half-pixel when n is even. The filter averages linear-light values;
    the sampled result is quantized to display intensities for the lookup.
    """
    H, W = img.shape[:2]
    filt = uniform_filter(img.astype(np.float64), size=(2 * n + 1, 2 * n + 1, 1), mode="reflect")
    off = (n - 1) // 2
    rows = np.clip(row_start + off, 0, H - 1)
    cols = np.clip(col_start + off, 0, W - 1)
    G = filt[np.ix_(rows, cols)]
    return quantize_intensity(G)


def guided_filter(img, img_int, G, Cnorm, n, row_start, col_start, alpha):
    """Co-occurrence guided kernel filtering (vectorized over output pixels).

    img holds the linear-light values that are averaged, img_int their 8-bit
    display-domain quantization used as co-occurrence lookup keys; gathering the
    latter avoids re-evaluating the transfer function per window pixel.
    """
    H, W, C = img.shape
    H2, W2, _ = G.shape
    out = np.zeros((H2, W2, C), dtype=np.float64)
    rows = (row_start[:, None] + np.arange(n)).reshape(H2, 1, n, 1)
    cols = (col_start[:, None] + np.arange(n)).reshape(1, W2, 1, n)
    # (H2, W2, n, n) gather index -> (H2*W2, n*n) blocks, same pixel order as the
    # integer path's reshape
    idx = (rows * W + cols).reshape(H2 * W2, n * n)
    for c in range(C):
        ch = np.ascontiguousarray(img[..., c])  # float64 linear (0-255)
        block_float = ch.reshape(-1)[idx]
        block_int = np.ascontiguousarray(img_int[..., c]).reshape(-1)[idx]
        G_flat = G[..., c].reshape(-1)
        w = np.exp(alpha * Cnorm[c][G_flat[:, None], block_int])  # (N, n*n)
        J = (w * block_float).sum(axis=1) / w.sum(axis=1)
        out[..., c] = J.reshape(H2, W2)
    return out


def lsid_downscale(img, scale, alpha=5.0, K=3, verbose=True):
    t0 = time.time()
    H, W, C = img.shape
    # The paper picks the ceiling of a non-integer factor as the neighborhood
    # size (Section IV-D); for an integer scale n == scale.
    n = math.ceil(scale)
    if n > H or n > W:
        raise ValueError(f"Image ({H}x{W}) is too small for scale {scale}x")
    H2 = int(np.floor(H / scale + 0.5))
    W2 = int(np.floor(W / scale + 0.5))
    if H2 < 1 or W2 < 1:
        raise ValueError(f"Scale {scale}x leaves no output pixel for image ({H}x{W})")

    row_start = block_starts(H2, H, scale, n)
    col_start = block_starts(W2, W, scale, n)

    G = guide_image(img, n, row_start, col_start)
    t1 = time.time()

    # Quantize once: the co-occurrence matrix and the filter's lookup keys share it.
    img_int = quantize_intensity(img)
    Cnorm = np.zeros((C, 256, 256), dtype=np.float64)
    for c in range(C):
        Cnorm[c] = cooccurrence_matrix(img_int[..., c], K)
    t2 = time.time()

    out = guided_filter(img, img_int, G, Cnorm, n, row_start, col_start, alpha)
    t3 = time.time()

    if verbose:
        print(f"scale : {scale}x -> {n}x{n} window (ceil), output {W2}x{H2}")
        print(f"guide image : {G.shape[1]}x{G.shape[0]}  ({t1-t0:.2f}s)")
        print(f"co-occurrence (K={K}, {C}ch) : {t2-t1:.2f}s")
        print(f"guided filter (alpha={alpha}) : {t3-t2:.2f}s")
        print(f"total : {t3-t0:.2f}s")
    return out


def save_image(linear, output, original_profile):
    """Convert linear RGB (float, 0-255) back to sRGB and save.

    If original_profile is given, convert to that color space and embed the
    original ICC profile. If it is None, save the sRGB image without a profile.
    """
    srgb = srgb_from_linear(np.clip(linear, 0, 255) / 255.0) * 255.0
    img = Image.fromarray(np.clip(np.round(srgb), 0, 255).astype(np.uint8))
    if original_profile is not None:
        try:
            srgb_profile = ImageCms.createProfile("sRGB")
            original_profile_obj = profile_from_bytes(original_profile)
            img = ImageCms.profileToProfile(
                img, srgb_profile, original_profile_obj, outputMode="RGB"
            )
            img.info["icc_profile"] = original_profile
        except (ImageCms.PyCMSError, OSError) as e:
            print(f"warning: could not convert back to original profile ({e}); saving as sRGB")
    img.save(output)


def main():
    ap = argparse.ArgumentParser(description="LSID - Large Scale Image Downscaling (arXiv:2510.24334)")
    ap.add_argument("input", help="input image path")
    ap.add_argument("output", help="output image path")
    ap.add_argument("--scale", "-s", type=float, required=True,
                    help="downscaling factor, must be greater than 1; fractional values are accepted (e.g. 4 or 8.75)")
    ap.add_argument("--alpha", "-a", type=float, default=5.0, help="co-occurrence weight strength (default: 5.0)")
    ap.add_argument("--k", "-K", type=int, default=3, help="neighborhood size K (default: 3)")
    args = ap.parse_args()

    if not math.isfinite(args.scale) or args.scale <= 1:
        ap.error("--scale must be a finite number greater than 1")

    img, original_profile = load_image(args.input)
    print(
        f"input : {img.shape[1]}x{img.shape[0]}, mode=RGB, "
        f"profile={'yes' if original_profile is not None else 'no'}"
    )
    out = lsid_downscale(img, args.scale, alpha=args.alpha, K=args.k)
    save_image(out, args.output, original_profile)
    print(f"output: {out.shape[1]}x{out.shape[0]} -> {args.output}")


if __name__ == "__main__":
    main()
