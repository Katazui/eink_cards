# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Shows trading cards on an e-ink panel. The target is a Raspberry Pi 3A+ (512 MB RAM, Debian 13, Python 3.13) with a Waveshare 3.7" 4-gray panel. Pokemon and One Piece are shown by default; Magic and Yu-Gi-Oh are supported but hidden (`SHOWN` in `games/__init__.py`). New games and panels should each need only one new entry.

## Commands

```bash
./setup.sh                                          # packages, SPI, venv, driver (uses sudo)
.venv/bin/python -m pytest -q                       # all tests; no panel or network needed
.venv/bin/python -m pytest -q -k red_panel_layers   # one test
.venv/bin/python tools/doctor.py                    # is this Pi ready?
.venv/bin/python tools/preview_panels.py            # test card on every panel, into out/
eink_cards show sample --out out/x.png   # offline preview
.venv/bin/python tools/fetch_driver.py epd7in3e     # get another panel's driver
```

Driver tests are skipped for panels whose driver has not been fetched. After changing `display.py` or `panels.py`, fetch all of them first.

## How a card reaches the panel

`deck.py` (entries) → `catalog.py` → `games/*.py` (one per game, using `web.py` to download and cache) → `render.py` (layout, contrast) → `dither.py` (ink indexes) → `Frame` → `display.py` (Waveshare driver) or `--out` (PNG).

- **Entries** look like `onepiece:OP01-001`, `onepiece:set:OP-01`, `onepiece:all` or `all`. Without a game, Pokemon is meant. Only `catalog.py` parses them; a `Game` sees plain ids.
- **`games` in `deck.toml`** filters what `next` and `slideshow` show (`deck.only`). `search`, `sets`, `show` and `slideshow --cards` ignore it.
- **Names typed by people** become entries in `pick.py`, which asks when several cards match. Everything after it works with entries only.
- **`deck.toml` is edited by commands and by hand.** `deck.py` changes single lines and saves only if the result parses to exactly the intended data, so comments survive. Never rewrite the file whole; it holds the owner's own choices.
- **Adding a game** means a `Game` subclass listed in `games/__init__.py`. `set_ids` and `all_ids` must leave out cards without images.
- **Kinds** (types of card) filter sets and whole games, never cards listed one by one. Every `Game` lists its `kinds`; the owner's choice is `<game>_kinds` in `deck.toml`.
- **Magic** has too many cards to list with their kinds, so `all_ids` returns names (`name=Lightning+Bolt`) and the kind is checked after lookup (`kind_unknown`, `catalog.is_wanted`). Scryfall allows two lookups a second and forbids altering images, hence `PAUSE` and `unaltered`.
- **Yu-Gi-Oh** lists are read in pages because the full 21 MB does not fit comfortably in the Pi's memory.
- **One Piece** answers everything from full lists downloaded weekly, because its server is paid for by one person. Its `card_image_id` repeats for different artwork, so ids come from image file names.
- **The look** (fit, background, dither, orientation) is resolved in `settings.py`, which also lists and checks every setting: command line, then `deck.toml`, then `Panel.look`. New hardware recommendations belong in `Panel.look`, not in code elsewhere.
- **Ink indexes are the common format.** `dither()` returns indexes into `panel.inks`. Each `Ink` has two colours: `seen` (how it looks; dithering and previews use it) and `code` (what the driver needs). Mixing them up gives wrong colours only on the real panel. `seen` values are estimates, not measurements.
- **Images go to the driver already dithered**, in native size and in exact `code` colours. Waveshare's colour drivers quantize again, which is harmless only because the colours match exactly.
- **Waveshare's drivers have inconsistent interfaces.** `Panel.protocol` picks the function in `display.py` that knows the calling style. Check a new driver's `init`, `display` and palette first.
- **Orientation** is applied after dithering, by rotating the indexes.

## Constraints

- Refreshing too often can damage a panel. Every refresh must go through `display.show()`, which makes commands take turns and waits for `Panel.cooldown`, remembered in `cache/refreshes.json`. Do not bypass it or call `send()` directly on hardware.
- The slideshow normally runs as a systemd user service (`service.py`), so assume it is using the panel. Changing a setting restarts it. SIGTERM is handled like Ctrl+C so the panel is powered off.
- `epd.sleep()` must always run after drawing, and power must be cut on errors. `display.send()` does both.
- Images are fetched one at a time, as they are shown or by `download`, which is paced and limited to `MAX_IMAGES`. Do not add a way to copy a whole catalogue: it is copyrighted art on free services.
- `web.offline` stops all network use. Without it, a lost connection raises `Unreachable` and the slideshow falls back to saved cards.
- Card images are copyrighted: they stay in `cache/`, which git ignores. Tests and previews use the made-up card in `sample.py`.
- The `eink_cards` command is `bin/eink_cards`, linked into `~/.local/bin` by `setup.sh`. The project is not pip-installed.
- `spidev`, `gpiozero` and `lgpio` come from apt, so the venv uses `--system-site-packages`.
- `vendor/` is downloaded from a pinned Waveshare commit. Change `COMMIT` in `tools/fetch_driver.py` rather than editing files there.
- Pillow does the per-pixel work in C. `atkinson` is pure Python and takes about 2.5 s on the Pi, against 0.3 s for `floyd`.
