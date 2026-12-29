"""Finds cards and images in any game.

Entries, as used in deck.toml and on the command line:
    pokemon:base1-4      one card
    onepiece:set:OP01    a whole set
    onepiece:all         a whole game
    all                  every game
Without a game (base1-4, set:base1), Pokemon is meant.
"""

import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from PIL import Image

from . import web
from .games import DEFAULT, GAMES, Card, Game
from .web import CatalogError

# How many saved images are kept, and how many bytes of them, which the command
# line sets from `keep` in deck.toml. The oldest are deleted beyond either; 0 is
# no limit of that sort.
keep = 1000  # about 300 MB
keep_bytes = 0
FREE = 1_000_000_000  # always left free on the disk, whatever `keep` says: a full one stops the Pi
SLACK = 0.01  # at a limit in bytes this much is cleared at once, so not every card has to count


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
        try:
            _trim(path)
        except OSError as error:  # tidying must never stop a card from being shown
            print(f"Could not tidy the saved cards: {error}", file=sys.stderr)
    try:
        with Image.open(path) as image:
            image.load()
            return image.copy()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        path.unlink(missing_ok=True)  # damaged download; the next try fetches it again
        raise CatalogError(f"the image for {card.ref} was damaged: {error}") from error


def room() -> int:
    """How many bytes of images this Pi's disk can hold, leaving FREE."""
    held = sum(path.stat().st_size for path in web.CACHE.glob("*/images/*"))
    return held + shutil.disk_usage(web.CACHE).free - FREE


def _trim(new: Path) -> None:
    """Delete the oldest images beyond `keep`, or when the disk is nearly full.

    Counting every file takes seconds once there are tens of thousands, so the
    count and bytes are noted in cache/images.json and only checked against the
    files when a limit seems reached. Deleting by hand makes the note too high,
    never too low, which costs one more check and nothing else.
    """
    note = web.CACHE / "images.json"
    short = FREE - shutil.disk_usage(web.CACHE).free
    try:
        count, size = json.loads(note.read_text())
        count, size = count + 1, size + new.stat().st_size
        sure = False
    except (OSError, ValueError, TypeError):
        count = size = 0
        sure = True  # nothing noted yet
    if sure or short > 0 or (keep and count > keep) or (keep_bytes and size > keep_bytes):
        images = []
        for path in web.CACHE.glob("*/images/*"):
            try:
                found = path.stat()
            except OSError:  # deleted meanwhile by another command
                continue
            images.append((found.st_mtime, found.st_size, path))
        images.sort(key=lambda image: image[:2])
        count, size = len(images), sum(image[1] for image in images)
        most = size
        if keep_bytes and size > keep_bytes:
            most = keep_bytes * (1 - SLACK)
        if short > 0:
            most = min(most, size - short)
        for _, length, old in images:
            if old == new or (count <= (keep or count) and size <= most):
                break  # the card about to be shown always stays
            old.unlink(missing_ok=True)
            count, size = count - 1, size - length
    web.save(note, json.dumps([count, size]).encode())
