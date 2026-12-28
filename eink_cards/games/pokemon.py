"""Pokemon, from TCGdex (https://tcgdex.dev). Free, no account."""

import urllib.parse

from .. import web
from .base import Card, CardSet, Game

API = "https://api.tcgdex.net/v2/en"
FILTERS = {  # how TCGdex describes each kind
    "pokemon": ("category", "Pokemon"),
    "supporter": ("trainerType", "Supporter"),
    "item": ("trainerType", "Item"),
    "tool": ("trainerType", "Tool"),
    "stadium": ("trainerType", "Stadium"),
    "energy": ("category", "Energy"),
}


def _ids(cards: list[dict]) -> list[str]:
    return [card["id"] for card in cards if card.get("image")]


class Pokemon(Game):
    name = "pokemon"
    title = "Pokemon"
    kinds = (*FILTERS, "other")
    default_kinds = ("pokemon",)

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

    def _kind_ids(self, kind: str) -> list[str]:
        if kind == "other":  # trainers that have no type, mostly from the oldest sets
            typed = {card_id for name, (field, _) in FILTERS.items() if field == "trainerType"
                     for card_id in self._kind_ids(name)}
            return [card_id for card_id in self._listed("trainer", "category", "Trainer")
                    if card_id not in typed]
        return self._listed(kind, *FILTERS[kind])

    def _listed(self, name: str, field: str, value: str) -> list[str]:
        query = urllib.parse.urlencode({field: f"eq:{value}"})
        return web.cached(f"pokemon/lists/kind-{name}",
                          lambda: _ids(web.download_json(f"{API}/cards?{query}")))

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        key = web.safe_name(set_id)
        ids = web.cached(f"pokemon/lists/set-{key}",
                         lambda: _ids(web.download_json(f"{API}/sets/{key}")["cards"]))
        if set(kinds) == set(self.kinds):
            return ids
        wanted = set(self.all_ids(kinds))
        return [card_id for card_id in ids if card_id in wanted]

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        if set(kinds) == set(self.kinds):
            return web.cached("pokemon/lists/cards",
                              lambda: _ids(web.download_json(f"{API}/cards")))
        return [card_id for kind in kinds for card_id in self._kind_ids(kind)]
