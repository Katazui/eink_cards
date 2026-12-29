"""Finds cards and images in any game.

Entries, as used in deck.toml and on the command line:
    pokemon:base1-4      one card
    onepiece:set:OP01    a whole set
    onepiece:all         a whole game
    all                  every game
Without a game (base1-4, set:base1), Pokemon is meant.
"""

from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from PIL import Image

from . import web
from .games import DEFAULT, GAMES, Card, Game
from .web import CatalogError

# How many saved images are kept, which the command line sets from `keep` in
# deck.toml. The oldest are deleted beyond it; 0 keeps every one.
keep = 1000  # about 300 MB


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


def saved_files() -> dict[str, Path]:
    """Every card whose image is on this Pi, and the file it is in."""
    return {f"{name}:{unquote(path.stem)}": path for name in GAMES
            for path in sorted((web.CACHE / name / "images").glob("*")) if path.suffix != ".part"}


def saved() -> list[str]:
    """The ids of every card whose image is on this Pi."""
    return list(saved_files())


def saved_among(entry: str) -> list[str]:
    """The saved cards an entry stands for, of every kind."""
    have = saved()
    if entry == "all":
        return have
    game, kind, item = parse(entry)
    if kind == "all":  # without the game's list: Magic's has names, not ids
        return [ref for ref in have if ref.startswith(f"{game.name}:")]
    ids = game.set_ids(item, game.kinds) if kind == "set" else [item]
    wanted = {f"{game.name}:{card_id}".lower() for card_id in ids}
    found = [ref for ref in have if ref.lower() in wanted]
    if not found and kind == "card":
        try:
            wanted = get_card(entry).ref  # the id may be an older way to write it
        except CatalogError:
            return []
        found = [ref for ref in have if ref == wanted]
    return found


def delete(refs: list[str]) -> int:
    """Delete these cards' saved images. Returns the bytes this frees."""
    files, freed = saved_files(), 0
    for ref in refs:
        freed += files[ref].stat().st_size
        files[ref].unlink()
    return freed


def only_saved(refs: list[str], kinds: dict[str, tuple[str, ...]]) -> list[str]:
    """The saved cards among these."""
    wanted = set(refs)
    unsure = set()  # games whose ids here do not say which printing or kind a card is
    for name, game in GAMES.items():
        if any(game.kind_unknown(ref.partition(":")[2]) for ref in refs
               if ref.startswith(f"{name}:")):
            unsure.add(name)
    found = []
    for ref in saved():
        name = ref.partition(":")[0]
        if ref in wanted:
            found.append(ref)
        elif name in unsure:
            try:
                if get_card(ref).kind in kinds.get(name, GAMES[name].kinds):
                    found.append(ref)
            except CatalogError:
                continue
    return found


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
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        path.unlink(missing_ok=True)  # damaged download; the next try fetches it again
        raise CatalogError(f"the image for {card.ref} was damaged: {error}") from error


def _trim() -> None:
    if not keep:
        return
    images = sorted(web.CACHE.glob("*/images/*"), key=lambda p: p.stat().st_mtime)
    for old in images[:-keep]:
        old.unlink(missing_ok=True)
