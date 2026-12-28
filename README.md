# eink_cards

Shows trading cards on an e-ink display connected to a Raspberry Pi. Built for a Pi 3A+ and Waveshare's 3.7" black/white/gray panel, and ready for other sizes and colour panels.

| Game | Name in commands | Cards and images from |
|---|---|---|
| Pokemon | `pokemon` | [TCGdex](https://tcgdex.dev) |
| One Piece | `onepiece` | [OPTCG API](https://optcgapi.com) |

Both services are free and need no account. [Other games](#add-a-game), such as Magic and Yu-Gi-Oh, can be added with one file each.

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
eink_cards show onepiece:OP01-001            # one card
eink_cards next                              # the next card in deck.toml
eink_cards slideshow --minutes 10            # keep going through deck.toml
eink_cards slideshow --game onepiece         # only the One Piece cards in it
eink_cards slideshow --cards pokemon:set:base1
eink_cards slideshow --all --shuffle         # every card of the games you show
eink_cards clear                             # blank the panel before storing it
```

Add `--out card.png` to save a preview instead of using the panel.

The panel rests at least 3 minutes between refreshes, as Waveshare advises. If you run a command sooner, even from another terminal, it waits and then draws.

Run `eink_cards --help` for every command. It works from any folder.

## Choose games

```bash
eink_cards games                             # list games and whether they are shown
eink_cards games onepiece                    # only show One Piece
eink_cards games all                         # show every game
```

This applies to `next` and `slideshow`, and is saved as `games` in `deck.toml`. Your card list is kept, so hidden games come back when you show them again. For one command only, add `--game onepiece`.

## Shuffle

```bash
eink_cards shuffle on                        # random order from now on
eink_cards shuffle off                       # back to the order in deck.toml
eink_cards next --shuffle                    # just this once
eink_cards slideshow --all --shuffle         # every card of the games you show
```

It works on any list: your own cards, a set, a game or everything. Each card comes up once before any repeats, and `next` remembers its place between runs.

## Choose cards

```bash
eink_cards search luffy                      # find cards in every game
eink_cards sets --game onepiece              # list sets
eink_cards add onepiece:OP01-001             # one card
eink_cards add pokemon:set:base2             # a whole set
eink_cards add onepiece:all                  # a whole game
```

These go in `deck.toml`, where you can also edit or remove them. Restart a running slideshow to pick up changes. Images download as each card comes up, and the newest 1,000 are kept (`MAX_IMAGES` in `eink_cards/catalog.py`).

## Change the look

Each panel comes with the look that suits it best. The 3.7" panel stretches cards to fill its screen. To choose for yourself, set these in `deck.toml`, or add them to one command, such as `--fit whole`:

| Setting | Choices |
|---|---|
| `fit` | `whole` (nothing cut), `crop` (cuts the edges), `stretch` (changes the shape) |
| `background` | `white` or `black`, around a whole card |
| `dither` | `floyd` (smooth), `atkinson` (more contrast), `bayer` (regular pattern), `none` |
| `orientation` | `portrait` or `landscape` |
| `caption` | `true` adds the name, set and rarity to a whole card |
| `flip` | `true` turns the picture upside down |

`.venv/bin/python tools/compare_fits.py onepiece:OP01-001` saves every fit side by side in `out/fits.png`.

## Use another panel

```bash
eink_cards panels                            # supported panels
.venv/bin/python tools/fetch_driver.py epd7in3e                  # download its driver
```

Then set `panel` in `deck.toml`. Only the 3.7" panel has been used on real hardware. The others are tested against Waveshare's drivers with a simulated connection.

### Share the best look for your panel

If you own a panel, please send in what works best on it. In `eink_cards/panels.py`, add a `look` to its entry:

```python
Panel("epd3in7", '3.7" 4 grays', 280, 480, GRAY4, "gray4_3in7",
      look=Look(fit="stretch")),
```

You can also set `cooldown`, the least seconds between refreshes, if the maker advises something other than 180. If shades or colours look wrong, compare the panel with `tools/test_pattern.py` and correct the `seen` values. A panel that is not listed needs its own entry with its Waveshare driver name, size and inks.

## Add a game

1. Copy `eink_cards/games/pokemon.py` and fill in the five functions for the new service.
2. List the class in `eink_cards/games/__init__.py`.

Everything else (commands, `deck.toml`, caching and drawing) then works with it. Good sources to start from are [Scryfall](https://scryfall.com/docs/api) for Magic and [YGOPRODeck](https://ygoprodeck.com/api-guide/) for Yu-Gi-Oh. Read their rules on request limits and images first.

## Tools

| Tool | What it does |
|---|---|
| `tools/doctor.py` | Checks SPI, permissions, libraries and the driver |
| `tools/test_pattern.py` | Shows every ink, to check wiring and shades |
| `tools/preview_panels.py` | Saves the test card as each panel would show it |
| `tools/compare_fits.py` | Saves whole, cropped and stretched versions side by side |
| `tools/fetch_driver.py` | Downloads a panel's Waveshare driver |

The cards and their artwork belong to their owners. This is an unofficial personal project, and no card images are included.
