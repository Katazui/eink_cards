"""Disney Lorcana, from Lorcast (https://lorcast.com/docs/api). Free, no account.

Lorcast asks for a short pause between requests and for its data to be kept for
at least a day, and says once a week is enough for card lists. So this downloads
the sets once a week, one request a set with a pause between, and answers
everything from them.
"""

import re
import time

from .. import web
from .base import Card, CardSet, Game

API = "https://api.lorcast.com/v0"
PAUSE = 0.1  # seconds between requests, as Lorcast asks


def _image(card: dict) -> str | None:
    # The list names the AVIF pictures, which the Pi's Pillow cannot open. The
    # full-size JPG that Lorcast documents has the same address but for two words.
    large = ((card.get("image_uris") or {}).get("digital") or {}).get("large")
    if not large or "/large/" not in large or ".avif" not in large:
        return None
    return large.replace("/large/", "/full/").replace(".avif", ".jpg")


def _fetch() -> list[list]:
    rows = []
    for item in web.download_json(f"{API}/sets")["results"]:
        time.sleep(PAUSE)
        code = item["code"]
        for card in web.download_json(f"{API}/sets/{web.safe_name(code)}/cards"):
            image = _image(card)
            number = re.sub(r"[\s/\\]+", "_", str(card["collector_number"]))
            if not image or card.get("lang", "en") != "en":
                continue
            name = " - ".join(part for part in (card["name"], card.get("version")) if part)
            rarity = (card.get("rarity") or "").replace("_", " ").capitalize() or None
            rows.append([f"{code}-{number}", name, card["type"][0].lower(), code, item["name"],
                         number, rarity, image])
    return rows


class Lorcana(Game):
    name = "lorcana"
    title = "Disney Lorcana"
    kinds = ("character", "action", "item", "location")
    default_kinds = ("character",)

    def _index(self) -> list[list]:
        return web.cached("lorcana/lists/cards", _fetch)

    def card(self, card_id: str) -> Card:
        for found, name, kind, _, set_name, number, rarity, image in self._index():
            if found.lower() == card_id.lower():
                return Card(self.name, found, name, set_name, number, rarity, image, kind)
        raise web.CatalogError(f"there is no Lorcana card with id {card_id!r}")

    def search(self, text: str) -> list[tuple[str, str, str]]:
        return [(row[0], row[1], row[4]) for row in self._index()
                if text.lower() in row[1].lower()]

    def sets(self) -> list[CardSet]:
        found: dict[str, list] = {}
        for row in self._index():
            found.setdefault(row[3], [row[4], 0])[1] += 1
        return [CardSet(code, name, count) for code, (name, count) in found.items()]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        rows = [row for row in self._index() if row[3].lower() == set_id.lower()]
        if not rows:
            raise web.CatalogError(f"there is no Lorcana set with id {set_id!r}")
        return [row[0] for row in rows if row[2] in kinds]

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        return [row[0] for row in self._index() if row[2] in kinds]
