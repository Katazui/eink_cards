"""One Piece, from OPTCG API (https://optcgapi.com). Free, no account.

One person pays for that server and asks people to go easy on it, so this
downloads the full card lists once a week and answers everything from them.
"""

import re
import sys
import urllib.parse
from pathlib import PurePosixPath

from .. import web
from .base import Card, CardSet, Game

API = "https://optcgapi.com/api"
PROMO = "PROMO"
RARITIES = {"L": "Leader", "C": "Common", "UC": "Uncommon", "R": "Rare", "SR": "Super Rare",
            "SEC": "Secret Rare", "TR": "Treasure Rare", "PR": "Promo", "P": "Promo"}


def _rows(cards: list[dict], promo: bool = False) -> list[dict]:
    rows = []
    for card in cards:
        url = card.get("card_image")
        if not url:
            continue
        # card_image_id repeats for different artwork, so use the file name.
        stem = PurePosixPath(urllib.parse.unquote(urllib.parse.urlsplit(url).path)).stem
        rows.append({
            "id": re.sub(r"\s+", "_", stem),
            "name": card["card_name"],
            "number": card["card_set_id"],
            "set_id": PROMO if promo else card["set_id"],
            "set_name": card["set_name"],
            "rarity": RARITIES.get(card["rarity"], card["rarity"]),
            "image": url,
            "kind": card["card_type"].lower(),
        })
    return rows


def _fetch() -> list[dict]:
    rows = _rows(web.download_json(f"{API}/allSetCards/"))
    rows += _rows(web.download_json(f"{API}/allSTCards/"))
    try:
        # The documented name, allPromoCards, does not work (December 2026).
        rows += _rows(web.download_json(f"{API}/allPromos/"), promo=True)
    except web.CatalogError as error:
        print(f"One Piece promo cards are missing: {error}", file=sys.stderr)
    return rows


class OnePiece(Game):
    name = "onepiece"
    title = "One Piece"
    kinds = ("leader", "character", "event", "stage")
    default_kinds = ("leader", "character")

    def _index(self) -> list[dict]:
        return web.cached("onepiece/lists/index", _fetch)

    def card(self, card_id: str) -> Card:
        for row in self._index():
            if row["id"].lower() == card_id.lower():
                return Card(self.name, row["id"], row["name"], row["set_name"], row["number"],
                            row["rarity"], row["image"], row["kind"])
        raise web.CatalogError(f"there is no One Piece card with id {card_id!r}")

    def search(self, text: str) -> list[tuple[str, str, str]]:
        found = {row["id"]: (row["name"], row["set_name"]) for row in reversed(self._index())
                 if text.lower() in row["name"].lower()}
        return [(card_id, *names) for card_id, names in reversed(found.items())]

    def sets(self) -> list[CardSet]:
        found: dict[str, list] = {}
        for row in self._index():
            found.setdefault(row["set_id"], [row["set_name"], set()])[1].add(row["id"])
        return [CardSet(set_id, name, len(ids)) for set_id, (name, ids) in found.items()]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        rows = [row for row in self._index() if row["set_id"].lower() == set_id.lower()]
        if not rows:
            raise web.CatalogError(f"there is no One Piece set with id {set_id!r}")
        return sorted({row["id"] for row in rows if row["kind"] in kinds})

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        return list(dict.fromkeys(row["id"] for row in self._index() if row["kind"] in kinds))
