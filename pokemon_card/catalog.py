"""Card data and images from TCGdex (https://tcgdex.dev), cached on disk."""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

API = "https://api.tcgdex.net/v2/en"
CACHE = Path(__file__).resolve().parent.parent / "cache"
LIST_DAYS = 7  # how long card lists are reused before checking for new cards
MAX_IMAGES = 1000  # about 320 MB; the oldest are deleted beyond this


class CatalogError(Exception):
    """A card could not be found or downloaded."""


@dataclass(frozen=True)
class Card:
    id: str
    name: str
    set_name: str
    number: str
    total: int | None
    rarity: str | None
    image_url: str | None

    def lines(self) -> list[str]:
        number = f"{self.number}/{self.total}" if self.total else self.number
        lines = [self.name, f"{self.set_name} · {number}"]
        if self.rarity and self.rarity != "None":
            lines.append(self.rarity)
        return lines


def _download(url: str, tries: int = 3) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "pokemon-card-eink/0.1"})
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == tries:
                raise CatalogError(f"{url} returned HTTP {error.code}") from error
        except OSError as error:
            if attempt == tries:
                raise CatalogError(f"could not reach {url}: {error}") from error
        time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def _save(path: Path, data: bytes) -> None:
    # Rename into place so a power cut cannot leave half a file.
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)


def _key(card_id: str) -> str:
    # Some real ids contain characters such as "!" and "?".
    if not re.fullmatch(r"[^\s/\\]+", card_id) or card_id.startswith("."):
        raise CatalogError(f"{card_id!r} is not a card id")
    return urllib.parse.quote(card_id, safe="")


def get_card(card_id: str) -> Card:
    key = _key(card_id)
    path = CACHE / "cards" / f"{key}.json"
    if not path.exists():
        _save(path, _download(f"{API}/cards/{key}"))
    data = json.loads(path.read_text())
    return Card(
        id=data["id"],
        name=data["name"],
        set_name=data["set"]["name"],
        number=data["localId"],
        total=data["set"].get("cardCount", {}).get("official"),
        rarity=data.get("rarity"),
        image_url=data.get("image"),
    )


def get_image(card: Card) -> Image.Image:
    path = CACHE / "images" / f"{_key(card.id)}.png"
    if not path.exists():
        if not card.image_url:
            raise CatalogError(f"TCGdex has no image for {card.name} ({card.id})")
        _save(path, _download(f"{card.image_url}/high.png"))
        _trim(path.parent)
    try:
        with Image.open(path) as image:
            image.load()
            return image.copy()
    except OSError as error:
        path.unlink()  # damaged download; the next try fetches it again
        raise CatalogError(f"the image for {card.id} was damaged: {error}") from error


def _trim(folder: Path) -> None:
    images = sorted(folder.glob("*.png"), key=lambda p: p.stat().st_mtime)
    for old in images[:-MAX_IMAGES]:
        old.unlink()


def _with_images(cards: list[dict]) -> list[dict]:
    return [card for card in cards if card.get("image")]


def search(name: str) -> list[dict]:
    query = urllib.parse.urlencode({"name": name})
    return _with_images(json.loads(_download(f"{API}/cards?{query}")))


def sets() -> list[dict]:
    return json.loads(_download(f"{API}/sets"))


def _cached_ids(name: str, url: str, pick) -> list[str]:
    path = CACHE / "lists" / f"{name}.json"
    old = path.exists()
    if not old or time.time() - path.stat().st_mtime > LIST_DAYS * 86400:
        try:
            ids = [card["id"] for card in _with_images(pick(json.loads(_download(url))))]
            _save(path, json.dumps(ids).encode())
        except CatalogError:
            if not old:
                raise  # otherwise an old list is better than none
    return json.loads(path.read_text())


def set_ids(set_id: str) -> list[str]:
    key = _key(set_id)
    return _cached_ids(f"set-{key}", f"{API}/sets/{key}", lambda data: data["cards"])


def all_ids() -> list[str]:
    return _cached_ids("all", f"{API}/cards", lambda data: data)
