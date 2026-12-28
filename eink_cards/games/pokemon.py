"""Pokemon, from TCGdex (https://tcgdex.dev). Free, no account."""

import urllib.parse

from .. import web
from .base import Card, CardSet, Game

API = "https://api.tcgdex.net/v2/en"


def _ids(cards: list[dict]) -> list[str]:
    return [card["id"] for card in cards if card.get("image")]


class Pokemon(Game):
    name = "pokemon"
    title = "Pokemon"

    def card(self, card_id: str) -> Card:
        key = web.safe_name(card_id)
        data = web.cached(f"pokemon/cards/{key}",
                          lambda: web.download_json(f"{API}/cards/{key}"), days=None)
        total = data["set"].get("cardCount", {}).get("official")
        rarity, image = data.get("rarity"), data.get("image")
        return Card(
            game=self.name,
            id=data["id"],
            name=data["name"],
            set_name=data["set"]["name"],
            number=f"{data['localId']}/{total}" if total else data["localId"],
            rarity=None if rarity == "None" else rarity,
            image_url=f"{image}/high.png" if image else None,
        )

    def search(self, text: str) -> list[tuple[str, str, str]]:
        found = web.download_json(f"{API}/cards?{urllib.parse.urlencode({'name': text})}")
        sets = {item.id: item.name for item in self.sets()}
        # A card id is its set id, a dash and its number.
        return [(card["id"], card["name"], sets.get(card["id"].rpartition("-")[0], "unknown set"))
                for card in found if card.get("image")]

    def sets(self) -> list[CardSet]:
        data = web.cached("pokemon/lists/sets", lambda: web.download_json(f"{API}/sets"))
        return [CardSet(item["id"], item["name"], item["cardCount"]["total"]) for item in data]

    def set_ids(self, set_id: str) -> list[str]:
        key = web.safe_name(set_id)
        return web.cached(f"pokemon/lists/set-{key}",
                          lambda: _ids(web.download_json(f"{API}/sets/{key}")["cards"]))

    def all_ids(self) -> list[str]:
        return web.cached("pokemon/lists/cards",
                          lambda: _ids(web.download_json(f"{API}/cards")))
