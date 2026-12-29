#!/usr/bin/python3
"""The two things about a PiSugar 3 that need root. tools/powersave_setup.sh installs
a copy; nothing here is run from the project folder.

    poweroff, halt   As the last step of shutting down, cut the Pi's power. Until
                     then the board keeps a halted Pi powered, and cannot wake it.
    clock            When starting, take the time from the board's clock, since the
                     Pi has none of its own and may be drawing before the internet
                     has told it the time.
"""

import calendar
import os
import sys
import time

ADDRESS = 0x57


def board():
    """The bus, if a PiSugar 3 answers on it."""
    from smbus2 import SMBus
    for _ in range(50):  # the bus can take a moment to appear while starting
        if os.path.exists("/dev/i2c-1"):
            break
        time.sleep(0.1)
    bus = SMBus(1)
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
        put(bus, 0x02, bus.read_byte_data(ADDRESS, 0x02) & ~0x20 & 0xFF)
        time.sleep(0.01)


def take_time(bus):
    def number(register):
        value = bus.read_byte_data(ADDRESS, register)
        return (value >> 4) * 10 + (value & 15)

    while True:
        parts = [number(register) for register in (0x31, 0x32, 0x33, 0x35, 0x36, 0x37)]
        if parts == [number(register) for register in (0x31, 0x32, 0x33, 0x35, 0x36, 0x37)]:
            break
    year, month, day, hour, minute, second = parts
    then = calendar.timegm((2000 + year, month, day, hour, minute, second))  # kept in UTC
    # Only ever forwards: a clock that was never set must not take the Pi back in time.
    if then > time.time():
        time.clock_settime(time.CLOCK_REALTIME, then)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if action in ("poweroff", "halt"):
            cut_power(board())
        elif action == "clock":
            take_time(board())
    except (OSError, ImportError, ValueError, OverflowError) as error:
        print(f"eink_cards: {error}", file=sys.stderr)  # no PiSugar 3: nothing to do
