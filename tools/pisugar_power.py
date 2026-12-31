#!/usr/bin/python3
"""The two things about a PiSugar 3 that need root. tools/powersave_setup.sh installs
a copy; nothing here is run from the project folder.

    poweroff, halt   As the last step of shutting down, cut the Pi's power. Until
                     then the board keeps a halted Pi powered, and cannot wake it.
                     If shutting down took so long that the time to wake at has
                     passed, it is set again first: the board would next look at
                     it a day later.
    clock [NOTE]     When starting, take the time from the board's clock, since the
                     Pi has none of its own and may be drawing before the internet
                     has told it the time. A board that does not take the time it
                     is given still counts it: NOTE is the file where powersave
                     wrote both clocks before switching off, so the Pi's can be
                     moved on by as long as the board's says it was off.
"""

import calendar
import json
import os
import stat
import sys
import time

ADDRESS = 0x57
DAY = 24 * 3600
PLACE = "/run/eink_cards-note"  # where `clock` leaves NOTE's path for `poweroff`
SOON = 15  # seconds from the power being cut to a time to wake at that was missed
TRIES = 4  # times the board is asked one thing before giving up
LATE = 600  # a time to wake at that passed longer ago was not missed by shutting down


class Patient:
    """A bus that asks again when nothing answers: the board lets about one question
    in 200 go by, and here that could leave the Pi halted with its power on."""

    def __init__(self, bus):
        self.bus = bus

    def ask(self, call, *words):
        for left in reversed(range(TRIES)):
            try:
                return call(*words)
            except OSError:
                if not left:
                    raise
                time.sleep(0.005)

    def read_byte_data(self, address, register):
        return self.ask(self.bus.read_byte_data, address, register)

    def write_byte_data(self, address, register, value):
        return self.ask(self.bus.write_byte_data, address, register, value)


def board():
    """The bus, if a PiSugar 3 answers on it."""
    from smbus2 import SMBus
    for _ in range(50):  # the bus can take a moment to appear while starting
        if os.path.exists("/dev/i2c-1"):
            break
        time.sleep(0.1)
    bus = Patient(SMBus(1))
    volts = (bus.read_byte_data(ADDRESS, 0x22) << 8 | bus.read_byte_data(ADDRESS, 0x23)) / 1000
    if not (2.5 <= volts <= 4.5 and bus.read_byte_data(ADDRESS, 0x2A) <= 100):
        raise OSError("that is not a PiSugar 3")
    return bus


def put(bus, register, value):
    bus.write_byte_data(ADDRESS, 0x0B, 0x29)
    bus.write_byte_data(ADDRESS, register, value)
    bus.write_byte_data(ADDRESS, 0x0B, 0)


def cut_power(bus):
    for _ in range(100):  # the first that works is the last thing this Pi does
        try:
            put(bus, 0x02, bus.read_byte_data(ADDRESS, 0x02) & ~0x20 & 0xFF)
        except OSError:
            pass  # asked again: giving up would leave the Pi halted with its power on
        time.sleep(0.01)


def clock(bus):
    """The board's clock, as seconds since 1970 if it was given the time (in UTC)."""
    def number(register):
        value = bus.read_byte_data(ADDRESS, register)
        return (value >> 4) * 10 + (value & 15)

    while True:
        parts = [number(register) for register in (0x31, 0x32, 0x33, 0x35, 0x36, 0x37)]
        if parts == [number(register) for register in (0x31, 0x32, 0x33, 0x35, 0x36, 0x37)]:
            break
    year, month, day, hour, minute, second = parts
    return calendar.timegm((2000 + year, month, day, hour, minute, second))


def keep_wake(bus, path):
    """Set the time to wake at again, a moment from now, if it passed while the Pi was
    shutting down or is about to. The board acts on it only once the Pi's power is
    off, so one that was missed would leave the Pi off until the same time tomorrow.

    Only for a time noted since this start, which powersave does just before it asks
    for the shutdown: a low battery and `powersave off` take the note away, and a
    shutdown by hand long after is not ours to undo.
    """
    _pi, before, wake = noted(path)
    now = clock(bus)
    if not wake or not now - time.monotonic() - 5 <= before <= now:
        return
    if not wake - 5 <= now <= wake + LATE:
        return
    then = (now + SOON) % DAY
    for register, value in ((0x45, then // 3600), (0x46, then // 60 % 60), (0x47, then % 60)):
        put(bus, register, value // 10 << 4 | value % 10)
    put(bus, 0x44, 0x7F)
    put(bus, 0x40, bus.read_byte_data(ADDRESS, 0x40) | 0x80)


def noted(path):
    """What powersave noted in `path`: the time on the Pi's clock and on the board's
    at one moment, and the time to wake at by the board's. The file is not root's,
    so it is read with care and may say anything; zeros for what is no use."""
    try:
        file = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(file).st_mode):
                return 0, 0, 0
            note = json.loads(os.read(file, 1000))
        finally:
            os.close(file)
        pi, then, wake = note["pi"], note["board"], note.get("wake")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 0, 0, 0
    if type(pi) not in (int, float) or type(then) is not int:
        return 0, 0, 0
    return pi, then, wake if type(wake) is int else 0


def take_time(bus, note=""):
    then = clock(bus)
    pi, before, _wake = noted(note) if note else (0, 0, 0)
    # A clock behind the Pi's was never given the time, but it has counted since the note.
    if pi and before <= then <= time.time():
        then = pi + then - before
    # Only ever forwards: a clock that was never set must not take the Pi back in time.
    if then > time.time():
        time.clock_settime(time.CLOCK_REALTIME, then)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if action in ("poweroff", "halt"):
            bus = board()
            try:
                with open(PLACE) as place:
                    keep_wake(bus, place.read(4096))
            except Exception as error:  # whatever it is, the power must still be cut
                print(f"eink_cards: {error}", file=sys.stderr)
            cut_power(bus)
        elif action == "clock":
            note = sys.argv[2] if len(sys.argv) > 2 else ""
            if note:
                try:  # /run is root's and emptied at every start
                    with open(PLACE, "w") as place:
                        place.write(note)
                except OSError as error:
                    print(f"eink_cards: {error}", file=sys.stderr)
            take_time(board(), note)
    except (OSError, ImportError, ValueError, OverflowError) as error:
        print(f"eink_cards: {error}", file=sys.stderr)  # no PiSugar 3: nothing to do
