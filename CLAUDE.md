# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Shows Pokemon cards on an e-ink panel. The target is a Raspberry Pi 3A+ (512 MB RAM, Debian 13, Python 3.13) with a Waveshare 3.7" 4-gray panel, but any size or colour of panel should work by adding an entry to `panels.py`.

## Commands

```bash
./setup.sh                                          # packages, SPI, venv, driver (uses sudo)
.venv/bin/python -m pytest -q                       # all tests; no panel or network needed
.venv/bin/python -m pytest -q -k red_panel_layers   # one test
.venv/bin/python tools/doctor.py                    # is this Pi ready?
.venv/bin/python tools/preview_panels.py            # test card on every panel, into out/
.venv/bin/python -m pokemon_card show sample --out out/x.png   # offline preview
.venv/bin/python tools/fetch_driver.py epd7in3e     # get another panel's driver
```

Driver tests are skipped for panels whose driver has not been fetched. After changing `display.py` or `panels.py`, fetch all of them first.

## How a card reaches the panel

`catalog.py` (TCGdex, cached in `cache/`) → `render.py` (layout, contrast) → `dither.py` (ink indexes) → `Frame` → `display.py` (Waveshare driver) or `--out` (PNG).

- **Ink indexes are the common format.** `dither()` returns indexes into `panel.inks`. Each `Ink` has two colours: `seen` (how it looks; dithering and previews use it) and `code` (what the driver needs). Mixing them up gives wrong colours only on the real panel. `seen` values are estimates, not measurements.
- **Images go to the driver already dithered**, in native size and in exact `code` colours. Waveshare's colour drivers quantize again, which is harmless only because the colours match exactly.
- **Waveshare's drivers have inconsistent interfaces.** `Panel.protocol` picks the function in `display.py` that knows the calling style. A new panel usually needs only a `PANELS` entry; check the driver's `init`, `display` and palette first.
- **Deck entries** can be card ids, `set:ID` or `all`; `deck.py` expands them. Id lists are cached for a week. Images are fetched one at a time as they are shown, not in bulk, to go easy on TCGdex.
- **Orientation** is applied after dithering, by rotating the indexes.

## Constraints

- `epd.sleep()` must always run after drawing, and power must be cut on errors; a panel left powered can be damaged. `display.send()` does both.
- Do not refresh more often than every 3 minutes (Waveshare's advice; enforced in `slideshow`).
- `spidev`, `gpiozero` and `lgpio` come from apt, so the venv uses `--system-site-packages`.
- Card images are copyrighted: they stay in `cache/`, which git ignores. Tests and previews use the made-up card in `sample.py`.
- `vendor/` is downloaded from a pinned Waveshare commit. Change `COMMIT` in `tools/fetch_driver.py` rather than editing files there.
- Pillow does the per-pixel work in C. `atkinson` is pure Python and takes about 2.5 s on the Pi, against 0.3 s for `floyd`.
