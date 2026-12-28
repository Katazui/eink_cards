"""Works out how to draw: command line, then deck.toml, then the panel's own look."""

import tomllib
from dataclasses import asdict
from pathlib import Path

from .panels import CHOICES, Look, Panel

DECK = Path(__file__).resolve().parent.parent / "deck.toml"


def load() -> dict:
    return {"flip": False, "caption": False} | tomllib.loads(DECK.read_text())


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
