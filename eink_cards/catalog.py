"""Finds cards and images in any game.

Entries, as used in deck.toml and on the command line:
    pokemon:base1-4      one card
    onepiece:set:OP-01   a whole set
    onepiece:all         a whole game
    all                  every game
Without a game (base1-4, set:base1), Pokemon is meant.
"""

from pathlib import PurePosixPath
from urllib.parse import urlsplit

from PIL import Image

from . import web
from .games import DEFAULT, GAMES, Card, Game
from .web import CatalogError

MAX_IMAGES = 1000  # about 300 MB; the oldest are deleted beyond this


def parse(entry: str) -> tuple[Game, str, str]:
    """Split an entry into its game, kind ("card", "set" or "all") and id."""
    head, colon, rest = entry.partition(":")
    if not colon or head == "set":
        head, rest = DEFAULT, entry
    if head not in GAMES:
        raise CatalogError(f"unknown game {head!r}; choose from {', '.join(GAMES)}")
    if rest == "all":
        return GAMES[head], "all", ""
    if rest.startswith("set:"):
        return GAMES[head], "set", rest.removeprefix("set:")
    return GAMES[head], "card", rest


def full_name(entry: str) -> str:
    """The entry with its game spelled out, so equal entries compare equal."""
    if entry == "all":
        return entry
    game, kind, item = parse(entry)
    return ":".join(part for part in (game.name, "" if kind == "card" else kind, item) if part)


def expand(entry: str, kinds: dict[str, tuple[str, ...]] | None = None) -> list[str]:
    """The full card ids an entry stands for.

    `kinds` limits sets and whole games to those kinds of card, by game. A card
    named by itself always counts.
    """
    if entry == "all":
        return [ref for name in GAMES for ref in expand(f"{name}:all", kinds)]
    game, kind, item = parse(entry)
    if kind == "card":
        return [f"{game.name}:{item}"]
    wanted = (kinds or {}).get(game.name, game.kinds)
    ids = game.all_ids(wanted) if kind == "all" else game.set_ids(item, wanted)
    return [f"{game.name}:{card_id}" for card_id in ids]


def get_card(entry: str) -> Card:
    if entry != "all":
        game, kind, item = parse(entry)
        if kind == "card":
            return game.card(item)
    raise CatalogError(f"{entry!r} is not a single card")


def is_wanted(ref: str, card: Card, kinds: dict[str, tuple[str, ...]]) -> bool:
    """False for a card that expand() let through without knowing its kind."""
    game, _, card_id = parse(ref)
    return not game.kind_unknown(card_id) or card.kind in kinds.get(game.name, game.kinds)


def get_image(card: Card) -> Image.Image:
    if not card.image_url:
        raise CatalogError(f"there is no image for {card.name} ({card.ref})")
    suffix = PurePosixPath(urlsplit(card.image_url).path).suffix
    path = web.CACHE / card.game / "images" / f"{web.safe_name(card.id)}{suffix}"
    if not path.exists():
        web.save(path, web.download(card.image_url))
        _trim()
    try:
        with Image.open(path) as image:
            image.load()
            return image.copy()
    except OSError as error:
        path.unlink()  # damaged download; the next try fetches it again
        raise CatalogError(f"the image for {card.ref} was damaged: {error}") from error


def _trim() -> None:
    images = sorted(web.CACHE.glob("*/images/*"), key=lambda p: p.stat().st_mtime)
    for old in images[:-MAX_IMAGES]:
        old.unlink()
