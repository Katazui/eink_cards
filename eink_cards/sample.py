"""A made-up card for tests and offline use, so no real artwork is in the repo."""

from PIL import Image, ImageDraw, ImageFont

LINES = ["Sample Card", "Test Set · 1/1"]


def sample_card() -> Image.Image:
    card = Image.new("RGB", (600, 825), "#e8c547")
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((28, 28, 572, 797), 20, fill="#f6efd9")
    draw.text((52, 44), "Sample Card", font=ImageFont.load_default(44), fill="black")
    art = Image.linear_gradient("L").resize((496, 330))
    art = Image.merge("RGB", (art, art.point(lambda v: 90 + v // 2), art.point(lambda v: 255 - v)))
    card.paste(art, (52, 110))
    draw.ellipse((90, 150, 270, 330), fill="#d1362f")
    draw.polygon([(300, 400), (400, 160), (500, 400)], fill="#2f7d4f")
    for i in range(6):
        draw.rectangle((52 + i * 83, 460, 134 + i * 83, 500), fill=(i * 51,) * 3)
    for i, size in enumerate((34, 28, 22, 18, 14)):
        draw.text((52, 520 + i * 48), f"Can you read this at size {size}?",
                  font=ImageFont.load_default(size), fill="black")
    return card
