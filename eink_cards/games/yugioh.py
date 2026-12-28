"""Yu-Gi-Oh, from YGOPRODeck (https://ygoprodeck.com/api-guide/). Free, no account.

It asks people to store its data and images rather than fetch them again, and
blocks anyone who makes more than 20 requests a second.
"""

import re
import time
import urllib.parse

from .. import web
from .base import Card, CardSet, Game

API = "https://db.ygoprodeck.com/api/v7"
PAGE = 1000  # the full list is 21 MB, too much for a small Pi to read at once


def _kind(card_type: str) -> str:
    for word, kind in (("Spell", "spell"), ("Trap", "trap"), ("Skill", "other"), ("Token", "other")):
        if word in card_type:
            return kind
    return "monster"


def _fetch() -> list[list]:
    rows, offset = [], 0
    while offset is not None:
        page = web.download_json(f"{API}/cardinfo.php?num={PAGE}&offset={offset}")
        for card in page["data"]:
            if card.get("card_images"):
                sets = card.get("card_sets") or [{"set_name": "No set"}]
                rows.append([str(card["id"]), card["name"], _kind(card["type"]),
                             sets[0]["set_name"], card["card_images"][0]["image_url"]])
        meta = page["meta"]
        offset = meta["next_page_offset"] if meta["rows_remaining"] > 0 else None
        time.sleep(0.2)
    return rows


def _slug(set_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", set_name.lower()).strip("-")


class YuGiOh(Game):
    name = "yugioh"
    title = "Yu-Gi-Oh"
    kinds = ("monster", "spell", "trap", "other")
    default_kinds = ("monster",)

    def _index(self) -> list[list]:
        return web.cached("yugioh/lists/cards", _fetch)

    def card(self, card_id: str) -> Card:
        for number, name, kind, set_name, image in self._index():
            if number == card_id:
                return Card(self.name, number, name, set_name, number, None, image, kind)
        raise web.CatalogError(f"there is no Yu-Gi-Oh card with id {card_id!r}")

    def search(self, text: str) -> list[tuple[str, str, str]]:
        return [(number, name, set_name) for number, name, _, set_name, _ in self._index()
                if text.lower() in name.lower()]

    def _sets(self) -> list[list]:
        # Set codes are shared by up to 70 sets, so ids are made from the names.
        return web.cached("yugioh/lists/sets", lambda: [
            [_slug(item["set_name"]), item["set_name"], item["num_of_cards"]]
            for item in web.download_json(f"{API}/cardsets.php")])

    def sets(self) -> list[CardSet]:
        return [CardSet(*item) for item in self._sets()]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        name = next((name for slug, name, _ in self._sets() if slug == set_id.lower()), None)
        if name is None:
            raise web.CatalogError(f"there is no Yu-Gi-Oh set with id {set_id!r}")
        query = urllib.parse.urlencode({"cardset": name})
        rows = web.cached(f"yugioh/lists/set-{web.safe_name(set_id.lower())}", lambda: [
            [str(card["id"]), _kind(card["type"])]
            for card in web.download_json(f"{API}/cardinfo.php?{query}")["data"]])
        return [number for number, kind in rows if kind in kinds]

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        return [row[0] for row in self._index() if row[2] in kinds]
