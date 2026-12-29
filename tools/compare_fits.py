#!/usr/bin/env python3
"""Save every fit and background side by side as out/fits.png.

    .venv/bin/python tools/compare_fits.py            # the made-up test card
    .venv/bin/python tools/compare_fits.py onepiece:OP01-001
    .venv/bin/python tools/compare_fits.py --docs     # redraw the README's picture

A picture of a real card is for your own eyes: only the made-up card goes into docs/.
"""

import argparse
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
DOCS = "epd3in7"  # the panel in the README's picture
GAP, LABEL = 16, 34
PAPER, TEXT = "#2b2d31", "#e8e8e8"

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("card", nargs="?", help="an entry such as onepiece:OP01-001")
parser.add_argument("--docs", action="store_true", help="redraw the README's picture in docs/")
args = parser.parse_args()

if args.docs and args.card:
    sys.exit("Error: the README's picture shows only the made-up card; leave the card out.")
folder = ROOT / ("docs" if args.docs else "out")
if args.docs:
    panel = get_panel(DOCS)
    base = panel.look
else:
    config = settings.load()
    panel = get_panel(config["panel"])
    base = settings.look_for(panel, config)
try:
    card = catalog.get_image(catalog.get_card(args.card)) if args.card else sample.sample_card()
except catalog.CatalogError as error:
    sys.exit(f"Error: {error}")

folder.mkdir(exist_ok=True)
shots = []
for fit, background in LOOKS:
    shot = render(card, [], panel, replace(base, fit=fit, background=background)).preview()
    name = f"{fit}-{background}" if fit == "whole" else fit
    if not args.docs:
        shot.save(folder / f"fit-{name}.png")
    shots.append((name.replace("-", ", "), shot))

width, height = shots[0][1].size
sheet = Image.new("RGB", (GAP + (width + GAP) * len(shots), height + LABEL + GAP), PAPER)
draw = ImageDraw.Draw(sheet)
for i, (name, shot) in enumerate(shots):
    x = GAP + i * (width + GAP)
    draw.text((x + width // 2, 6), name, font=ImageFont.load_default(20), fill=TEXT, anchor="ma")
    sheet.paste(shot, (x, LABEL))
sheet.save(folder / "fits.png", optimize=args.docs)
print(f"Saved {folder.name}/fits.png")
