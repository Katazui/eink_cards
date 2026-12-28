"""Every supported panel. To add one, add an entry to PANELS."""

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
    name: str  # also the Waveshare driver module name
    title: str
    width: int  # native size, as the driver defines it
    height: int
    inks: tuple[Ink, ...]
    protocol: str  # which function in display.py sends the image
    look: Look = Look()  # the best settings found on real hardware
    cooldown: int = 180  # least seconds between refreshes; 180 is Waveshare's advice

    @property
    def is_gray(self) -> bool:
        return all(r == g == b for r, g, b in (ink.code for ink in self.inks))


def _gray(name: str, code: int, seen: int) -> Ink:
    return Ink(name, (code,) * 3, (seen,) * 3)


# The `seen` values are estimates, not measurements. Adjust them if a panel
# looks too dark, too light or off-colour (compare with tools/test_pattern.py).
BLACK = _gray("black", 0x00, 0x00)
WHITE = _gray("white", 0xFF, 0xFF)
GRAY4 = (BLACK, _gray("dark gray", 0x80, 0x55), _gray("light gray", 0xC0, 0xAA), WHITE)
RED = Ink("red", (255, 0, 0), (178, 32, 32))
YELLOW = Ink("yellow", (255, 255, 0), (228, 200, 40))
BLUE = Ink("blue", (0, 0, 255), (40, 70, 150))
GREEN = Ink("green", (0, 255, 0), (50, 115, 75))
ORANGE = Ink("orange", (255, 128, 0), (205, 100, 45))

PANELS = {
    p.name: p
    for p in (
        Panel("epd3in7", '3.7" 4 grays', 280, 480, GRAY4, "gray4_3in7",
              look=Look(fit="stretch")),
        Panel("epd4in2_V2", '4.2" 4 grays', 400, 300, GRAY4, "gray4"),
        Panel("epd7in5_V2", '7.5" 4 grays', 800, 480, GRAY4, "gray4"),
        Panel("epd7in5b_V2", '7.5" black/white/red', 800, 480, (BLACK, WHITE, RED), "red_layer"),
        Panel("epd3in0g", '3.0" 4 colours', 168, 400, (BLACK, WHITE, YELLOW, RED), "colour"),
        Panel("epd7in3f", '7.3" 7 colours (ACeP)', 800, 480,
              (BLACK, WHITE, GREEN, BLUE, RED, YELLOW, ORANGE), "colour"),
        Panel("epd7in3e", '7.3" 6 colours (Spectra 6)', 800, 480,
              (BLACK, WHITE, YELLOW, RED, BLUE, GREEN), "colour"),
    )
}


def get_panel(name: str) -> Panel:
    try:
        return PANELS[name]
    except KeyError:
        raise ValueError(f"unknown panel {name!r}; choose from {', '.join(PANELS)}") from None
