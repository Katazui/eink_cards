"""How the Pi is doing at a glance, as a picture for the panel and as text."""

import time
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from . import battery, catalog, service
from .games import GAMES

BLACK, DARK, LIGHT, WHITE = "#000000", "#555555", "#aaaaaa", "#ffffff"


@dataclass
class Status:
    reading: battery.Reading | None
    left: str  # how long the battery lasts, in words
    wifi: str  # the network's name, or "" without one
    signal: int  # percent
    address: str
    card: str
    rows: list[tuple[str, str]]  # settings worth a glance

    def lines(self) -> list[str]:
        power = [str(self.reading), self.left] if self.reading else ["No battery found"]
        wifi = (f"Wi-Fi: {self.wifi}, signal {self.signal}%, {self.address}" if self.wifi
                else "Wi-Fi: not connected")
        return [*power, wifi, f"Showing: {self.card}",
                *(f"{name}: {value}" for name, value in self.rows)]


def _wifi() -> tuple[str, int]:
    """The connected network and its signal, from NetworkManager."""
    found = service._run("nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "device", "wifi", "list",
                         "--rescan", "no")[1]
    for line in found.splitlines():
        active, _, rest = line.partition(":")
        name, _, signal = rest.rpartition(":")
        if active == "yes" and signal.isdecimal():
            return name.replace("\\:", ":"), int(signal)
    return "", 0


def gather(config: dict, state: dict) -> Status:
    reading = battery.note()
    used = battery.rate(battery.log())
    if not reading or not used:
        left = "No estimate yet"
    else:
        hours = (100 if reading.plugged else reading.percent) / used
        amount = f"{hours / 24:.1f} days" if hours >= 48 else f"{hours:.1f} hours"
        left = f"A full charge lasts about {amount}" if reading.plugged else f"About {amount} left"
    wifi, signal = _wifi()
    address = service._run("hostname", "-I")[1].split()
    night = (f"{config['night']} · {config['night_minutes']:g} min"
             if config["night"] != "off" else "Off")
    rows = [("Games", ", ".join(GAMES[name].title for name in config["games"])),
            ("New card", f"Every {config['minutes']:g} min"),
            ("Night", night),
            ("Order", "Shuffled" if config["shuffle"] else "In order"),
            ("Saved", f"{len(catalog.saved()):,} cards" + (", offline" if config["offline"] else "")),
            ("Power saving", "On" if config["powersave"] else "Off")]
    return Status(reading, left, wifi, signal, address[0] if wifi and address else "",
                  state.get("name") or state.get("current") or "Nothing yet", rows)


def draw(status: Status, size: tuple[int, int]) -> Image.Image:
    """The status as a picture, in the four shades every gray panel has."""
    width, height = size
    unit = min(width / 280, height / 480)
    image = Image.new("RGB", size, WHITE)
    pen = ImageDraw.Draw(image)
    edge, inner = round(16 * unit), width - 2 * round(16 * unit)

    def px(number: float) -> int:
        return round(number * unit)

    def text(x, y, words, points, fill=BLACK, anchor="la", room=None):
        points = px(points)
        while points > 8 and pen.textlength(words, font=ImageFont.load_default(points)) > (room or inner):
            points -= 1
        pen.text((x, y), words, font=ImageFont.load_default(points), fill=fill, anchor=anchor)

    def heading(y, words):
        text(edge, y, words.upper(), 11, DARK)
        pen.line((edge, y + px(17), width - edge, y + px(17)), fill=LIGHT, width=1)
        return y + px(24)

    # The top band, with the time.
    pen.rectangle((0, 0, width, px(50)), fill=BLACK)
    text(edge, px(25), "Status", 24, WHITE, "lm", inner // 2)
    text(width - edge, px(25), time.strftime(f"%a {time.localtime().tm_mday} %b  %H:%M"), 13, LIGHT, "rm", inner // 2)

    # The battery: a big number, and the battery itself filled that far.
    y = heading(px(62), "Battery")
    if status.reading:
        text(edge, y + px(22), f"{status.reading.percent:.0f}%", 40, anchor="lm", room=px(110))
        left, top, right, bottom = width - edge - px(124), y + px(4), width - edge - px(8), y + px(40)
        pen.rounded_rectangle((left, top, right, bottom), px(6), outline=BLACK, width=max(2, px(2)))
        pen.rounded_rectangle((right, top + px(11), right + px(6), bottom - px(11)), px(2), fill=BLACK)
        gap = max(2, px(2)) + px(3)
        full = (right - left - 2 * gap) * min(100, status.reading.percent) / 100
        if full >= 1:
            pen.rounded_rectangle((left + gap, top + gap, left + gap + full, bottom - gap), px(3),
                                  fill=BLACK if status.reading.percent > 20 else DARK)
        where = "Plugged in" if status.reading.plugged else "On battery"
        text(edge, y + px(50), f"{where}  ·  {status.reading.volts:.2f} V  ·  {status.reading.model}", 13)
        text(edge, y + px(68), status.left, 13, DARK)
    else:
        text(edge, y + px(14), "No battery found", 18, anchor="lm")
        text(edge, y + px(50), "Running from the power supply", 13, DARK)

    # Wi-Fi: its name, and signal bars.
    y = heading(y + px(94), "Wi-Fi")
    bars, bar = 4, px(7)
    for place in range(bars):
        x = width - edge - (bars - place) * (bar + px(3))
        tall = px(8 + 7 * place)
        lit = status.wifi and status.signal > place * 25
        pen.rectangle((x, y + px(32) - tall, x + bar, y + px(32)), fill=BLACK if lit else LIGHT)
    text(edge, y + px(14), status.wifi or "Not connected", 20, anchor="lm", room=inner - px(50))
    text(edge, y + px(30), f"{status.address}  ·  signal {status.signal}%" if status.wifi
         else "Showing saved cards until it is back", 13, DARK)

    y = heading(y + px(58), "Now showing")
    text(edge, y + px(10), status.card, 16, anchor="lm")

    # Settings, two to a row.
    y = heading(y + px(32), "Settings")
    half = inner // 2
    for place, (name, value) in enumerate(status.rows):
        x, top = edge + place % 2 * half, y + place // 2 * px(36)
        text(x, top, name, 11, DARK, room=half - px(6))
        text(x, top + px(14), value, 13, room=half - px(6))

    text(width // 2, height - px(12), "Press once for the next card, twice for this", 11, DARK, "mm")
    return image



def low(reading: battery.Reading, size: tuple[int, int], off: bool) -> Image.Image:
    """What is left on the panel when the battery is nearly empty. `off` says whether
    the Pi shuts down now, or only warns."""
    width, height = size
    unit = min(width, height) / 280
    image = Image.new("RGB", size, WHITE)
    pen = ImageDraw.Draw(image)

    def px(number: float) -> int:
        return round(number * unit)

    def text(y, words, points, fill=BLACK):
        points = px(points)
        while points > 8 and pen.textlength(words, font=ImageFont.load_default(points)) > width - px(32):
            points -= 1
        pen.text((width // 2, y), words, font=ImageFont.load_default(points), fill=fill, anchor="mm")

    # An empty battery, with only a sliver left in it.
    middle, top = width // 2, height // 2 - px(120)
    left, right, bottom = middle - px(70), middle + px(62), top + px(70)
    pen.rounded_rectangle((left, top, right, bottom), px(10), outline=BLACK, width=max(3, px(4)))
    pen.rounded_rectangle((right, top + px(22), right + px(10), bottom - px(22)), px(3), fill=BLACK)
    pen.rounded_rectangle((left + px(10), top + px(10), left + px(22), bottom - px(10)), px(3), fill=DARK)
    text(bottom + px(36), "Battery low", 30)
    text(bottom + px(70), f"{reading.percent:.0f}% left", 18, DARK)
    text(bottom + px(108), "Plug in the charger", 20)
    for place, words in enumerate(("Switched off to keep the", "memory card safe. It starts",
                                   "again by itself when plugged in.") if off else
                                  ("Still running, and will lose", "power when it is empty.")):
        text(bottom + px(140 + 18 * place), words, 13, DARK)
    return image
