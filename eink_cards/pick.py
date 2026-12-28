"""Turns what a person types (a name, an id or an entry) into deck entries."""

import re
import sys

from .games import GAMES
from .web import CatalogError

PAGE = 15


def _is_id(word: str) -> bool:
    return "-" in word and any(letter.isdigit() for letter in word)


def _by_id(text: str) -> str | None:
    for game in GAMES.values():
        try:
            return game.card(text).ref
        except CatalogError:
            continue
    return None


def find(text: str, games: list[str]) -> list[tuple[str, str, str]]:
    """(entry, name, set name) of matching cards, exact names first."""
    found, errors = [], []
    for name in games:
        try:
            found += [(f"{name}:{card_id}", card, set_name)
                      for card_id, card, set_name in GAMES[name].search(text)]
        except CatalogError as error:
            errors.append(f"no {GAMES[name].title} results: {error}")
    if errors and not found:
        raise CatalogError("; ".join(errors))
    for error in errors:
        print(error, file=sys.stderr)
    return sorted(found, key=lambda item: item[1].lower() != text.lower())


def _ask(text: str, found: list[tuple[str, str, str]]) -> str:
    print(f"{len(found)} cards match {text!r}:")
    shown = 0
    while True:
        for number, (entry, name, set_name) in enumerate(found[shown:shown + PAGE], shown + 1):
            print(f"{number:4}  {name}, {set_name}  ({entry})")
        shown = min(shown + PAGE, len(found))
        more = "Enter for more, " if shown < len(found) else ""
        while True:
            try:
                answer = input(f"Number of the card, {more}q to cancel: ").strip().lower()
            except EOFError:
                answer = "q"
            if answer == "q":
                raise KeyboardInterrupt
            if answer.isdecimal() and 1 <= int(answer) <= shown:
                return found[int(answer) - 1][0]
            if not answer and more:
                break
            print("Type one of the numbers above.")


def one(text: str, games: list[str]) -> str:
    """The single entry the text means, asking if several cards match."""
    if ":" in text or text == "all":
        return text
    if text in GAMES:
        return f"{text}:all"
    if _is_id(text) and " " not in text:
        entry = _by_id(text)
        if entry:
            return entry
    found = find(text, games)
    if not found:
        raise CatalogError(f"no card matches {text!r}")
    if len(found) == 1:
        return found[0][0]
    if not sys.stdin.isatty():
        raise CatalogError(f"{len(found)} cards match {text!r}; choose an id from: "
                           f"eink_cards search {text}")
    return _ask(text, found)


def several(words: list[str], games: list[str]) -> list[str]:
    """Entries for a list of ids, or for one name typed without quotes."""
    if all(":" in word or word == "all" or word in GAMES or _is_id(word) for word in words):
        return [one(word, games) for word in words]
    # A quoted name counts as one word, so allow several of those too.
    if len(words) > 1 and any(re.search(r"\s", word) for word in words):
        return [one(word, games) for word in words]
    return [one(" ".join(words), games)]
