#!/usr/bin/env python3
"""LSID (Large Scale Image Downscaling) - reference implementation.

Based on the paper:
  "High-Quality and Large-Scale Image Downscaling for Modern Display Devices"
  Suvrojit Mitra, G B Kevin Arjun, Sanjay Ghosh (IIT Kharagpur)
  arXiv:2510.24334v1, Oct 2025

Pipeline (per paper Section III):
  1. Guide image G: uniform average filter with a (2s+1)x(2s+1) kernel on the
     input, then subsample at the centre of every s x s block (H' = H/s,
     W' = W/s). Values are rounded to the nearest integer (for co-occurrence
     lookup).
  2. Co-occurrence profile learning: for each channel, build a 256x256 matrix
     C(a, b) = number of times intensity pair (a, b) occurs within the K-neighborhood
     S(i) = i + [-K, K]^2 of any pixel. Normalize by max(C) -> Cnorm in [0, 1].
  3. Co-occurrence guided kernel filtering: for each output pixel p, weight every
     input pixel j in the s x s block mapped to p by
         w_j = exp(alpha * Cnorm(G(p), I(j)))
     and set J(p) = sum(w_j * I(j)) / sum(w_j).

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

Note on interpretation:
  - The paper does not give an exact pseudocode for the (2s+1)-kernel guide image
    (the phrase "non-overlapping regions" is ambiguous). We apply the uniform
    average filter to the whole input and sample it at the centre of each
    s x s block, which yields a guide image of size floor(H/s) x floor(W/s).
    Sampling at the block's top-left corner instead would make G(p) describe a
    region shifted (s-1)/2 pixels up-left of the block it weights. Output pixels
    correspond exactly to s x s blocks in the input (remainder rows/cols at the
    border are ignored).
  - Color images are processed per channel (co-occurrence matrices computed per
    channel, as the algorithm is defined for scalar intensity).
"""
import argparse
import io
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


def cooccurrence_matrix(ch, K):
    """256x256 co-occurrence matrix for one channel (float linear image)."""
    H, W = ch.shape
    C = np.zeros((256, 256), dtype=np.int64)
    ch_i = np.clip(np.round(ch), 0, 255).astype(np.int32)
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


def guide_image(img, s):
    """Uniform average filter with (2s+1) kernel, subsampled at each block's centre.

    Output pixel p is built from the s x s input block starting at (s*i, s*j), so
    the guide pixel that weights it must come from the same block. Sampling the
    filtered image at k*s (the block's top edge) would describe a region centred
    (s-1)//2 pixels up-left of that block, pulling the neighbouring block's
    content into the weights. Sampling at off + k*s keeps the guide aligned,
    apart from a residual half-pixel when s is even.
    """
    filt = uniform_filter(img.astype(np.float64), size=(2 * s + 1, 2 * s + 1, 1), mode="reflect")
    H, W = img.shape[:2]
    off = (s - 1) // 2
    G = filt[off::s, off::s]
    # keep only fully-inside blocks (H//s x W//s); remainder rows/cols are ignored
    G = G[: H // s, : W // s]
    return np.clip(np.round(G), 0, 255).astype(np.int32)


def guided_filter(img, G, Cnorm, s, alpha):
    """Co-occurrence guided kernel filtering (vectorized over output pixels)."""
    H, W, C = img.shape
    H2, W2, _ = G.shape
    out = np.zeros((H2, W2, C), dtype=np.float64)
    for c in range(C):
        ch = img[..., c]  # float64 linear (0-255)
        # (H2, s, W2, s) -> (H2*W2, s*s) blocks
        blocks = ch[:H2 * s, :W2 * s].reshape(H2, s, W2, s).transpose(0, 2, 1, 3)
        block_float = blocks.reshape(H2 * W2, s * s)
        block_int = np.clip(np.round(block_float), 0, 255).astype(np.int32)
        G_flat = G[..., c].reshape(-1)
        w = np.exp(alpha * Cnorm[c][G_flat[:, None], block_int])  # (N, s*s)
        J = (w * block_float).sum(axis=1) / w.sum(axis=1)
        out[..., c] = J.reshape(H2, W2)
    return out


def lsid_downscale(img, scale, alpha=5.0, K=3, verbose=True):
    t0 = time.time()
    H, W, C = img.shape
    if H < scale or W < scale:
        raise ValueError(f"Image ({H}x{W}) is too small for scale {scale}x")

    G = guide_image(img, scale)
    t1 = time.time()

    Cnorm = np.zeros((C, 256, 256), dtype=np.float64)
    for c in range(C):
        Cnorm[c] = cooccurrence_matrix(img[..., c], K)
    t2 = time.time()

    out = guided_filter(img, G, Cnorm, scale, alpha)
    t3 = time.time()

    if verbose:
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
    ap.add_argument("--scale", "-s", type=int, required=True, help="downscaling factor (e.g. 4)")
    ap.add_argument("--alpha", "-a", type=float, default=5.0, help="co-occurrence weight strength (default: 5.0)")
    ap.add_argument("--k", "-K", type=int, default=3, help="neighborhood size K (default: 3)")
    args = ap.parse_args()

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
