"""One Piece, from TCGCSV (https://tcgcsv.com). Free, no account.

TCGCSV is one person's daily copy of TCGplayer's catalogue, and the pictures are
TCGplayer's. Bandai's own pictures, which other free services pass on, have
SAMPLE printed across the card. TCGCSV asks programs to keep their own copy and
not to hurry, so this downloads the lists once a week, one set at a time with a
pause between them, and answers everything from them.
"""

import re
import sys
import time

from .. import web
from .base import Card, CardSet, Game

LISTS = "https://tcgcsv.com/tcgplayer/68"  # 68 is One Piece
PAUSE = 0.1  # seconds between sets, as TCGCSV asks
MISSING = 3  # more unreadable sets than this means the service is refusing us
OLD_SETS = {"PROMO": "OPPR"}  # set ids from the service used before
OLD_LISTS = ("index.json", "cards.json")  # that service's lists, in two versions of this
RARITIES = {"L": "Leader", "C": "Common", "UC": "Uncommon", "R": "Rare", "SR": "Super Rare",
            "SEC": "Secret Rare", "TR": "Treasure Rare", "PR": "Promo", "P": "Promo"}


def _key(set_id: str) -> str:
    """OP-01, op01 and OP01 are the same set."""
    key = re.sub(r"[^A-Z0-9]", "", set_id.upper())
    return OLD_SETS.get(key, key)


def _extras(name: str) -> int:
    """How many notes such as (Parallel) or [Winner] a name has. (001) is not one."""
    return len(re.findall(r"\((?!\d+\))|\[| - ", name))


def _rows(group: dict, products: list[dict]) -> list[dict]:
    rows = []
    for product in products:
        facts = {fact["name"]: fact["value"] for fact in product.get("extendedData", [])}
        # Booster boxes and DON!! cards have no number, and the newest cards no picture yet.
        if not product.get("imageCount") or "Number" not in facts or "CardType" not in facts:
            continue
        rows.append({
            "product": product["productId"],
            "name": product["name"],
            "number": re.sub(r"[\s/\\]+", "_", facts["Number"]),
            "set_id": re.sub(r"\s+", "-", group["abbreviation"]) or str(group["groupId"]),
            "set_name": group["name"].partition(": ")[2] or group["name"],  # without "OP01: "
            "rarity": RARITIES.get(facts.get("Rarity"), facts.get("Rarity")),
            # The list has the small picture; this is the largest one.
            "image": re.sub(r"_200w(\.\w+)$", r"_in_1000x1000\1", product["imageUrl"]),
            "kind": facts["CardType"].lower(),
        })
    return rows


def _name(rows: list[dict]) -> list[dict]:
    """Give every row its id.

    A card is printed many times under one number: parallel art, promos, reprints.
    The plainest printing gets the number as its id, and the others add TCGplayer's
    own number for them, which never changes.
    """
    plain: dict[str, int] = {}
    for row in sorted(rows, key=lambda row: (_extras(row["name"]), row["product"])):
        plain.setdefault(row["number"].upper(), row["product"])
    for row in rows:
        product = row.pop("product")
        is_plain = plain[row["number"].upper()] == product
        row["id"] = row["number"] if is_plain else f"{row['number']}_{product}"
    return rows


def _fetch() -> list[dict]:
    print("Getting the One Piece card lists, which takes a minute...", file=sys.stderr)
    rows, missing = [], []
    for group in web.download_json(f"{LISTS}/groups")["results"]:
        time.sleep(PAUSE)
        try:
            products = web.download_json(f"{LISTS}/{group['groupId']}/products")["results"]
        except web.Unreachable:
            raise
        except web.CatalogError:
            missing.append(group["name"])  # a set can be announced before it has cards
            continue
        rows += _rows(group, products)
    if len(missing) > MISSING:
        raise web.CatalogError(f"{len(missing)} One Piece sets could not be read")
    for name in missing:
        print(f"One Piece set left out for now: {name}", file=sys.stderr)
    # Pictures saved from the service used before say SAMPLE; let them be fetched again.
    old = [web.CACHE / "onepiece" / "lists" / name for name in OLD_LISTS]
    if any(path.exists() for path in old):
        for image in (web.CACHE / "onepiece" / "images").glob("*"):
            image.unlink(missing_ok=True)
        for path in old:
            path.unlink(missing_ok=True)
    return _name(rows)


class OnePiece(Game):
    name = "onepiece"
    title = "One Piece"
    kinds = ("leader", "character", "event", "stage")
    default_kinds = ("leader", "character")

    def _index(self) -> list[dict]:
        return web.cached("onepiece/lists/tcgcsv", _fetch)

    def card(self, card_id: str) -> Card:
        # An id whose ending is not known (a printing no longer listed, or an id from
        # the service used before, such as OP01-001_p1) shows the plain card.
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
        found: dict[str, list] = {}
        for row in self._index():
            found.setdefault(row["set_id"], [row["set_name"], 0])[1] += 1
        return [CardSet(set_id, name, count) for set_id, (name, count) in found.items()]

    def set_ids(self, set_id: str, kinds: tuple[str, ...]) -> list[str]:
        rows = [row for row in self._index() if _key(row["set_id"]) == _key(set_id)]
        if not rows:
            raise web.CatalogError(f"there is no One Piece set with id {set_id!r}")
        return sorted(row["id"] for row in rows if row["kind"] in kinds)

    def all_ids(self, kinds: tuple[str, ...]) -> list[str]:
        return [row["id"] for row in self._index() if row["kind"] in kinds]
