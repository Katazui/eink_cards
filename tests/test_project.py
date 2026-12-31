import calendar
import importlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import tomllib
import types
from pathlib import Path

import pytest
from PIL import Image

from eink_cards import __main__ as cli
from eink_cards import battery, catalog, deck, display, pick, service, settings, web as net
from eink_cards.dither import dither
from eink_cards.games import GAMES, SHOWN, lorcana, magic, pokemon
from eink_cards.panels import CHOICES, PANELS, WHITE, Look
from eink_cards.render import compose, render, to_frame
from eink_cards.sample import LINES, sample_card

ALL = list(PANELS.values())
REAL_DOWNLOAD = net.download
REAL_SEND = display.send
METHODS = CHOICES["dither"]


@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_frame_has_native_size_and_only_real_inks(panel, orientation):
    frame = render(sample_card(), LINES, panel, Look(orientation=orientation))
    image = frame.for_driver()
    assert image.size == (panel.width, panel.height)
    assert {c for _, c in image.getcolors()} <= {ink.code for ink in panel.inks}
    width, height = frame.preview().size
    assert panel.width == panel.height or (height > width) == (orientation == "portrait")


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("name", ["epd3in7", "epd7in3e"])
def test_flat_ink_colours_survive_dithering(method, name):
    panel = PANELS[name]
    for index, ink in enumerate(panel.inks):
        result = dither(Image.new("RGB", (24, 24), ink.seen), panel, method)
        counts = dict((c, n) for n, c in result.getcolors())
        assert counts.get(index, 0) >= 24 * 24 * 0.6, (ink.name, counts)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
def test_white_background_stays_clean(method, panel):
    result = dither(Image.new("RGB", (24, 24), "white"), panel, method)
    assert result.getcolors() == [(24 * 24, panel.inks.index(WHITE))]


@pytest.mark.parametrize("method", ["floyd", "atkinson", "bayer"])
def test_dithering_keeps_average_brightness(method):
    panel = PANELS["epd3in7"]
    result = dither(Image.new("RGB", (64, 64), (128,) * 3), panel, method)
    seen = [panel.inks[i].seen[0] for i in result.tobytes()]
    assert abs(sum(seen) / len(seen) - 128) < 12


@pytest.mark.parametrize("size", [(280, 480), (480, 280), (480, 800), (800, 480)])
def test_without_caption_the_whole_card_is_centred(size):
    canvas = compose(Image.new("RGB", (600, 825), "black"), [], size)
    left, top, right, bottom = canvas.convert("L").point(lambda v: 255 - v).getbbox()
    assert right - left == size[0] or bottom - top == size[1]  # as large as possible
    assert abs((right - left) / (bottom - top) - 600 / 825) < 0.01  # nothing cut or stretched
    assert abs(left - (size[0] - right)) <= 1 and abs(top - (size[1] - bottom)) <= 1


@pytest.mark.parametrize("fit", ["crop", "stretch"])
@pytest.mark.parametrize("size", [(280, 480), (480, 280), (480, 800)])
def test_crop_and_stretch_fill_the_screen(fit, size):
    # A red card with a blue left half: cropping keeps the middle, stretching keeps it all.
    card = Image.new("RGB", (600, 825), "red")
    card.paste("blue", (0, 0, 300, 825))
    canvas = compose(card, ["ignored"], size, fit)
    assert canvas.size == size
    assert canvas.getpixel((0, 0)) == canvas.getpixel((0, size[1] - 1)) == (0, 0, 255)
    assert canvas.getpixel((size[0] - 1, 0)) == (255, 0, 0)


def test_black_background_stays_solid_and_caption_turns_white():
    panel = PANELS["epd3in7"]
    clear = Image.new("RGBA", (600, 825), (0, 0, 0, 0))  # like a card's see-through corners
    assert compose(clear, [], (280, 480), background="black").getextrema() == ((0, 0),) * 3
    plain, captioned = (render(sample_card(), lines, panel, Look(background="black")).preview()
                        .crop((0, 440, 280, 480)).convert("L").getextrema()
                        for lines in ([], LINES))
    assert plain == (0, 0)
    assert captioned == (0, 255)


def test_look_order_is_command_line_then_deck_then_panel():
    panel = PANELS["epd3in7"]
    assert settings.look_for(panel, {}).fit == "stretch"
    assert settings.look_for(PANELS["epd7in3e"], {}).fit == "whole"
    assert settings.look_for(panel, {"fit": "crop"}).fit == "crop"
    assert settings.look_for(panel, {"fit": "crop"}, {"fit": "whole"}).fit == "whole"
    # Stretching sideways or over the caption is never what was meant ...
    assert settings.look_for(panel, {}, {"orientation": "landscape"}).fit == "whole"
    assert settings.look_for(panel, {}, caption=True).fit == "whole"
    # ... unless it was asked for.
    assert settings.look_for(panel, {"fit": "stretch"}, {"orientation": "landscape"}).fit == "stretch"
    with pytest.raises(ValueError, match="fit must be"):
        settings.look_for(panel, {"fit": "zoom"})


def test_every_panel_recommends_allowed_settings():
    for panel in ALL:
        for key, values in CHOICES.items():
            assert getattr(panel.look, key) in values
        assert panel.cooldown >= 60
        assert panel.protocol in display.PROTOCOLS


@pytest.mark.parametrize("flags, expected", [([], False), (["--caption"], True)])
def test_caption_is_off_unless_asked_for(tmp_path, flags, expected):
    out = tmp_path / "card.png"
    assert cli.main(["show", "sample", "--panel", "epd3in7", "--fit", "whole",
                     "--out", str(out), *flags]) == 0
    below_card = Image.open(out).convert("L").crop((0, 436, 280, 480))
    assert (below_card.getextrema()[0] < 255) == expected


def test_flip_turns_the_picture_but_not_the_preview():
    panel = PANELS["epd3in7"]
    canvas = Image.new("RGB", (280, 480), "white")
    canvas.paste("black", (0, 0, 40, 40))
    normal, flipped = (to_frame(canvas, panel, "none", flip) for flip in (False, True))
    assert normal.for_driver().getpixel((5, 5)) == (0, 0, 0)
    assert flipped.for_driver().getpixel((274, 474)) == (0, 0, 0)
    assert normal.preview().tobytes() == flipped.preview().tobytes()


@pytest.fixture(autouse=True)
def system(monkeypatch, tmp_path):
    """Tests must never touch the real slideshow service, or the owner's deck.toml."""
    calls = []
    (tmp_path / "fresh").mkdir()
    monkeypatch.setattr(settings, "DECK", tmp_path / "fresh" / "deck.toml")

    def run(*command):
        calls.append(" ".join(command))
        return True, "Linger=yes"

    monkeypatch.setattr(service, "_run", run)
    monkeypatch.setattr(service, "UNIT", tmp_path / "unit" / service.NAME)
    monkeypatch.setattr(battery, "DEVICE", tmp_path / "no-i2c")  # nor a real battery
    monkeypatch.setattr(service, "HOOK", tmp_path / "no-hook")
    return calls


# --- Waveshare's real drivers, run against a pretend SPI bus ---------------

@pytest.fixture
def bus(monkeypatch):
    sent = types.SimpleNamespace(bytes=0, exits=[], data=bytearray())
    fake = types.ModuleType("waveshare_epd.epdconfig")
    fake.RST_PIN, fake.DC_PIN, fake.CS_PIN, fake.BUSY_PIN, fake.PWR_PIN = 17, 25, 8, 24, 18
    reads = iter(lambda: None, 0)
    state = {"busy": 0, "data": 0}

    def digital_read(_pin):
        next(reads)
        state["busy"] ^= 1  # alternate, since panels disagree on what 1 means
        return state["busy"]

    def digital_write(pin, value):
        if pin == fake.DC_PIN:  # high for picture data, low for commands
            state["data"] = value

    def write(data):
        sent.bytes += len(data)
        if state["data"]:
            sent.data += bytes(value & 0xFF for value in data)  # as the real bus cuts them

    fake.digital_read, fake.digital_write = digital_read, digital_write
    fake.delay_ms = lambda *_: None
    fake.spi_writebyte = fake.spi_writebyte2 = write
    fake.SPI = types.SimpleNamespace(writebytes=write, writebytes2=write)
    fake.module_init = lambda *_, **__: 0
    fake.module_exit = lambda cleanup=False: sent.exits.append(cleanup)
    for name in [m for m in sys.modules if m.startswith("waveshare_epd")]:
        monkeypatch.delitem(sys.modules, name)
    # A few drivers import these without using them. A Pi has them; this computer may not.
    for name in ("RPi", "RPi.GPIO", "distutils", "distutils.command",
                 "distutils.command.build_scripts"):
        if name not in sys.modules:
            monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(
                GPIO=None, command=None, build_scripts=None))
    monkeypatch.syspath_prepend(str(display.VENDOR))
    if (display.VENDOR / "waveshare_epd").exists():
        importlib.import_module("waveshare_epd").epdconfig = fake
    monkeypatch.setitem(sys.modules, "waveshare_epd.epdconfig", fake)
    yield sent
    for name in [m for m in sys.modules if m.startswith("waveshare_epd")]:
        sys.modules.pop(name)


def _driver(panel):
    if not display.has_driver(panel):
        pytest.skip(f"fetch it with: tools/fetch_driver.py {panel.name}")
    return display.load_driver(panel)


def _flat(panel, ink):
    return to_frame(Image.new("RGB", (panel.width, panel.height), ink.seen), panel,
                    "none").for_driver()


def _filling(data, panel):
    """The byte values that fill a good part of the screen."""
    return {value for value in set(data) if data.count(value) >= panel.width * panel.height // 32}


@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
def test_real_driver_accepts_the_frame(panel, bus):
    driver = _driver(panel)
    assert (driver.EPD_WIDTH, driver.EPD_HEIGHT) == (panel.width, panel.height)
    display.send(driver, panel, render(sample_card(), LINES, panel).for_driver())
    bits = {2: 1, 3: 2, 4: 2}.get(len(panel.inks), 4)
    assert bus.bytes >= panel.width * panel.height * bits // 8
    assert bus.exits and bus.exits[-1] is True  # powered down, and the pins let go
    assert not [name for name in sys.modules if name.startswith("waveshare_epd.epd")]


@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
def test_every_ink_reaches_the_driver_as_something_different(panel, bus):
    driver = _driver(panel)
    sent = []
    for ink in panel.inks:
        del bus.data[:]
        display.PROTOCOLS[panel.protocol](driver.EPD(), _flat(panel, ink))
        sent.append(bytes(bus.data))
    assert len(set(sent)) == len(panel.inks)


@pytest.mark.parametrize("panel", [p for p in ALL if not p.protocol.startswith("gray4")],
                         ids=lambda p: p.name)
def test_white_is_what_the_driver_itself_calls_white(panel, bus):
    # Drivers disagree on whether a 1 or a 0 means ink, and some turn a layer over
    # themselves. Each one's own Clear() shows what a white screen looks like to it.
    driver = _driver(panel)
    epd = driver.EPD()
    display.PROTOCOLS[panel.protocol](epd, _flat(panel, WHITE))
    ours = _filling(bus.data, panel)
    del bus.data[:]
    epd.Clear()
    theirs = _filling(bus.data, panel)
    # A black and white driver may also wipe a second memory that display() leaves alone.
    assert ours and (ours <= theirs if len(panel.inks) == 2 else ours == theirs)


def test_3in7_gray_codes_reach_the_driver_as_four_levels(bus):
    panel = PANELS["epd3in7"]
    driver = _driver(panel)
    canvas = Image.new("RGB", (280, 480))
    for i, ink in enumerate(panel.inks):
        canvas.paste(ink.seen, (0, i * 120, 280, (i + 1) * 120))
    buffer = driver.EPD().getbuffer_4Gray(to_frame(canvas, panel, "none").for_driver().convert("L"))
    assert [buffer[row * 70] for row in (0, 120, 240, 360)] == [0x00, 0x55, 0xAA, 0xFF]


def test_red_panel_layers(bus):
    panel = PANELS["epd7in5b_V2"]
    driver = _driver(panel)
    image = Image.new("RGB", (800, 480), "white")
    image.paste((0, 0, 0), (0, 0, 800, 160))
    image.paste((255, 0, 0), (0, 160, 800, 320))
    layers = []

    class Fake(driver.EPD):
        def display(self, black, red):
            layers.extend((bytes(black), bytes(red)))

    display.PROTOCOLS["red_layer"](Fake(), image)
    # The driver uses 1 for ink in both buffers.
    black, red = layers
    assert [black[row * 100] for row in (0, 160, 320)] == [0xFF, 0, 0]
    assert [red[row * 100] for row in (0, 160, 320)] == [0, 0xFF, 0]


def test_panel_is_powered_off_after_an_error(bus):
    panel = PANELS["epd3in7"]
    driver = _driver(panel)
    with pytest.raises(AttributeError):
        display.send(driver, panel, None)
    # The driver's own sleep cuts the power, and then the pins are let go.
    assert bus.exits == [False, True]


def test_stuck_panel_times_out(monkeypatch):
    monkeypatch.setattr(display, "TIMEOUT_SECONDS", 1)
    exits = []

    class Stuck:
        def init(self, _mode):
            while True:
                pass

    driver = types.SimpleNamespace(EPD=Stuck, epdconfig=types.SimpleNamespace(
        module_exit=lambda cleanup: exits.append(1)))
    with pytest.raises(display.DisplayError, match="did not finish"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert exits == [1]


def _pretend_driver(fail_in=None, error=None, sleep_errors=()):
    """A driver that fails where asked, and notes what was called."""
    calls = []

    class Pretend:
        def step(self, name):
            calls.append(name)
            if name == fail_in:
                if error is None:  # the panel never answers
                    while True:
                        pass
                raise error

        def init(self, _mode):
            self.step("init")

        def getbuffer_4Gray(self, image):
            return image

        def display_4Gray(self, _buffer):
            self.step("display")

        def sleep(self):
            calls.append("sleep")
            if calls.count("sleep") <= len(sleep_errors):  # one for each time it is asked
                raise sleep_errors[calls.count("sleep") - 1]

    config = types.SimpleNamespace(module_exit=lambda cleanup: calls.append(f"exit {cleanup}"))
    return types.SimpleNamespace(EPD=Pretend, epdconfig=config), calls


def test_a_good_refresh_sleeps_once_and_lets_go():
    driver, calls = _pretend_driver()
    display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert calls == ["init", "display", "sleep", "exit True"]


@pytest.mark.parametrize("error, raised", [
    (None, display.DisplayError),  # hangs until the time limit
    (OSError("bus"), OSError),  # the driver fails
    (KeyboardInterrupt(), KeyboardInterrupt),  # Ctrl+C, or being stopped by the system
])
def test_a_failed_refresh_still_sleeps_and_reports_the_first_error(monkeypatch, error, raised):
    monkeypatch.setattr(display, "TIMEOUT_SECONDS", 1)
    driver, calls = _pretend_driver("display", error)
    with pytest.raises(raised):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert calls == ["init", "display", "sleep", "exit True"]


def test_sleep_failing_after_an_error_does_not_hide_it_or_keep_the_pins():
    driver, calls = _pretend_driver("init", OSError("first"), sleep_errors=[RuntimeError("second")])
    with pytest.raises(OSError, match="first"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert calls == ["init", "sleep", "exit True"]


def test_sleep_itself_failing_is_tried_once_more_and_reported():
    driver, calls = _pretend_driver(sleep_errors=[OSError("no sleep")])
    with pytest.raises(OSError, match="no sleep"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert calls == ["init", "display", "sleep", "sleep", "exit True"]


def test_a_panel_that_hangs_while_going_to_sleep_is_given_up_on(monkeypatch):
    monkeypatch.setattr(display, "SLEEP_SECONDS", 1)
    driver, calls = _pretend_driver("init", OSError("first"))
    driver.EPD.sleep = lambda self: calls.append("sleep") or self.step(None)  # never returns
    with pytest.raises(OSError, match="first"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert calls == ["init", "sleep", None, "exit True"]


def test_a_driver_that_cannot_start_still_lets_go():
    def no_panel():
        raise OSError("no SPI")

    exits = []
    driver = types.SimpleNamespace(EPD=no_panel, epdconfig=types.SimpleNamespace(
        module_exit=lambda cleanup: exits.append(cleanup)))
    with pytest.raises(OSError, match="no SPI"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert exits == [True]


# --- Cooldown ---------------------------------------------------------------

@pytest.fixture
def clock(monkeypatch, tmp_path):
    """A pretend clock and panel, so waiting takes no time."""
    now = types.SimpleNamespace(time=1_000_000.0, slept=[], drawn=0)

    def sleep(seconds):
        now.slept.append(seconds)
        now.time += seconds

    def send(*_):
        now.drawn += 1
        now.time += 5

    monkeypatch.setattr(net, "CACHE", tmp_path)
    monkeypatch.setattr(display, "time", types.SimpleNamespace(time=lambda: now.time, sleep=sleep))
    monkeypatch.setattr(display, "send", send)
    monkeypatch.setattr(display, "load_driver", lambda panel: None)
    monkeypatch.setattr(display, "SPI", tmp_path)
    return now


def test_second_refresh_waits_for_the_cooldown(clock):
    frame = render(sample_card(), [], PANELS["epd3in7"])
    display.show(frame)
    assert clock.slept == []
    clock.time += 60
    display.show(frame)
    assert clock.slept == [120] and clock.drawn == 2
    clock.time += 180
    display.show(frame)
    assert clock.slept == [120]


def test_failed_refresh_counts_and_clock_jumps_wait_at_most_once(clock, monkeypatch):
    frame = render(sample_card(), [], PANELS["epd3in7"])

    def broken(*_):
        raise display.DisplayError("broken")

    monkeypatch.setattr(display, "send", broken)
    with pytest.raises(display.DisplayError):
        display.show(frame)
    assert display.cooldown_left(PANELS["epd3in7"]) == 180
    clock.time -= 1_000
    assert display.cooldown_left(PANELS["epd3in7"]) == 180
    assert display.cooldown_left(PANELS["epd7in3e"]) == 0


def test_the_driver_takes_the_pins_only_during_our_turn(clock, monkeypatch):
    # Importing a driver takes hold of the panel's pins, which another command may be using.
    def load(_panel):
        with open(net.CACHE / "panel.lock") as other, pytest.raises(BlockingIOError):
            display.fcntl.flock(other, display.fcntl.LOCK_EX | display.fcntl.LOCK_NB)
        loaded.append(1)

    loaded = []
    monkeypatch.setattr(display, "has_driver", lambda _panel: True)
    monkeypatch.setattr(display, "load_driver", load)
    display.show(render(sample_card(), [], PANELS["epd3in7"]))
    assert loaded == [1] and clock.drawn == 1


def test_big_panels_get_longer_to_finish(monkeypatch):
    limits = []

    @display.contextmanager
    def limit(seconds):
        limits.append(seconds)
        yield

    monkeypatch.setattr(display, "_time_limit", limit)
    monkeypatch.setitem(display.PROTOCOLS, "gray4_3in7", lambda *_: None)
    monkeypatch.setitem(display.PROTOCOLS, "gray4", lambda *_: None)
    driver = types.SimpleNamespace(EPD=lambda: types.SimpleNamespace(sleep=lambda: None),
                                   epdconfig=types.SimpleNamespace(module_exit=lambda cleanup: 0))
    for name in ("epd3in7", "epd13in3k"):
        display.send(driver, PANELS[name], None)
    assert limits == [display.TIMEOUT_SECONDS, display.TIMEOUT_SECONDS * 6]


def test_fetch_tool_knows_where_every_driver_is():
    spec = importlib.util.spec_from_file_location(
        "fetch_driver", display.VENDOR.parent / "tools" / "fetch_driver.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    modules = {panel.module for panel in ALL}
    assert set(tool.ELSEWHERE) <= modules
    assert PANELS["epd2in13c"].module == "epd2in13bc" in modules
    assert tool.address("epd3in7").endswith("/python/lib/waveshare_epd/epd3in7.py")
    assert "/E-paper_Separate_Program/4inch_e-Paper_E/" in tool.address("epd4in0e")
    assert tool.COMMIT in tool.address("epd4in0e")


def test_two_commands_take_turns(clock):
    with display._turn(PANELS["epd3in7"]):
        with open(net.CACHE / "panel.lock") as other, pytest.raises(BlockingIOError):
            display.fcntl.flock(other, display.fcntl.LOCK_EX | display.fcntl.LOCK_NB)


# --- Games, deck and command line, with the network replaced ---------------

CARD = (b'{"id":"test1-1","localId":"1","name":"Sample","rarity":"Common",'
        b'"image":"https://img/test1/1","set":{"name":"Test","cardCount":{"official":9}}}')
LIST = (b'[{"id":"a-1","name":"One","image":"x"},{"id":"a-2","name":"Two"},'
        b'{"id":"a-3","name":"Three","image":"x"}]')


def _op(card_id, name, kind="CHARACTER", language="en", set_id="OP01", pack="-Test- [OP-01]"):
    return [card_id, card_id.partition("_")[0], "SR", kind, name, pack, set_id, language]


ONE_PIECE = {  # as DotGG sends it: the names of the columns once, then a row for each card
    "names": ["id", "id_normal", "rarity", "cardType", "name", "CardSets", "set", "language"],
    "data": [_op("OP01-001", "Red Hat"), _op("OP01-002", "Blue Hat"),
             _op("OP01-002_p1", "Blue Hat", language="jp"),  # still says SAMPLE
             _op("OP01-900", "DON!!", kind="DON"),
             _op("ST01-001", "Boat", set_id="ST01", pack="-Bow &amp; Stern- [ST-01]"),
             _op("OP01-001_p1", "Red Hat (Promo)", set_id="P", pack="Promo Pack")],
}


def yugioh_answer(url):
    if "cardsets" in url:
        return [{"set_name": "Set One!", "set_code": "S", "num_of_cards": 2}]
    cards = [{"id": number, "name": name, "type": kind, "card_sets": [{"set_name": "Set One!"}],
              "card_images": [{"image_url": f"https://img/{number}.jpg"}]}
             for number, name, kind in ((11, "Test Beast", "Effect Monster"),
                                        (12, "Test Charm", "Spell Card"))]
    if "cardset=" in url:
        return {"data": cards}
    offset = int(url.rpartition("=")[2])  # one card a page
    return {"data": cards[offset:offset + 1],
            "meta": {"rows_remaining": 1 - offset, "next_page_offset": offset + 1}}


def lorcana_answer(url):
    if url.endswith("/sets"):
        return {"results": [{"code": "1", "name": "First Tale"}, {"code": "P1", "name": "Promos"}]}

    def card(number, name, version, kinds, rarity="Super_rare", picture=True):
        uris = {"digital": {"large": f"https://img/large/{number}.avif?1"}} if picture else None
        return {"collector_number": number, "name": name, "version": version, "type": kinds,
                "rarity": rarity, "lang": "en", "image_uris": uris}

    if "/sets/1/" in url:
        return [card("1", "Mouse", "Brave Tailor", ["Character"]),
                card("2", "A Tune", None, ["Action", "Song"]),
                card("3", "No Picture", None, ["Character"], picture=False)]
    return [card("7", "Mouse", "Guest", ["Character"], "Promo")]


def magic_answer(url):
    def card(number, name, kind, **image):
        return {"set": "tst", "set_name": "Test", "collector_number": number, "name": name,
                "rarity": "rare", "type_line": kind,
                **(image or {"image_uris": {"large": f"https://img/{number}.jpg?123"}})}

    beast = card("1", "Test Beast", "Artifact Creature")
    zap = card("2", "Zap + Zip", "Instant // Creature")
    double = card("3", "Two // Sides", "Land // Creature",
                  card_faces=[{"image_uris": {"large": "https://img/3.jpg"}}])
    if "card-names" in url:
        return {"data": ["Test Beast", "Zap + Zip"]}
    if "/cards/search" in url:
        if "ghost" in url:
            raise net.CatalogError("no matches", 404)
        if "page=2" in url:
            return {"data": [double], "has_more": False}
        return {"data": [beast, zap], "has_more": True, "next_page": f"{url}&page=2"}
    return zap if "Zap" in url or url.endswith("/2") else double if url.endswith("/3") else beast


@pytest.fixture
def web(monkeypatch, tmp_path):
    png = io.BytesIO()
    sample_card().save(png, "PNG")
    calls = []

    def download(url):
        calls.append(url)
        if url.startswith("https://img/"):
            return png.getvalue()
        if "ygoprodeck" in url:
            return json.dumps(yugioh_answer(url)).encode()
        if "lorcast" in url:
            return json.dumps(lorcana_answer(url)).encode()
        if "scryfall" in url:
            return json.dumps(magic_answer(url)).encode()
        if "static.dotgg" in url:
            return png.getvalue()
        if "api.dotgg" in url:
            return json.dumps(ONE_PIECE).encode()
        if "category=" in url or "trainerType=" in url:
            kind = url.rpartition("%3A")[2]
            return b'[{"id":"a-1","image":"x"}]' if kind == "Pokemon" else (
                b'[{"id":"a-3","image":"x"}]' if kind in ("Trainer", "Item") else b"[]")
        if url.endswith("/sets"):
            return b'[{"id":"a","name":"Set A","cardCount":{"total":3}}]'
        if "/sets/" in url:
            return b'{"cards":%s}' % LIST
        return CARD if "/cards/" in url else LIST

    monkeypatch.setattr(net, "CACHE", tmp_path)
    monkeypatch.setattr(net, "offline", False)
    monkeypatch.setattr(catalog, "keep", 1000)
    monkeypatch.setattr(catalog, "keep_bytes", 0)
    # The tests' folder may be on a small disk in memory, which would look nearly full.
    monkeypatch.setattr(catalog.shutil, "disk_usage",
                        lambda _path: types.SimpleNamespace(free=20 * catalog.FREE))
    monkeypatch.setattr(net, "download", download)
    monkeypatch.setattr(magic, "PAUSE", 0)
    monkeypatch.setattr(lorcana, "PAUSE", 0)
    return calls


def test_show_saves_a_preview_and_second_time_uses_the_cache(web, tmp_path):
    out = tmp_path / "card.png"
    for _ in range(2):
        assert cli.main(["show", "test1-1", "--panel", "epd3in7", "--out", str(out)]) == 0
    assert Image.open(out).size == (280, 480)
    assert web == [f"{pokemon.API}/cards/test1-1", "https://img/test1/1/high.png"]


def test_only_secure_addresses_are_downloaded(monkeypatch):
    monkeypatch.setattr(net, "offline", False)
    for address in ("file:///etc/passwd", "http://img/1.png", "ftp://img/1.png"):
        with pytest.raises(net.CatalogError, match="secure"):
            REAL_DOWNLOAD(address)


def test_a_list_that_cannot_be_renewed_is_asked_for_once_an_hour(web, tmp_path):
    tries = []

    def fetch():
        tries.append(1)
        if len(tries) > 1:
            raise net.CatalogError("busy")
        return ["a"]

    assert net.cached("lists/x", fetch) == ["a"]
    os.utime(tmp_path / "lists" / "x.json", (0, 0))  # now it is too old
    assert [net.cached("lists/x", fetch) for _ in range(3)] == [["a"]] * 3
    assert len(tries) == 2
    old = time.time() - net.LIST_DAYS * 86400
    os.utime(tmp_path / "lists" / "x.json", (old, old))  # the hour has passed
    net.cached("lists/x", fetch)
    assert len(tries) == 3


def test_a_service_that_changes_its_answers_is_an_error_not_a_crash(web, monkeypatch, capsys):
    monkeypatch.setattr(net, "download", lambda url: b'[{"card_image": "https://img/1.jpg"}]')
    assert cli.main(["search", "--game", "onepiece", "luffy"]) == 1
    assert "does not understand" in capsys.readouterr().err


def test_damaged_image_is_removed(web, tmp_path):
    card = catalog.get_card("pokemon:test1-1")
    path = tmp_path / "pokemon" / "images" / "test1-1.png"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a png")
    with pytest.raises(net.CatalogError):
        catalog.get_image(card)
    assert catalog.get_image(card).size == (600, 825)


@pytest.mark.parametrize("bad", ["../../etc/passwd", "..", "a b", "", "chess:e4", "set:a", "all"])
def test_bad_card_ids_are_refused(web, bad):
    with pytest.raises(net.CatalogError):
        catalog.get_card(bad)
    assert web == []


def test_one_piece_comes_from_one_download_without_sample_pictures(web):
    game = GAMES["onepiece"]
    # No Japanese printing, whose picture says SAMPLE, and no DON!! card.
    assert game.all_ids(game.kinds) == ["OP01-001", "OP01-002", "ST01-001", "OP01-001_p1"]
    assert game.search("red") == [
        ("OP01-001", "Red Hat", "Test"), ("OP01-001_p1", "Red Hat (Promo)", "Promo Pack")]
    assert {item.id: (item.name, item.count) for item in game.sets()} == {
        "OP01": ("Test", 2), "ST01": ("Bow & Stern", 1), "P": ("Promotion cards", 1)}
    for typed in ("OP01", "op-01", "OP-01"):  # the last is how the first service spelled it
        assert game.set_ids(typed, game.kinds) == ["OP01-001", "OP01-002"]
    for typed in ("PROMO", "op-pr", "p"):  # the first two are from the services before
        assert game.set_ids(typed, game.kinds) == ["OP01-001_p1"]
    card = catalog.get_card("onepiece:op01-001")
    assert card.lines() == ["Red Hat", "Test · OP01-001", "Super Rare"]
    assert len(web) == 1  # the whole list at once
    assert card.image_url == "https://static.dotgg.gg/onepiece/card/OP01-001.webp"
    assert catalog.get_image(card).size == (600, 825)
    assert len(web) == 2


def test_one_piece_ids_from_the_services_before_still_work(web):
    game = GAMES["onepiece"]
    assert game.card("OP01-001_P1").name == "Red Hat (Promo)"
    # An ending that is not known, such as TCGplayer's number, shows the plain card.
    assert game.card("OP01-001_454513").ref == "onepiece:OP01-001"
    with pytest.raises(net.CatalogError, match="no One Piece card"):
        game.card("OP09-999_p1")


def test_an_empty_one_piece_list_is_not_saved_as_the_whole_list(web, monkeypatch):
    monkeypatch.setitem(ONE_PIECE, "data", [_op("OP01-900", "DON!!", kind="DON")])
    with pytest.raises(net.CatalogError, match="without cards"):
        GAMES["onepiece"].all_ids(("character",))
    assert not (net.CACHE / "onepiece/lists/dotgg.json").exists()


@pytest.mark.parametrize("name", ["index", "cards", "tcgcsv"])
def test_one_piece_pictures_from_the_service_before_are_fetched_again(web, name):
    old = net.CACHE / f"onepiece/lists/{name}.json"  # its list, and a picture that says SAMPLE
    picture = net.CACHE / "onepiece/images/OP01-001.jpg"
    net.save(old, b'[{"id": "OP01-001"}]')  # fresh, and without what is needed now
    net.save(picture, b"old")
    other = net.CACHE / "pokemon/images/a-1.png"
    net.save(other, b"kept")
    card = catalog.get_card("onepiece:OP01-001")
    assert not old.exists() and not picture.exists() and other.exists()
    assert catalog.get_image(card).size == (600, 825)


def test_entries_for_every_game_expand_without_repeats(web):
    assert deck.expand(["a-3", "pokemon:set:a", "set:a", "onepiece:ST01-001"]) == [
        "pokemon:a-3", "pokemon:a-1", "onepiece:ST01-001"]
    everything = deck.expand(["all"])
    assert len(everything) == 13 and {ref.split(":")[0] for ref in everything} == set(GAMES)
    with pytest.raises(ValueError):
        deck.expand([])


def test_kinds_limit_sets_and_games_but_not_single_cards(web, monkeypatch):
    monkeypatch.setitem(ONE_PIECE, "data", [_op("OP01-001", "Red Hat"), _op(
        "ST01-001", "Boat", kind="STAGE", set_id="ST01", pack="-Test- [ST-01]")])
    kinds = {name: game.default_kinds for name, game in GAMES.items()}
    assert deck.expand(["set:a", "a-3"], kinds) == ["pokemon:a-1", "pokemon:a-3"]
    assert deck.expand(["pokemon:all"], kinds) == ["pokemon:a-1"]
    assert "onepiece:ST01-001" not in deck.expand(["onepiece:all"], kinds)
    assert deck.expand(["onepiece:set:ST-01"]) == ["onepiece:ST01-001"]
    items = {"pokemon": ("item",), "yugioh": ("spell",), "magic": ("land",)}
    assert deck.expand(["pokemon:all", "yugioh:all", "yugioh:set:set-one", "magic:set:tst"],
                       items) == ["pokemon:a-3", "yugioh:12", "magic:tst-3"]


def test_every_game_has_sensible_kinds():
    for game in GAMES.values():
        assert game.default_kinds and set(game.default_kinds) < set(game.kinds)


def test_lorcana_reads_each_set_once_and_asks_for_pictures_the_pi_can_open(web):
    game = GAMES["lorcana"]
    assert game.all_ids(game.kinds) == ["1-1", "1-2", "P1-7"]  # none without a picture
    assert game.all_ids(game.default_kinds) == ["1-1", "P1-7"]
    assert game.set_ids("p1", game.kinds) == ["P1-7"]
    assert game.search("mouse") == [("1-1", "Mouse - Brave Tailor", "First Tale"),
                                    ("P1-7", "Mouse - Guest", "Promos")]
    assert [(item.id, item.name, item.count) for item in game.sets()] == [
        ("1", "First Tale", 2), ("P1", "Promos", 1)]
    card = catalog.get_card("lorcana:1-1")
    assert card.lines() == ["Mouse - Brave Tailor", "First Tale · 1", "Super rare"]
    assert len(web) == 3  # the sets, then each set once
    assert card.image_url == "https://img/full/1.jpg?1"  # not the AVIF one in the list
    assert catalog.get_image(card).size == (600, 825)
    with pytest.raises(net.CatalogError, match="no Lorcana card"):
        game.card("1-3")


def test_yugioh_reads_every_page_once(web):
    game = GAMES["yugioh"]
    assert game.search("test") == [("11", "Test Beast", "Set One!"), ("12", "Test Charm", "Set One!")]
    card = catalog.get_card("yugioh:12")
    assert (card.name, card.kind) == ("Test Charm", "spell")
    assert len(web) == 2
    assert catalog.get_image(card).size == (600, 825)
    with pytest.raises(net.CatalogError):
        game.card("99")


def test_magic_names_sides_and_kinds(web):
    game = GAMES["magic"]
    assert [item[0] for item in game.search("test")] == ["tst-1", "tst-2", "tst-3"]
    assert game.search("ghost") == []
    assert game.all_ids(("creature",)) == ["name=Test+Beast", "name=Zap+%2B+Zip"]
    beast, zap = (catalog.get_card(f"magic:{card_id}") for card_id in game.all_ids(("creature",)))
    assert (beast.id, beast.kind, zap.id, zap.kind) == ("tst-1", "creature", "tst-2", "instant")
    kinds = {"magic": ("creature",)}
    assert catalog.is_wanted("magic:name=Test+Beast", beast, kinds)
    assert not catalog.is_wanted("magic:name=Zap+%2B+Zip", zap, kinds)
    assert catalog.is_wanted("magic:tst-2", zap, kinds)  # asked for by itself
    assert catalog.get_card("magic:tst-3").image_url == "https://img/3.jpg"
    assert catalog.get_image(beast).size == (600, 825)
    assert (net.CACHE / "magic" / "images" / "tst-1.jpg").exists()


def test_next_passes_over_magic_cards_of_other_kinds(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["games", "magic"]) == 0
    capsys.readouterr()
    for _ in range(2):
        assert cli.main(["next", "--no-shuffle"]) == 0
    assert capsys.readouterr().out == "Test Beast (magic:tst-1)\n" * 2


def test_unaltered_cards_keep_their_shape_and_tones():
    panel = PANELS["epd3in7"]
    gray = Image.new("RGB", (600, 825), (0x55,) * 3)
    gray.paste((0xAA,) * 3, (0, 400, 600, 825))
    frame = render(gray, [], panel, Look(fit="stretch"), unaltered=True).preview().convert("L")
    assert [frame.getpixel((140, y)) for y in (5, 100, 380, 475)] == [0xFF, 0x55, 0xAA, 0xFF]


def test_kinds_command(deck_file, capsys):
    assert cli.main(["kinds", "pokemon", "item", "supporter"]) == 0
    assert settings.load()["pokemon_kinds"] == ["supporter", "item"]
    assert cli.main(["kinds", "onepiece", "all"]) == 0
    assert settings.load()["onepiece_kinds"] == list(GAMES["onepiece"].kinds)
    capsys.readouterr()
    assert cli.main(["kinds", "pokemon"]) == 0
    assert re.search(r"item +shown", capsys.readouterr().out)
    assert cli.main(["kinds", "pokemon", "default"]) == 0
    assert settings.load()["pokemon_kinds"] == ["pokemon"]
    before = deck_file.read_text()
    assert cli.main(["kinds", "pokemon", "dragon"]) == 1
    assert deck_file.read_text() == before


def test_adding_from_a_hidden_game_says_so(deck_file, capsys):
    assert cli.main(["add", "yugioh:11"]) == 0
    assert "eink_cards games pokemon onepiece yugioh" in capsys.readouterr().out


def test_old_card_list_is_used_when_offline(web, monkeypatch, tmp_path):
    GAMES["pokemon"].all_ids(GAMES["pokemon"].kinds)
    os.utime(tmp_path / "pokemon" / "lists" / "cards.json", (0, 0))

    def offline(url):
        raise net.CatalogError("offline")

    monkeypatch.setattr(net, "download", offline)
    assert GAMES["pokemon"].all_ids(GAMES["pokemon"].kinds) == ["a-1", "a-3"]
    with pytest.raises(net.CatalogError):
        GAMES["pokemon"].set_ids("a", GAMES["pokemon"].kinds)


def test_search_covers_every_game_even_if_one_is_down(web, monkeypatch, capsys):
    good = net.download

    def download(url):
        if "tcgdex" in url:
            raise net.CatalogError("down")
        return good(url)

    monkeypatch.setattr(net, "download", download)
    assert cli.main(["search", "boat"]) == 0
    output = capsys.readouterr()
    assert "onepiece:ST01-001" in output.out and "no Pokemon results" in output.err


def test_add_keeps_the_rest_of_the_deck_file(web, tmp_path):
    path = tmp_path / "deck.toml"
    path.write_text(settings.EXAMPLE.read_text())
    before = path.read_text()
    assert deck.add(path, "test1-1") == "Sample, Test"
    assert deck.add(path, "pokemon:test1-1") is None
    assert path.read_text().replace('    "pokemon:test1-1",  # Sample, Test\n', "") == before


@pytest.mark.parametrize("text", ['cards = ["a"]\n', 'cards = [\n    "a"\n]\n'])
def test_add_leaves_a_file_it_cannot_edit_alone(web, tmp_path, text):
    path = tmp_path / "deck.toml"
    path.write_text(text)
    with pytest.raises(ValueError):
        deck.add(path, "test1-1")
    assert path.read_text() == text


def test_only_chosen_games_are_shown():
    entries = ["base1-4", "onepiece:set:OP-01", "all"]
    assert deck.only(entries, ["onepiece"]) == ["onepiece:set:OP-01", "onepiece:all"]
    assert deck.only(entries, list(GAMES))[:2] == entries[:2]
    with pytest.raises(ValueError, match="eink_cards add onepiece"):
        deck.only(["base1-4"], ["onepiece"])


def test_games_command_saves_the_choice(web, monkeypatch, tmp_path, capsys):
    path = tmp_path / "deck.toml"
    before = settings.EXAMPLE.read_text()
    path.write_text(before)
    monkeypatch.setattr(settings, "DECK", path)
    assert cli.main(["games", "onepiece"]) == 0
    assert "pokemon      hidden" in capsys.readouterr().out
    assert settings.load()["games"] == ["onepiece"]
    assert settings.load()["cards"] == tomllib.loads(before)["cards"]
    assert cli.main(["games", "all"]) == 0
    assert settings.load()["games"] == list(GAMES)
    assert SHOWN == ("pokemon", "onepiece")
    path.write_text('games = ["chess"]\npanel = "epd3in7"\ncards = []\n')
    assert cli.main(["games"]) == 1
    path.write_text('panel = "epd3in7"\ncards = []\n')  # an older file without the setting
    assert cli.main(["games", "pokemon"]) == 0
    assert settings.load()["games"] == ["pokemon"]


def test_next_goes_round_the_deck(web):
    assert [cli._next_card(["a", "b", "c"]) for _ in range(4)] == ["a", "b", "c", "a"]


def test_shuffle_shows_every_card_once_per_round(web):
    cards = list("abcdef")
    for _ in range(5):
        assert sorted(cli._next_card(cards, True) for _ in cards) == cards
    shown = [cli._next_card(["a", "b"], True) for _ in range(30)]
    assert all(one != two for one, two in zip(shown, shown[1:]))  # also across rounds
    assert cli._next_card(["a"], True) == cli._next_card(["a"], True) == "a"


def test_new_cards_are_mixed_into_the_next_stretch_and_the_round_goes_on(web, capsys):
    cli.random.seed(1)
    cards = [f"onepiece:{n}" for n in range(2000)]
    shown = [cli._next_card(cards, True) for _ in range(500)]
    more = [*cards, *(f"onepiece:new{n}" for n in range(100))]
    later = [cli._next_card(more, True) for _ in range(1600)]
    new = ["new" in ref for ref in later]
    assert sum(new[:400]) == 100  # all of them soon, about one card in four
    assert max(sum(new[at:at + 12]) for at in range(400)) < 12  # and never in a row
    assert sorted(shown + later) == sorted(more)  # nothing repeated, nothing missed
    assert "100 new cards, mixed into the next 400" in capsys.readouterr().out
    assert sorted(cli._next_card(more, True) for _ in more) == sorted(more)  # the next round


def test_new_cards_at_the_end_of_a_round_wait_for_the_next_one(web):
    cards = [f"onepiece:{n}" for n in range(5)]
    for _ in cards:
        cli._next_card(cards, True)
    more = [*cards, "onepiece:new"]
    assert sorted(cli._next_card(more, True) for _ in more) == sorted(more)  # not shown twice


def test_a_card_that_is_gone_is_left_out_of_the_round(web):
    cards = [f"onepiece:{n}" for n in range(9)]
    shown = [cli._next_card(cards, True) for _ in range(3)]
    gone = next(ref for ref in cards if ref not in shown)
    now = [ref for ref in cards if ref != gone]
    assert sorted(shown + [cli._next_card(now, True) for _ in range(5)]) == sorted(now)


def test_another_game_starts_a_new_round(web):
    cards = [f"onepiece:{n}" for n in range(5)]
    cli._next_card(cards, True)
    both = [*cards, "pokemon:a"]
    assert sorted(cli._next_card(both, True) for _ in both) == sorted(both)


@pytest.mark.parametrize("shuffle", [True, False])
def test_a_card_put_back_comes_again_but_not_for_ever(web, shuffle):
    cards = list("abcdef")
    first = cli._next_card(cards, shuffle)
    for _ in range(cli.AGAIN):
        cli._put_back(shuffle)
        assert cli._next_card(cards, shuffle) == first
    cli._put_back(shuffle)  # tried often enough: the others get their turn
    rest = [cli._next_card(cards, shuffle) for _ in range(5)]
    assert sorted([first, *rest]) == cards and "held" not in cli._state()


def test_games_take_turns_when_balanced(web):
    cards = [f"pokemon:{n}" for n in range(9)] + ["onepiece:a", "onepiece:b"]
    shown = [cli._next_card(cards, True, True) for _ in range(18)]
    assert set(shown) == set(cards)
    assert sum(ref.startswith("onepiece") for ref in shown) == 9
    assert len({ref for ref in shown if ref.startswith("pokemon")}) == 9
    games = [ref.partition(":")[0] for ref in shown]
    assert all(one != two for one, two in zip(games, games[1:]))
    # Turning it off starts a plain round with each card once.
    assert sorted(cli._next_card(cards, True, False) for _ in cards) == sorted(cards)


def test_balance_is_only_for_whole_games(deck_file):
    config = settings.load()
    parser = cli._parser(config)
    assert cli._balanced(parser.parse_args(["next"]), config)
    for words in (["next", "--list"], ["slideshow", "--cards", "base1-4"]):
        assert not cli._balanced(parser.parse_args(words), config)
    assert cli.main(["settings", "balance", "off"]) == 0
    assert not cli._balanced(parser.parse_args(["next"]), settings.load())


def test_download_then_offline_uses_only_saved_cards(deck_file, web, monkeypatch, capsys):
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["offline", "on"]) == 1  # nothing saved yet
    assert cli.main(["next", "--offline"]) == 1
    assert "eink_cards download" in capsys.readouterr().err
    assert cli.main(["download", "2", "--game", "onepiece"]) == 0
    assert len(catalog.saved()) == 2 and "2/2" in capsys.readouterr().out
    assert cli.main(["download", "50", "--game", "onepiece"]) == 0  # only two more exist
    assert "no more cards" in capsys.readouterr().out
    assert len(catalog.saved()) == 4
    assert cli.main(["offline", "on"]) == 0
    web.clear()
    capsys.readouterr()
    monkeypatch.setattr(net, "download", REAL_DOWNLOAD)  # which refuses while offline
    for _ in range(4):
        assert cli.main(["next", "--no-shuffle"]) == 0
    assert len(set(re.findall(r"onepiece:[^)]+", capsys.readouterr().out))) == 4


def test_offline_magic_cards_are_found_by_kind(deck_file, monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    assert cli.main(["games", "magic"]) == 0
    assert cli.main(["kinds", "magic", "all"]) == 0
    assert cli.main(["download", "2"]) == 0
    assert catalog.saved() == ["magic:tst-1", "magic:tst-2"]
    names = catalog.expand("magic:all")
    assert catalog.only_saved(names, {"magic": ("creature",)}) == ["magic:tst-1"]


def test_delete_removes_saved_cards_and_nothing_else(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    assert cli.main(["games", "all"]) == 0
    assert cli.main(["download", "6", "--no-shuffle"]) == 0
    before, deck_text = catalog.saved(), settings.DECK.read_text()
    games = {ref.partition(":")[0] for ref in before}
    assert len(before) == 6 and len(games) > 1
    capsys.readouterr()
    assert cli.main(["delete"]) == 0  # only says what there is
    assert "onepiece" in capsys.readouterr().out and catalog.saved() == before
    assert cli.main(["delete", before[0]]) == 0
    assert catalog.saved() == before[1:]
    assert cli.main(["delete", before[0]]) == 1  # no longer there
    assert "none of those" in capsys.readouterr().err
    game = before[-1].partition(":")[0]
    assert cli.main(["delete", game]) == 0
    left = catalog.saved()
    assert left and not any(ref.startswith(f"{game}:") for ref in left)
    assert cli.main(["delete", "all"]) == 0
    assert catalog.saved() == [] and settings.DECK.read_text() == deck_text
    assert list(net.CACHE.glob("*/lists/*"))  # the card lists are kept


@pytest.mark.parametrize("count", ["0", "1001"])
def test_download_is_limited(deck_file, count, capsys):
    assert cli.main(["download", count]) == 1
    assert "1 to 1000" in capsys.readouterr().err


def test_keep_decides_how_many_saved_cards_stay(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    assert cli.main(["settings", "keep", "2"]) == 0
    assert cli.main(["download", "3"]) == 1  # more than are kept
    assert "settings keep" in capsys.readouterr().err
    assert cli.main(["download", "2", "--game", "onepiece"]) == 0
    assert cli.main(["download", "2", "--game", "onepiece"]) == 0
    assert len(catalog.saved()) == 2  # the two oldest made way
    assert cli.main(["settings", "keep", "all"]) == 0
    assert settings.load()["keep"] == 0 and "keep is all" in capsys.readouterr().out
    assert cli.main(["download", "1001", "--game", "pokemon"]) == 0  # as many as there are
    assert len(catalog.saved()) == 3 and "all are kept" in capsys.readouterr().out
    for wrong in ("0", "-5", "many", "5MB", "2TB"):
        assert cli.main(["settings", "keep", wrong]) == 1
    assert settings.load()["keep"] == 0


def _save_images(tmp_path, count, size):
    """Made-up saved images of `size` bytes each, oldest first."""
    paths = []
    for number in range(count):
        path = tmp_path / "pokemon" / "images" / f"a-{number}.png"
        net.save(path, bytes(size))
        os.utime(path, (number, number))
        catalog._trim(path)
        paths.append(path)
    return paths


def test_keep_can_be_a_size(deck_file, monkeypatch, tmp_path, capsys):
    assert cli.main(["settings", "keep", "0.1", "gb"]) == 0
    assert 'keep = "0.1GB"' in deck_file.read_text() and "keep is 0.1GB" in capsys.readouterr().out
    assert settings.kept(settings.load()["keep"]) == (0, 100_000_000)
    assert cli.main(["download", "0"]) == 1  # sets the limits, as every command does
    assert (catalog.keep, catalog.keep_bytes) == (0, 100_000_000)
    monkeypatch.setattr(catalog, "keep_bytes", 1000)
    paths = _save_images(tmp_path, 12, 100)
    # The eleventh went over, so the oldest made way, and a little more to save counting.
    assert [path.exists() for path in paths] == [False] * 2 + [True] * 10
    assert json.loads((tmp_path / "images.json").read_text()) == [10, 1000]
    deck_file.write_text(deck_file.read_text().replace('"0.1GB"', '"lots"'))
    assert cli.main(["settings"]) == 1 and "24GB" in capsys.readouterr().err


def test_saved_images_never_fill_the_disk(web, monkeypatch, tmp_path):
    free = [5 * catalog.FREE]
    monkeypatch.setattr(catalog.shutil, "disk_usage",
                        lambda _path: types.SimpleNamespace(free=free[0]))
    monkeypatch.setattr(catalog, "keep", 0)  # every one is kept
    paths = _save_images(tmp_path, 3, 100)
    free[0] = catalog.FREE - 150
    newest = tmp_path / "pokemon" / "images" / "a-9.png"
    net.save(newest, bytes(100))
    catalog._trim(newest)
    # Two of 100 bytes cover the 150 that were short; the card being shown stays.
    assert [path.exists() for path in paths] == [False, False, True] and newest.exists()
    free[0] = 0
    catalog._trim(newest)
    assert newest.exists() and not paths[2].exists()


def test_keep_says_what_the_disk_can_hold(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(catalog.shutil, "disk_usage",
                        lambda _path: types.SimpleNamespace(free=21 * catalog.FREE))
    assert cli.main(["settings", "keep", "24GB"]) == 0
    assert "room for about 20.0 GB" in capsys.readouterr().out
    assert cli.main(["settings", "keep", "all"]) == 0
    assert "Not advised" in capsys.readouterr().out
    assert cli.main(["settings", "keep", "500"]) == 0
    said = capsys.readouterr().out
    assert "keep is 500" in said and "room for" not in said and "Not advised" not in said


def test_slideshow_uses_saved_cards_when_the_connection_drops(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["show", "onepiece:OP01-001"]) == 0
    assert cli.main(["show", "onepiece:OP01-002"]) == 0
    deck.expand(["pokemon:all", "onepiece:all"], settings.kinds(settings.load()))
    capsys.readouterr()

    def dropped(url):
        raise net.Unreachable("no network")

    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 6:
            raise KeyboardInterrupt

    monkeypatch.setattr(net, "download", dropped)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["slideshow"]) == 130
    shown = re.findall(r"\((onepiece:[^)]+)\)", capsys.readouterr().out)
    assert len(shown) == 6 and set(shown) == {"onepiece:OP01-001", "onepiece:OP01-002"}
    assert waits == [600] * 6
    assert cli.main(["next"]) == 0  # one card by hand falls back too
    # Both saved cards come up before either repeats, round after round.
    config = settings.load()
    args = cli._parser(config).parse_args(["slideshow"])
    cards, spare = cli._cards(args, config), []
    capsys.readouterr()
    for _ in range(6):
        assert cli._show_saved(cards, spare, args, config)
    shown = re.findall(r"\((onepiece:[^)]+)\)", capsys.readouterr().out)
    assert all(set(shown[at:at + 2]) == {"onepiece:OP01-001", "onepiece:OP01-002"}
               for at in (0, 2, 4))


def test_slideshow_goes_back_to_every_card_when_the_connection_returns(deck_file, web,
                                                                       monkeypatch, capsys):
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["show", "onepiece:OP01-001"]) == 0
    deck.expand(["pokemon:all", "onepiece:all"], settings.kinds(settings.load()))
    capsys.readouterr()
    good, waits = net.download, []

    def download(url):
        if len(waits) < 2:  # no connection for the first two cards
            raise net.Unreachable("no network")
        return good(url)

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 8:
            raise KeyboardInterrupt

    monkeypatch.setattr(net, "download", download)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["slideshow"]) == 130
    shown = re.findall(r"\((\w+:[^)]+)\)", capsys.readouterr().out)
    assert shown[:2] == ["onepiece:OP01-001"] * 2  # the only saved card, meanwhile
    assert len(set(shown[2:])) > 1  # and then the others again, saved or not
    # A card that is already saved is not downloaded a second time.
    assert sum("OP01-001.webp" in url for url in web) == 1


def test_slideshow_slows_down_when_card_after_card_fails(deck_file, monkeypatch):
    def refuse(_ref):
        raise net.CatalogError("HTTP 429", 429)

    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 8:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.catalog, "get_card", refuse)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["slideshow"]) == 130
    assert waits == [10, 20, 40, 80, 160, 320, 600, 600]  # never slower than the slideshow


def test_shuffle_keeps_the_place_in_the_normal_order(web):
    cards = ["a", "b", "c"]
    assert cli._next_card(cards) == "a"
    cli._next_card(cards, True)
    assert cli._next_card(cards) == "b"


def test_shuffle_command_changes_only_that_line(web, monkeypatch, tmp_path):
    path = tmp_path / "deck.toml"
    before = settings.EXAMPLE.read_text().replace("shuffle = true", "shuffle = false")
    path.write_text(before)
    monkeypatch.setattr(settings, "DECK", path)
    assert cli.main(["shuffle", "on"]) == 0
    assert path.read_text() == before.replace("shuffle = false", "shuffle = true")
    assert cli.main(["shuffle", "off"]) == 0
    assert path.read_text() == before


DECK_TEXT = """panel = "epd3in7"
flip = false  # keep this comment
# fit = "stretch"  # whole, crop, stretch
cards = [
    "base1-4",  # Charizard, Base Set
    "onepiece:OP01-003",  # Monkey.D.Luffy (003), Romance Dawn
    "onepiece:OP01-016",  # Nami, Romance Dawn
]
"""


@pytest.fixture
def deck_file(web, monkeypatch, tmp_path):
    path = tmp_path / "deck.toml"
    path.write_text(DECK_TEXT)
    monkeypatch.setattr(settings, "DECK", path)
    return path


def test_settings_change_and_go_back_without_losing_comments(deck_file, capsys):
    for words in (["fit", "crop"], ["flip", "on"], ["minutes", "5"], ["games", "onepiece"]):
        assert cli.main(["settings", *words]) == 0
    text = deck_file.read_text()
    assert 'fit = "crop"  # whole, crop, stretch' in text
    assert "flip = true  # keep this comment" in text
    config = settings.load()
    assert (config["minutes"], config["games"]) == (5, ["onepiece"])
    assert cli.main(["settings", "fit", "default"]) == 0
    assert "fit" not in settings.load()
    capsys.readouterr()
    assert cli.main(["settings"]) == 0
    output = capsys.readouterr().out
    assert re.search(r"fit +stretch .*panel default", output) and re.search(r"flip +on", output)


@pytest.mark.parametrize("words", [["fit", "zoom"], ["flip", "maybe"], ["minutes", "1"],
                                   ["minutes", "nan"], ["minutes", "soon"], ["panel", "tv"],
                                   ["games", "chess"], ["fit", "whole", "crop"]])
def test_wrong_settings_change_nothing(deck_file, words, capsys):
    assert cli.main(["settings", *words]) == 1
    assert words[0] in capsys.readouterr().err
    assert deck_file.read_text() == DECK_TEXT


def test_the_first_run_makes_deck_toml_from_the_example(capsys):
    assert not settings.DECK.exists()
    assert cli.main(["settings"]) == 0
    assert settings.DECK.read_text() == settings.EXAMPLE.read_text()
    assert settings.load()["minutes"] == settings.DEFAULTS["minutes"]


@pytest.mark.parametrize("text, said", [
    ('panel = "epd3in7', "mistake"), ("cards = []", "must name your panel"),
    ('panel = "epd3in7_V9"', "did you mean epd3in7"), ('panel = "epd3in7"\nflip = "yes"', "flip"),
    ('panel = "epd3in7"\nminutes = "5"', "minutes"), ('panel = "epd3in7"\ncards = "a"', "cards"),
    ('panel = "epd3in7"\ngames = "pokemon"', "games"),
    ('panel = "epd3in7"\nyugioh_kinds = "monster"', "yugioh_kinds")])
def test_slips_in_a_hand_edited_file_are_explained(deck_file, capsys, text, said):
    deck_file.write_text(text)
    assert cli.main(["next"]) == 1
    assert said in capsys.readouterr().err


def test_panels_are_listed_found_and_checked(deck_file, monkeypatch, tmp_path, capsys):
    assert cli.main(["panels"]) == 0
    listed = capsys.readouterr().out
    assert all(panel.name in listed for panel in ALL)
    assert re.search(r"epd3in7 .*<- yours, seen working", listed)
    assert cli.main(["panels", "yellow"]) == 0
    assert capsys.readouterr().out.count("epd") == sum("yellow" in p.title for p in ALL) == 6
    with pytest.raises(SystemExit):
        cli.main(["show", "sample", "--panel", "epd7in5v2"])
    assert "did you mean" in capsys.readouterr().err
    monkeypatch.setattr(display, "VENDOR", tmp_path)  # no drivers here
    assert cli.main(["settings", "panel", "epd2in13c"]) == 0
    assert "tools/fetch_driver.py epd2in13c" in capsys.readouterr().out
    assert settings.load()["panel"] == "epd2in13c"


@pytest.mark.parametrize("words, gone", [(["2"], "onepiece:OP01-003"), (["nami"], "onepiece:OP01-016"),
                                         (["base1-4"], "base1-4"), (["op01-003"], "onepiece:OP01-003")])
def test_remove_by_number_name_or_id(deck_file, words, gone):
    before = settings.load()["cards"]
    assert cli.main(["remove", *words]) == 0
    assert settings.load()["cards"] == [entry for entry in before if entry != gone]


@pytest.mark.parametrize("text", ["0", "4", "zoro", "romance dawn"])
def test_unclear_remove_changes_nothing(deck_file, text):
    assert cli.main(["remove", text]) == 1
    assert deck_file.read_text() == DECK_TEXT


def test_names_and_ids_are_understood(web, monkeypatch):
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: False))
    games = ["onepiece"]
    assert pick.one("blue hat", games) == "onepiece:OP01-002"
    assert pick.one("onepiece", games) == "onepiece:all"
    assert pick.several(["blue", "hat"], games) == ["onepiece:OP01-002"]
    assert pick.several(["onepiece:ST01-001", "all"], games) == ["onepiece:ST01-001", "all"]
    with pytest.raises(net.CatalogError, match="2 cards match"):
        pick.one("red hat", games)
    with pytest.raises(net.CatalogError, match="no card matches"):
        pick.one("ghost", games)
    # An id is looked up in every game, whichever has it.
    monkeypatch.setattr(GAMES["pokemon"], "card", lambda _id: (_ for _ in ()).throw(
        net.CatalogError("not here")), raising=False)
    assert pick.one("ST01-001", games) == "onepiece:ST01-001"


def test_choosing_from_a_list(web, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(pick, "PAGE", 1)
    answers = iter(["2", "", "", "2"])  # 2 is not on screen until Enter shows it
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    assert pick.one("red hat", ["onepiece"]) == "onepiece:OP01-001_p1"
    monkeypatch.setattr("builtins.input", lambda _prompt: "q")
    assert cli.main(["show", "red", "hat"]) == 130


def test_again_redraws_the_card_on_the_panel(deck_file, monkeypatch, tmp_path, capsys):
    assert cli.main(["again"]) == 1
    drawn = []
    monkeypatch.setattr(cli, "show", drawn.append)
    assert cli.main(["show", "onepiece:OP01-002"]) == 0
    assert cli.main(["show", "onepiece:ST01-001", "--out", str(tmp_path / "x.png")]) == 0
    capsys.readouterr()
    assert cli.main(["again", "--flip"]) == 0
    assert "onepiece:OP01-002" in capsys.readouterr().out
    assert drawn[1].flipped and not drawn[0].flipped


def test_defaults_are_every_card_shuffled_stretched_and_upside_down(deck_file, monkeypatch):
    deck_file.write_text('panel = "epd3in7"\ncards = []\n')
    frames, waits = [], []
    monkeypatch.setattr(cli, "show", frames.append)

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 12:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    seen = []
    monkeypatch.setattr(cli.catalog, "get_card",
                        lambda ref, real=catalog.get_card: seen.append(ref) or real("onepiece:OP01-001"))
    assert cli.main(["slideshow"]) == 130
    everything = ["pokemon:a-1", *(f"onepiece:{card_id}" for card_id in (
        "OP01-001", "OP01-002", "ST01-001", "OP01-001_p1"))]  # no trainers, no other games
    games = [ref.partition(":")[0] for ref in seen]
    assert all(one != two for one, two in zip(games[:8], games[1:8]))  # the games take turns
    assert set(seen[:8]) == set(everything)  # one round shows every card
    assert waits == [600] * 12 and all(frame.flipped for frame in frames)
    assert settings.look_for(PANELS["epd3in7"], settings.load()).fit == "stretch"


def test_source_list_shows_only_the_list(deck_file):
    parser = cli._parser(settings.load())
    assert len(cli._cards(parser.parse_args(["next"]), settings.load())) == 5
    assert cli.main(["settings", "source", "list"]) == 0
    config = settings.load()
    assert cli._cards(parser.parse_args(["next"]), config)[0] == "pokemon:base1-4"
    assert len(cli._cards(parser.parse_args(["slideshow", "--all"]), config)) == 5


def test_clearing_several_times_waits_between_and_always_sleeps(deck_file, clock, monkeypatch,
                                                               capsys):
    driver, calls = _pretend_driver()
    monkeypatch.setattr(display, "send", lambda *args: (REAL_SEND(*args), clock.slept.append("drawn")))
    monkeypatch.setattr(display, "load_driver", lambda panel: driver)
    assert cli.main(["clear", "--times", "5"]) == 0
    assert calls == ["init", "display", "sleep", "exit True"] * 5
    # A full rest before every refresh but the first, and nothing drawn in between.
    assert clock.slept == ["drawn", *[180, "drawn"] * 4]
    assert "White 5 of 5" in capsys.readouterr().out
    assert display.cooldown_left(PANELS["epd3in7"]) == 180


def test_clearing_stopped_with_ctrl_c_still_puts_the_panel_to_sleep(deck_file, clock, monkeypatch):
    driver, calls = _pretend_driver("display", KeyboardInterrupt())
    monkeypatch.setattr(display, "send", REAL_SEND)
    monkeypatch.setattr(display, "load_driver", lambda panel: driver)
    assert cli.main(["clear", "--times", "5"]) == 130
    assert calls == ["init", "display", "sleep", "exit True"]
    with cli._only_slideshow():  # and a slideshow may run again
        pass


def test_clearing_several_times_needs_the_slideshow_stopped(deck_file, clock, capsys):
    with cli._only_slideshow():
        assert cli.main(["clear", "--times", "5"]) == 1
    assert "autostart off" in capsys.readouterr().err and clock.drawn == 0
    assert cli.main(["clear", "--times", "11"]) == 1
    assert "1 to 10" in capsys.readouterr().err and clock.drawn == 0
    assert cli.main(["clear"]) == 0 and clock.drawn == 1  # once is as before


def test_restart_without_a_slideshow_says_how_to_start_one(deck_file, monkeypatch, capsys):
    monkeypatch.setattr(service, "_run", lambda *command: (False, ""))
    assert cli.main(["restart"]) == 1
    assert "eink_cards autostart on" in capsys.readouterr().err


@pytest.mark.parametrize("hour, minute, wait", [
    (12, 0, 600),  # by day, as always
    (20, 55, 600),  # the night has not begun
    (21, 0, 1800), (23, 30, 1800), (3, 0, 1800),  # past midnight too
    (8, 45, 900),  # the last wait ends with the night
    (8, 58, 600),  # but is never shorter than by day
    (9, 0, 600),
])
def test_cards_change_less_often_at_night(deck_file, monkeypatch, hour, minute, wait):
    assert cli.main(["settings", "night", "9pm", "-", "9am"]) == 0
    assert cli.main(["settings", "night_minutes", "30"]) == 0
    config = settings.load()
    assert config["night"] == "21:00-09:00"
    monkeypatch.setattr(settings, "time", types.SimpleNamespace(
        localtime=lambda: time.struct_time((2026, 12, 28, hour, minute, 0, 0, 362, 0))))
    assert cli._wait(10, config) == wait
    assert cli.main(["settings", "night", "off"]) == 0
    assert cli._wait(10, settings.load()) == 600


def test_night_hours_are_understood_or_refused(deck_file, capsys):
    for typed, saved in ((["21:00-09:00"], "21:00-09:00"), (["9:30pm", "to", "6am"], "21:30-06:00"),
                         (["1-6"], "01:00-06:00"), (["12am-12pm"], "00:00-12:00")):
        assert cli.main(["settings", "night", *typed]) == 0
        assert settings.load()["night"] == saved
    for wrong in (["late"], ["25-9"], ["9pm"], ["9pm-9pm"], ["13pm-9am"]):
        assert cli.main(["settings", "night", *wrong]) == 1
        assert "9pm-9am" in capsys.readouterr().err
    assert cli.main(["settings", "night_minutes", "1"]) == 1  # too fast for the panel
    assert settings.load()["night"] == "00:00-12:00"
    deck_file.write_text(deck_file.read_text().replace('"00:00-12:00"', '"soon"'))
    assert cli.main(["settings"]) == 1 and "night must be" in capsys.readouterr().err


class Stop(Exception):
    pass


@pytest.fixture
def slides(deck_file, monkeypatch):
    """Start the slideshow on made-up cards, until it has shown so many more."""
    cards, asked = [f"onepiece:{n}" for n in range(30)], []

    def start(more, *options, show=lambda ref: True):
        end = len(asked) + more

        def rest(*_):
            if len(asked) == end:
                raise Stop

        monkeypatch.setattr(cli, "_cards", lambda *_: list(cards))
        monkeypatch.setattr(cli, "_low_battery", lambda *_: False)
        monkeypatch.setattr(cli, "_show_card", lambda ref, *_: asked.append(ref) or show(ref))
        monkeypatch.setattr(cli, "_show_saved", lambda *_: True)
        monkeypatch.setattr(cli, "_rest", rest)
        config = settings.load()
        with pytest.raises(Stop):
            cli._slideshow(cli._parser(config).parse_args(["slideshow", *options]), config)
        return asked

    start.cards = cards
    return start


def test_slideshow_keeps_its_place_and_finds_new_cards(slides):
    slides(10)
    slides.cards.append("onepiece:new")
    shown = slides(10)  # as after the Pi was off
    assert "onepiece:new" in shown[10:14]
    assert len(set(shown)) == 20


def test_slideshow_in_order_keeps_its_place_too(slides):
    for _ in range(4):  # as with powersave, which switches the Pi off after every card
        shown = slides(1, "--no-shuffle")
    assert shown == slides.cards[:4]


def test_one_card_that_keeps_failing_does_not_hold_up_the_slideshow(slides):
    def show(ref):
        if ref == "onepiece:7":
            raise net.Unreachable("HTTP 503")
        return True

    asked = slides(len(slides.cards) + cli.AGAIN, show=show)  # one round, and its tries
    assert asked.count("onepiece:7") == 1 + cli.AGAIN
    assert set(asked) == set(slides.cards)  # every other card still had its turn


def test_next_for_one_game_leaves_the_round_alone(deck_file, monkeypatch):
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["next"]) == 0
    before = (net.CACHE / "round.json").read_bytes(), cli._state()["step"]
    for _ in range(3):
        assert cli.main(["next", "--game", "onepiece"]) == 0
    assert cli._state()["current"].startswith("onepiece:")
    assert ((net.CACHE / "round.json").read_bytes(), cli._state()["step"]) == before
    config = settings.load()
    parser = cli._parser(config)
    assert cli._lasting(parser.parse_args(["slideshow", "--all"]), config)  # as deck.toml says
    for once in (["--list"], ["--offline"], ["--game", "onepiece"], ["--cards", "base1-4"]):
        assert not cli._lasting(parser.parse_args(["slideshow", *once]), config)


def test_running_slideshow_finds_a_new_card_when_its_list_is_a_week_old(deck_file, web,
                                                                        monkeypatch, capsys):
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:  # a week goes by, and a card comes out
            old = time.time() - 8 * 86400
            os.utime(net.CACHE / "onepiece" / "lists" / "dotgg.json", (old, old))
            monkeypatch.setitem(ONE_PIECE, "data", [*ONE_PIECE["data"], _op("OP02-001", "New Hat")])
        if len(waits) == 9:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["slideshow"]) == 130
    said = capsys.readouterr().out
    assert "1 new card, mixed" in said and "(onepiece:OP02-001)" in said
    # Quiet meanwhile: the list was asked for at the start and after the week, and
    # no picture twice.
    assert sum("api.dotgg" in url for url in web) == 2
    pictures = [url for url in web if "static.dotgg" in url]
    assert len(pictures) == len(set(pictures))


def test_only_one_slideshow_runs(deck_file, capsys):
    with cli._only_slideshow():
        assert cli.main(["slideshow"]) == 1
    assert "already running" in capsys.readouterr().err


@pytest.mark.skipif(os.geteuid() == 0, reason="update.sh refuses to run as root")
def test_update_fetches_then_lets_the_new_version_finish_and_restart(tmp_path):
    root = Path(cli.__file__).resolve().parent.parent
    home, log = tmp_path / "home", tmp_path / "log"
    files = {  # a made-up project, so nothing real is set up, restarted or asked for
        "setup.sh": '#!/bin/bash\necho setup >> "$LOG"\n[ ! -e "$BROKEN" ]\n',
        "bin/eink_cards": '#!/bin/bash\necho "eink_cards $*" >> "$LOG"\n',
        "tools/powersave_setup.sh": '#!/bin/bash\necho powersave >> "$LOG"\n',
        "tools/pisugar_power.py": "",
        "stubs/systemctl": "#!/bin/bash\n",  # says the slideshow starts with the Pi
        "update.sh": (root / "update.sh").read_text(),
    }
    # The Pi running the tests may have powersave set up; this one has not.
    env = os.environ | {"HOME": str(home), "LOG": str(log), "BROKEN": str(tmp_path / "broken"),
                        "EINK_CARDS_HOOK": str(tmp_path / "hook"),
                        "PATH": f"{tmp_path / 'origin' / 'stubs'}:{os.environ['PATH']}"}

    def git(where, *words):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        *words], cwd=where, env=env, check=True, capture_output=True)

    def publish(message, **changed):
        for name, content in changed.items():
            path = tmp_path / "origin" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            path.chmod(0o755)
        git(tmp_path / "origin", "add", "-A")
        git(tmp_path / "origin", "commit", "-m", message)

    def update():
        log.write_text("")
        done = subprocess.run([str(tmp_path / "pi" / "update.sh")], env=env, cwd=tmp_path,
                              capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr, log.read_text().split("\n")[:-1]

    home.mkdir()
    (tmp_path / "origin").mkdir()
    git(tmp_path / "origin", "init")
    publish("The first version", **files)
    git(tmp_path, "clone", "origin", "pi")

    # The version that is fetched does the rest, so a step added to it runs at once.
    publish("Add a step", **{"update.sh": files["update.sh"] + 'echo "a new step" >> "$LOG"\n'})
    code, said, did = update()
    assert code == 0 and "New in this version:\n  Add a step" in said
    assert did == ["setup", "eink_cards autostart on", "a new step"]
    code, said, did = update()  # nothing newer: still sets up and restarts, to be sure
    assert code == 0 and "no newer version" in said
    assert did == ["setup", "eink_cards autostart on", "a new step"]

    # A problem in setup.sh is told, and the slideshow still runs the new files.
    (tmp_path / "broken").touch()
    code, said, did = update()
    assert code == 1 and "setup.sh did not finish" in said and "eink_cards autostart on" in did
    (tmp_path / "broken").unlink()

    # A file changed on the Pi stops the update before anything is done, and says how to go on.
    publish("Change setup", **{"setup.sh": files["setup.sh"] + "# newer\n"})
    (tmp_path / "pi" / "setup.sh").write_text("my own\n")
    code, said, did = update()
    assert code == 1 and "git stash" in said and did == []
    assert (tmp_path / "pi" / "setup.sh").read_text() == "my own\n"

    shutil.rmtree(tmp_path / "pi" / ".git")
    code, said, did = update()
    assert code == 1 and "git clone" in said and did == []


def test_autostart_and_settings_control_the_service(deck_file, system):
    assert cli.main(["autostart", "on"]) == 0
    assert 'bin/eink_cards" slideshow' in service.UNIT.read_text()
    assert f"systemctl --user enable {service.NAME}" in system
    system.clear()
    assert cli.main(["flip", "off"]) == 0
    assert system[-1] == f"systemctl --user restart {service.NAME}"
    system.clear()
    assert cli.main(["restart"]) == 0
    assert system[-1] == f"systemctl --user restart {service.NAME}"
    assert cli.main(["autostart", "off"]) == 0
    assert system[-1] == f"systemctl --user disable --now {service.NAME}"


def test_being_stopped_by_the_system_is_like_ctrl_c(deck_file, monkeypatch):
    def stopped(_frame):
        os.kill(os.getpid(), signal.SIGTERM)

    monkeypatch.setattr(cli, "show", stopped)
    old = signal.getsignal(signal.SIGTERM)
    try:
        assert cli.main(["show", "sample"]) == 130
    finally:
        signal.signal(signal.SIGTERM, old)


def test_slideshow_refuses_to_refresh_too_fast(web, capsys):
    assert cli.main(["slideshow", "--minutes", "1"]) == 1
    assert "at least 3" in capsys.readouterr().err


def test_the_readme_charts_match_the_settings():
    """docs/*.svg are drawn from the defaults, so a changed default must redraw them."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("refresh_charts", f"{root}/tools/refresh_charts.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    assert tool.per_day(10) == 144 and tool.per_day(10, "21:00-09:00", 30) == 96
    assert tool.per_day(10, "01:00-06:00", 60) == 19 * 6 + 5
    for name, text in tool.charts().items():
        with open(f"{root}/docs/{name}", encoding="utf-8") as file:
            assert file.read() == text, f"run tools/refresh_charts.py to redraw docs/{name}"


# --- A PiSugar battery, pretended ------------------------------------------

RUNS = battery._runs  # the real one; the pretend board's clock only moves when a test moves it

@pytest.fixture
def pisugar(monkeypatch, tmp_path):
    """A pretend I2C bus. `boards` holds {address: {register: value}}."""
    boards = {0x57: {0x22: 0x0F, 0x23: 0x8C, 0x2A: 78, 0x02: 0x00, 0x04: 71}}  # 3980 mV, 31 C
    now = types.SimpleNamespace(time=1_000_000.0, boards=boards, closed=0, runs=True)

    class Bus:
        def read_byte_data(self, address, register):
            try:
                return now.boards[address][register]
            except KeyError:
                raise OSError("nothing answers") from None

        def write_byte_data(self, address, register, value):
            now.boards[address][register] = value

        def close(self):
            now.closed += 1

    (tmp_path / "i2c-1").touch()
    monkeypatch.setattr(battery, "DEVICE", tmp_path / "i2c-1")
    monkeypatch.setattr(battery, "_open", Bus)
    monkeypatch.setattr(battery, "_runs", lambda _bus, _now: now.runs)  # its clock stands still here
    monkeypatch.setattr(battery, "LOOKS", 1)  # one look for the charger, so no waiting
    monkeypatch.setattr(battery.time, "time", lambda: now.time)
    monkeypatch.setattr(net, "CACHE", tmp_path / "cache")
    return now


def test_battery_reads_each_pisugar_and_lets_the_bus_go(pisugar):
    assert str(battery.read()) == "PiSugar 3: 78% full, 3.98 V, on battery, 31°C"
    pisugar.boards[0x57][0x02] = 0x80
    assert battery.read().plugged
    # The larger PiSugar 2 reports volts only: 2600 mV + 0x1234 * 0.26855 mV.
    pisugar.boards = {0x75: {0xD0: 0x34, 0xD1: 0x12, 0xDD: 0x1F}}
    reading = battery.read()
    assert (reading.model, reading.plugged) == ("PiSugar 2 Plus", True)
    assert reading.volts == pytest.approx(3.851, abs=0.001) and 77 < reading.percent < 88
    pisugar.boards = {0x75: {0xA2: 0x34, 0xA3: 0x12, 0x55: 0x00}}
    assert (battery.read().model, battery.read().plugged) == ("PiSugar 2", False)
    assert pisugar.closed == 5


def test_a_board_that_lets_a_question_go_by_is_asked_again(pisugar, monkeypatch):
    real, asked = battery._open, []

    def open_bus(heard=lambda count: count % 4 == 0):  # only every fourth question
        bus = real()
        answer, take = bus.read_byte_data, bus.write_byte_data

        def read(address, register):
            asked.append(register)
            if not heard(len(asked)):
                raise OSError(5, "Input/output error")
            return answer(address, register)

        def write(address, register, value):
            asked.append(register)
            if not heard(len(asked)):
                raise OSError(5, "Input/output error")
            take(address, register, value)

        bus.read_byte_data, bus.write_byte_data = read, write
        return bus

    monkeypatch.setattr(battery, "_open", open_bus)
    monkeypatch.setattr(battery.time, "sleep", lambda _seconds: None)
    assert battery.read().model == "PiSugar 3"
    pisugar.boards[0x57][0x08] = 1
    assert battery.presses() == 1 and pisugar.boards[0x57][0x08] == 0
    # One that never answers is still no board at all.
    monkeypatch.setattr(battery, "_open", lambda: open_bus(lambda _count: False))
    with pytest.raises(battery.BatteryError, match="no PiSugar answered"):
        battery.read()
    # The last step of shutting down keeps asking too: giving up there leaves the Pi on.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("pisugar_power", f"{root}/tools/pisugar_power.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(tool.time, "sleep", lambda _seconds: None)
    pisugar.boards[0x57][0x02] = 0x68
    asked.clear()
    tool.cut_power(open_bus(lambda count: count > 30))  # deaf at first, and asked without patience
    assert pisugar.boards[0x57][0x02] == 0x48


def test_battery_says_what_to_do_when_it_cannot_be_read(pisugar, monkeypatch, capsys):
    # A clock module's memory chip answers at the PiSugar 3's address too.
    pisugar.boards = {0x57: dict.fromkeys(range(256), 0xFF)}
    assert cli.main(["battery"]) == 1
    assert "no PiSugar answered" in capsys.readouterr().err

    def missing():
        raise ImportError

    monkeypatch.setattr(battery, "_open", missing)
    assert cli.main(["battery"]) == 1
    assert "apt-get install python3-smbus2" in capsys.readouterr().err
    battery.DEVICE.unlink()
    assert cli.main(["battery"]) == 1
    assert "raspi-config nonint do_i2c 0" in capsys.readouterr().err
    assert battery.note() is None and battery.log() == []


def test_battery_estimate_comes_from_the_latest_stretch_unplugged(pisugar, capsys):
    def at(hours, percent, plugged=False):
        pisugar.time = 1_000_000 + hours * 3600
        pisugar.boards[0x57] |= {0x2A: percent, 0x02: 0x80 if plugged else 0}
        assert cli.main(["battery"]) == 0
        return capsys.readouterr().out

    assert "No estimate yet" in at(0, 100, plugged=True)
    assert "No estimate yet" in at(1, 100)
    assert "No estimate yet" in at(1.25, 98)  # too little used, for too short a time
    assert "about 8.0% an hour, so about 11.5 hours are left" in at(2, 92)
    assert "about 8.0% an hour, so about 10.5 hours are left" in at(3, 84)
    # Plugged in, it still knows how long a full charge lasted.
    assert "a full charge lasts about 12.5 hours" in at(3.5, 90, plugged=True)
    # Off for a day and charged meanwhile: the old stretch says nothing about the new.
    assert "No estimate yet" in at(30, 100)
    assert "about 2.0% an hour, so about 2.0 days are left" in at(32, 96)
    assert len(battery.log()) == 8


def test_slideshow_notes_the_battery_with_each_card(deck_file, pisugar, monkeypatch):
    def sleep(_seconds):
        if len(battery.log()) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    assert cli.main(["slideshow"]) == 130
    assert battery.log() == [[1_000_000, 78, False]] * 2


@pytest.fixture
def unattended(pisugar, system, monkeypatch):
    """A PiSugar 3 on its battery, set up to switch off, with nobody logged in."""
    answers = {"who": "", "timedatectl": "yes"}

    def run(*command):
        system.append(" ".join(command))
        return True, answers.get(command[0], "")

    monkeypatch.setattr(service, "_run", run)
    service.HOOK.touch()
    # The board's clock says 23:59:50 on a day in 2024, as one that was never given the
    # time does, with no time to wake at yet.
    pisugar.boards[0x57] |= {0x02: 0x68, 0x31: 0x24, 0x32: 0x10, 0x33: 0x23, 0x35: 0x23, 0x36: 0x59,
                             0x37: 0x50, 0x40: 0, 0x45: 0, 0x46: 0, 0x47: 0}
    monkeypatch.setattr(cli.time, "monotonic", lambda: 5000.0)
    return answers


def test_powersave_sets_the_time_to_wake_before_switching_off(unattended, pisugar, system, capsys):
    reading = battery.read()
    unattended["timedatectl"] = "no"  # the Pi has not been told the time, so the board keeps its own
    cli._power_off(reading, 180, False)
    board = pisugar.boards[0x57]
    # Three minutes after 23:59:50 is past midnight, on every day, and plugging in wakes it too.
    assert [board[r] for r in (0x45, 0x46, 0x47, 0x44)] == [0x00, 0x02, 0x50, 0x7F]
    assert board[0x40] & 0x80 and board[0x02] & 0x10 and board[0x02] & 0x20
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff"
    assert "Switching off for 3 minutes" in capsys.readouterr().out
    # Both clocks are noted, for telling after the wake who switched the Pi on and how long it was off.
    then = calendar.timegm((2024, 10, 23, 23, 59, 50))
    assert json.loads((net.CACHE / cli.WAKE).read_text()) == {"wake": then + 180, "board": then,
                                                              "pi": 1_000_000.0}
    # When the Pi knows the time, the board's clock is set first, in UTC.
    unattended["timedatectl"] = "yes"
    cli._power_off(reading, 180, False)
    assert board[0x31] == battery._bcd(time.gmtime().tm_year % 100)


@pytest.mark.parametrize("why", ["plugged", "logged in", "just switched on", "another board",
                                 "board refuses", "clock stands still"])
def test_powersave_leaves_the_pi_on_when_someone_may_need_it(why, unattended, pisugar, system,
                                                             monkeypatch):
    if why == "plugged":
        pisugar.boards[0x57][0x02] = 0x80
    elif why == "logged in":
        unattended["who"] = "someone  pts/0"
    elif why == "just switched on":
        monkeypatch.setattr(cli.time, "monotonic", lambda: 60.0)
    elif why == "another board":
        pisugar.boards = {0x75: {0xD0: 0x34, 0xD1: 0x12, 0xDD: 0}}
    elif why == "board refuses":
        monkeypatch.setattr(battery, "_put", lambda *_: None)  # nothing written sticks
    else:
        pisugar.runs = False
    cli._power_off(battery.read(), 180, False)
    assert not any("poweroff" in call for call in system)


@pytest.mark.parametrize("seen", [0xE8, 0x6C])  # plugged in for a moment, or only trying
def test_a_charger_that_comes_and_goes_keeps_the_pi_on(seen, nearly_empty, pisugar, system,
                                                       monkeypatch, capsys):
    # As seen on a PiSugar 3: the card's reading falls in a gap, a later look does not.
    board, looks = pisugar.boards[0x57], []

    def sleep(seconds):
        looks.append(seconds)
        board[0x02] = seen if looks.count(battery.EVERY) == 3 else 0x68

    monkeypatch.setattr(battery, "LOOKS", 50)
    monkeypatch.setattr(battery.time, "sleep", sleep)
    reading = battery.read()
    assert not reading.plugged
    cli._power_off(reading, 180, False)
    assert looks == [battery.EVERY] * 3 and not (net.CACHE / cli.WAKE).exists()
    assert not any(call.endswith("systemctl poweroff") and "-l" not in call for call in system)
    assert "a charger is connected" in capsys.readouterr().out
    # Nor does a low battery shut it down then, though both of its readings fell in gaps.
    del looks[:]
    board[0x02] = 0x68
    cli._low_battery(nearly_empty.args, nearly_empty.config)
    assert looks.count(battery.EVERY) == 3
    assert not any(call.endswith("systemctl poweroff") and "-l" not in call for call in system)
    # Without a charger every look is taken, and then it is switched off.
    monkeypatch.setattr(battery.time, "sleep", looks.append)
    del looks[:]
    board[0x02] = 0x68
    cli._power_off(battery.read(), 180, False)
    assert looks.count(battery.EVERY) == 49 and system[-1] == "sudo -n /usr/bin/systemctl poweroff"


def test_a_few_answers_that_come_back_shifted_are_not_a_charger(unattended, pisugar, monkeypatch):
    real, asked = battery._open, []
    shifted = types.SimpleNamespace(left=0)

    class Shifting:
        def __init__(self):
            self.bus = real()

        def read_byte_data(self, address, register):
            asked.append(register)
            value = self.bus.read_byte_data(address, register)
            if register == 0x02 and len(asked) % 7 == 0 and shifted.left:
                shifted.left -= 1
                return value >> 1  # as the board was seen to answer, now and then
            return value

        def close(self):
            pass

    monkeypatch.setattr(battery, "_open", Shifting)
    monkeypatch.setattr(battery, "LOOKS", 2000)
    monkeypatch.setattr(battery.time, "sleep", lambda _seconds: None)
    assert pisugar.boards[0x57][0x02] >> 1 & 0x04
    shifted.left = battery.ODD
    assert battery.unplugged() and not shifted.left and len(asked) == 2000
    shifted.left = battery.ODD + 1  # more than that is a charger
    assert not battery.unplugged()


def test_a_clock_is_only_trusted_to_wake_the_pi_once_it_is_seen_to_move(unattended, pisugar, monkeypatch):
    monkeypatch.setattr(battery.time, "sleep", lambda _seconds: None)
    bus = battery._open()
    then = calendar.timegm((2024, 10, 23, 23, 59, 50))
    assert battery._clock(bus) == then and not RUNS(bus, then)
    pisugar.boards[0x57][0x37] = 0x51
    assert RUNS(bus, then)


@pytest.mark.parametrize("why", ["no battery", "another board", "no setup step"])
def test_the_slideshow_says_why_powersave_cannot_work(why, deck_file, unattended, pisugar, monkeypatch,
                                                      capsys):
    assert cli._can_powersave() and not capsys.readouterr().err
    if why == "no battery":
        pisugar.boards = {}
    elif why == "another board":
        pisugar.boards = {0x75: {0xD0: 0x34, 0xD1: 0x12, 0xDD: 0}}
    else:
        service.HOOK.unlink()
    assert not cli._can_powersave()
    said = capsys.readouterr().err
    assert "the Pi stays on between cards" in said
    assert {"no battery": "no PiSugar answered", "another board": "a PiSugar 2 Plus cannot",
            "no setup step": "tools/powersave_setup.sh"}[why] in said


def test_a_pi_that_woke_itself_switches_off_again_at_once(unattended, pisugar, system, monkeypatch):
    monkeypatch.setattr(cli.time, "monotonic", lambda: 5000.0)
    assert not cli._woke_itself()  # nothing was noted: it never switched itself off
    unattended["timedatectl"] = "no"  # so the board's clock stays where the test put it
    cli._power_off(battery.read(), 180, False)
    board = pisugar.boards[0x57]
    # Three minutes and 45 seconds later it has been up for 40: the board woke it, 5 seconds
    # late. The board no longer shows the time to wake at as set, which must not matter.
    board |= {0x33: 0x24, 0x35: 0x00, 0x36: 0x03, 0x37: 0x35, 0x40: 0}
    monkeypatch.setattr(cli.time, "monotonic", lambda: 40.0)
    assert cli._woke_itself()
    system.clear()
    cli._power_off(battery.read(), 180, cli._woke_itself())
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff"


@pytest.mark.parametrize("why", ["up for long", "early", "a day later", "note spoiled", "no date"])
def test_a_pi_that_a_person_switched_on_is_not_taken_for_one_that_woke_itself(why, unattended,
                                                                              pisugar, monkeypatch):
    unattended["timedatectl"] = "no"  # so the board's clock stays where the test put it
    cli._power_off(battery.read(), 180, False)  # to wake at 00:02:50 the next day
    board = pisugar.boards[0x57]
    board |= {0x33: 0x24, 0x35: 0x00, 0x36: 0x03, 0x37: 0x35}
    monkeypatch.setattr(cli.time, "monotonic", lambda: 40.0)
    assert cli._woke_itself()
    if why == "up for long":
        monkeypatch.setattr(cli.time, "monotonic", lambda: 4000.0)
    elif why == "early":
        board |= {0x36: 0x02, 0x37: 0x00}  # switched on a minute and a half before it was due
    elif why == "a day later":
        board[0x33] = 0x25  # the same time of day, when the time to wake at comes round again
    elif why == "note spoiled":
        (net.CACHE / cli.WAKE).write_text('{"wake": "soon"}')
    else:
        board[0x32] = 0x00
    assert not cli._woke_itself()


def test_powersave_needs_a_pisugar_3_and_the_setup_step(deck_file, unattended, pisugar, capsys):
    service.HOOK.unlink()
    assert cli.main(["powersave", "on"]) == 1
    assert "tools/powersave_setup.sh" in capsys.readouterr().err
    service.HOOK.touch()
    assert cli.main(["powersave", "on"]) == 0
    assert settings.load()["powersave"] and "plug in the charger" in capsys.readouterr().out
    pisugar.boards[0x57][0x40] = 0x80
    assert cli.main(["powersave", "off"]) == 0
    assert not settings.load()["powersave"] and not pisugar.boards[0x57][0x40] & 0x80
    pisugar.boards = {0x75: {0xD0: 0x34, 0xD1: 0x12, 0xDD: 0}}
    assert cli.main(["powersave", "on"]) == 1
    assert "needs a PiSugar 3" in capsys.readouterr().err


def test_the_root_helper_cuts_power_and_only_moves_the_clock_forwards(pisugar, monkeypatch):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("pisugar_power", f"{root}/tools/pisugar_power.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    bus = battery._open()
    bus.read_byte_data = lambda _address, register: pisugar.boards[0x57][register]
    bus.write_byte_data = lambda _address, register, value: pisugar.boards[0x57].__setitem__(register, value)
    pisugar.boards[0x57][0x02] = 0x68
    monkeypatch.setattr(tool.time, "sleep", lambda _seconds: None)
    tool.cut_power(bus)
    assert pisugar.boards[0x57][0x02] == 0x48
    moved = []
    monkeypatch.setattr(tool.time, "clock_settime", lambda _clock, when: moved.append(when), raising=False)
    monkeypatch.setattr(tool.time, "time", lambda: 1_800_000_000.0)
    stamp = {0x31: 0x24, 0x32: 0x10, 0x33: 0x23, 0x35: 0x02, 0x36: 0x05, 0x37: 0x16}
    pisugar.boards[0x57] |= stamp
    tool.take_time(bus)  # a clock still at 2024 was never set
    assert moved == []
    pisugar.boards[0x57] |= {0x31: 0x27, 0x32: 0x02, 0x33: 0x15}
    tool.take_time(bus)
    assert time.gmtime(moved[0])[:6] == (2027, 2, 15, 2, 5, 16)


def test_the_root_helper_counts_the_time_off_on_a_clock_that_was_never_set(pisugar, tmp_path, monkeypatch):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("pisugar_power", f"{root}/tools/pisugar_power.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    bus = battery._open()
    bus.read_byte_data = lambda _address, register: pisugar.boards[0x57][register]
    moved = []
    monkeypatch.setattr(tool.time, "clock_settime", lambda _clock, when: moved.append(when), raising=False)
    # The Pi starts where it stopped, a little after switching off at 1 800 000 000.
    monkeypatch.setattr(tool.time, "time", lambda: 1_800_000_020.0)
    pisugar.boards[0x57] |= {0x31: 0x24, 0x32: 0x10, 0x33: 0x23, 0x35: 0x02, 0x36: 0x05, 0x37: 0x16}
    then = calendar.timegm((2024, 10, 23, 2, 0, 16))  # five minutes before, by the board
    note = tmp_path / "wake.json"

    def start(text):
        note.write_text(text)
        moved.clear()
        tool.take_time(bus, str(note))
        return moved

    assert start(json.dumps({"wake": then + 300, "board": then, "pi": 1_800_000_000.0})) == [1_800_000_300.0]
    # A board that lost its power and began again says nothing about how long that was.
    assert start(json.dumps({"board": then + 900, "pi": 1_800_000_000.0})) == []
    # Never backwards, and nothing in the note can stop the Pi starting.
    assert start(json.dumps({"board": then, "pi": 1_700_000_000.0})) == []
    for spoiled in ("", "[]", "{}", '{"board": "x", "pi": 1}', '{"board": 1, "pi": true}', "x" * 5000):
        assert start(spoiled) == []
    note.unlink()
    tool.take_time(bus, str(note))
    os.symlink("/etc/hostname", note)
    tool.take_time(bus, str(note))
    assert moved == []
    # A clock that does take the time is believed as before, with or without the note.
    pisugar.boards[0x57] |= {0x31: 0x27, 0x32: 0x02, 0x33: 0x15}
    note.unlink()
    assert time.gmtime(start(json.dumps({"board": then, "pi": 1_800_000_000.0}))[0])[:6] == (2027, 2, 15, 2, 5, 16)


def test_the_root_helper_sets_again_a_time_to_wake_at_that_shutting_down_missed(pisugar, tmp_path,
                                                                                monkeypatch):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("pisugar_power", f"{root}/tools/pisugar_power.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    bus = battery._open()
    board = pisugar.boards[0x57]
    monkeypatch.setattr(tool.time, "monotonic", lambda: 400.0)  # up for 400 seconds
    now = calendar.timegm((2024, 10, 23, 23, 59, 50))
    note = tmp_path / "wake.json"

    def shut_down(wake, noted_at, text=None):
        board.update({0x31: 0x24, 0x32: 0x10, 0x33: 0x23, 0x35: 0x23, 0x36: 0x59, 0x37: 0x50,
                      0x40: 0, 0x44: 0, 0x45: 0x11, 0x46: 0x11, 0x47: 0x11})
        note.write_text(text or json.dumps({"wake": wake, "board": noted_at, "pi": 5.0}))
        tool.keep_wake(bus, str(note))
        return [board[register] for register in (0x45, 0x46, 0x47, 0x40, 0x44)]

    untouched = [0x11, 0x11, 0x11, 0, 0]
    # Noted 200 seconds ago, to wake in 100 more: there is time, so nothing is touched.
    assert shut_down(now + 100, now - 200) == untouched
    # It was to wake 20 seconds ago, or will in 3: set for 15 seconds from now, past midnight.
    again = [0x00, 0x00, 0x05, 0x80, 0x7F]
    assert shut_down(now - 20, now - 200) == again
    assert shut_down(now + 3, now - 200) == again
    # Not a note from before this start, nor a time that passed long ago: someone else is
    # shutting the Pi down, and it should stay off.
    assert shut_down(now - 20, now - 500) == untouched
    assert shut_down(now - 700, now - 390) == untouched
    assert shut_down(now - 20, now + 50) == untouched
    # A low battery and `powersave off` take the time out of the note.
    assert shut_down(0, 0, json.dumps({"board": now - 200, "pi": 5.0})) == untouched
    for spoiled in ("", "[]", '{"wake": "x", "board": 1, "pi": 1}', '{"wake": 1.5, "board": 1, "pi": 1}'):
        assert shut_down(0, 0, spoiled) == untouched


def test_a_low_battery_and_powersave_off_forget_the_time_to_wake_at(deck_file, unattended, pisugar):
    unattended["timedatectl"] = "no"
    cli._power_off(battery.read(), 180, False)
    assert "wake" in json.loads((net.CACHE / cli.WAKE).read_text())
    assert cli.main(["powersave", "off"]) == 0
    then = calendar.timegm((2024, 10, 23, 23, 59, 50))
    assert json.loads((net.CACHE / cli.WAKE).read_text()) == {"board": then, "pi": 1_000_000.0}
    (net.CACHE / cli.WAKE).write_text("[]")
    cli._forget_wake()  # nothing to forget, and nothing goes wrong


def test_one_press_of_the_button_brings_the_next_card(deck_file, pisugar, monkeypatch, capsys):
    waited = []

    def sleep(seconds):
        waited.append(seconds)
        if len(waited) == 5:
            pisugar.boards[0x57][0x08] = 0b101  # one press, beside a bit that is not ours
        if len(waited) == 6:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", sleep)
    monkeypatch.setattr(cli, "show", lambda _frame: None)
    pisugar.boards[0x57][0x08] = 0b10  # two presses show the status instead
    assert cli.main(["slideshow", "--minutes", "3.5"]) == 130
    # Asked once a second: the press ended a wait of 210 after four, and the next began.
    assert waited == [0, 1, 1, 1, 1, 0]
    assert pisugar.boards[0x57][0x08] == 0b100
    said = capsys.readouterr().out
    assert said.index("PiSugar 3: 78% full") < said.index("Wi-Fi: not connected")
    assert said.index("Wi-Fi: not connected") < said.index("on to the next card")


def test_after_the_status_the_card_comes_back_when_the_panel_has_rested(deck_file, pisugar,
                                                                        monkeypatch, capsys):
    drawn = []
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(cli, "show", drawn.append)
    args = cli._parser(settings.load()).parse_args(["slideshow"])
    pisugar.boards[0x57][0x08] = 0b10
    cli._rest(600, battery.read(), "test1-1", args, settings.load())
    assert len(drawn) == 2 and "Sample (pokemon:test1-1)" in capsys.readouterr().out
    # When the next card is due before that, the status simply stays until then.
    pisugar.boards[0x57][0x08] = 0b10
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: pisugar.boards[0x57].update({0x08: 0b10}))
    cli._rest(180, battery.read(), "test1-1", args, settings.load())
    assert len(drawn) == 3  # and asking again meanwhile does not draw it again


@pytest.mark.parametrize("size", [(280, 480), (480, 280), (800, 480)])
def test_status_picture_fits_with_and_without_a_battery_or_wifi(size, pisugar, system, monkeypatch):
    from eink_cards import status
    config = settings.load()
    empty = status.gather(config | {"games": list(GAMES)}, {})
    assert status.draw(empty, size).size == size and not empty.wifi
    monkeypatch.setattr(service, "_run", lambda *command: (
        True, "no:Other:80\nyes:Home\\:5G:61" if command[0] == "nmcli" else "192.168.1.20 fd00::1"))
    battery.DEVICE.unlink()
    full = status.gather(config, {"name": "A card with a very long name " * 4})
    assert (full.wifi, full.signal, full.address, full.reading) == ("Home:5G", 61, "192.168.1.20", None)
    picture = status.draw(full, size)
    assert picture.size == size and len(picture.getcolors(100000)) > 2


# --- A battery that is nearly empty -----------------------------------------

@pytest.fixture
def nearly_empty(deck_file, unattended, pisugar, monkeypatch):
    """A PiSugar 3 at 8%, on its battery, with a time to wake at left from powersave."""
    pisugar.boards[0x57] |= {0x2A: 8, 0x40: 0x80}
    drawn = []
    monkeypatch.setattr(cli, "show", drawn.append)
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    config = settings.load()
    return types.SimpleNamespace(drawn=drawn, config=config,
                                 args=cli._parser(config).parse_args(["slideshow"]))


def test_a_low_battery_warns_once_and_shuts_down_until_the_charger(nearly_empty, pisugar, system,
                                                                  capsys):
    assert nearly_empty.config["low_battery"] == 8
    assert cli._low_battery(nearly_empty.args, nearly_empty.config)
    board = pisugar.boards[0x57]
    # The charger switches it back on, and the clock no longer does.
    assert board[0x02] & 0x10 and not board[0x40] & 0x80
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff" and len(nearly_empty.drawn) == 1
    assert "8% left: shutting down" in capsys.readouterr().out
    # Switched on again without the charger: off again, without another refresh.
    assert not cli._low_battery(nearly_empty.args, nearly_empty.config)
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff" and len(nearly_empty.drawn) == 1
    # Charged, the warning is forgotten, so the next time it is low it is drawn again.
    board[0x2A] = 60
    assert not cli._low_battery(nearly_empty.args, nearly_empty.config)
    board[0x2A] = 7
    assert cli._low_battery(nearly_empty.args, nearly_empty.config)
    assert len(nearly_empty.drawn) == 2


@pytest.mark.parametrize("why, warned", [("plugged", 0), ("enough left", 0), ("turned off", 0),
                                         ("one odd reading", 0), ("just switched on", 1),
                                         ("not set up", 1), ("another board", 1)])
def test_a_low_battery_leaves_the_pi_on(why, warned, nearly_empty, unattended, pisugar, system,
                                        monkeypatch):
    config = nearly_empty.config
    if why == "plugged":
        pisugar.boards[0x57][0x02] = 0x80
    elif why == "enough left":
        pisugar.boards[0x57][0x2A] = 9
    elif why == "turned off":
        config = config | {"low_battery": 0}
    elif why == "one odd reading":
        monkeypatch.setattr(cli.time, "sleep", lambda _seconds: pisugar.boards[0x57].update({0x2A: 50}))
    elif why == "just switched on":
        monkeypatch.setattr(cli.time, "monotonic", lambda: 60.0)
    elif why == "not set up":
        service.HOOK.unlink()
    else:
        pisugar.boards = {0x75: {0xD0: 0x34, 0xD1: 0x02, 0xDD: 0}}  # a PiSugar 2 Plus at 2.7 V
    assert cli._low_battery(nearly_empty.args, config) == bool(warned)
    assert len(nearly_empty.drawn) == warned
    assert not any(call.endswith("systemctl poweroff") and "-l" not in call for call in system)
    if why == "just switched on":  # and once there was time to log in, it shuts down
        monkeypatch.setattr(cli.time, "monotonic", lambda: 700.0)
        assert not cli._low_battery(nearly_empty.args, config)
        assert system[-1] == "sudo -n /usr/bin/systemctl poweroff" and len(nearly_empty.drawn) == 1


def test_a_low_battery_shuts_down_even_if_the_warning_cannot_be_drawn(nearly_empty, system,
                                                                      monkeypatch, capsys):
    def broken(_frame):
        raise display.DisplayError("the panel did not answer")

    monkeypatch.setattr(cli, "show", broken)
    assert not cli._low_battery(nearly_empty.args, nearly_empty.config)
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff"
    assert "Could not draw the warning" in capsys.readouterr().err


def test_the_slideshow_looks_at_the_battery_before_a_card_and_while_waiting(nearly_empty, pisugar,
                                                                           system, monkeypatch,
                                                                           capsys):
    # Low from the start: the warning is drawn in place of a card.
    def sleep(seconds):
        if seconds == cli.SHUTTING:
            raise KeyboardInterrupt  # the system stopping us on its way down

    monkeypatch.setattr(cli.time, "sleep", sleep)
    assert cli.main(["slideshow"]) == 130
    assert len(nearly_empty.drawn) == 1 and "Sample" not in capsys.readouterr().out
    # Running low during a wait: noticed within a minute, not at the next card.
    pisugar.boards[0x57][0x2A] = 30
    cli._low_battery(nearly_empty.args, nearly_empty.config)
    system.clear()
    waited = []

    def drain(seconds):
        waited.append(seconds)
        if len(waited) == 30:
            pisugar.boards[0x57][0x2A] = 8
        if seconds == cli.SHUTTING:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", drain)
    with pytest.raises(KeyboardInterrupt):
        cli._rest(600, battery.read(), "test1-1", nearly_empty.args, nearly_empty.config)
    assert waited[-2:] == [cli.CONFIRM, cli.SHUTTING] and waited.count(1) == 60
    assert system[-1] == "sudo -n /usr/bin/systemctl poweroff" and len(nearly_empty.drawn) == 2


def test_low_battery_is_a_percent_or_off(deck_file, capsys):
    assert cli.main(["settings", "low_battery", "12%"]) == 0
    assert settings.load()["low_battery"] == 12 and "low_battery is 12%" in capsys.readouterr().out
    assert cli.main(["settings", "low_battery", "off"]) == 0
    assert settings.load()["low_battery"] == 0 and "low_battery is off" in capsys.readouterr().out
    for wrong in ("0", "80", "soon"):
        assert cli.main(["settings", "low_battery", wrong]) == 1
        assert "a percent from 1 to 50, or off" in capsys.readouterr().err
    deck_file.write_text(deck_file.read_text().replace("low_battery = 0", "low_battery = 90"))
    assert cli.main(["settings"]) == 1 and "low_battery in deck.toml" in capsys.readouterr().err


@pytest.mark.parametrize("size", [(280, 480), (480, 280), (800, 480)])
def test_low_battery_picture_fits(size, pisugar):
    from eink_cards import status
    for off in (True, False):
        picture = status.low(battery.read(), size, off)
        assert picture.size == size and len(picture.getcolors(100000)) > 2
