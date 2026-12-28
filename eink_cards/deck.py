"""The `cards` list in deck.toml. catalog.py describes the entries."""

import re
import tomllib
from pathlib import Path

from . import catalog, web


def expand(entries: list[str]) -> list[str]:
    """Turn the entries into full card ids, in order and without repeats."""
    refs = list(dict.fromkeys(ref for entry in entries for ref in catalog.expand(entry)))
    if not refs:
        raise ValueError("there are no cards to show; add some with the add command")
    return refs


def describe(entry: str) -> str:
    """Check that an entry exists, and return its name for the comment."""
    if entry == "all" or catalog.parse(entry)[1] != "card":
        count = len(catalog.expand(entry))
        if not count:
            raise web.CatalogError(f"there are no images for {entry}")
        return f"{count} cards"
    card = catalog.get_card(entry)
    if not card.image_url:
        raise web.CatalogError(f"there is no image for {card.name} ({card.ref})")
    return f"{card.name}, {card.set_name}"


def add(path: Path, entry: str) -> str | None:
    """Add an entry to deck.toml, keeping comments. None if already there."""
    entry = catalog.full_name(entry)
    text = path.read_text()
    before = tomllib.loads(text)["cards"]
    if entry in map(catalog.full_name, before):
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
    web.save(path, updated.encode())
    return name
