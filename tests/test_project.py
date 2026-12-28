import importlib
import io
import os
import sys
import types

import pytest
from PIL import Image

from pokemon_card import __main__ as cli
from pokemon_card import catalog, deck, display
from pokemon_card.dither import METHODS, dither
from pokemon_card.panels import PANELS, WHITE
from pokemon_card.render import compose, render, to_frame
from pokemon_card.sample import LINES, sample_card

ALL = list(PANELS.values())


@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
@pytest.mark.parametrize("orientation", ["portrait", "landscape"])
def test_frame_has_native_size_and_only_real_inks(panel, orientation):
    frame = render(sample_card(), LINES, panel, orientation=orientation)
    image = frame.for_driver()
    assert image.size == (panel.width, panel.height)
    assert {c for _, c in image.getcolors()} <= {ink.code for ink in panel.inks}
    width, height = frame.preview().size
    assert (height > width) == (orientation == "portrait")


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
    plain, captioned = (render(sample_card(), lines, panel, background="black").preview()
                        .crop((0, 440, 280, 480)).convert("L").getextrema()
                        for lines in ([], LINES))
    assert plain == (0, 0)
    assert captioned == (0, 255)


@pytest.mark.parametrize("option", [{"fit": "zoom"}, {"background": "pink"}])
def test_wrong_settings_are_reported(option):
    with pytest.raises(ValueError, match="must be"):
        compose(sample_card(), [], (280, 480), **option)


@pytest.mark.parametrize("flags, expected", [([], False), (["--caption"], True)])
def test_caption_is_off_unless_asked_for(tmp_path, flags, expected):
    out = tmp_path / "card.png"
    assert cli.main(["show", "sample", "--panel", "epd3in7", "--out", str(out), *flags]) == 0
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


# --- Waveshare's real drivers, run against a pretend SPI bus ---------------

@pytest.fixture
def bus(monkeypatch):
    sent = types.SimpleNamespace(bytes=0, exits=0, blocks=[])
    fake = types.ModuleType("waveshare_epd.epdconfig")
    fake.RST_PIN, fake.DC_PIN, fake.CS_PIN, fake.BUSY_PIN = 17, 25, 8, 24
    reads = iter(lambda: None, 0)
    state = {"busy": 0}

    def digital_read(_pin):
        next(reads)
        state["busy"] ^= 1  # alternate, since panels disagree on what 1 means
        return state["busy"]

    def write(data):
        sent.bytes += len(data)
        if len(data) > 1000:
            sent.blocks.append(bytes(data))

    fake.digital_read = digital_read
    fake.digital_write = lambda *_: None
    fake.delay_ms = lambda *_: None
    fake.spi_writebyte = fake.spi_writebyte2 = write
    fake.module_init = lambda *_, **__: 0
    fake.module_exit = lambda *_, **__: setattr(sent, "exits", sent.exits + 1)
    for name in [m for m in sys.modules if m.startswith("waveshare_epd")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.syspath_prepend(str(display.VENDOR))
    if (display.VENDOR / "waveshare_epd").exists():
        importlib.import_module("waveshare_epd").epdconfig = fake
    monkeypatch.setitem(sys.modules, "waveshare_epd.epdconfig", fake)
    yield sent
    for name in [m for m in sys.modules if m.startswith("waveshare_epd")]:
        sys.modules.pop(name)


def _driver(panel):
    try:
        return display.load_driver(panel)
    except display.DisplayError as error:
        pytest.skip(str(error))


@pytest.mark.parametrize("panel", ALL, ids=lambda p: p.name)
def test_real_driver_accepts_the_frame(panel, bus):
    driver = _driver(panel)
    assert (driver.EPD_WIDTH, driver.EPD_HEIGHT) == (panel.width, panel.height)
    display.send(driver, panel, render(sample_card(), LINES, panel).for_driver())
    bits = {2: 1, 3: 2, 4: 2}.get(len(panel.inks), 4)
    assert bus.bytes >= panel.width * panel.height * bits // 8
    assert bus.exits == 1  # sleep() powered the panel down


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
    assert bus.exits == 1


def test_stuck_panel_times_out(monkeypatch):
    monkeypatch.setattr(display, "TIMEOUT_SECONDS", 1)
    exits = []

    class Stuck:
        def init(self, _mode):
            while True:
                pass

    driver = types.SimpleNamespace(EPD=Stuck, epdconfig=types.SimpleNamespace(
        module_exit=lambda: exits.append(1)))
    with pytest.raises(display.DisplayError, match="busy"):
        display.send(driver, PANELS["epd3in7"], Image.new("RGB", (280, 480)))
    assert exits == [1]


# --- Catalogue and command line, with the network replaced -----------------

CARD = (b'{"id":"test1-1","localId":"1","name":"Sample","rarity":"Common",'
        b'"image":"https://img/test1/1","set":{"name":"Test","cardCount":{"official":9}}}')


@pytest.fixture
def web(monkeypatch, tmp_path):
    png = io.BytesIO()
    sample_card().save(png, "PNG")
    calls = []

    def download(url):
        calls.append(url)
        return png.getvalue() if url.endswith("high.png") else CARD

    monkeypatch.setattr(catalog, "CACHE", tmp_path)
    monkeypatch.setattr(cli, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(catalog, "_download", download)
    return calls


def test_show_saves_a_preview_and_second_time_uses_the_cache(web, tmp_path):
    out = tmp_path / "card.png"
    for _ in range(2):
        assert cli.main(["show", "test1-1", "--panel", "epd3in7", "--out", str(out)]) == 0
    assert Image.open(out).size == (280, 480)
    assert web == [f"{catalog.API}/cards/test1-1", "https://img/test1/1/high.png"]


def test_damaged_image_is_removed(web, tmp_path):
    card = catalog.get_card("test1-1")
    path = tmp_path / "images" / "test1-1.png"
    path.parent.mkdir()
    path.write_bytes(b"not a png")
    with pytest.raises(catalog.CatalogError):
        catalog.get_image(card)
    assert catalog.get_image(card).size == (600, 825)


@pytest.mark.parametrize("bad", ["../../etc/passwd", "..", "a b", ""])
def test_bad_card_ids_are_refused(web, bad):
    with pytest.raises(catalog.CatalogError):
        catalog.get_card(bad)
    assert web == []


LIST = b'[{"id":"a-1","image":"x"},{"id":"a-2"},{"id":"a-3","image":"x"}]'


def test_deck_entries_expand_without_repeats_or_missing_images(web, monkeypatch):
    monkeypatch.setattr(catalog, "_download", lambda url: b'{"cards":%s}' % LIST
                        if "/sets/" in url else LIST)
    assert deck.expand(["a-3", "set:a", "b-1"]) == ["a-3", "a-1", "b-1"]
    assert deck.expand(["all"]) == ["a-1", "a-3"]
    with pytest.raises(ValueError):
        deck.expand([])


def test_old_card_list_is_used_when_offline(web, monkeypatch, tmp_path):
    monkeypatch.setattr(catalog, "_download", lambda url: LIST)
    catalog.all_ids()
    os.utime(tmp_path / "lists" / "all.json", (0, 0))

    def offline(url):
        raise catalog.CatalogError("offline")

    monkeypatch.setattr(catalog, "_download", offline)
    assert catalog.all_ids() == ["a-1", "a-3"]
    with pytest.raises(catalog.CatalogError):
        catalog.set_ids("a")


def test_add_keeps_the_rest_of_the_deck_file(web, tmp_path):
    path = tmp_path / "deck.toml"
    path.write_text((cli.ROOT / "deck.toml").read_text())
    before = path.read_text()
    assert deck.add(path, "test1-1") == "Sample, Test"
    assert deck.add(path, "test1-1") is None
    assert path.read_text().replace('    "test1-1",  # Sample, Test\n', "") == before


@pytest.mark.parametrize("text", ['cards = ["a"]\n', 'cards = [\n    "a"\n]\n'])
def test_add_leaves_a_file_it_cannot_edit_alone(web, tmp_path, text):
    path = tmp_path / "deck.toml"
    path.write_text(text)
    with pytest.raises(ValueError):
        deck.add(path, "test1-1")
    assert path.read_text() == text


def test_next_goes_round_the_deck(web):
    assert [cli._next_card(["a", "b", "c"]) for _ in range(4)] == ["a", "b", "c", "a"]


def test_slideshow_refuses_to_refresh_too_fast(web, capsys):
    assert cli.main(["slideshow", "--minutes", "1"]) == 1
    assert "at least 3" in capsys.readouterr().err
