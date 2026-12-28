"""Command line: eink_cards --help"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

from PIL import Image

from . import catalog, deck, sample, settings, web
from .display import DisplayError, show
from .games import GAMES
from .panels import CHOICES, PANELS, get_panel
from .render import Frame, canvas_size, render, to_frame
from .web import CatalogError

EXAMPLES = """examples:
  eink_cards next                         show the next card in your list
  eink_cards show onepiece:OP01-001       show one card
  eink_cards search luffy                 find cards by name
  eink_cards add onepiece:set:OP-01       add a whole set to your list
  eink_cards games onepiece               only show One Piece from now on
  eink_cards games all                    show every game again
  eink_cards shuffle on                   random order from now on
  eink_cards slideshow --minutes 10       keep changing cards

Use "eink_cards COMMAND --help" for a command's options. Your card list and
settings are in deck.toml.
"""


def _shuffled(cards: list[str], last: str | None) -> tuple[int, list[str]]:
    """A random order that does not begin with the card shown last, and its seed."""
    while True:
        seed = random.randrange(2**32)
        order = random.Random(seed).sample(cards, len(cards))
        if len(cards) == 1 or order[0] != last:
            return seed, order


def _next_card(cards: list[str], shuffle: bool = False) -> str:
    """The card after the last one shown, remembered between runs.

    Shuffled, every card comes up once before any comes up again.
    """
    path = web.CACHE / "state.json"
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    if shuffle:
        step, seed = state.get("step", -1) + 1, state.get("seed")
        if seed is None or step >= len(cards) or state.get("count") != len(cards):
            step = 0  # a new round, or the list of cards changed
            seed, order = _shuffled(cards, state.get("last"))
        else:
            order = random.Random(seed).sample(cards, len(cards))
        state |= {"step": step, "seed": seed, "count": len(cards)}
        card = order[step]
    else:
        state["position"] = (state.get("position", -1) + 1) % len(cards)
        card = cards[state["position"]]
    state["last"] = card
    web.save(path, json.dumps(state).encode())
    return card


def _look(args, config: dict):
    chosen = {key: getattr(args, key) for key in CHOICES}
    return settings.look_for(get_panel(args.panel), config, chosen, args.caption)


def _output(frame: Frame, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        frame.preview().save(out)
        print(f"Saved {out}")
    else:
        show(frame)


def _draw(image: Image.Image, lines: list[str], args, config: dict) -> None:
    frame = render(image, lines if args.caption else [], get_panel(args.panel),
                   _look(args, config), args.flip)
    _output(frame, args.out)


def _show_card(ref: str, args, config: dict) -> None:
    card = catalog.get_card(ref)
    print(f"{card.name} ({card.ref})", flush=True)
    _draw(catalog.get_image(card), card.lines(), args, config)


def _games(args, config: dict) -> list[str]:
    return [args.game] if args.game else config["games"]


def _slideshow(args, config: dict) -> None:
    least = get_panel(args.panel).cooldown / 60
    if args.minutes < least:
        raise ValueError(f"--minutes must be at least {least:g} to protect the panel")
    if args.cards and not args.game:
        cards = deck.expand(args.cards)  # asked for by name, so show them whatever the game
    else:
        entries = ["all"] if args.all else args.cards or config["cards"]
        cards = deck.expand(deck.only(entries, _games(args, config)))
    ref = None
    while True:
        # Shuffle again for every round.
        for ref in _shuffled(cards, ref)[1] if args.shuffle else cards:
            try:
                _show_card(ref, args, config)
            except CatalogError as error:
                # One missing card or a network drop should not end the show.
                print(f"Skipped {ref}: {error}", file=sys.stderr)
                time.sleep(10)
                continue
            time.sleep(args.minutes * 60)


def _each_game(args):
    """The chosen games. One service being down does not hide the others."""
    for game in [GAMES[args.game]] if args.game else GAMES.values():
        try:
            yield from ((game, item) for item in (
                game.search(args.name) if args.command == "search" else game.sets()))
        except CatalogError as error:
            print(f"No {game.title} results: {error}", file=sys.stderr)


def _parser(config: dict) -> argparse.ArgumentParser:
    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("--panel", default=config["panel"], choices=PANELS)
    for key, values in CHOICES.items():
        look.add_argument(f"--{key}", choices=values, help="default: deck.toml, then the panel's")
    look.add_argument("--flip", action=argparse.BooleanOptionalAction, default=config["flip"])
    look.add_argument("--caption", action=argparse.BooleanOptionalAction,
                      default=config["caption"], help="add the name, set and rarity")
    look.add_argument("--out", metavar="PNG", help="save a preview instead of using the panel")
    mix = argparse.ArgumentParser(add_help=False)
    mix.add_argument("--shuffle", action=argparse.BooleanOptionalAction,
                     default=config["shuffle"], help="random order, without repeats")
    game = argparse.ArgumentParser(add_help=False)
    game.add_argument("--game", choices=GAMES, help="only this game")

    parser = argparse.ArgumentParser(
        prog="eink_cards", description="Show trading cards on an e-ink display.",
        epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    one = commands.add_parser("show", parents=[look], help="show one card")
    one.add_argument("card", help="such as pokemon:base1-4, or 'sample' for the offline test card")
    commands.add_parser("next", parents=[look, mix, game], help="show the next card in deck.toml")
    slides = commands.add_parser("slideshow", parents=[look, mix, game], help="keep changing cards")
    slides.add_argument("--minutes", type=float, default=10)
    source = slides.add_mutually_exclusive_group()
    source.add_argument("--cards", nargs="+", metavar="CARD",
                        help="use these instead of deck.toml, such as onepiece:set:OP-01")
    source.add_argument("--all", action="store_true", help="use every card that has an image")
    commands.add_parser("clear", parents=[look], help="blank the panel, for storage")
    find = commands.add_parser("search", parents=[game], help="find cards by name")
    find.add_argument("name")
    sets = commands.add_parser("sets", parents=[game], help="list sets")
    sets.add_argument("name", nargs="?", default="", help="only sets whose name contains this")
    more = commands.add_parser("add", help="add cards to deck.toml")
    more.add_argument("entries", nargs="+", metavar="CARD",
                      help="such as onepiece:OP01-001, pokemon:set:base1, onepiece:all or all")
    games = commands.add_parser("games", help="list games, or choose which ones to show")
    games.add_argument("names", nargs="*", metavar="GAME", choices=[*GAMES, "all", []],
                       help=f"{', '.join(GAMES)} or all; leave out to list them")
    shuffle = commands.add_parser("shuffle", help="turn shuffle on or off")
    shuffle.add_argument("state", nargs="?", choices=("on", "off"), help="leave out to see it")
    commands.add_parser("panels", help="list supported panels")
    return parser


def _run(args, config: dict) -> None:
    if args.command == "panels":
        for panel in PANELS.values():
            print(f"{panel.name:12} {panel.width}x{panel.height}  {panel.title}")
    elif args.command == "games":
        if args.names:
            chosen = [name for name in GAMES if name in args.names or "all" in args.names]
            deck.set_option(settings.DECK, "games", chosen)
            config["games"] = chosen
        for game in GAMES.values():
            state = "shown" if game.name in config["games"] else "hidden"
            print(f"{game.name:12} {state:8} {game.title}")
    elif args.command == "shuffle":
        if args.state:
            config["shuffle"] = args.state == "on"
            deck.set_option(settings.DECK, "shuffle", config["shuffle"])
        print(f"Shuffle is {'on' if config['shuffle'] else 'off'}")
    elif args.command == "search":
        for game, (card_id, name) in _each_game(args):
            print(f"{game.name + ':' + card_id:26} {name}")
    elif args.command == "sets":
        for game, item in _each_game(args):
            if args.name.lower() in item.name.lower():
                print(f"{game.name + ':set:' + item.id:26} {item.count:4} cards  {item.name}")
    elif args.command == "add":
        for entry in args.entries:
            name = deck.add(settings.DECK, entry)
            print(f"Added {entry} ({name})" if name else f"{entry} is already in deck.toml")
    elif args.command == "clear":
        panel = get_panel(args.panel)
        blank = Image.new("RGB", canvas_size(panel, _look(args, config).orientation), "white")
        _output(to_frame(blank, panel, "none"), args.out)
    elif args.command == "show" and args.card == "sample":
        _draw(sample.sample_card(), sample.LINES, args, config)
    elif args.command == "show":
        _show_card(args.card, args, config)
    elif args.command == "next":
        _show_card(_next_card(deck.expand(
            deck.only(config["cards"], _games(args, config))), args.shuffle), args, config)
    elif args.command == "slideshow":
        _slideshow(args, config)


def main(argv: list[str] | None = None) -> int:
    try:
        config = settings.load()
        parser = _parser(config)
        args = parser.parse_args(argv)
        if args.command:
            _run(args, config)
        else:
            parser.print_help()
    except (CatalogError, DisplayError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
