#!/usr/bin/env python3
"""Draw the README's charts of how often the panel refreshes: docs/refreshes.svg and docs/lifetime.svg

The numbers come from the project's own settings, so run this again after changing
the default minutes, the night minutes or a panel's cooldown.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eink_cards.panels import get_panel  # noqa: E402
from eink_cards.settings import DEFAULTS, night_hours  # noqa: E402

PANEL = get_panel("epd3in7")  # the panel the figures below were read for
# Waveshare's manual for the 3.7" panel: "Ideally, with normal use, it can be
# refreshed 1,000,000 times". An ideal, not a promise.
LIFETIME = 1_000_000
NIGHT = "21:00-09:00"  # the example in deck.example.toml

WIDTH, LEFT, BAR_START, BAR_END, ROW, THICK = 780, 24, 300, 680, 36, 20
STYLE = """
    .surface { fill: #ffffff; } .title { fill: #191919; font-weight: 600; font-size: 16px; }
    .text { fill: #191919; font-size: 13px; } .quiet { fill: #666666; font-size: 12.5px; }
    .bar { fill: #257de0; } .axis { stroke: #dddddd; stroke-width: 1; }
    text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }
    @media (prefers-color-scheme: dark) {
      .surface { fill: #191919; } .title, .text { fill: #efefef; } .quiet { fill: #9c9c9c; }
      .bar { fill: #338ced; } .axis { stroke: #383838; }
    }"""


def per_day(minutes: float, night: str = "off", night_minutes: float = 0) -> int:
    """Refreshes in 24 hours of a slideshow, waiting as `_wait` in __main__.py does."""
    hours = night_hours(night)
    if not hours:
        return round(24 * 60 / minutes)
    start, end = hours
    now, count = float(end), 0  # start as the night ends
    while now < end + 24 * 60:
        count += 1
        minute = now % (24 * 60)
        inside = start <= minute < end if start < end else minute >= start or minute < end
        left = (end - minute) % (24 * 60)
        now += min(night_minutes, max(minutes, left)) if inside else minutes
    return count


def rows() -> list[tuple[str, int]]:
    """Each setting worth showing, with its refreshes a day."""
    fastest, usual, night = PANEL.cooldown / 60, DEFAULTS["minutes"], DEFAULTS["night_minutes"]
    start, end = (part[:5] for part in NIGHT.split("-"))
    found = {f"Every {fastest:g} minutes (the fastest allowed)": per_day(fastest),
             "Every 5 minutes": per_day(5),
             f"Every {usual:g} minutes (the default)": per_day(usual),
             f"{usual:g} by day, {night:g} at night ({start} to {end})": per_day(usual, NIGHT, night),
             "Every 30 minutes": per_day(30),
             "Every hour": per_day(60)}
    return sorted(found.items(), key=lambda row: -row[1])


def chart(title: str, notes: list[str], values: list[tuple[str, float, str]], describe: str) -> str:
    """Horizontal bars, one a row, each with its number at the tip."""
    top = 44 + 18 * len(notes) + 12
    height = top + ROW * len(values) + 14
    most = max(value for _, value, _ in values)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" '
           f'height="{height}" role="img" aria-label="{describe}">',
           f"  <style>{STYLE}\n  </style>",
           f'  <rect class="surface" width="{WIDTH}" height="{height}" rx="8"/>',
           f'  <text class="title" x="{LEFT}" y="32">{title}</text>']
    out += [f'  <text class="quiet" x="{LEFT}" y="{52 + 18 * line}">{note}</text>'
            for line, note in enumerate(notes)]
    out.append(f'  <line class="axis" x1="{BAR_START}" y1="{top - 4}" x2="{BAR_START}" '
               f'y2="{top + ROW * len(values) - 4}"/>')
    for index, (label, value, shown) in enumerate(values):
        y = top + ROW * index + (ROW - THICK) / 2 - 4
        length = max(6, (BAR_END - BAR_START) * value / most)
        # Square at the baseline, rounded at the end that carries the number.
        bar = (f"M{BAR_START},{y:g} h{length - 4:.1f} a4,4 0 0 1 4,4 v{THICK - 8} "
               f"a4,4 0 0 1 -4,4 h-{length - 4:.1f} z")
        out += [f'  <text class="text" x="{LEFT}" y="{y + THICK / 2 + 4.5:g}">{label}</text>',
                f'  <path class="bar" d="{bar}"/>',
                f'  <text class="text" x="{BAR_START + length + 8:.1f}" y="{y + THICK / 2 + 4.5:g}">'
                f"{shown}</text>"]
    return "\n".join(out + ["</svg>", ""])


def charts() -> dict[str, str]:
    """The two files in docs/, by name."""
    found = rows()
    years = [(label, LIFETIME / (count * 365.25)) for label, count in found]
    said = "; ".join(f"{label}: {count}" for label, count in found)
    lasts = "; ".join(f"{label}: {value:.0f} years" for label, value in years)
    return {
        "refreshes.svg": chart(
            "Refreshes a day, if it is never switched off",
            ["One refresh for each card shown. Counted from the time between cards."],
            [(label, count, f"{count:,}") for label, count in found],
            f"Bar chart of refreshes a day. {said}."),
        "lifetime.svg": chart(
            f"Years of cycling before {LIFETIME:,} refreshes",
            [f"Waveshare says of the 3.7\u2033 panel that \u201cideally, with normal use, it can be "
             f"refreshed {LIFETIME:,} times\u201d.",
             "That is an ideal and not a promise, and nobody has run this project that long."],
            [(label, value, f"{value:.1f}" if value < 10 else f"{value:.0f}") for label, value in years],
            f"Bar chart of years until {LIFETIME:,} refreshes. {lasts}."),
    }


if __name__ == "__main__":
    for name, text in charts().items():
        (ROOT / "docs" / name).write_text(text, encoding="utf-8")
        print(f"docs/{name}")
    for label, count in rows():
        print(f"  {count:4} a day, {LIFETIME / (count * 365.25):6.1f} years  {label}")
