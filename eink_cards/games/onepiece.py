"""One Piece, from DotGG (https://onepiece.gg). Free, no account.

Bandai's own pictures have SAMPLE printed across the card, and the other free
services, and TCGplayer too, pass them on as they are. DotGG's English pictures
have had the word taken out. Its list is not a documented service, so go easy on
it: this asks for the whole list in one request, once a week, and answers
everything from that.
"""

import html
import re
import urllib.parse
from collections import Counter

from .. import web
from .base import Card, CardSet, Game

LIST = "https://api.dotgg.gg/cgfw/getcards?game=onepiece&mode=indexed"
IMAGES = "https://static.dotgg.gg/onepiece/card"
OLD_SETS = {"PROMO": "P", "OPPR": "P"}  # how the services used before named the promos
OLD_LISTS = ("index.json", "cards.json", "tcgcsv.json")  # those services' lists
RARITIES = {"L": "Leader", "C": "Common", "UC": "Uncommon", "R": "Rare", "SR": "Super Rare",
            "SEC": "Secret Rare", "TR": "Treasure Rare", "PR": "Promo", "P": "Promo",
            "SP CARD": "Special"}


def _key(set_id: str) -> str:
    """OP-01, op01 and OP01 are the same set."""
    key = re.sub(r"[^A-Z0-9]", "", set_id.upper())
    return OLD_SETS.get(key, key)


def _set_name(text: str | None) -> str:
    """Romance Dawn, from -Romance Dawn- [OP-01]."""
    text = re.sub(r"\s*\[[^\]]*\]\s*$", "", html.unescape(text or "")).strip()
    inside = re.search(r"-\s*(.+?)\s*-$", text)
    return (inside.group(1) if inside else text) or "Promotion cards"


def _fetch() -> list[dict]:
    answer = web.download_json(LIST)
    rows = []
    for values in answer["data"]:
        card = dict(zip(answer["names"], values))
        kind = (card["cardType"] or "").lower()
        # The Japanese printings still say SAMPLE, faintly. DON!! cards are not a kind.
        if card["language"] != "en" or kind not in OnePiece.kinds:
            continue
        try:
            name = web.safe_name(card["id"])
        except web.CatalogError:
            continue
        rows.append({
            "id": card["id"],  # OP01-001, and OP01-001_p1 for its other printings
            "name": html.unescape(card["name"]),
            "number": card["id_normal"],
            "set_id": _key(card["set"] or "P"),
            "set_name": _set_name(card["CardSets"]),
            "rarity": RARITIES.get(card["rarity"], card["rarity"]),
            "image": f"{IMAGES}/{urllib.parse.quote(name, safe='%')}.webp",
            "kind": kind,
        })
    if not rows:
        raise web.CatalogError("the One Piece list arrived without cards")
    # Pictures saved from the services used before say SAMPLE; let them be fetched again.
    old = [web.CACHE / "onepiece" / "lists" / name for name in OLD_LISTS]
    if any(path.exists() for path in old):
        for image in (web.CACHE / "onepiece" / "images").glob("*"):
            image.unlink(missing_ok=True)
        for path in old:
            path.unlink(missing_ok=True)
    return rows


class OnePiece(Game):
    name = "onepiece"
    title = "One Piece"
    kinds = ("leader", "character", "event", "stage")
    default_kinds = ("leader", "character")

    def _index(self) -> list[dict]:
        return web.cached("onepiece/lists/dotgg", _fetch)

    def card(self, card_id: str) -> Card:
        # An id whose ending is not known (a printing no longer listed, or an id from
        # a service used before, such as OP01-001_454513) shows the plain card.
        for wanted in dict.fromkeys((card_id.lower(), card_id.partition("_")[0].lower())):
            for row in self._index():
                if row["id"].lower() == wanted:
                    return Card(self.name, row["id"], row["name"], row["set_name"],
                                row["number"], row["rarity"], row["image"], row["kind"])
        raise web.CatalogError(f"there is no One Piece card with id {card_id!r}")

    def search(self, text: str) -> list[tuple[str, str, str]]:
        return [(row["id"], row["name"], row["set_name"]) for row in self._index()
                if text.lower() in row["name"].lower()]

    def sets(self) -> list[CardSet]:
        found: dict[str, Counter] = {}
        for row in self._index():
            found.setdefault(row["set_id"], Counter())[row["set_name"]] += 1
        # A set also holds a few cards reprinted elsewhere; most carry its own name.
        return [CardSet(set_id, "Promotion cards" if set_id == "P" else names.most_common(1)[0][0],
                        sum(names.values())) for set_id, names in found.items()]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        rows = [row for row in self._index() if row["set_id"] == _key(set_id)]
        if not rows:
            raise web.CatalogError(f"there is no One Piece set with id {set_id!r}")
        return sorted(row["id"] for row in rows if row["kind"] in kinds)

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        return [row["id"] for row in self._index() if row["kind"] in kinds]
