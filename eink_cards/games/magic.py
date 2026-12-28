"""Magic: The Gathering, from Scryfall (https://scryfall.com/docs/api). Free, no account.

Scryfall allows two searches or name lookups a second, and asks that card images
are not cropped, stretched, sharpened or recoloured (see `unaltered`).

There are too many cards to list with their kinds, so `all_ids` gives every name
as an id such as name=Lightning+Bolt. Its kind is only known once looked up.
"""

import json
import time
import urllib.parse

from .. import web
from .base import Card, CardSet, Game

API = "https://api.scryfall.com"
BY_NAME = "name="
PAUSE = 0.6


def _kind(card: dict) -> str:
    # An artifact creature counts as a creature, so the order matters. For cards
    # with two halves, the first half decides.
    front = (card.get("type_line") or "").split("//")[0].lower()
    return next((kind for kind in Magic.kinds if kind in front), "other")


def _image(card: dict) -> str | None:
    if card.get("image_status") in ("missing", "placeholder"):
        return None
    front = card if "image_uris" in card else (card.get("card_faces") or [{}])[0]
    return front.get("image_uris", {}).get("large")


def _id(card: dict) -> str:
    return f"{card['set']}-{card['collector_number']}"


def _search(query: str, **options) -> list[dict]:
    url = f"{API}/cards/search?{urllib.parse.urlencode({'q': query, **options})}"
    found = []
    while url:
        try:
            page = web.download_json(url)
        except web.CatalogError as error:
            if error.status == 404:  # how Scryfall says "no matches"
                return found
            raise
        found += page["data"]
        url = page.get("next_page") if page.get("has_more") else None
        time.sleep(PAUSE)
    return found


class Magic(Game):
    name = "magic"
    title = "Magic: The Gathering"
    kinds = ("creature", "planeswalker", "battle", "land", "artifact", "enchantment", "instant",
             "sorcery", "other")
    default_kinds = ("creature", "planeswalker")
    unaltered = True

    def card(self, card_id: str) -> Card:
        if card_id.startswith(BY_NAME):
            path = f"named?exact={card_id.removeprefix(BY_NAME)}"
        else:
            set_code, dash, number = card_id.partition("-")
            if not dash:
                raise web.CatalogError(f"{card_id!r} is not a Magic card id, such as lea-161")
            path = f"{web.safe_name(set_code.lower())}/{web.safe_name(number)}"

        def fetch() -> dict:
            card = web.download_json(f"{API}/cards/{path}")
            time.sleep(PAUSE)
            data = {"id": _id(card), "name": card["name"], "set_name": card["set_name"],
                    "number": card["collector_number"], "rarity": card["rarity"].capitalize(),
                    "image_url": _image(card), "kind": _kind(card)}
            # Also save it under its own id, which is what its image is saved as.
            web.save(web.CACHE / "magic" / "cards" / f"{web.safe_name(data['id'])}.json",
                     json.dumps(data).encode())
            return data

        return Card(game=self.name,
                    **web.cached(f"magic/cards/{web.safe_name(card_id)}", fetch, days=None))

    def kind_unknown(self, card_id: str) -> bool:
        return card_id.startswith(BY_NAME)

    def search(self, text: str) -> list[tuple[str, str, str]]:
        name = text.replace('"', "").replace("\\", "")
        return [(_id(card), card["name"], card["set_name"])
                for card in _search(f'name:"{name}"') if _image(card)]

    def sets(self) -> list[CardSet]:
        return [CardSet(*item) for item in web.cached("magic/lists/sets", lambda: [
            [item["code"], item["name"], item["card_count"]]
            for item in web.download_json(f"{API}/sets")["data"]])]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        key = web.safe_name(set_id.lower())
        rows = web.cached(f"magic/lists/set-{key}", lambda: [
            [_id(card), _kind(card)]
            for card in _search(f'set:"{key}"', unique="prints", order="set") if _image(card)])
        if not rows:
            raise web.CatalogError(f"there is no Magic set with id {set_id!r}")
        return [card_id for card_id, kind in rows if kind in kinds]

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        names = web.cached("magic/lists/names",
                           lambda: web.download_json(f"{API}/catalog/card-names")["data"])
        return [BY_NAME + urllib.parse.quote_plus(name) for name in names]
