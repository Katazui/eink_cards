"""A PiSugar battery board, if one is fitted: how full it is, and how long it lasts.

Reading never writes to the board; only powersave and a low battery do. The registers are those in PiSugar's own
open-source power manager (github.com/PiSugar/pisugar-power-manager-rs).
"""

import calendar
import json
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import web

DEVICE = Path("/dev/i2c-1")
LOG = "battery.json"
KEEP = 2000  # readings remembered: four days at one every three minutes
GAP = 2 * 3600  # a longer silence means the Pi was off, which says nothing about use
SLACK = 2  # percent a reading may wobble upwards without it meaning a charge
LEAST_USED, LEAST_HOURS = 3, 0.5  # anything less is too little to judge a rate by
# (volts, percent full) for the boards that report only volts, fullest first.
CURVE_5312 = ((4.10, 100), (4.05, 95), (3.90, 88), (3.80, 77), (3.70, 65), (3.62, 55),
              (3.58, 49), (3.49, 25.6), (3.32, 4.5), (3.1, 0))
CURVE_5209 = ((4.16, 100), (4.05, 95), (4.00, 80), (3.92, 65), (3.86, 40), (3.79, 25.5),
              (3.66, 10), (3.52, 6.5), (3.49, 3.2), (3.1, 0))


class BatteryError(Exception):
    """The battery board could not be read."""


@dataclass(frozen=True)
class Reading:
    model: str
    percent: float
    volts: float
    plugged: bool
    celsius: int | None = None

    def __str__(self) -> str:
        return (f"{self.model}: {self.percent:.0f}% full, {self.volts:.2f} V, "
                + ("plugged in" if self.plugged else "on battery")
                + ("" if self.celsius is None else f", {self.celsius}°C"))


def _level(volts: float, curve) -> float:
    for place, (low, level) in enumerate(curve):
        if volts >= low:
            if place == 0:
                return level
            high, above = curve[place - 1]
            return level + (volts - low) / (high - low) * (above - level)
    return 0.0


def _pisugar3(get) -> Reading | None:
    volts, percent = (get(0x22) << 8 | get(0x23)) / 1000, get(0x2A)
    # Clock modules keep a memory chip at this address too, so make sure it is a battery.
    if not (2.5 <= volts <= 4.5 and percent <= 100):
        return None
    return Reading("PiSugar 3", percent, volts, bool(get(0x02) & 0x80), get(0x04) - 40)


def _pisugar2(get) -> Reading | None:
    # Two chips share this address. Only the larger board's answers here.
    try:
        low, high = get(0xD0), get(0xD1)
    except OSError:
        low = high = 0
    if low or high:
        volts = 2.6 + (((high & 0x3F) << 8) + low) * 0.26855 / 1000
        return Reading("PiSugar 2 Plus", _level(volts, CURVE_5312), volts, get(0xDD) == 0x1F)
    low, high = get(0xA2), get(0xA3)
    volts = 2.6 + (((high & 0x1F) << 8) + low) * 0.26855 / 1000
    return Reading("PiSugar 2", _level(volts, CURVE_5209), volts, bool(get(0x55) & 0x10))


BOARDS = ((0x57, _pisugar3), (0x75, _pisugar2))


TRIES = 4  # a PiSugar 3 lets about one question in 200 go by unanswered (seen on firmware 1.0.0)


def _open():
    from smbus2 import SMBus  # only needed with a battery, so only looked for here
    return SMBus(1)


class _Patient:
    """A bus that asks again when nothing answers, so one question that the board let
    go by does not keep the Pi on for a card or lose a press of the button."""

    def __init__(self, bus):
        self.bus = bus

    def _ask(self, call, *words):
        for left in reversed(range(TRIES)):
            try:
                return call(*words)
            except OSError:
                if not left:
                    raise
                time.sleep(0.005)

    def read_byte_data(self, address, register):
        return self._ask(self.bus.read_byte_data, address, register)

    def write_byte_data(self, address, register, value):
        return self._ask(self.bus.write_byte_data, address, register, value)

    def close(self):
        self.bus.close()


def read() -> Reading:
    if not DEVICE.exists():
        raise BatteryError("I2C, which a PiSugar battery uses to report, is off. Turn it on "
                           "with: sudo raspi-config nonint do_i2c 0")
    try:
        bus = _Patient(_open())
    except ImportError:
        raise BatteryError("a library is missing; get it with: "
                           "sudo apt-get install python3-smbus2") from None
    except PermissionError:
        raise BatteryError("you may not use I2C yet; fix that with: "
                           "sudo usermod -aG i2c $USER, then log in again") from None
    except OSError as error:
        raise BatteryError(f"could not open {DEVICE}: {error}") from None
    with closing(bus):
        for address, board in BOARDS:
            try:
                reading = board(lambda register: bus.read_byte_data(address, register))
            except OSError:  # nothing answers at this address
                continue
            if reading:
                return reading
    raise BatteryError("no PiSugar answered. Check that its gold pins touch the underside of "
                       "the Pi's pin header, and that it is switched on. (The PiSugar S "
                       "models cannot report.)")


def log() -> list[list]:
    """Remembered readings, oldest first: [time, percent, plugged]."""
    try:
        rows = json.loads((web.CACHE / LOG).read_text())
    except (OSError, ValueError):
        return []
    return [row for row in rows if isinstance(row, list) and len(row) == 3] \
        if isinstance(rows, list) else []


def note() -> Reading | None:
    """Read the battery and remember it, for the estimate. None without a battery."""
    try:
        reading = read()
        rows = [*log(), [round(time.time()), reading.percent, reading.plugged]]
        web.save(web.CACHE / LOG, json.dumps(rows[-KEEP:]).encode())
    except (BatteryError, OSError):
        return None
    return reading


def rate(rows: list[list]) -> float | None:
    """Percent used an hour over the latest stretch on battery. None if too little to tell."""
    stretch: list[tuple[float, float]] = []  # newest first
    for moment, percent, plugged in reversed(rows):
        if plugged and not stretch:
            continue  # charging now; look back to when it last was not
        if plugged or (stretch and (not 0 <= stretch[-1][0] - moment <= GAP
                                    or percent < stretch[-1][1] - SLACK)):
            break
        stretch.append((moment, percent))
    if not stretch:
        return None
    (end, low), (start, high) = stretch[0], stretch[-1]
    hours = (end - start) / 3600
    return (high - low) / hours if high - low >= LEAST_USED and hours >= LEAST_HOURS else None


# --- Switching the Pi off between cards, which only the PiSugar 3 can undo ---

WAKES = "PiSugar 3"
DAY = 24 * 3600
LOOKS, EVERY = 2000, 0.003  # how often, and seconds apart, the charger is looked for: 6 seconds
ODD = 20  # looks in those that may show a charger with none there: 6 were seen to, 150 with one


def _bcd(number: int) -> int:
    return number // 10 << 4 | number % 10


def _seconds(bus, first: int) -> int:
    """The time of day in three registers (hours, minutes, seconds), as seconds."""
    while True:
        parts = [bus.read_byte_data(0x57, first + place) for place in range(3)]
        if parts == [bus.read_byte_data(0x57, first + place) for place in range(3)]:
            hours, minutes, seconds = ((part >> 4) * 10 + (part & 15) for part in parts)
            return hours * 3600 + minutes * 60 + seconds


def _clock(bus) -> int:
    """The board's clock, as seconds since 1970. Only good for telling how much time
    has passed: some boards do not take the time they are given, and count on from
    the day they were made."""
    while True:
        parts = [bus.read_byte_data(0x57, register) for register in (0x31, 0x32, 0x33)]
        seconds = _seconds(bus, 0x35)
        if parts == [bus.read_byte_data(0x57, register) for register in (0x31, 0x32, 0x33)]:
            year, month, day = ((part >> 4) * 10 + (part & 15) for part in parts)
            try:
                return calendar.timegm((2000 + year, month, day, 0, 0, 0)) + seconds
            except ValueError:
                raise OSError("its clock shows no date") from None


def _runs(bus, now: int) -> bool:
    """Whether the board's clock moves on from `now`. One that stands still would
    take a time to wake at and never reach it."""
    for _ in range(30):
        if _clock(bus) != now:
            return True
        time.sleep(0.1)
    return False


def _put(bus, register: int, value: int) -> None:
    # Newer boards ignore writes until they are unlocked; older ones ignore the lock.
    bus.write_byte_data(0x57, 0x0B, 0x29)
    bus.write_byte_data(0x57, register, value)
    bus.write_byte_data(0x57, 0x0B, 0)


def _board(change):
    """Run `change(bus)` on the board. Any trouble is a BatteryError."""
    try:
        with closing(_Patient(_open())) as bus:
            return change(bus)
    except (OSError, ImportError) as error:
        raise BatteryError(f"the PiSugar could not be set: {error}") from None


def wake_in(seconds: float) -> int:
    """Have the board switch the Pi back on `seconds` from now, by its own clock,
    and return what that clock says now (see `_clock`).

    Nothing is switched off here. Raises unless the board took the time and its
    clock is running, so the Pi is never switched off without a way back.
    """
    def change(bus):
        now = _clock(bus)
        then = (now + round(seconds)) % DAY
        for register, value in ((0x45, then // 3600), (0x46, then // 60 % 60), (0x47, then % 60)):
            _put(bus, register, _bcd(value))
        _put(bus, 0x44, 0x7F)  # every day of the week
        _put(bus, 0x40, bus.read_byte_data(0x57, 0x40) | 0x80)
        # Plugging in the charger switches the Pi on too: the way back in by hand.
        _put(bus, 0x02, bus.read_byte_data(0x57, 0x02) | 0x10)
        if _seconds(bus, 0x45) != then or not bus.read_byte_data(0x57, 0x40) & 0x80:
            raise BatteryError("the PiSugar did not take the time to wake at")
        if not _runs(bus, now):
            raise BatteryError("the PiSugar's clock is standing still, so it could not "
                               "switch the Pi back on")
        return now

    return _board(change)


def unplugged() -> bool:
    """Whether a PiSugar 3 is without its charger, going by `LOOKS` looks and not one.

    One reading cannot tell. With a charger that gives too little (a thin cable was
    enough), the board seen here (firmware 1.0.0) shows it as plugged in only now and
    then, for less than a thousandth of a second, and a Pi switched off in between
    was not woken at the time it had set. The bit below it flickers the same way
    while a charger is trying: together they showed in one look in 13, and without a
    charger in one in 300, where an answer comes back shifted. So the looks are
    counted, over long enough to span the seconds in which neither shows.
    """
    def watch(bus):
        odd = 0
        for look in range(LOOKS):
            odd += bool(bus.read_byte_data(0x57, 0x02) & 0x84)
            if odd > min(ODD, LOOKS // 100):
                return False
            if look < LOOKS - 1:
                time.sleep(EVERY)
        return True

    return _board(watch)


def wake_on_charger() -> None:
    """Have the board switch the Pi on when the charger is plugged in, and at no set
    time: a battery that is nearly empty should not be woken for cards.

    Raises unless the board took both.
    """
    def change(bus):
        _put(bus, 0x40, bus.read_byte_data(0x57, 0x40) & 0x7F)
        _put(bus, 0x02, bus.read_byte_data(0x57, 0x02) | 0x10)
        if bus.read_byte_data(0x57, 0x40) & 0x80 or not bus.read_byte_data(0x57, 0x02) & 0x10:
            raise BatteryError("the PiSugar did not take being switched on by the charger")

    _board(change)


def no_wake() -> None:
    """Stop the board switching the Pi on by itself."""
    _board(lambda bus: _put(bus, 0x40, bus.read_byte_data(0x57, 0x40) & 0x7F))


def set_clock(now: time.struct_time) -> None:
    """Set the board's clock (kept in UTC), which the Pi takes its time from when it wakes."""
    def change(bus):
        for register, value in ((0x37, now.tm_sec % 60), (0x36, now.tm_min), (0x35, now.tm_hour),
                                (0x34, (now.tm_wday + 1) % 7), (0x33, now.tm_mday),
                                (0x32, now.tm_mon), (0x31, now.tm_year % 100)):
            _put(bus, register, _bcd(value))

    _board(change)


def woke_itself(uptime: float, wake) -> bool:
    """Whether the board switched the Pi on at `wake`, the time by its own clock that
    it was given, and not a person.

    The board's own registers cannot tell: a PiSugar 3 (firmware 1.0.0) no longer
    shows the time to wake at as set once it has woken the Pi.
    """
    if not isinstance(wake, (int, float)):
        return False
    try:
        return -10 < _board(_clock) - uptime - wake < 120
    except BatteryError:
        return False


def presses() -> int:
    """How the PiSugar 3's button was pressed since this was last asked: 1 is once,
    2 is twice, 3 is a long press, and 0 is not at all."""
    def check(bus):
        taps = bus.read_byte_data(0x57, 0x08)
        if taps & 3:  # the board keeps it until it is cleared
            _put(bus, 0x08, taps & ~3)
        return taps & 3

    try:
        return _board(check)
    except BatteryError:
        return 0
