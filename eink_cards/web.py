"""Downloads and the on-disk cache, shared by every game."""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CACHE = Path(__file__).resolve().parent.parent / "cache"
offline = False  # set by the command line; True means never use the network
LIST_DAYS = 7  # how long card lists are reused before checking for new cards
RETRY_SECONDS = 3600  # how long to wait after a list could not be renewed


class CatalogError(Exception):
    """A card could not be found or downloaded."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status  # the HTTP status, if the service answered


class Unreachable(CatalogError):
    """There is no network, or the service is down."""


def download(url: str, tries: int = 3) -> bytes:
    if offline:
        raise Unreachable("not saved on this Pi, and offline is on")
    if not url.startswith("https://"):  # addresses come from the services' own data
        raise CatalogError(f"{url!r} is not a secure web address")
    # Some services (Scryfall, for one) refuse requests without these headers.
    request = urllib.request.Request(url, headers={"User-Agent": "eink-cards/0.1",
                                                   "Accept": "*/*"})
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == tries:
                kind = Unreachable if error.code >= 500 else CatalogError
                raise kind(f"{url} returned HTTP {error.code}", error.code) from error
        except OSError as error:
            if attempt == tries:
                raise Unreachable(f"could not reach {url}: {error}") from error
        time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def download_json(url: str):
    try:
        return json.loads(download(url))
    except ValueError as error:
        raise CatalogError(f"{url} did not return card data") from error


def save(path: Path, data: bytes) -> None:
    # Rename into place so a power cut cannot leave half a file.
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    part.replace(path)


def safe_name(card_id: str) -> str:
    """A form of the id that is safe in a file name or URL."""
    # Some real ids contain characters such as "!" and "?".
    if not re.fullmatch(r"[^\s/\\]+", card_id) or card_id.startswith("."):
        raise CatalogError(f"{card_id!r} is not a card id")
    return urllib.parse.quote(card_id, safe="")


def cached(name: str, fetch, days: float | None = LIST_DAYS):
    """The saved JSON called `name`, or fetch() if missing or too old.

    With days=None it never expires. If refreshing fails, the old copy is used.
    """
    path = CACHE / f"{name}.json"
    old = path.exists()
    if not old or (days is not None and time.time() - path.stat().st_mtime > days * 86400):
        try:
            try:
                data = fetch()
            except (KeyError, IndexError, TypeError, AttributeError) as error:
                # The service changed what it sends. Say so instead of crashing.
                raise CatalogError(f"{name} arrived in a form this version does not "
                                   f"understand ({error!r})") from error
            save(path, json.dumps(data).encode())
        except CatalogError as error:
            if not old:
                raise
            if not offline:
                print(f"Using the saved copy of {name}: {error}", file=sys.stderr)
                # Ask again in an hour, not for every card, to go easy on the service.
                again = time.time() - days * 86400 + RETRY_SECONDS
                os.utime(path, (again, again))
    return json.loads(path.read_text())
