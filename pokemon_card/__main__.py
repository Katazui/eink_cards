"""Command line: python -m pokemon_card --help"""

import argparse
import json
import random
import sys
import time
import tomllib
from pathlib import Path

from PIL import Image

from . import catalog, deck, sample
from .catalog import CatalogError
from .display import DisplayError, show
from .dither import METHODS
from .panels import PANELS, get_panel
from .render import BACKGROUNDS, FITS, Frame, canvas_size, render, to_frame

ROOT = Path(__file__).resolve().parent.parent
STATE = catalog.CACHE / "state.json"
MIN_MINUTES = 3  # Waveshare advises at least 180 s between refreshes


def _next_card(cards: list[str]) -> str:
    """The card after the last one shown, remembered between runs."""
    try:
        position = json.loads(STATE.read_text())["position"] + 1
    except (OSError, ValueError, KeyError):
        position = 0
    position %= len(cards)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"position": position}))
    return cards[position]


def _output(frame: Frame, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        frame.preview().save(out)
        print(f"Saved {out}")
    else:
        show(frame)


def _show_card(card_id: str, args) -> None:
    card = catalog.get_card(card_id)
    print(f"{card.name} ({card.id})", flush=True)
    _output(_render(catalog.get_image(card), card.lines(), args), args.out)


def _render(image: Image.Image, lines: list[str], args) -> Frame:
    return render(image, lines if args.caption else [], get_panel(args.panel), args.dither,
                  args.orientation, args.flip, args.fit, args.background)


def _slideshow(cards: list[str], args) -> None:
    if args.minutes < MIN_MINUTES:
        raise ValueError(f"--minutes must be at least {MIN_MINUTES} to protect the panel")
    if args.shuffle:
        random.shuffle(cards)
    while True:
        for card_id in cards:
            try:
                _show_card(card_id, args)
            except CatalogError as error:
                # One missing card or a network drop should not end the show.
                print(f"Skipped {card_id}: {error}", file=sys.stderr)
                time.sleep(10)
                continue
            time.sleep(args.minutes * 60)


def _parser(config: dict) -> argparse.ArgumentParser:
    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("--panel", default=config["panel"], choices=PANELS)
    look.add_argument("--dither", default=config["dither"], choices=METHODS)
    look.add_argument("--orientation", default=config["orientation"],
                      choices=("portrait", "landscape"))
    look.add_argument("--flip", action=argparse.BooleanOptionalAction, default=config["flip"])
    look.add_argument("--fit", default=config["fit"], choices=FITS,
                      help="whole card, or fill the screen by cropping or stretching")
    look.add_argument("--background", default=config["background"], choices=BACKGROUNDS,
                      help="colour around a whole card")
    look.add_argument("--caption", action=argparse.BooleanOptionalAction,
                      default=config["caption"], help="add the name, set and rarity")
    look.add_argument("--out", metavar="PNG", help="save a preview instead of using the panel")

    parser = argparse.ArgumentParser(prog="python -m pokemon_card",
                                     description="Show Pokemon cards on an e-ink display.")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("show", parents=[look], help="show one card")
    one.add_argument("card", help="card id such as base1-4, or 'sample' for the offline test card")
    commands.add_parser("next", parents=[look], help="show the next card in deck.toml")
    slides = commands.add_parser("slideshow", parents=[look], help="keep changing cards")
    slides.add_argument("--minutes", type=float, default=10)
    slides.add_argument("--shuffle", action="store_true")
    source = slides.add_mutually_exclusive_group()
    source.add_argument("--set", dest="set_id", help="use a whole set, such as base1")
    source.add_argument("--all", action="store_true", help="use every card that has an image")
    commands.add_parser("clear", parents=[look], help="blank the panel, for storage")
    find = commands.add_parser("search", help="find card ids by name")
    find.add_argument("name")
    more = commands.add_parser("add", help="add cards to deck.toml")
    more.add_argument("entries", nargs="+", metavar="CARD",
                      help="a card id, set:ID for a whole set, or all")
    sets = commands.add_parser("sets", help="list set ids")
    sets.add_argument("name", nargs="?", default="", help="only sets whose name contains this")
    commands.add_parser("panels", help="list supported panels")
    return parser


def main(argv: list[str] | None = None) -> int:
    config = {"dither": "floyd", "orientation": "portrait", "flip": False, "caption": False,
              "fit": "whole", "background": "white"}
    config |= tomllib.loads((ROOT / "deck.toml").read_text())
    args = _parser(config).parse_args(argv)
    try:
        if args.command == "panels":
            for panel in PANELS.values():
                print(f"{panel.name:12} {panel.width}x{panel.height}  {panel.title}")
        elif args.command == "search":
            for card in catalog.search(args.name):
                print(f"{card['id']:16} {card['name']}")
        elif args.command == "sets":
            for item in catalog.sets():
                if args.name.lower() in item["name"].lower():
                    print(f"{item['id']:12} {item['cardCount']['total']:4} cards  {item['name']}")
        elif args.command == "add":
            for entry in args.entries:
                name = deck.add(ROOT / "deck.toml", entry)
                print(f"Added {entry} ({name})" if name else f"{entry} is already in deck.toml")
        elif args.command == "clear":
            panel = get_panel(args.panel)
            blank = Image.new("RGB", canvas_size(panel, args.orientation), "white")
            _output(to_frame(blank, panel, "none"), args.out)
        elif args.command == "show" and args.card == "sample":
            _output(_render(sample.sample_card(), sample.LINES, args), args.out)
        elif args.command == "show":
            _show_card(args.card, args)
        elif args.command == "next":
            _show_card(_next_card(deck.expand(config["cards"])), args)
        elif args.command == "slideshow":
            entries = config["cards"]
            if args.set_id:
                entries = [f"set:{args.set_id}"]
            elif args.all:
                entries = ["all"]
            _slideshow(deck.expand(entries), args)
    except (CatalogError, DisplayError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
