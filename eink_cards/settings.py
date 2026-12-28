"""Works out how to draw: command line, then deck.toml, then the panel's own look."""

import tomllib
from dataclasses import asdict
from pathlib import Path

from .games import GAMES
from .panels import CHOICES, Look, Panel

DECK = Path(__file__).resolve().parent.parent / "deck.toml"


def load() -> dict:
    config = {"flip": False, "caption": False, "shuffle": False, "games": list(GAMES)}
    config |= tomllib.loads(DECK.read_text())
    unknown = [name for name in config["games"] if name not in GAMES]
    if unknown or not config["games"]:
        raise ValueError(f"games in deck.toml must be some of {', '.join(GAMES)}")
    return config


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
