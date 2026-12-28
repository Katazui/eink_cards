"""Lay a card out on a panel-sized canvas and dither it."""

from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from .dither import dither, paint
from .panels import Panel

MARGIN = 4
FITS = ("whole", "crop", "stretch")
BACKGROUNDS = ("white", "black")


@dataclass
class Frame:
    """A finished picture, stored as ink indexes in the panel's native size."""

    panel: Panel
    indexes: Image.Image
    turned: bool  # the canvas was rotated to fit the panel's native direction
    flipped: bool

    def for_driver(self) -> Image.Image:
        return paint(self.indexes, [ink.code for ink in self.panel.inks])

    def preview(self) -> Image.Image:
        """The picture the right way up, in roughly the colours you will see."""
        image = paint(self.indexes, [ink.seen for ink in self.panel.inks])
        if self.flipped:
            image = image.transpose(Image.Transpose.ROTATE_180)
        return image.transpose(Image.Transpose.ROTATE_270) if self.turned else image


def _fit_font(draw: ImageDraw.ImageDraw, text: str, width: int, size: int):
    while size > 9 and draw.textlength(text, font=ImageFont.load_default(size)) > width:
        size -= 1
    return ImageFont.load_default(size)


def _caption(canvas: Image.Image, box: tuple[int, int, int, int], lines: list[str],
             colour: str) -> None:
    draw = ImageDraw.Draw(canvas)
    left, top, right, bottom = box
    width = right - left - 2 * MARGIN
    room = (bottom - top) / (len(lines) + 0.6)
    short = min(canvas.size)
    fonts = [_fit_font(draw, line, width, int(min(room, short / (9 if i == 0 else 16))))
             for i, line in enumerate(lines)]
    heights = [int(font.size * 1.3) for font in fonts]
    y = top + (bottom - top - sum(heights)) // 2
    for line, font, height in zip(lines, fonts, heights):
        draw.text(((left + right) // 2, y), line, font=font, fill=colour, anchor="ma")
        y += height


def compose(card: Image.Image, lines: list[str], size: tuple[int, int], fit: str = "whole",
            background: str = "white") -> Image.Image:
    """Place the card on the canvas. Only a whole card leaves room for a caption."""
    if fit not in FITS:
        raise ValueError(f"fit must be one of {', '.join(FITS)}, not {fit!r}")
    if background not in BACKGROUNDS:
        raise ValueError(f"background must be white or black, not {background!r}")
    width, height = size
    canvas = Image.new("RGB", size, background)
    if card.mode in ("RGBA", "LA", "P"):
        card = card.convert("RGBA")
        backing = Image.new("RGBA", card.size, background)
        card = Image.alpha_composite(backing, card)
    card = card.convert("RGB")
    if fit == "crop":
        return ImageOps.fit(card, size, Image.Resampling.LANCZOS)
    if fit == "stretch":
        return card.resize(size, Image.Resampling.LANCZOS)
    card = ImageOps.contain(card, size, Image.Resampling.LANCZOS)
    text = "black" if background == "white" else "white"
    below, beside = height - card.height, width - card.width
    if lines and below >= 40:
        canvas.paste(card, (beside // 2, 0))
        _caption(canvas, (0, card.height, width, height), lines, text)
    elif lines and beside >= 100:
        canvas.paste(card, (0, below // 2))
        _caption(canvas, (card.width, 0, width, height), lines, text)
    else:
        canvas.paste(card, (beside // 2, below // 2))
    return canvas


def enhance(image: Image.Image, panel: Panel) -> Image.Image:
    """E-ink is flat and soft, so push contrast, colour and sharpness."""
    image = ImageOps.autocontrast(image, cutoff=1, preserve_tone=True)
    if not panel.is_gray:
        image = ImageEnhance.Color(image).enhance(1.4)
    return ImageEnhance.Sharpness(image).enhance(1.6)


def to_frame(canvas: Image.Image, panel: Panel, method: str = "floyd",
             flip: bool = False) -> Frame:
    indexes = dither(canvas, panel, method)
    turned = canvas.size != (panel.width, panel.height)
    if turned:
        indexes = indexes.transpose(Image.Transpose.ROTATE_90)
    if flip:
        indexes = indexes.transpose(Image.Transpose.ROTATE_180)
    if indexes.size != (panel.width, panel.height):
        raise ValueError(f"canvas {canvas.size} does not fit {panel.name}")
    return Frame(panel, indexes, turned, flip)


def canvas_size(panel: Panel, orientation: str) -> tuple[int, int]:
    short, long = sorted((panel.width, panel.height))
    if orientation not in ("portrait", "landscape"):
        raise ValueError(f"orientation must be portrait or landscape, not {orientation!r}")
    return (short, long) if orientation == "portrait" else (long, short)


def render(card: Image.Image, lines: list[str], panel: Panel, method: str = "floyd",
           orientation: str = "portrait", flip: bool = False, fit: str = "whole",
           background: str = "white") -> Frame:
    canvas = compose(card, lines, canvas_size(panel, orientation), fit, background)
    return to_frame(enhance(canvas, panel), panel, method, flip)
