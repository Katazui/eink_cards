# pokemon_card

Shows Pokemon cards on an e-ink display connected to a Raspberry Pi. Built for a Pi 3A+ and Waveshare's 3.7" black/white/gray panel, and ready for larger and colour panels.

Card data and images come from [TCGdex](https://tcgdex.dev), which is free and needs no account. Images are downloaded when a card is first shown and kept in `cache/`.

## Set up

1. Turn the Pi off and connect the panel. A HAT plugs straight onto the 40 pins. With loose wires:

   | Panel | Pi pin | GPIO |
   |---|---|---|
   | VCC | 1 | 3.3 V |
   | GND | 6 | ground |
   | DIN | 19 | 10 |
   | CLK | 23 | 11 |
   | CS | 24 | 8 |
   | DC | 22 | 25 |
   | RST | 11 | 17 |
   | BUSY | 18 | 24 |
   | PWR (if present) | 12 | 18 |

2. Run `./setup.sh`. It installs packages, turns on SPI and checks the result.
3. Run `.venv/bin/python tools/test_pattern.py`. You should see four labelled bars from black to white.

## Show cards

```bash
source .venv/bin/activate
python -m pokemon_card show base1-4              # one card
python -m pokemon_card next                      # the next card in deck.toml
python -m pokemon_card slideshow --minutes 10    # keep going through deck.toml
python -m pokemon_card slideshow --set base1     # a whole set
python -m pokemon_card slideshow --all --shuffle # every card with an image
python -m pokemon_card search pikachu            # find card ids
python -m pokemon_card clear                     # blank the panel before storing it
```

Add `--out card.png` to save a preview instead of using the panel. Choose your cards, panel, dithering and orientation in `deck.toml`. The whole card is shown on its own; set `caption = true` there, or add `--caption`, to include its name, set and rarity.

### Add cards

```bash
python -m pokemon_card search gengar             # find a card's id
python -m pokemon_card sets jungle               # find a set's id
python -m pokemon_card add base1-58              # one card
python -m pokemon_card add set:base2             # a whole set
python -m pokemon_card add all                   # every card with an image
```

These go in `deck.toml`, where you can also edit or remove them. Restart a running slideshow to pick up changes. Images download as each card comes up; the newest 1,000 are kept (about 320 MB, set by `MAX_IMAGES` in `catalog.py`).

### Fill the screen

A card is wider than the 3.7" panel's shape, so a whole card leaves bands above and below. These settings in `deck.toml` change that, and each also works for one command:

| Setting | Choices |
|---|---|
| `fit` / `--fit` | `whole` (nothing cut), `crop` (cuts the edges), `stretch` (changes the shape) |
| `background` / `--background` | `white` or `black`, around a whole card |
| `caption` / `--caption` | `true` adds the name, set and rarity to a whole card |

To compare them first, run `python tools/compare_fits.py base1-4` and open `out/fits.png`.

## Use another panel

```bash
python -m pokemon_card panels                    # supported panels
python tools/fetch_driver.py epd7in3e            # download its driver
```

Then set `panel` in `deck.toml`. For a panel that is not listed, add it to `pokemon_card/panels.py`. Only the 3.7" panel is the current target; the others are tested against Waveshare's drivers but not on real hardware.

## Tools

| Tool | What it does |
|---|---|
| `tools/doctor.py` | Checks SPI, permissions, libraries and the driver |
| `tools/test_pattern.py` | Shows every ink, to check wiring and shades |
| `tools/preview_panels.py` | Saves the test card as each panel would show it |
| `tools/compare_fits.py` | Saves whole, cropped and stretched versions side by side |
| `tools/fetch_driver.py` | Downloads a panel's Waveshare driver |

Pokemon cards and their artwork belong to their owners. This is a personal project, and no card images are included.
