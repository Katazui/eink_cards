#!/usr/bin/env python3
"""Save every fit and background side by side as out/fits.png.

    .venv/bin/python tools/compare_fits.py            # the made-up test card
    .venv/bin/python tools/compare_fits.py onepiece:OP01-001
"""

import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards import catalog, sample, settings  # noqa: E402
from eink_cards.panels import get_panel  # noqa: E402
from eink_cards.render import render  # noqa: E402

LOOKS = (("whole", "white"), ("whole", "black"), ("crop", "white"), ("stretch", "white"))
GAP, LABEL = 16, 34

config = settings.load()
panel = get_panel(config["panel"])
base = settings.look_for(panel, config)
try:
    card = catalog.get_image(catalog.get_card(sys.argv[1])) if sys.argv[1:] else sample.sample_card()
except catalog.CatalogError as error:
    sys.exit(f"Error: {error}")

(ROOT / "out").mkdir(exist_ok=True)
shots = []
for fit, background in LOOKS:
    shot = render(card, [], panel, replace(base, fit=fit, background=background)).preview()
    name = f"{fit}-{background}" if fit == "whole" else fit
    shot.save(ROOT / "out" / f"fit-{name}.png")
    shots.append((name.replace("-", ", "), shot))

width, height = shots[0][1].size
sheet = Image.new("RGB", (GAP + (width + GAP) * len(shots), height + LABEL + GAP), "#7a7f87")
draw = ImageDraw.Draw(sheet)
for i, (name, shot) in enumerate(shots):
    x = GAP + i * (width + GAP)
    draw.text((x + width // 2, 6), name, font=ImageFont.load_default(20), fill="white", anchor="ma")
    sheet.paste(shot, (x, LABEL))
sheet.save(ROOT / "out" / "fits.png")
print("Saved out/fits.png")
