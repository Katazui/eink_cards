"""The `cards` and `games` lists in deck.toml. catalog.py describes the entries."""

import json
import re
import tomllib
from pathlib import Path

from . import catalog, web
from .games import GAMES


def only(entries: list[str], games: list[str]) -> list[str]:
    """The entries that belong to these games."""
    split = [part for entry in entries
             for part in ([f"{name}:all" for name in GAMES] if entry == "all" else [entry])]
    kept = [entry for entry in split if catalog.parse(entry)[0].name in games]
    if not kept:
        raise ValueError(f"there are no {' or '.join(games)} cards in deck.toml; add some with: "
                         f"eink_cards add {games[0]}")
    return kept


def expand(entries: list[str], kinds: dict[str, tuple[str, ...]] | None = None) -> list[str]:
    """Turn the entries into full card ids, in order and without repeats."""
    refs = list(dict.fromkeys(ref for entry in entries for ref in catalog.expand(entry, kinds)))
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
    _save_if(path, updated, tomllib.loads(text) | {"cards": [*before, entry]},
             "is the last card missing its comma?")
    return name


def names(path: Path) -> dict[str, str]:
    """Each entry with the name in the comment beside it."""
    text = path.read_text()
    found = {}
    for entry in tomllib.loads(text)["cards"]:
        comment = re.search(rf'^\s*"{re.escape(entry)}"\s*,?[ \t]*#[ \t]*(.*)$', text, re.M)
        found[entry] = comment[1].strip() if comment else ""
    return found


def _save_if(path: Path, updated: str, expected: dict, advice: str) -> None:
    """Save an edited deck.toml only if it now holds exactly what was meant."""
    try:
        correct = tomllib.loads(updated) == expected
    except tomllib.TOMLDecodeError:
        correct = False
    if not correct:
        raise ValueError(f"could not edit deck.toml safely; {advice}")
    web.save(path, updated.encode())


def remove(path: Path, text: str) -> str:
    """Remove a card by its number in the list, entry or name. Returns the entry."""
    listed = names(path)
    entries = list(listed)
    if text.isdecimal():
        matches = entries[int(text) - 1:int(text)] if int(text) else []
    else:
        matches = [entry for entry in entries if text.lower() in
                   (entry.lower(), entry.lower().partition(":")[2])]
        matches = matches or [entry for entry in entries if text.lower() in listed[entry].lower()]
    if len(matches) != 1:
        problem = f"{len(matches)} cards in your list match" if matches else "nothing in your list matches"
        raise ValueError(f"{problem} {text!r}; see the numbers with: eink_cards cards")
    before = path.read_text()
    updated = re.sub(rf'^\s*"{re.escape(matches[0])}"[ \t]*,?[ \t]*(#.*)?\n', "", before, flags=re.M)
    data = tomllib.loads(before)
    data["cards"] = [entry for entry in data["cards"] if entry != matches[0]]
    _save_if(path, updated, data, "write the cards one per line")
    return matches[0]


def set_option(path: Path, key: str, value) -> None:
    """Change one setting in deck.toml, keeping the rest of the file.

    None turns the setting back into a comment, so its default applies.
    """
    text = path.read_text()
    expected = tomllib.loads(text)
    expected.pop(key, None)
    setting = rf"{key}[ \t]*=[ \t]*(?:\[[^\]\n]*\]|[^#\n]*[^#\s])"
    if value is None:
        updated = re.sub(rf"^(?={setting})", "# ", text, count=1, flags=re.M)
    else:
        expected[key] = value
        line = f"{key} = {json.dumps(value)}"  # JSON and TOML agree on these simple values
        # Prefer the live setting, then a commented-out one, then a new line.
        for start in ("^", "^# "):
            updated, found = re.subn(start + setting, line, text, count=1, flags=re.M)
            if found:
                break
        else:
            updated = f"{line}\n{text}"
    _save_if(path, updated, expected, f"write {key} on a single line")
