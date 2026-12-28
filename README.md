# eink_cards

Shows trading cards on an e-ink display connected to a Raspberry Pi. Built for a Pi 3A+ and Waveshare's 3.7" black/white/gray panel, and ready for other sizes and colour panels.

| Game | Name in commands | Shown at first | Cards and images from |
|---|---|---|---|
| Pokemon | `pokemon` | yes | [TCGdex](https://tcgdex.dev) |
| One Piece | `onepiece` | yes | [OPTCG API](https://optcgapi.com) |
| Magic: The Gathering | `magic` | no | [Scryfall](https://scryfall.com) |
| Yu-Gi-Oh | `yugioh` | no | [YGOPRODeck](https://ygoprodeck.com) |

These services are free and need no account. [More games](#add-a-game) can be added with one file each.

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

These work from any folder. Run `eink_cards --help` to see every command.

```bash
eink_cards show charizard                    # by name; pick from a list if several match
eink_cards next                              # the next card in your list
eink_cards again                             # redraw the current card
eink_cards slideshow                         # keep changing cards
eink_cards slideshow --list                  # only the cards in your list
eink_cards slideshow --cards pokemon:set:base1
eink_cards clear                             # blank the panel before storing it
```

Add `--out card.png` to save a preview instead of using the panel.

The panel rests at least 3 minutes between refreshes, as Waveshare advises. If you run a command sooner, even from another terminal, it waits and then draws.

### Without a connection

Each image is downloaded once and then reused; the newest 1,000 are kept. To stock up while you have a connection:

```bash
eink_cards download 200                      # save 200 more cards, about one a second
eink_cards download 50 --game onepiece
eink_cards download --list                   # the cards in your list
eink_cards offline                           # how many are saved
eink_cards offline on                        # use only saved cards
eink_cards offline off
```

`download` follows your settings for games, types and shuffle. If the connection drops during a slideshow, it shows saved cards until the connection is back, even with `offline` off.

### Start with the Pi

`./setup.sh` makes the slideshow start by itself whenever the Pi turns on. By default it goes through every card in random order.

```bash
eink_cards autostart                         # is it on?
eink_cards autostart off                     # stop it, now and in future
eink_cards autostart on
journalctl --user -u eink_cards -n 20        # what it has been doing
```

Other commands still work while it runs, and it picks up changed settings by itself.

## Your list

Every card is shown by default. To show only your own list, run `eink_cards settings source list`.

```bash
eink_cards cards                             # see it
eink_cards add luffy                         # a card by name
eink_cards add base1-58 OP01-001             # cards by id
eink_cards add pokemon:set:base2             # a whole set
eink_cards add onepiece                      # a whole game
eink_cards remove 3                          # by number, id or name
eink_cards search zoro                       # look without adding
eink_cards sets jungle                       # find a set's id
```

Images download as each card comes up.

## Choose games and types of card

```bash
eink_cards games                             # which games are shown
eink_cards games pokemon onepiece magic      # show these
eink_cards games all

eink_cards kinds                             # which types of card are shown
eink_cards kinds pokemon pokemon supporter   # Pokemon and supporters
eink_cards kinds onepiece all                # every type of One Piece card
eink_cards kinds onepiece default            # back to the start
```

| Game | Types | Shown at first |
|---|---|---|
| `pokemon` | `pokemon` `supporter` `item` `tool` `stadium` `energy` `other` | `pokemon` |
| `onepiece` | `leader` `character` `event` `stage` | `leader` `character` |
| `magic` | `creature` `planeswalker` `battle` `land` `artifact` `enchantment` `instant` `sorcery` `other` | `creature` `planeswalker` |
| `yugioh` | `monster` `spell` `trap` `other` | `monster` |

Types apply to `next` and `slideshow`. Cards you added to your list one by one are always shown. `other` for Pokemon is mostly trainers from the oldest sets, which have no type.

Magic cards always keep their own shape, whatever `fit` says, because Scryfall asks that its images are not stretched, cropped or sharpened.

## Settings

```bash
eink_cards settings                          # see them all
eink_cards settings fit                      # see what one can be
eink_cards settings fit whole                # change it
eink_cards settings fit default              # back to the panel's own look
```

| Setting | Choices |
|---|---|
| `panel` | the connected panel (see below) |
| `games` | which games `next` and `slideshow` show, or `all` |
| `source` | `all` for every card of those games, `list` for only your list |
| `shuffle` | `on` for random order, each card once before any repeats (except with `balance`) |
| `balance` | `on` makes the games take turns when every card is shuffled; smaller games then repeat sooner |
| `offline` | `on` shows only cards saved on the Pi |
| `minutes` | time between slideshow cards, at least 3 |
| `flip` | `on` turns the card 180°; choose what suits how your panel is mounted |
| `caption` | `on` adds the name, set and rarity to a whole card |
| `fit` | `whole` (nothing cut), `crop` (cuts the edges), `stretch` (changes the shape) |
| `background` | `white` or `black`, around a whole card |
| `dither` | `floyd` (smooth), `atkinson` (more contrast), `bayer` (regular pattern), `none` |
| `orientation` | `portrait` or `landscape` |

`games`, `shuffle`, `flip` and `caption` also work on their own, such as `eink_cards flip off`. For one command only, add an option such as `--flip`, `--fit whole` or `--game onepiece`.

`fit`, `background`, `dither` and `orientation` start with what suits the panel best; the 3.7" panel stretches cards to fill its screen. `.venv/bin/python tools/compare_fits.py onepiece:OP01-001` saves every fit side by side in `out/fits.png`. Everything is stored in `deck.toml`, which you can also edit by hand.

The defaults are every card, shuffled, turned 180°, every 10 minutes.

## Use another panel

```bash
eink_cards panels                            # supported panels
.venv/bin/python tools/fetch_driver.py epd7in3e                  # download its driver
```

Then choose it with `eink_cards settings panel epd7in3e`. Only the 3.7" panel has been used on real hardware. The others are tested against Waveshare's drivers with a simulated connection.

### Share the best look for your panel

If you own a panel, please send in what works best on it. In `eink_cards/panels.py`, add a `look` to its entry:

```python
Panel("epd3in7", '3.7" 4 grays', 280, 480, GRAY4, "gray4_3in7",
      look=Look(fit="stretch")),
```

You can also set `cooldown`, the least seconds between refreshes, if the maker advises something other than 180. If shades or colours look wrong, compare the panel with `tools/test_pattern.py` and correct the `seen` values. A panel that is not listed needs its own entry with its Waveshare driver name, size and inks.

## Add a game

1. Copy `eink_cards/games/pokemon.py` and fill in the functions described in `eink_cards/games/base.py` for the new service.
2. List the class in `eink_cards/games/__init__.py`.

Everything else (commands, settings, caching and drawing) then works with it. Read the service's rules on request limits and images first. If it does not allow images to be altered, set `unaltered = True`.

## Tools

| Tool | What it does |
|---|---|
| `tools/doctor.py` | Checks SPI, permissions, libraries and the driver |
| `tools/test_pattern.py` | Shows every ink, to check wiring and shades |
| `tools/preview_panels.py` | Saves the test card as each panel would show it |
| `tools/compare_fits.py` | Saves whole, cropped and stretched versions side by side |
| `tools/fetch_driver.py` | Downloads a panel's Waveshare driver |

The cards and their artwork belong to their owners. This is an unofficial personal project, and no card images are included.
