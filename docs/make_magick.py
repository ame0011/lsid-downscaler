"""Generate downscaled images with the ImageMagick methods compared in the README.

Runs the documented commands (see the comparison section of README.md) in one
batch, downscaling the input by a fixed factor of 12.5% (1/8):

- box:         `-scale` (moving average)
- ewarobidoux: `-distort Resize` with its default filter
- ewalanczos:  `-filter Lanczos -distort Resize`
- hermite:     `-filter Hermite -distort Resize`

As with the LSID path, the resize runs in linear RGB (`-colorspace RGB`) and
the result is converted back to sRGB. The output path gains the method name
before its extension, so `out.png` yields `out-box.png`, `out-ewarobidoux.png`,
`out-ewalanczos.png` and `out-hermite.png`.
"""

import argparse
import subprocess
from pathlib import Path


SCALE = "12.5%"

# method name -> resize operation, run between -colorspace RGB and -colorspace sRGB
METHODS = {
    "box": ["-scale", SCALE],
    "ewarobidoux": ["-distort", "Resize", SCALE],
    "ewalanczos": ["-filter", "Lanczos", "-distort", "Resize", SCALE],
    "hermite": ["-filter", "Hermite", "-distort", "Resize", SCALE],
}


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Generate ImageMagick downscaled images (box, ewarobidoux, ewalanczos, hermite)"
    )
    ap.add_argument("input", help="input image path")
    ap.add_argument("output", help="output image path; the method name is inserted before the "
                    "extension of each output (e.g. out.png -> out-box.png, out-hermite.png, ...)")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    for method, operation in METHODS.items():
        path = output.with_name(f"{output.stem}-{method}{output.suffix}")
        command = ["magick", args.input, "-colorspace", "RGB", *operation,
                   "-colorspace", "sRGB", "-quality", "100", str(path)]
        try:
            subprocess.run(command, check=True)
        except FileNotFoundError:
            raise SystemExit("error: magick not found, please install ImageMagick 7") from None
        except subprocess.CalledProcessError as error:
            raise SystemExit(f"error: magick failed for {method} (exit code {error.returncode})") from None
        print(f"saved {path}")


if __name__ == "__main__":
    main()
