#!/usr/bin/env python3
"""Save every dither side by side as out/dithers.png, each with a part of it three times larger.

    .venv/bin/python tools/compare_dithers.py                      # the made-up test card
    .venv/bin/python tools/compare_dithers.py onepiece:OP01-001    # a card, as your panel shows it
    .venv/bin/python tools/compare_dithers.py --panel epd4in0e     # on another panel
    .venv/bin/python tools/compare_dithers.py --docs               # redraw the README's pictures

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
from eink_cards.panels import CHOICES, Look, Panel, get_panel  # noqa: E402
from eink_cards.render import render  # noqa: E402

# The README shows one panel of each kind where the dithers differ most.
DOCS = {"epd3in52": "dither-mono.png", "epd3in7": "dither-grays.png", "epd4in0e": "dither-colours.png"}
GAP, LABEL, ZOOM = 16, 34, 3
CENTRE = (0.5, 0.3)  # of the part shown larger: where a card's picture usually is
PAPER, TEXT = "#2b2d31", "#e8e8e8"


def closer(shot: Image.Image) -> Image.Image:
    """A part of the screen with every pixel made ZOOM times larger, as wide as the screen."""
    side = shot.width // ZOOM
    left = int(shot.width * CENTRE[0]) - side // 2
    top = int(shot.height * CENTRE[1]) - side // 2
    part = shot.crop((left, top, left + side, top + side))
    return part.resize((side * ZOOM, side * ZOOM), Image.Resampling.NEAREST)


def sheet(card: Image.Image, panel: Panel, look: Look) -> Image.Image:
    shots = [(method, render(card, [], panel, replace(look, dither=method)).preview())
             for method in CHOICES["dither"]]
    width, height = shots[0][1].size
    page = Image.new("RGB", (GAP + (width + GAP) * len(shots),
                             LABEL + height + GAP + width // ZOOM * ZOOM + GAP), PAPER)
    draw = ImageDraw.Draw(page)
    for i, (method, shot) in enumerate(shots):
        x = GAP + i * (width + GAP)
        draw.text((x + width // 2, 6), method, font=ImageFont.load_default(20), fill=TEXT,
                  anchor="ma")
        page.paste(shot, (x, LABEL))
        page.paste(closer(shot), (x, LABEL + height + GAP))
    return page


parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("card", nargs="?", help="an entry such as onepiece:OP01-001")
parser.add_argument("--panel", help="a panel other than your own")
parser.add_argument("--docs", action="store_true", help="redraw the README's pictures in docs/")
args = parser.parse_args()

if args.docs:
    if args.card:
        sys.exit("Error: the README's pictures show only the made-up card; leave the card out.")
    for name, file in DOCS.items():
        panel = get_panel(name)
        sheet(sample.sample_card(), panel, panel.look).save(ROOT / "docs" / file, optimize=True)
        print(f"Saved docs/{file}")
    sys.exit()

config = settings.load()
try:
    panel = get_panel(args.panel or config["panel"])
    card = catalog.get_image(catalog.get_card(args.card)) if args.card else sample.sample_card()
except (ValueError, catalog.CatalogError) as error:
    sys.exit(f"Error: {error}")

(ROOT / "out").mkdir(exist_ok=True)
sheet(card, panel, settings.look_for(panel, config)).save(ROOT / "out" / "dithers.png")
print("Saved out/dithers.png")
