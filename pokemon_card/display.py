"""Send a Frame to a real panel through Waveshare's driver."""

import importlib
import signal
import sys
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageChops

from .panels import Panel
from .render import Frame

VENDOR = Path(__file__).resolve().parent.parent / "vendor"
TIMEOUT_SECONDS = 120


class DisplayError(Exception):
    """The panel could not be updated."""


def load_driver(panel: Panel):
    if not (VENDOR / "waveshare_epd" / f"{panel.name}.py").exists():
        raise DisplayError(f"driver missing; run: .venv/bin/python tools/fetch_driver.py {panel.name}")
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    return importlib.import_module(f"waveshare_epd.{panel.name}")


# One function per driver calling style. Waveshare's modules are not consistent,
# so a new style means a new function here and its name in Panel.protocol.

def _gray4_3in7(epd, image: Image.Image) -> None:
    epd.init(0)
    epd.display_4Gray(epd.getbuffer_4Gray(image.convert("L")))


def _gray4(epd, image: Image.Image) -> None:
    epd.init_4Gray() if hasattr(epd, "init_4Gray") else epd.Init_4Gray()
    epd.display_4Gray(epd.getbuffer_4Gray(image.convert("L")))


def _red_layer(epd, image: Image.Image) -> None:
    # Two 1-bit layers; 0 means "put ink here" in both. The input holds only pure
    # black, white and red, so black is where red is 0 and red is where only green is.
    red, green, _ = image.split()
    is_black = red
    is_red = ImageChops.add(green, ImageChops.invert(red))
    epd.init()
    epd.display(epd.getbuffer(is_black.convert("1")), epd.getbuffer(is_red.convert("1")))


def _colour(epd, image: Image.Image) -> None:
    epd.init()
    epd.display(epd.getbuffer(image))


PROTOCOLS = {"gray4_3in7": _gray4_3in7, "gray4": _gray4, "red_layer": _red_layer,
             "colour": _colour}


@contextmanager
def _time_limit(seconds: int):
    # Waveshare's drivers wait on the BUSY pin forever if the panel never answers.
    def stop(*_):
        raise DisplayError(f"the panel stayed busy for {seconds}s; check the cable and panel name")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def show(frame: Frame) -> None:
    """Draw the frame, then put the panel to sleep. The picture stays."""
    panel = frame.panel
    if not Path("/dev/spidev0.0").exists():
        raise DisplayError("SPI is off; run ./setup.sh (or: sudo raspi-config nonint do_spi 0)")
    send(load_driver(panel), panel, frame.for_driver())


def send(driver, panel: Panel, image: Image.Image) -> None:
    epd = driver.EPD()
    try:
        with _time_limit(TIMEOUT_SECONDS):
            PROTOCOLS[panel.protocol](epd, image)
            # Leaving a panel powered can damage it, so always finish with sleep.
            epd.sleep()
    except BaseException:
        driver.epdconfig.module_exit()  # cuts power to the panel
        raise
