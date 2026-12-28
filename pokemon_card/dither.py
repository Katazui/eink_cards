"""Reduce an RGB image to a panel's inks.

Every method returns a "P" image whose pixel values are indexes into
`panel.inks`, so nothing downstream depends on how the image was dithered.
"""

from PIL import Image, ImageChops

from .panels import Panel, RGB

BAYER_8 = (
    0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26,
    12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22,
    3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25,
    15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21,
)


def paint(indexes: Image.Image, colours: list[RGB]) -> Image.Image:
    """Turn ink indexes into an RGB image using the given colours."""
    out = indexes.copy()
    out.putpalette([channel for colour in colours for channel in colour])
    return out.convert("RGB")


def _quantize(image: Image.Image, colours: list[RGB], method: Image.Dither) -> Image.Image:
    # Pad with the first colour so unused palette slots cannot add new ones.
    padded = colours + [colours[0]] * (256 - len(colours))
    palette = Image.new("P", (1, 1))
    palette.putpalette([channel for colour in padded for channel in colour])
    result = image.quantize(palette=palette, dither=method)
    # A padded slot can win a tie with colour 0; fold those back onto it.
    return result.point([i if i < len(colours) else 0 for i in range(256)])


def _bayer(image: Image.Image, colours: list[RGB]) -> Image.Image:
    # Spread the threshold pattern over just under one step between inks, so
    # areas that already match an ink stay solid. Pillow compares colours in
    # steps of 4, hence the margin of 8.
    spread = 255 // (len(colours) - 1) - 8 if len(colours) <= 4 else 96
    tile = Image.new("L", (8, 8))
    tile.putdata([v * spread // 63 for v in BAYER_8])
    pattern = Image.new("L", image.size)
    for y in range(0, image.height, 8):
        for x in range(0, image.width, 8):
            pattern.paste(tile, (x, y))
    pattern = Image.merge("RGB", (pattern,) * 3)
    shifted = ImageChops.add(image, pattern, 1, -spread // 2)
    return _quantize(shifted, colours, Image.Dither.NONE)


def _atkinson(image: Image.Image, colours: list[RGB]) -> Image.Image:
    """Atkinson spreads only 6/8 of the error, which keeps highlights clean."""
    width, height = image.size
    source = image.tobytes()
    out = bytearray(width * height)
    stride = width * 3
    # Error rows for this line and the next two, padded for x-1, x+1 and x+2.
    rows = [[0] * (stride + 9) for _ in range(3)]
    nearest: dict[tuple[int, int, int], int] = {}

    for y in range(height):
        now, below, below2 = rows
        offset = y * stride
        for x in range(width):
            i = x * 3
            e = i + 3
            r = min(255, max(0, source[offset + i] + now[e]))
            g = min(255, max(0, source[offset + i + 1] + now[e + 1]))
            b = min(255, max(0, source[offset + i + 2] + now[e + 2]))
            key = (r >> 2, g >> 2, b >> 2)
            index = nearest.get(key)
            if index is None:
                index = min(range(len(colours)), key=lambda c: (r - colours[c][0]) ** 2
                            + (g - colours[c][1]) ** 2 + (b - colours[c][2]) ** 2)
                nearest[key] = index
            out[y * width + x] = index
            for channel, error in enumerate((r - colours[index][0], g - colours[index][1],
                                             b - colours[index][2])):
                error = int(error / 8)
                if error:
                    k = e + channel
                    now[k + 3] += error
                    now[k + 6] += error
                    below[k - 3] += error
                    below[k] += error
                    below[k + 3] += error
                    below2[k] += error
        rows = [below, below2, [0] * (stride + 9)]
    return Image.frombytes("P", image.size, bytes(out))


METHODS = ("floyd", "atkinson", "bayer", "none")


def dither(image: Image.Image, panel: Panel, method: str = "floyd") -> Image.Image:
    image = image.convert("L").convert("RGB") if panel.is_gray else image.convert("RGB")
    colours = [ink.seen for ink in panel.inks]
    if method == "floyd":
        return _quantize(image, colours, Image.Dither.FLOYDSTEINBERG)
    if method == "none":
        return _quantize(image, colours, Image.Dither.NONE)
    if method == "bayer":
        return _bayer(image, colours)
    if method == "atkinson":
        return _atkinson(image, colours)
    raise ValueError(f"unknown dither {method!r}; choose from {', '.join(METHODS)}")
