#!/usr/bin/env python3
"""Show every ink as a labelled bar, to check wiring and tune panels.py.

    .venv/bin/python tools/test_pattern.py                  # on the panel
    .venv/bin/python tools/test_pattern.py --out out/t.png  # as a picture
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards import settings  # noqa: E402
from eink_cards.display import DisplayError, show  # noqa: E402
from eink_cards.panels import PANELS, get_panel  # noqa: E402
from eink_cards.render import canvas_size, to_frame  # noqa: E402


def pattern(panel) -> Image.Image:
    width, height = canvas_size(panel, "portrait")
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    solid = height * 2 // 3
    step = solid / len(panel.inks)
    for i, ink in enumerate(panel.inks):
        draw.rectangle((0, int(i * step), width, int((i + 1) * step)), fill=ink.seen)
        text = "white" if sum(ink.seen) < 380 else "black"
        draw.text((8, int(i * step) + 6), ink.name, font=ImageFont.load_default(18), fill=text)
    # A smooth ramp below the solid bars shows how well the dithering works.
    ramp = Image.linear_gradient("L").rotate(90).resize((width, height - solid))
    canvas.paste(ramp.convert("RGB"), (0, solid))
    ImageDraw.Draw(canvas).rectangle((0, 0, width - 1, height - 1), outline="black")
    return canvas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--panel", choices=PANELS, metavar="PANEL",
                        default=settings.load()["panel"], help="default: the one in deck.toml")
    parser.add_argument("--out", metavar="PNG")
    args = parser.parse_args()
    panel = get_panel(args.panel)
    frame = to_frame(pattern(panel), panel)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        frame.preview().save(args.out)
        print(f"Saved {args.out}")
    else:
        try:
            show(frame)
        except DisplayError as error:
            sys.exit(f"Error: {error}")
