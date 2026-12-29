import importlib
import importlib.util
import io
import json
import os
import re
import signal
import sys
import time
import tomllib
import types

import pytest
from PIL import Image

from eink_cards import __main__ as cli
from eink_cards import catalog, deck, display, pick, service, settings, web as net
from eink_cards.dither import dither
from eink_cards.games import GAMES, SHOWN, magic, onepiece, pokemon
from eink_cards.panels import CHOICES, PANELS, WHITE, Look
from eink_cards.render import compose, render, to_frame
from eink_cards.sample import LINES, sample_card

ALL = list(PANELS.values())
REAL_DOWNLOAD = net.download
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
    assert bus.exits == [True]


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


def _op(product, name, number="OP01-001", kind="Character", pictures=1):
    facts = {"Rarity": "SR", "Number": number, "CardType": kind}
    return {"productId": product, "name": name, "imageCount": pictures,
            "imageUrl": f"https://img/{product}_200w.jpg",
            "extendedData": [{"name": key, "value": value} for key, value in facts.items() if value]}


ONE_PIECE = {  # as TCGCSV sends it: the sets, then the products of each by its number
    "groups": [{"groupId": 1, "name": "OP01: Test", "abbreviation": "OP01"},
               {"groupId": 2, "name": "ST-01: Test", "abbreviation": "ST-01"},
               {"groupId": 3, "name": "Test", "abbreviation": "OP-PR"}],
    "1": [_op(11, "Red Hat"), _op(12, "Blue Hat", "OP01-002"), _op(13, "No Picture", pictures=0),
          _op(14, "Booster Box", number=None, kind=None)],
    "2": [_op(21, "Boat", "ST01-001")],
    "3": [_op(31, "Red Hat (Promo)")],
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
        if "scryfall" in url:
            return json.dumps(magic_answer(url)).encode()
        if "tcgcsv" in url:
            key = "groups" if url.endswith("/groups") else url.rsplit("/", 2)[1]
            return json.dumps({"results": ONE_PIECE[key]}).encode()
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
    monkeypatch.setattr(net, "download", download)
    monkeypatch.setattr(magic, "PAUSE", 0)
    # Its pause between sets must not be mistaken for a wait of the slideshow.
    monkeypatch.setattr(onepiece, "time", types.SimpleNamespace(sleep=lambda _seconds: None))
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


def test_one_piece_cards_get_unique_ids_from_one_set_of_downloads(web):
    game = GAMES["onepiece"]
    # No box of packs, and no card without a picture.
    assert game.all_ids(game.kinds) == ["OP01-001", "OP01-002", "ST01-001", "OP01-001_31"]
    assert game.search("red") == [
        ("OP01-001", "Red Hat", "Test"), ("OP01-001_31", "Red Hat (Promo)", "Test")]
    assert {item.id: item.count for item in game.sets()} == {"OP01": 2, "ST-01": 1, "OP-PR": 1}
    for typed in ("OP01", "op-01", "OP-01"):  # the last is how the service before spelled it
        assert game.set_ids(typed, game.kinds) == ["OP01-001", "OP01-002"]
    assert game.set_ids("PROMO", game.kinds) == game.set_ids("op-pr", game.kinds) == ["OP01-001_31"]
    card = catalog.get_card("onepiece:op01-001")
    assert card.lines() == ["Red Hat", "Test · OP01-001", "Super Rare"]
    assert len(web) == 4  # the sets, then each set once
    assert card.image_url == "https://img/11_in_1000x1000.jpg"  # the big picture, not the small
    assert catalog.get_image(card).size == (600, 825)
    assert len(web) == 5


def test_the_plainest_one_piece_printing_has_the_plain_id(web, monkeypatch):
    # TCGplayer lists a card once for every printing, in no helpful order.
    monkeypatch.setitem(ONE_PIECE, "1", [
        _op(5, "Red Hat (003) (Parallel)", "OP01-003"), _op(7, "Red Hat (003)", "OP01-003"),
        _op(9, "Red Hat - OP01-003 [Winner]", "OP01-003"), _op(8, "Red Hat (003)", "OP01-003")])
    game = GAMES["onepiece"]
    assert game.set_ids("OP01", game.kinds) == ["OP01-003", "OP01-003_5", "OP01-003_8",
                                                "OP01-003_9"]
    assert game.card("op01-003").name == "Red Hat (003)"
    assert game.card("OP01-003_5").name == "Red Hat (003) (Parallel)"
    # An ending that is not known, such as one from the service before, shows the plain card.
    assert game.card("OP01-003_p1").ref == "onepiece:OP01-003"
    with pytest.raises(net.CatalogError, match="no One Piece card"):
        game.card("OP09-999_p1")


def test_one_piece_leaves_out_a_set_that_cannot_be_read_but_not_many(web, monkeypatch, capsys):
    good, gone = net.download, ["/3/"]

    def download(url):
        if any(part in url for part in gone):
            raise net.CatalogError("refused", 403)
        return good(url)

    monkeypatch.setattr(net, "download", download)
    assert GAMES["onepiece"].all_ids(("character",)) == ["OP01-001", "OP01-002", "ST01-001"]
    assert "left out for now: Test" in capsys.readouterr().err
    # Being refused set after set is not saved as if it were the whole list.
    (net.CACHE / "onepiece/lists/tcgcsv.json").unlink()
    monkeypatch.setattr(onepiece, "MISSING", 1)
    gone.append("/2/")
    with pytest.raises(net.CatalogError, match="2 One Piece sets could not be read"):
        GAMES["onepiece"].all_ids(("character",))


@pytest.mark.parametrize("name", ["index", "cards"])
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
    assert len(everything) == 10 and {ref.split(":")[0] for ref in everything} == set(GAMES)
    with pytest.raises(ValueError):
        deck.expand([])


def test_kinds_limit_sets_and_games_but_not_single_cards(web, monkeypatch):
    monkeypatch.setitem(ONE_PIECE, "2", [_op(21, "Boat", "ST01-001", "Stage")])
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
    assert pick.one("red hat", ["onepiece"]) == "onepiece:OP01-001_31"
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
        "OP01-001", "OP01-002", "ST01-001", "OP01-001_31"))]  # no trainers, no other games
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


def test_only_one_slideshow_runs(deck_file, capsys):
    with cli._only_slideshow():
        assert cli.main(["slideshow"]) == 1
    assert "already running" in capsys.readouterr().err


def test_autostart_and_settings_control_the_service(deck_file, system):
    assert cli.main(["autostart", "on"]) == 0
    assert 'bin/eink_cards" slideshow' in service.UNIT.read_text()
    assert f"systemctl --user enable {service.NAME}" in system
    system.clear()
    assert cli.main(["flip", "off"]) == 0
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
