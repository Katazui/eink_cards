"""Send a Frame to a real panel through Waveshare's driver."""

import fcntl
import importlib
import json
import signal
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from PIL import Image, ImageChops

from . import web
from .panels import Panel
from .render import Frame

VENDOR = Path(__file__).resolve().parent.parent / "vendor"
TIMEOUT_SECONDS = 120
SLEEP_SECONDS = 15  # for going to sleep after a refresh that failed
SPI = Path("/dev/spidev0.0")


class DisplayError(Exception):
    """The panel could not be updated."""


def has_driver(panel: Panel) -> bool:
    return (VENDOR / "waveshare_epd" / f"{panel.module}.py").exists()


def load_driver(panel: Panel):
    """Import the panel's driver, which also takes hold of the panel's pins."""
    if not has_driver(panel):
        raise DisplayError(f"driver missing; run: .venv/bin/python tools/fetch_driver.py {panel.name}")
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    try:
        return importlib.import_module(f"waveshare_epd.{panel.module}")
    except Exception as error:  # a missing library, or pins that another program holds
        raise DisplayError(f"could not start the driver ({error}); check this Pi with: "
                           ".venv/bin/python tools/doctor.py") from error


def _forget_driver() -> None:
    # Once its pins are let go a loaded driver cannot be used again, so the next
    # refresh imports it afresh.
    for name in [name for name in sys.modules if name.split(".")[0] == "waveshare_epd"]:
        del sys.modules[name]


# One function per driver calling style. Waveshare's modules are not consistent,
# so a new style means a new function here and its name in Panel.protocol.

def _either(epd, *names: str):
    """The same function is spelled differently from driver to driver."""
    return next(getattr(epd, name) for name in names if hasattr(epd, name))


def _mono(epd, image: Image.Image, *start) -> None:
    epd.init(*start)
    epd.display(epd.getbuffer(image.convert("1")))


def _mono_full(epd, image: Image.Image) -> None:
    _mono(epd, image, 0)  # 0 asks for a full refresh rather than a partial one


def _mono_lut(epd, image: Image.Image) -> None:
    _mono(epd, image, epd.lut_full_update)


def _mono_1in02(epd, image: Image.Image) -> None:
    epd.Init()
    epd.display(epd.getbuffer(image.convert("1")))


def _mono_3in52(epd, image: Image.Image) -> None:
    _mono(epd, image)
    # This driver only loads the picture; the refresh is asked for separately.
    epd.lut_GC()
    epd.refresh()


def _gray4_3in7(epd, image: Image.Image) -> None:
    epd.init(0)
    epd.display_4Gray(epd.getbuffer_4Gray(image.convert("L")))


def _gray4(epd, image: Image.Image) -> None:
    _either(epd, "init_4Gray", "Init_4Gray", "init_4GRAY")()
    _either(epd, "display_4Gray", "display_4GRAY")(epd.getbuffer_4Gray(image.convert("L")))


def _red_layer(epd, image: Image.Image) -> None:
    # Two 1-bit layers; 0 means "put ink here" in both. The input holds only pure
    # black, white and red (or yellow), so black is where red is 0 and the colour
    # is where red is not matched by blue.
    red, _, blue = image.split()
    is_black = red
    is_red = ImageChops.add(blue, ImageChops.invert(red))
    epd.init()
    epd.display(epd.getbuffer(is_black.convert("1")), epd.getbuffer(is_red.convert("1")))


def _colour(epd, image: Image.Image) -> None:
    epd.init()
    epd.display(epd.getbuffer(image))


PROTOCOLS = {"mono": _mono, "mono_full": _mono_full, "mono_lut": _mono_lut,
             "mono_1in02": _mono_1in02, "mono_3in52": _mono_3in52, "gray4_3in7": _gray4_3in7,
             "gray4": _gray4, "red_layer": _red_layer, "colour": _colour}


@contextmanager
def _time_limit(seconds: int):
    # Waveshare's drivers wait on the BUSY pin forever if the panel never answers.
    def stop(*_):
        raise DisplayError(f"the panel did not finish in {seconds}s; check the cable, and that "
                           "the panel setting is your exact model and version")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _refreshes() -> dict[str, float]:
    try:
        return json.loads((web.CACHE / "refreshes.json").read_text())
    except (OSError, ValueError):
        return {}


def _note_refresh(panel: Panel) -> None:
    times = _refreshes() | {panel.name: time.time()}
    web.save(web.CACHE / "refreshes.json", json.dumps(times).encode())


def cooldown_left(panel: Panel) -> float:
    """Seconds until the panel may refresh again."""
    since = time.time() - _refreshes().get(panel.name, 0)
    # The Pi has no clock battery, so the time can jump back; wait in full then.
    return min(panel.cooldown, max(0, panel.cooldown - since))


@contextmanager
def _turn(panel: Panel):
    """Wait for other commands using the panel, then for its cooldown."""
    web.CACHE.mkdir(parents=True, exist_ok=True)
    with open(web.CACHE / "panel.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another command is using the panel; waiting for it.", flush=True)
            fcntl.flock(lock, fcntl.LOCK_EX)
        left = cooldown_left(panel)
        if left > 0:
            print(f"Drawing in {left:.0f}s: this panel needs {panel.cooldown}s between refreshes "
                  "(Ctrl+C to cancel).", flush=True)
            time.sleep(left)
        _note_refresh(panel)  # also counts if drawing is cut short
        try:
            yield
        finally:
            _note_refresh(panel)


def show(frame: Frame) -> None:
    """Draw the frame, then put the panel to sleep. The picture stays."""
    panel = frame.panel
    if not SPI.exists():
        raise DisplayError("there is no SPI connection here; on a Pi run ./setup.sh, and on "
                           "another computer add --out card.png to save a picture instead")
    if not has_driver(panel):
        load_driver(panel)  # explains how to get it
    image = frame.for_driver()
    with _turn(panel):
        # Loaded only now, because a driver holds the panel's pins from the moment
        # it is imported and another command may have been using them until here.
        send(load_driver(panel), panel, image)


def send(driver, panel: Panel, image: Image.Image) -> None:
    # Some drivers send one byte at a time, so a big panel on a slow Pi takes minutes.
    limit = TIMEOUT_SECONDS * max(1, panel.width * panel.height // 100_000)
    epd = None
    try:
        with _time_limit(limit):
            epd = driver.EPD()
            PROTOCOLS[panel.protocol](epd, image)
            # Leaving a panel powered can damage it, so always finish with sleep.
            _either(epd, "sleep", "Sleep")()
    except BaseException:  # also Ctrl+C: some HATs cannot cut the panel's power
        if epd is not None:
            # Whatever went wrong, still ask the panel to sleep. The first error is
            # the one worth reporting, so a second one here is dropped.
            with suppress(Exception), _time_limit(SLEEP_SECONDS):
                _either(epd, "sleep", "Sleep")()
        raise
    finally:
        # Cuts power and lets go of the pins, also after an error. Most drivers cut
        # power in sleep() already, and doing it twice is harmless; letting go is
        # what allows the next command, in this program or another, to use the panel.
        try:
            driver.epdconfig.module_exit(cleanup=True)
        finally:
            _forget_driver()
