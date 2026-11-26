#!/usr/bin/env python3
"""LSID (Large Scale Image Downscaling) - reference implementation.

Based on the paper:
  "High-Quality and Large-Scale Image Downscaling for Modern Display Devices"
  Suvrojit Mitra, G B Kevin Arjun, Sanjay Ghosh (IIT Kharagpur)
  arXiv:2510.24334v1, Oct 2025

Pipeline (per paper Section III):
  1. Guide image G: uniform average filter with a (2s+1)x(2s+1) kernel on the
     input, then subsample every s-th pixel (H' = H/s, W' = W/s). Values are
     rounded to the nearest integer (for co-occurrence lookup).
  2. Co-occurrence profile learning: for each channel, build a 256x256 matrix
     C(a, b) = number of times intensity pair (a, b) occurs within the K-neighborhood
     S(i) = i + [-K, K]^2 of any pixel. Normalize by max(C) -> Cnorm in [0, 1].
  3. Co-occurrence guided kernel filtering: for each output pixel p, weight every
     input pixel j in the s x s block mapped to p by
         w_j = exp(alpha * Cnorm(G(p), I(j)))
     and set J(p) = sum(w_j * I(j)) / sum(w_j).

Note on interpretation:
  - The paper does not give an exact pseudocode for the (2s+1)-kernel guide image
    (the phrase "non-overlapping regions" is ambiguous). We apply the uniform
    average filter to the whole input and sample every s-th pixel, which yields a
    guide image of size floor(H/s) x floor(W/s). Output pixels correspond exactly
    to s x s blocks in the input (remainder rows/cols at the border are ignored).
  - Color images are processed per channel (co-occurrence matrices computed per
    channel, as the algorithm is defined for scalar intensity).
"""
import argparse
import time

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter


def load_image(path):
    img = Image.open(path)
    if img.mode != "RGB":
        img = img.convert("RGB")
    return np.asarray(img, dtype=np.uint8)  # (H, W, C)


def cooccurrence_matrix(ch, K):
    """256x256 co-occurrence matrix for one channel (uint8 image)."""
    H, W = ch.shape
    C = np.zeros((256, 256), dtype=np.int64)
    ch_i = ch.astype(np.int32)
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
    """Uniform average filter with (2s+1) kernel, subsample every s-th pixel."""
    filt = uniform_filter(img.astype(np.float64), size=(2 * s + 1, 2 * s + 1, 1), mode="reflect")
    H, W = img.shape[:2]
    G = filt[::s, ::s]
    # keep only fully-inside blocks (H//s x W//s); remainder rows/cols are ignored
    G = G[: H // s, : W // s]
    return np.round(G).astype(np.int32)


def guided_filter(img, G, Cnorm, s, alpha):
    """Co-occurrence guided kernel filtering (vectorized over output pixels)."""
    H, W, C = img.shape
    H2, W2, _ = G.shape
    out = np.zeros((H2, W2, C), dtype=np.float64)
    for c in range(C):
        ch = img[..., c].astype(np.int32)
        # (H2, s, W2, s) -> (H2*W2, s*s) blocks
        blocks = ch[:H2 * s, :W2 * s].reshape(H2, s, W2, s).transpose(0, 2, 1, 3)
        block_flat = blocks.reshape(H2 * W2, s * s)
        G_flat = G[..., c].reshape(-1)
        w = np.exp(alpha * Cnorm[c][G_flat[:, None], block_flat])  # (N, s*s)
        J = (w * block_flat).sum(axis=1) / w.sum(axis=1)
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
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser(description="LSID - Large Scale Image Downscaling (arXiv:2510.24334)")
    ap.add_argument("input", help="input image path")
    ap.add_argument("output", help="output image path")
    ap.add_argument("--scale", "-s", type=int, required=True, help="downscaling factor (e.g. 4)")
    ap.add_argument("--alpha", "-a", type=float, default=5.0, help="co-occurrence weight strength (default: 5.0)")
    ap.add_argument("--k", "-K", type=int, default=3, help="neighborhood size K (default: 3)")
    args = ap.parse_args()

    img = load_image(args.input)
    print(f"input : {img.shape[1]}x{img.shape[0]}, mode=RGB")
    out = lsid_downscale(img, args.scale, alpha=args.alpha, K=args.k)
    Image.fromarray(out).save(args.output)
    print(f"output: {out.shape[1]}x{out.shape[0]} -> {args.output}")


if __name__ == "__main__":
    main()
