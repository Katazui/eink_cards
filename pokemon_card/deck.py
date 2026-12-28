"""The `cards` list in deck.toml: card ids, "set:ID" for a whole set, or "all"."""

import re
import tomllib
from pathlib import Path

from . import catalog
from .catalog import CatalogError


def expand(entries: list[str]) -> list[str]:
    """Turn the entries into card ids, in order and without repeats."""
    ids: list[str] = []
    for entry in entries:
        if entry == "all":
            ids += catalog.all_ids()
        elif entry.startswith("set:"):
            ids += catalog.set_ids(entry.removeprefix("set:"))
        else:
            ids.append(entry)
    if not ids:
        raise ValueError("there are no cards in deck.toml; add one with the add command")
    return list(dict.fromkeys(ids))


def describe(entry: str) -> str:
    """Check that an entry exists, and return its name for the comment."""
    if entry == "all":
        return "every card with an image"
    if entry.startswith("set:"):
        set_id = entry.removeprefix("set:")
        count = len(catalog.set_ids(set_id))
        if not count:
            raise CatalogError(f"TCGdex has no images for set {set_id}")
        return f"{count} cards"
    card = catalog.get_card(entry)
    if not card.image_url:
        raise CatalogError(f"TCGdex has no image for {card.name} ({card.id})")
    return f"{card.name}, {card.set_name}"


def add(path: Path, entry: str) -> str | None:
    """Add an entry to deck.toml, keeping comments. None if already there."""
    text = path.read_text()
    before = tomllib.loads(text)["cards"]
    if entry in before:
        return None
    name = " ".join(describe(entry).split())
    start = re.search(r"^cards\s*=\s*\[", text, re.M)
    end = re.compile(r"^\s*\]", re.M).search(text, start.end()) if start else None
    if not end:
        raise ValueError("write the cards in deck.toml one per line, with ] on its own line")
    body = text[:end.start()].rstrip()
    line = f'    "{entry}",  # {name}\n'
    updated = f"{body}\n{line}{text[end.start():].lstrip()}"
    try:
        correct = tomllib.loads(updated)["cards"] == [*before, entry]
    except tomllib.TOMLDecodeError:
        correct = False
    if not correct:
        raise ValueError("could not edit deck.toml safely; is the last card missing its comma?")
    catalog._save(path, updated.encode())
    return name
