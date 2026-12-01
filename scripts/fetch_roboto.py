"""Download Roboto Bold from the googlefonts/roboto-2 GitHub release.

Idempotent: skips the download if the font already exists.
"""

import io
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = ROOT / "fonts" / "Roboto-Bold.ttf"
ZIP_URL = "https://github.com/googlefonts/roboto-2/releases/download/v2.138/roboto-unhinted.zip"


def main() -> int:
    if FONT_PATH.exists():
        print(f"font already present: {FONT_PATH}")
        return 0

    print(f"downloading {ZIP_URL}")
    with urllib.request.urlopen(ZIP_URL) as response:
        data = response.read()

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = [n for n in zf.namelist() if n.endswith(("Roboto-Bold.ttf", "Roboto-Bold.otf"))]
        if not names:
            print(f"error: Roboto-Bold not found in zip (entries: {zf.namelist()})", file=sys.stderr)
            return 1
        entry = names[0]
        FONT_PATH.parent.mkdir(parents=True, exist_ok=True)
        FONT_PATH.write_bytes(zf.read(entry))

    print(f"saved {FONT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
