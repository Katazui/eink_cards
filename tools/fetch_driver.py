#!/usr/bin/env python3
"""Download Waveshare's driver for a panel into vendor/ (not kept in git).

    .venv/bin/python tools/fetch_driver.py epd3in7
"""

import re
import sys
import urllib.request
from pathlib import Path

# Pinned so a change on Waveshare's side cannot break or alter this project.
COMMIT = "d28b3c4cfc78eef1c6cd6e6e3013654e449d2864"
BASE = (f"https://raw.githubusercontent.com/waveshareteam/e-Paper/{COMMIT}"
        "/RaspberryPi_JetsonNano/python/lib/waveshare_epd")
TARGET = Path(__file__).resolve().parent.parent / "vendor" / "waveshare_epd"


def fetch(names: list[str]) -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    (TARGET / "__init__.py").touch()
    for name in ["epdconfig", *names]:
        with urllib.request.urlopen(f"{BASE}/{name}.py", timeout=30) as response:
            (TARGET / f"{name}.py").write_bytes(response.read())
        print(f"Fetched {name}")


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["epd3in7"]
    if not all(re.fullmatch(r"epd\w+", name) for name in wanted):
        sys.exit(__doc__)
    fetch(wanted)
