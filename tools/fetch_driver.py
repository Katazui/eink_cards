#!/usr/bin/env python3
"""Download Waveshare's driver for a panel into vendor/ (not kept in git).

    .venv/bin/python tools/fetch_driver.py epd3in7
    .venv/bin/python tools/fetch_driver.py all        # every supported panel
"""

import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards.panels import PANELS  # noqa: E402

# Pinned so a change on Waveshare's side cannot break or alter this project.
COMMIT = "d28b3c4cfc78eef1c6cd6e6e3013654e449d2864"
REPO = f"https://raw.githubusercontent.com/waveshareteam/e-Paper/{COMMIT}"
LIBRARY = "RaspberryPi_JetsonNano/python/lib/waveshare_epd"
# Drivers that Waveshare keeps outside its main library, and the folder of each.
# Only those that use the main library's epdconfig.py are listed.
ELSEWHERE = {
    "epd1in54g": "1in54_e-Paper_G", "epd1in54g_V2": "1in54_e-Paper_G",
    "epd2in13g_V2": "2in13_e-Paper_G", "epd2in9g": "2.9inch_e-Paper_G",
    "epd3in52b": "3in52_e-Paper_B", "epd3in5g": "3in5_e-Paper_G",
    "epd3in5g_V2": "3in5_e-Paper_G", "epd3in6e": "3.6inch_e-Paper_E",
    "epd3in7g": "3in7_e-Paper_G", "epd3in97": "3in97_e-Paper",
    "epd4in0e": "4inch_e-Paper_E", "epd4in2g": "4in2_e-Paper_G",
    "epd5in0": "5inch_e-Paper", "epd5in83g": "5in83_e-Paper_G",
    "epd7in5h": "7in5_e-Paper_H", "epd7in5h_V2": "7in5_e-Paper_H",
    "epd10in2g": "10in2_e-Paper_G",
}
TARGET = ROOT / "vendor" / "waveshare_epd"


def address(module: str) -> str:
    folder = ELSEWHERE.get(module)
    library = f"E-paper_Separate_Program/{folder}/{LIBRARY}" if folder else LIBRARY
    return f"{REPO}/{library}/{module}.py"


def fetch(modules: list[str]) -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    (TARGET / "__init__.py").touch()
    stamp = TARGET / "COMMIT"
    if not stamp.exists() or stamp.read_text() != COMMIT:
        for old in TARGET.glob("epd*.py"):  # from another commit, so not to be mixed in
            old.unlink()
    stamp.write_text(COMMIT)
    for module in dict.fromkeys(["epdconfig", *modules]):
        path = TARGET / f"{module}.py"
        if path.exists():  # a commit never changes, so neither does this file
            continue
        try:
            with urllib.request.urlopen(address(module), timeout=30) as response:
                data = response.read()
        except urllib.error.HTTPError as error:
            sys.exit(f"Error: Waveshare has no driver called {module} (HTTP {error.code}); "
                     "see the panels with: eink_cards panels")
        except OSError as error:
            sys.exit(f"Error: could not download {module}: {error}")
        # Rename into place so a dropped connection cannot leave half a driver.
        part = path.with_name(path.name + ".part")
        part.write_bytes(data)
        part.replace(path)
        print(f"Fetched {module}")


if __name__ == "__main__":
    wanted = sys.argv[1:] or ["epd3in7"]
    if wanted == ["all"]:
        wanted = list(PANELS)
    if not all(name in PANELS or re.fullmatch(r"epd\w+", name) for name in wanted):
        sys.exit(__doc__)
    # A panel that shares another panel's driver is known by its own name.
    fetch([PANELS[name].module if name in PANELS else name for name in wanted])
