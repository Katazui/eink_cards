#!/usr/bin/env python3
"""Check that this Pi is ready to drive the panel. Changes nothing.

    .venv/bin/python tools/doctor.py
"""

import importlib.util
import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards import battery  # noqa: E402
from eink_cards.panels import PANELS  # noqa: E402

problems = 0


def check(name: str, ok: bool, fix: str) -> None:
    global problems
    problems += not ok
    print(f"[{'ok' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n       fix: {fix}"))


def importable(name: str) -> bool:
    # Only looked for, not imported: importing a driver's libraries can take hold
    # of the panel's pins while the slideshow is using them.
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


model = Path("/proc/device-tree/model")
print("Board:", model.read_text().strip("\0") if model.exists() else "not a Raspberry Pi")
deck = ROOT / "deck.toml"
name = tomllib.loads((deck if deck.exists() else ROOT / "deck.example.toml").read_text())["panel"]
print("Panel in deck.toml:", name)

check("The panel is one this project knows", name in PANELS, "eink_cards panels lists them")
module = PANELS[name].module if name in PANELS else name
spi = Path("/dev/spidev0.0")
check("SPI is on", spi.exists(), "./setup.sh, then reboot if it still fails")
if spi.exists():
    check("You may use SPI", os.access(spi, os.R_OK | os.W_OK),
          "sudo usermod -aG spi,gpio $USER, then log in again")
for library, package in (("PIL", "pillow"), ("spidev", "python3-spidev"),
                         ("gpiozero", "python3-gpiozero"), ("lgpio", "python3-lgpio")):
    check(f"Python module {library}", importable(library), f"./setup.sh installs {package}")
driver = ROOT / f"vendor/waveshare_epd/{module}.py"
check("Waveshare driver", driver.exists(), f".venv/bin/python tools/fetch_driver.py {name}")
if driver.exists():
    # Some drivers import more than the rest, such as RPi.GPIO.
    packages = {"RPi": "python3-rpi-lgpio", "distutils": "python3-setuptools"}
    for library in sorted(set(re.findall(r"^(?:import|from)\s+([A-Za-z_]\w*)",
                                         driver.read_text(errors="replace"), re.M))):
        if library not in ("PIL", "logging"):
            check(f"The driver's module {library}", importable(library),
                  f"sudo apt-get install {packages.get(library, 'python3-' + library.lower())}")

if battery.DEVICE.exists():  # I2C is on, so there may be a PiSugar battery
    try:
        print("Battery:", battery.read())
    except battery.BatteryError as error:
        print(f"Battery: {error}\n         (This only matters if you fitted one.)")

print("\nThis cannot tell whether the panel is wired correctly. To check that, run:"
      "\n  .venv/bin/python tools/test_pattern.py" if not problems
      else f"\n{problems} problem(s) to fix.")
sys.exit(bool(problems))
