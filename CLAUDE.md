# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Shows trading cards on an e-ink panel. It is built on a Raspberry Pi 3A+ (512 MB RAM, Debian 13, Python 3.13) with a Waveshare 3.7" 4-gray panel. That panel and the 2.13" black/white (V3) are the only ones seen working on real hardware (`proven` in `panels.py`); the 2.13" looks good from a distance, but at 122 × 250 in two inks a card's small print cannot be read up close whatever the dither. The other 83 panels are checked against Waveshare's real drivers on a pretend connection. It must keep working on Python 3.11 (Raspberry Pi OS 12). Pokemon and One Piece are shown by default; Magic, Yu-Gi-Oh and Disney Lorcana are supported but hidden (`SHOWN` in `games/__init__.py`). New games and panels should each need only one new entry.

The project is public and used by people who are new to the Pi. Error messages say what to do next, and nothing may draw on a panel before its owner has said which panel it is (`setup.sh` asks).

## Commands

```bash
./setup.sh                                          # packages, SPI, venv, driver (uses sudo); asks for the panel
./update.sh                                         # on a Pi: fetch the new version, set up again, restart the slideshow
.venv/bin/python -m pytest -q                       # all tests; no panel or network needed
.venv/bin/python -m pytest -q -k red_panel_layers   # one test
.venv/bin/python tools/doctor.py                    # is this Pi ready?
eink_cards battery                                  # a PiSugar's charge, if one is fitted
.venv/bin/python tools/preview_panels.py            # test card on every panel, into out/
.venv/bin/python tools/refresh_charts.py             # redraw the README's refresh charts in docs/
eink_cards show sample --out out/x.png   # offline preview
.venv/bin/python tools/compare_dithers.py --docs    # redraw the README's dither pictures in docs/
.venv/bin/python tools/compare_fits.py --docs       # and its picture of the fits
.venv/bin/python tools/fetch_driver.py epd7in3e     # get another panel's driver
.venv/bin/python tools/fetch_driver.py all          # every panel's driver, for the tests
```

Driver tests are skipped for panels whose driver has not been fetched. After changing `display.py` or `panels.py`, fetch all of them first. The tests also run on GitHub (`.github/workflows/tests.yml`), with every driver, on Python 3.11 and 3.13.

## How a card reaches the panel

`deck.py` (entries) → `catalog.py` → `games/*.py` (one per game, using `web.py` to download and cache) → `render.py` (layout, contrast) → `dither.py` (ink indexes) → `Frame` → `display.py` (Waveshare driver) or `--out` (PNG).

- **Entries** look like `onepiece:OP01-001`, `onepiece:set:OP01`, `onepiece:all` or `all`. Without a game, Pokemon is meant. Only `catalog.py` parses them; a `Game` sees plain ids.
- **`games` in `deck.toml`** filters what `next` and `slideshow` show (`deck.only`). `search`, `sets`, `show` and `slideshow --cards` ignore it.
- **The round** being shown is kept in `cache/round.json` and the place in it in `cache/state.json`, so `next` and the slideshow go on where they were after a restart, which with `powersave` is after every card. `round.json` is about 1 MB with every card, so it is written only when a round begins or the cards change; `state.json` is written with every card. The slideshow asks for its cards again after each one, the lists ask their services once a week (`web.LIST_DAYS`), and `_round` mixes what is new into the next stretch of the round (`SPREAD`), not in one block: lists from free services lose and regain cards, and a set is hundreds of cards. More than `MANY` new cards at once, or another game, is a new choice and starts a new round. A game, a list or `--cards` given for one command (`_lasting`) leaves the round alone. A card that could not be fetched is put back for the next turn (`_put_back`), `AGAIN` times, so an outage loses none and one card that keeps failing cannot hold up the rest.
- **Names typed by people** become entries in `pick.py`, which asks when several cards match. Everything after it works with entries only.
- **`deck.toml` is edited by commands and by hand.** `deck.py` changes single lines and saves only if the result parses to exactly the intended data, so comments survive. Never rewrite the file whole; it holds the owner's own choices.
- **`deck.toml` is not in git.** `settings.load()` copies it from `deck.example.toml` the first time, so an update never collides with someone's choices. Change defaults in the example and in `settings.DEFAULTS` together. `load()` checks everything a slip of the hand could break, and tests get a fresh copy (the `system` fixture).
- **Adding a game** means a `Game` subclass listed in `games/__init__.py`. `set_ids` and `all_ids` must leave out cards without images.
- **Kinds** (types of card) filter sets and whole games, never cards listed one by one. Every `Game` lists its `kinds`; the owner's choice is `<game>_kinds` in `deck.toml`.
- **Magic** has too many cards to list with their kinds, so `all_ids` returns names (`name=Lightning+Bolt`) and the kind is checked after lookup (`kind_unknown`, `catalog.is_wanted`). Scryfall allows two lookups a second and forbids altering images, hence `PAUSE` and `unaltered`.
- **Yu-Gi-Oh** lists are read in pages because the full 21 MB does not fit comfortably in the Pi's memory.
- **One Piece** comes from DotGG (onepiece.gg), because Bandai's own pictures have SAMPLE printed across the card and the other free services, TCGplayer included, pass them on as they are (checked by eye in December 2026: OPTCG API, TCGCSV/TCGplayer, Limitless and Bandai's sites). DotGG's English pictures have the word taken out; its Japanese printings still show it faintly, so they are left out. Its list is not a documented service, so it is downloaded once a week in a single request and everything is answered from that. The plain printing has the card's number as its id (`OP01-001`) and the others add an ending (`OP01-001_p1`); ids from the services used before fall back to the plain card.
- **Lorcana** comes from Lorcast, whose lists name only AVIF pictures. The Pi's Pillow cannot open those, so `_image` turns the address into the full-size JPG that Lorcast documents.
- **The look** (fit, background, dither, orientation) is resolved in `settings.py`, which also lists and checks every setting: command line, then `deck.toml`, then `Panel.look`. New hardware recommendations belong in `Panel.look`, not in code elsewhere.
- **Ink indexes are the common format.** `dither()` returns indexes into `panel.inks`. Each `Ink` has two colours: `seen` (how it looks; dithering and previews use it) and `code` (what the driver needs). Mixing them up gives wrong colours only on the real panel. `seen` values are estimates, not measurements.
- **Images go to the driver already dithered**, in native size and in exact `code` colours. Waveshare's colour drivers quantize again, which is harmless only because the colours match exactly.
- **Waveshare's drivers have inconsistent interfaces.** `Panel.protocol` picks the function in `display.py` that knows the calling style. Check a new driver's `init`, `display` and palette first. Names differ too (`init_4Gray`, `Init_4Gray`, `init_4GRAY`; `sleep`, `Sleep`), which `_either` handles.
- **Drivers disagree on whether 1 or 0 means ink**, and some turn a layer over themselves. `test_white_is_what_the_driver_itself_calls_white` compares a white frame with the driver's own `Clear()`, and `test_every_ink_reaches_the_driver_as_something_different` catches an ink that gets lost. Both run for every panel, so a new entry is checked without new tests.
- **A panel's name is usually its driver's.** Yellow (C) panels share the driver of the red (B) panel, so they set `Panel.driver`; use `Panel.module` for the file. Drivers that Waveshare keeps outside its main library are listed in `ELSEWHERE` in `tools/fetch_driver.py`.
- **Three drivers are left out on purpose**: `epd4in2b_V2` and `epd4in2b_V2_old` need Waveshare's compiled library, and `epd3in97g` sends a fraction to the SPI bus in `init()`. The 10.85" and 13.3" (E) have their own `epdconfig.py`.
- **Orientation** is applied after dithering, by rotating the indexes.
- **A PiSugar battery is optional** and read in `battery.py`, straight from I2C with the registers of PiSugar's own power manager and I2C datasheet; its daemon is not needed. `smbus2` is imported only when a battery is asked for, so nobody else needs it or I2C. The slideshow notes a reading with each card in `cache/battery.json`, and `battery.rate` works out the use from the latest stretch unplugged. Reading is seen working on a PiSugar 3 (firmware 1.0.0); the PiSugar 2 code is not.
- **A PiSugar 3's button** is watched by `_rest` during the slideshow's wait (`battery.presses`, once a second, only when that board was read). One press ends the wait; two draw `status.py`'s screen, and the card returns after `Panel.cooldown`. Both are drawn by `show()`, so the cooldown holds: the status cannot be a 15-second popup, because that would be two refreshes inside the cooldown.
- **`powersave`** (PiSugar 3 only) switches the Pi off after each card: `_power_off` sets the board's time to wake at, then asks for `systemctl poweroff`. The parts that need root are in `tools/pisugar_power.py`, installed as a copy by `tools/powersave_setup.sh`: the last step of shutting down cuts the board's output (firmware 1.0.0 has no delayed cut, and a halted Pi that still has power cannot be woken), and a unit takes the time from the board's clock at start, because the Pi has no clock and the panel's cooldown is counted by it. The board's clock is kept in UTC and set whenever the Pi has the time from the internet.
- **A low battery** is `_low_battery`, asked before every card and every `CHECK` seconds in `_rest`. At the `low_battery` setting (8 percent; 0 is off), unplugged, on two readings `CONFIRM` apart, it draws `status.low` once through `show()` (`low` in `cache/state.json` remembers it, until charged) and, on a PiSugar 3 with `tools/powersave_setup.sh` run, shuts the Pi down after `battery.wake_on_charger`, which also clears the time to wake at: that repeats daily and would wake an empty battery for nothing. Other boards only get the warning. It has not been seen on the real board down to 8 percent.

## Constraints

- Refreshing too often can damage a panel. Every refresh must go through `display.show()`, which makes commands take turns and waits for `Panel.cooldown`, remembered in `cache/refreshes.json`. Do not bypass it or call `send()` directly on hardware.
- The slideshow normally runs as a systemd user service (`service.py`), so assume it is using the panel. Changing a setting restarts it. SIGTERM is handled like Ctrl+C so the panel is powered off.
- `epd.sleep()` must always run after drawing, and power must be cut on errors. `display.send()` does both. It always calls `module_exit(cleanup=True)` itself, because four drivers' `sleep()` leaves the power on.
- A loaded driver holds the panel's GPIO pins, and two programs cannot hold them at once. So `show()` imports the driver only inside its turn, and `send()` lets the pins go and forgets the module afterwards. Without that, the slideshow would keep every other command out. This has not been tried on hardware yet with the slideshow and a second command together.
- The time limit for a refresh grows with the panel, since some drivers send one byte at a time.
- A Pi that switches itself off must always leave a way back in. `_power_off` keeps it on with the charger plugged in, with someone logged in, and for `GRACE` after a person switched it on (`battery.woke_itself` tells), and never switches off unless the board confirmed the time to wake at. Do not weaken any of these. The one exception, which the owner asked for, is a low battery: `_low_battery` shuts down with someone logged in and with no time to wake at, because losing power mid-write is worse. Its way back in is the charger (it never shuts down while plugged in, and the board is asked to switch on when it is plugged in) and `GRACE` still holds.
- `update.sh` is how a Pi gets a new version, and owners run nothing else. It does `git pull --ff-only` and hands over to the version it just fetched (`--fetched`), so a step added to it runs in the same update. Whatever a new version needs on Pis that are already set up (a package, a file copied elsewhere such as powersave's) belongs in `setup.sh` or there. After a problem it still restarts the slideshow, because the new files are in place already. It has not been run on a real Pi yet; `test_update_fetches_then_lets_the_new_version_finish_and_restart` runs it against a made-up project.
- `setup.sh` must never start drawing with a guessed panel. Driving a panel as another model is the likeliest way for a newcomer to get a bad result.
- Images are fetched one at a time, as they are shown or by `download`, which is paced (one a second) and limited to the `keep` setting, 1000 unless an owner raises it on their own Pi, as a number of cards or a size (`"24GB"`). `catalog._trim` deletes the oldest beyond it and always leaves `FREE` (1 GB) of the disk, even with `keep` at all; it counts from a note in `cache/images.json` and looks at every file only when a limit seems reached. Keep that default and the pace, and do not add a faster or automatic way to copy a whole catalogue: it is copyrighted art on free services.
- `web.offline` stops all network use. Without it, a lost connection raises `Unreachable` and the slideshow falls back to saved cards.
- Many Pis now run this, so mistakes multiply on the free services. `web.download` takes only `https://` addresses; a list that cannot be renewed is asked for again after an hour, not for every card; a service that changes its answers is a `CatalogError`, not a crash that systemd repeats every minute; and the slideshow waits longer after each card that fails in a row.
- Card images are copyrighted: they stay in `cache/`, which git ignores. Tests and previews use the made-up card in `sample.py`.
- The `eink_cards` command is `bin/eink_cards`, linked into `~/.local/bin` by `setup.sh`. The project is not pip-installed.
- `spidev`, `gpiozero` and `lgpio` come from apt, so the venv uses `--system-site-packages`.
- `vendor/` is downloaded from a pinned Waveshare commit. Change `COMMIT` in `tools/fetch_driver.py` rather than editing files there.
- Pillow does the per-pixel work in C. `atkinson` is pure Python and takes about 2.5 s on the Pi, against 0.3 s for `floyd`.
