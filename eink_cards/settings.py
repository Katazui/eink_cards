"""Settings in deck.toml, and how a card should look.

A look comes from the command line, then deck.toml, then the panel's own look.
"""

import re
import shutil
import time
import tomllib
from dataclasses import asdict
from pathlib import Path

from . import deck
from .games import GAMES, SHOWN
from .panels import CHOICES, PANELS, Look, Panel, get_panel

DECK = Path(__file__).resolve().parent.parent / "deck.toml"
EXAMPLE = DECK.with_name("deck.example.toml")  # what a new deck.toml starts as
LOWEST = 50  # the highest percent `low_battery` takes
LEAST = 100_000_000  # the smallest size `keep` takes, about 300 cards
SWITCHES = ("shuffle", "balance", "offline", "flip", "caption", "powersave")
DEFAULTS = {"games": list(SHOWN), "source": "all", "shuffle": True, "balance": True, "offline": False,
            "minutes": 10, "night": "off", "night_minutes": 30, "keep": 1000, "flip": True, "cards": [],
            "caption": False, "powersave": False, "low_battery": 8} | {f"{game.name}_kinds": list(game.default_kinds)
                                 for game in GAMES.values()}
ABOUT = {
    "panel": "the connected e-ink panel",
    "games": "games to show",
    "source": "every card (all), or only your list (list)",
    "shuffle": "random order",
    "balance": "games take turns when every card is shuffled",
    "offline": "show only cards saved on this Pi",
    "minutes": "time between slideshow cards",
    "night": "hours when cards change less often",
    "night_minutes": "time between cards in those hours",
    "keep": "how many saved cards to keep, or how much space",
    "powersave": "on a battery, switch the Pi off between cards",
    "low_battery": "percent of battery left at which the Pi shuts down",
    "flip": "turn the card upside down",
    "caption": "show the name, set and rarity",
    "fit": "how a card fills the screen",
    "background": "colour around a whole card",
    "dither": "how shades are made",
    "orientation": "which way up the panel is",
} | {f"{game.name}_kinds": f"types of {game.title} card to show" for game in GAMES.values()}


def load() -> dict:
    if not DECK.exists():
        # deck.toml is each owner's own, so git leaves it alone and the first run makes it.
        shutil.copyfile(EXAMPLE, DECK)
    try:
        config = DEFAULTS | tomllib.loads(DECK.read_text())
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"deck.toml has a mistake: {error}") from None
    # The file is also edited by hand, so check everything a slip could break.
    if "panel" not in config:
        raise ValueError('deck.toml must name your panel, such as: panel = "epd3in7"')
    get_panel(config["panel"])
    if (not isinstance(config["games"], list) or not config["games"]
            or any(name not in GAMES for name in config["games"])):
        raise ValueError(f"games in deck.toml must be some of {', '.join(GAMES)}")
    if config["source"] not in ("all", "list"):
        raise ValueError("source in deck.toml must be all or list")
    for game in GAMES.values():
        chosen = config[f"{game.name}_kinds"]
        if (not isinstance(chosen, list) or not chosen
                or any(kind not in game.kinds for kind in chosen)):
            raise ValueError(f"{game.name}_kinds in deck.toml must be some of {', '.join(game.kinds)}")
    for name in SWITCHES:
        if not isinstance(config[name], bool):
            raise ValueError(f"{name} in deck.toml must be true or false")
    if isinstance(config["minutes"], bool) or not isinstance(config["minutes"], (int, float)):
        raise ValueError("minutes in deck.toml must be a number")
    night_hours(config["night"])
    if (isinstance(config["night_minutes"], bool)
            or not isinstance(config["night_minutes"], (int, float)) or config["night_minutes"] <= 0):
        raise ValueError("night_minutes in deck.toml must be a number")
    if (not isinstance(config["low_battery"], int) or isinstance(config["low_battery"], bool)
            or not 0 <= config["low_battery"] <= LOWEST):
        raise ValueError(f"low_battery in deck.toml must be a percent from 1 to {LOWEST}, "
                         "or 0 for off")
    try:
        kept(config["keep"])
    except ValueError:
        raise ValueError('keep in deck.toml must be a number of cards, a size such as "24GB", '
                         "or 0 to keep every one") from None
    if (not isinstance(config["cards"], list)
            or not all(isinstance(entry, str) for entry in config["cards"])):
        raise ValueError("cards in deck.toml must be a list of entries in quotes")
    return config


def kept(value) -> tuple[int, int]:
    """What `keep` allows, as (cards, bytes). 0 is no limit of that sort."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value, 0
    found = re.fullmatch(r"(\d+(?:\.\d+)?) ?(MB|GB)", value) if isinstance(value, str) else None
    size = int(float(found[1]) * (1e6 if found[2] == "MB" else 1e9)) if found else 0
    if size < LEAST:
        raise ValueError("keep must be a number of cards such as 1000, a size such as 24GB "
                         "(100MB or more), or all")
    return 0, size


def _clock(text: str) -> int | None:
    """Minutes after midnight for 21, 21:30, 9pm or 9:30 am. None if it is not a time."""
    found = re.fullmatch(r"(\d{1,2})(?::(\d\d))?\s*(am|pm)?", text.strip().lower())
    if not found:
        return None
    hour, minute, half = int(found[1]), int(found[2] or 0), found[3]
    if half and not 1 <= hour <= 12:
        return None
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    return hour * 60 + minute if hour < 24 and minute < 60 else None


def night_hours(value) -> tuple[int, int] | None:
    """When the night starts and ends, in minutes after midnight. None if it is off."""
    if value == "off":
        return None
    parts = re.split(r"\s*(?:-|–|\bto\b)\s*", value) if isinstance(value, str) else []
    times = [_clock(part) for part in parts]
    if len(times) != 2 or None in times or times[0] == times[1]:
        raise ValueError("night must be hours such as 21:00-09:00 or 9pm-9am, or off")
    return times[0], times[1]


def _night_text(value: str) -> str:
    start, end = night_hours(value)
    return f"{start // 60:02}:{start % 60:02}-{end // 60:02}:{end % 60:02}"


def night_left(config: dict) -> float | None:
    """Seconds until the night ends, by the Pi's clock. None if it is not night."""
    hours = night_hours(config["night"])
    if not hours:
        return None
    start, end = hours
    now = time.localtime()
    minute = now.tm_hour * 60 + now.tm_min + now.tm_sec / 60
    # 21:00-09:00 goes past midnight; 01:00-06:00 does not.
    inside = start <= minute < end if start < end else minute >= start or minute < end
    return (end - minute) % (24 * 60) * 60 if inside else None


def kinds(config: dict) -> dict[str, tuple[str, ...]]:
    """The kinds of card to show, by game."""
    return {name: tuple(config[f"{name}_kinds"]) for name in GAMES}


def options(name: str) -> str:
    """The allowed values, for people."""
    if name in CHOICES:
        return ", ".join([*CHOICES[name], "default"])
    if name.endswith("_kinds"):
        return ", ".join([*GAMES[name.removesuffix("_kinds")].kinds, "all", "default"])
    return {"panel": "a name from: eink_cards panels", "games": ", ".join([*GAMES, "all"]),
            "minutes": "a number", "night_minutes": "a number",
            "night": "hours such as 21:00-09:00 or 9pm-9am, or off", "keep": "a number of cards, a size such as 24GB, or all",
            "low_battery": f"a percent from 1 to {LOWEST}, or off",
            "source": "all, list"}.get(name, "on, off")


def _parse(name: str, words: list[str], config: dict):
    """The value to store, or None to go back to the panel's own look."""
    word = words[0].lower() if len(words) == 1 else ""
    if name == "games" and all(item in (*GAMES, "all") for item in words):
        return [game for game in GAMES if game in words or "all" in words]
    if name.endswith("_kinds"):
        game = GAMES[name.removesuffix("_kinds")]
        if word == "default":
            return list(game.default_kinds)
        if all(item in (*game.kinds, "all") for item in words):
            return [kind for kind in game.kinds if kind in words or "all" in words]
    if name == "source" and word in ("all", "list"):
        return word
    if name == "panel" and len(words) == 1:
        return get_panel(words[0]).name  # or says which names are close
    if name in CHOICES and word in (*CHOICES[name], "default"):
        return None if word == "default" else word
    if name in SWITCHES and word in ("on", "off"):
        return word == "on"
    if name == "night":
        text = " ".join(words).lower()
        return "off" if text == "off" else _night_text(text)
    if name in ("minutes", "night_minutes"):
        least = get_panel(config["panel"]).cooldown / 60
        try:
            minutes = float(word)
        except ValueError:
            minutes = 0
        if least <= minutes <= 7 * 24 * 60:
            return int(minutes) if minutes.is_integer() else minutes
        raise ValueError(f"{name} must be a number from {least:g} (to protect the panel) to 10080")
    if name == "low_battery":
        if word == "off":
            return 0
        if word.removesuffix("%").isdecimal() and 1 <= int(word.removesuffix("%")) <= LOWEST:
            return int(word.removesuffix("%"))
    if name == "keep":
        if word == "all":
            return 0
        if word.isdecimal() and int(word) > 0:
            return int(word)
        size = "".join(words).upper()
        kept(size)  # or says what it can be
        return size
    raise ValueError(f"{name} can be: {options(name)}")


def change(name: str, words: list[str]) -> None:
    deck.set_option(DECK, name, _parse(name, words, load()))


def look_for(panel: Panel, config: dict, chosen: dict | None = None,
             caption: bool = False) -> Look:
    asked = {key: config[key] for key in CHOICES if key in config}
    asked |= {key: value for key, value in (chosen or {}).items() if value is not None}
    for key, value in asked.items():
        if value not in CHOICES[key]:
            raise ValueError(f"{key} must be one of {', '.join(CHOICES[key])}, not {value!r}")
    look = asdict(panel.look) | asked
    # A panel's fit suits its own orientation and leaves no room for a caption,
    # so fall back to the whole card unless a fit was asked for.
    if "fit" not in asked and (caption or look["orientation"] != panel.look.orientation):
        look["fit"] = "whole"
    return Look(**look)


def table(config: dict) -> list[tuple[str, str, str]]:
    """(name, value, description) of every setting."""
    look = asdict(look_for(get_panel(config["panel"]), config, caption=config["caption"]))
    rows = []
    for name, about in ABOUT.items():
        if name.endswith("_kinds") and name.removesuffix("_kinds") not in config["games"]:
            continue
        value = config.get(name, look.get(name))
        if isinstance(value, bool):
            value = "on" if value else "off"
        elif name == "keep" and not value:
            value = "all"
        elif name == "low_battery":
            value = f"{value}%" if value else "off"
        elif isinstance(value, list):
            value = ", ".join(value)
        if name in CHOICES and name not in config:
            about += " (panel default)"
        rows.append((name, str(value), about))
    return rows
