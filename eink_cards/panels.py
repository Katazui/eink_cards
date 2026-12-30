"""Every supported panel. To add one, add an entry to PANELS."""

import difflib
from dataclasses import dataclass

RGB = tuple[int, int, int]

# The settings that make up a look, and their allowed values.
CHOICES = {
    "fit": ("whole", "crop", "stretch"),
    "background": ("white", "black"),
    "dither": ("floyd", "atkinson", "bayer", "none"),
    "orientation": ("portrait", "landscape"),
}


@dataclass(frozen=True)
class Ink:
    name: str
    code: RGB  # the exact value Waveshare's driver expects for this ink
    seen: RGB  # roughly how the ink looks on the panel; dithering aims at this


@dataclass(frozen=True)
class Look:
    """How cards look best on a panel. deck.toml and the command line override it."""

    fit: str = "whole"
    background: str = "white"  # around a whole card
    dither: str = "floyd"
    orientation: str = "portrait"


@dataclass(frozen=True)
class Panel:
    name: str  # what people type; also the Waveshare driver module, unless `driver` is set
    title: str
    width: int  # native size, as the driver defines it
    height: int
    inks: tuple[Ink, ...]
    protocol: str  # which function in display.py sends the image
    look: Look = Look()  # the best settings found on real hardware
    cooldown: int = 180  # least seconds between refreshes; 180 is Waveshare's advice
    driver: str = ""  # the driver module, for a panel that shares another panel's
    proven: bool = False  # someone has seen this entry work on the real panel

    @property
    def module(self) -> str:
        return self.driver or self.name

    @property
    def is_gray(self) -> bool:
        return all(r == g == b for r, g, b in (ink.code for ink in self.inks))


def _gray(name: str, code: int, seen: int) -> Ink:
    return Ink(name, (code,) * 3, (seen,) * 3)


# The `seen` values are estimates, not measurements. Adjust them if a panel
# looks too dark, too light or off-colour (compare with tools/test_pattern.py).
BLACK = _gray("black", 0x00, 0x00)
WHITE = _gray("white", 0xFF, 0xFF)
RED = Ink("red", (255, 0, 0), (178, 32, 32))
YELLOW = Ink("yellow", (255, 255, 0), (228, 200, 40))
BLUE = Ink("blue", (0, 0, 255), (40, 70, 150))
GREEN = Ink("green", (0, 255, 0), (50, 115, 75))
ORANGE = Ink("orange", (255, 128, 0), (205, 100, 45))

# The sets of inks Waveshare sells. Its model letters are in brackets.
MONO = (BLACK, WHITE)
GRAY4 = (BLACK, _gray("dark gray", 0x80, 0x55), _gray("light gray", 0xC0, 0xAA), WHITE)
RED3 = (BLACK, WHITE, RED)  # (B)
YELLOW3 = (BLACK, WHITE, YELLOW)  # (C)
COLOUR4 = (BLACK, WHITE, YELLOW, RED)  # (G) and (H)
ACEP7 = (BLACK, WHITE, GREEN, BLUE, RED, YELLOW, ORANGE)  # (F)
SPECTRA6 = (BLACK, WHITE, YELLOW, RED, BLUE, GREEN)  # (E)

# Every panel that Waveshare publishes a Raspberry Pi Python driver for and that
# uses its usual wiring. tests/test_project.py runs each one's real driver on a
# pretend connection; `proven` marks those also seen working on the real panel.
PANELS = {
    p.name: p
    for p in (
        # Black and white
        Panel("epd1in02", '1.02" black/white', 80, 128, MONO, "mono_1in02"),
        Panel("epd1in54", '1.54" black/white (V1)', 200, 200, MONO, "mono_lut"),
        Panel("epd1in54_V2", '1.54" black/white (V2)', 200, 200, MONO, "mono_full"),
        Panel("epd2in13", '2.13" black/white (V1)', 122, 250, MONO, "mono_lut"),
        Panel("epd2in13_V2", '2.13" black/white (V2)', 122, 250, MONO, "mono_full"),
        Panel("epd2in13_V3", '2.13" black/white (V3)', 122, 250, MONO, "mono", proven=True),
        Panel("epd2in13_V4", '2.13" black/white (V4)', 122, 250, MONO, "mono"),
        Panel("epd2in13d", '2.13" black/white, flexible (D)', 104, 212, MONO, "mono"),
        Panel("epd2in66", '2.66" black/white', 152, 296, MONO, "mono_full"),
        Panel("epd2in9", '2.9" black/white (V1)', 128, 296, MONO, "mono_lut"),
        Panel("epd2in9d", '2.9" black/white, flexible (D)', 128, 296, MONO, "mono"),
        Panel("epd3in52", '3.52" black/white', 240, 360, MONO, "mono_3in52"),
        Panel("epd5in0", '5" black/white', 960, 552, MONO, "mono"),
        Panel("epd5in83", '5.83" black/white (V1)', 600, 448, MONO, "mono"),
        Panel("epd7in5", '7.5" black/white (V1)', 640, 384, MONO, "mono"),
        Panel("epd7in5_V2_old", '7.5" black/white (V2, older)', 800, 480, MONO, "mono"),
        Panel("epd7in5_HD", '7.5" black/white (HD)', 880, 528, MONO, "mono"),
        # Four grays
        Panel("epd2in7", '2.7" 4 grays (V1)', 176, 264, GRAY4, "gray4"),
        Panel("epd2in7_V2", '2.7" 4 grays (V2)', 176, 264, GRAY4, "gray4"),
        Panel("epd2in9_V2", '2.9" 4 grays (V2)', 128, 296, GRAY4, "gray4"),
        Panel("epd2in9_V3", '2.9" 4 grays (V3)', 128, 296, GRAY4, "gray4"),
        Panel("epd3in7", '3.7" 4 grays', 280, 480, GRAY4, "gray4_3in7",
              look=Look(fit="stretch"), proven=True),
        Panel("epd3in97", '3.97" 4 grays', 800, 480, GRAY4, "gray4"),
        Panel("epd4in2", '4.2" 4 grays (V1)', 400, 300, GRAY4, "gray4"),
        Panel("epd4in2_V2", '4.2" 4 grays (V2)', 400, 300, GRAY4, "gray4"),
        Panel("epd4in26", '4.26" 4 grays', 800, 480, GRAY4, "gray4"),
        Panel("epd5in79", '5.79" 4 grays', 792, 272, GRAY4, "gray4"),
        Panel("epd5in83_V2", '5.83" 4 grays (V2)', 648, 480, GRAY4, "gray4"),
        Panel("epd7in5_V2", '7.5" 4 grays (V2)', 800, 480, GRAY4, "gray4"),
        Panel("epd13in3k", '13.3" 4 grays (K)', 960, 680, GRAY4, "gray4"),
        # Black, white and red (B)
        Panel("epd1in54b", '1.54" black/white/red (B, V1)', 200, 200, RED3, "red_layer"),
        Panel("epd1in54b_V2", '1.54" black/white/red (B, V2)', 200, 200, RED3, "red_layer"),
        Panel("epd2in13bc", '2.13" black/white/red (B, V1)', 104, 212, RED3, "red_layer"),
        Panel("epd2in13b_V3", '2.13" black/white/red (B, V3)', 104, 212, RED3, "red_layer"),
        Panel("epd2in13b_V4", '2.13" black/white/red (B, V4)', 122, 250, RED3, "red_layer"),
        Panel("epd2in15b", '2.15" black/white/red (B)', 160, 296, RED3, "red_layer"),
        Panel("epd2in66b", '2.66" black/white/red (B)', 152, 296, RED3, "red_layer"),
        Panel("epd2in7b", '2.7" black/white/red (B, V1)', 176, 264, RED3, "red_layer"),
        Panel("epd2in7b_V2", '2.7" black/white/red (B, V2)', 176, 264, RED3, "red_layer"),
        Panel("epd2in9bc", '2.9" black/white/red (B, V1)', 128, 296, RED3, "red_layer"),
        Panel("epd2in9b_V3", '2.9" black/white/red (B, V3)', 128, 296, RED3, "red_layer"),
        Panel("epd2in9b_V4", '2.9" black/white/red (B, V4)', 128, 296, RED3, "red_layer"),
        Panel("epd3in52b", '3.52" black/white/red (B)', 240, 360, RED3, "red_layer"),
        Panel("epd4in2bc", '4.2" black/white/red (B, V1)', 400, 300, RED3, "red_layer"),
        Panel("epd5in79b", '5.79" black/white/red (B)', 792, 272, RED3, "red_layer"),
        Panel("epd5in83bc", '5.83" black/white/red (B, V1)', 600, 448, RED3, "red_layer"),
        Panel("epd5in83b_V2", '5.83" black/white/red (B, V2)', 648, 480, RED3, "red_layer"),
        Panel("epd7in5bc", '7.5" black/white/red (B, V1)', 640, 384, RED3, "red_layer"),
        Panel("epd7in5b_V2_old", '7.5" black/white/red (B, V2, older)', 800, 480, RED3,
              "red_layer"),
        Panel("epd7in5b_V2", '7.5" black/white/red (B, V2)', 800, 480, RED3, "red_layer"),
        Panel("epd7in5b_HD", '7.5" black/white/red (B, HD)', 880, 528, RED3, "red_layer"),
        Panel("epd13in3b", '13.3" black/white/red (B)', 960, 680, RED3, "red_layer"),
        # Black, white and yellow (C). Most share the driver of the red panel.
        Panel("epd1in54c", '1.54" black/white/yellow (C)', 152, 152, YELLOW3, "red_layer"),
        Panel("epd2in13c", '2.13" black/white/yellow (C)', 104, 212, YELLOW3, "red_layer",
              driver="epd2in13bc"),
        Panel("epd2in9c", '2.9" black/white/yellow (C)', 128, 296, YELLOW3, "red_layer",
              driver="epd2in9bc"),
        Panel("epd4in2c", '4.2" black/white/yellow (C)', 400, 300, YELLOW3, "red_layer",
              driver="epd4in2bc"),
        Panel("epd5in83c", '5.83" black/white/yellow (C)', 600, 448, YELLOW3, "red_layer",
              driver="epd5in83bc"),
        Panel("epd7in5c", '7.5" black/white/yellow (C)', 640, 384, YELLOW3, "red_layer",
              driver="epd7in5bc"),
        # Black, white, yellow and red (G and H)
        Panel("epd1in54g", '1.54" 4 colours (G, V1)', 200, 200, COLOUR4, "colour"),
        Panel("epd1in54g_V2", '1.54" 4 colours (G, V2)', 200, 200, COLOUR4, "colour"),
        Panel("epd1in64g", '1.64" 4 colours (G)', 168, 168, COLOUR4, "colour"),
        Panel("epd2in13g", '2.13" 4 colours (G, V1)', 122, 250, COLOUR4, "colour"),
        Panel("epd2in13g_V2", '2.13" 4 colours (G, V2)', 122, 250, COLOUR4, "colour"),
        Panel("epd2in15g", '2.15" 4 colours (G)', 160, 296, COLOUR4, "colour"),
        Panel("epd2in36g", '2.36" 4 colours (G)', 168, 296, COLOUR4, "colour"),
        Panel("epd2in66g", '2.66" 4 colours (G)', 184, 360, COLOUR4, "colour"),
        Panel("epd2in9g", '2.9" 4 colours (G)', 128, 296, COLOUR4, "colour"),
        Panel("epd3in0g", '3.0" 4 colours (G)', 168, 400, COLOUR4, "colour"),
        Panel("epd3in5g", '3.5" 4 colours (G, V1)', 184, 384, COLOUR4, "colour"),
        Panel("epd3in5g_V2", '3.5" 4 colours (G, V2)', 184, 384, COLOUR4, "colour"),
        Panel("epd3in7g", '3.7" 4 colours (G)', 240, 416, COLOUR4, "colour"),
        Panel("epd4in2g", '4.2" 4 colours (G)', 400, 300, COLOUR4, "colour"),
        Panel("epd4in37g", '4.37" 4 colours (G)', 512, 368, COLOUR4, "colour"),
        Panel("epd5in79g", '5.79" 4 colours (G)', 792, 272, COLOUR4, "colour"),
        Panel("epd5in83g", '5.83" 4 colours (G)', 648, 480, COLOUR4, "colour"),
        Panel("epd7in3g", '7.3" 4 colours (G)', 800, 480, COLOUR4, "colour"),
        Panel("epd7in5h", '7.5" 4 colours (H, V1)', 800, 480, COLOUR4, "colour"),
        Panel("epd7in5h_V2", '7.5" 4 colours (H, V2)', 800, 480, COLOUR4, "colour"),
        Panel("epd10in2g", '10.2" 4 colours (G)', 960, 640, COLOUR4, "colour"),
        # Six colours, Spectra 6 (E)
        Panel("epd3in6e", '3.6" 6 colours (E)', 400, 600, SPECTRA6, "colour"),
        Panel("epd4in0e", '4" 6 colours (E)', 400, 600, SPECTRA6, "colour"),
        Panel("epd7in3e", '7.3" 6 colours (E)', 800, 480, SPECTRA6, "colour"),
        # Seven colours, ACeP (F)
        Panel("epd4in01f", '4.01" 7 colours (F)', 640, 400, ACEP7, "colour"),
        Panel("epd5in65f", '5.65" 7 colours (F)', 600, 448, ACEP7, "colour"),
        Panel("epd7in3f", '7.3" 7 colours (F)', 800, 480, ACEP7, "colour"),
    )
}


def get_panel(name: str) -> Panel:
    try:
        return PANELS[name]
    except KeyError:
        close = difflib.get_close_matches(str(name), PANELS, 3, 0.5)
        hint = f"did you mean {' or '.join(close)}? " if close else ""
        raise ValueError(f"unknown panel {name!r}; {hint}see them all with: "
                         "eink_cards panels") from None
