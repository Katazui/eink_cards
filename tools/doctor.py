#!/usr/bin/env python3
"""Check that this Pi is ready to drive the panel. Changes nothing.

    .venv/bin/python tools/doctor.py
"""

import importlib
import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
problems = 0


def check(name: str, ok: bool, fix: str) -> None:
    global problems
    problems += not ok
    print(f"[{'ok' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n       fix: {fix}"))


def importable(name: str) -> bool:
    try:
        importlib.import_module(name)
        return True
    except ImportError:
        return False


model = Path("/proc/device-tree/model")
print("Board:", model.read_text().strip("\0") if model.exists() else "not a Raspberry Pi")
panel = tomllib.loads((ROOT / "deck.toml").read_text())["panel"]
print("Panel in deck.toml:", panel)

spi = Path("/dev/spidev0.0")
check("SPI is on", spi.exists(), "./setup.sh, then reboot if it still fails")
if spi.exists():
    check("You may use SPI", os.access(spi, os.R_OK | os.W_OK),
          "sudo usermod -aG spi,gpio $USER, then log in again")
for module, package in (("PIL", "pillow"), ("spidev", "python3-spidev"),
                        ("gpiozero", "python3-gpiozero"), ("lgpio", "python3-lgpio")):
    check(f"Python module {module}", importable(module), f"./setup.sh installs {package}")
check("Waveshare driver", (ROOT / f"vendor/waveshare_epd/{panel}.py").exists(),
      f".venv/bin/python tools/fetch_driver.py {panel}")

print("\nThis cannot tell whether the panel is wired correctly. To check that, run:"
      "\n  .venv/bin/python tools/test_pattern.py" if not problems
      else f"\n{problems} problem(s) to fix.")
sys.exit(bool(problems))
