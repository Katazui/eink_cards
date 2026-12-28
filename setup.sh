#!/bin/bash
# Prepare a Raspberry Pi for this project. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

sudo apt-get update
sudo apt-get install -y git python3-venv python3-spidev python3-gpiozero python3-lgpio
sudo raspi-config nonint do_spi 0

# spidev, gpiozero and lgpio come from apt, so the venv must see system packages.
[ -d .venv ] || python3 -m venv --system-site-packages .venv
# Run pip as a module so it still works if the folder is renamed.
.venv/bin/python -m pip install --quiet 'pillow>=11' pytest

# Make the eink_cards command available everywhere.
mkdir -p ~/.local/bin
ln -sfn "$PWD/bin/eink_cards" ~/.local/bin/eink_cards

panel=$(.venv/bin/python -c 'import tomllib; print(tomllib.load(open("deck.toml", "rb"))["panel"])')
.venv/bin/python tools/fetch_driver.py "$panel"
.venv/bin/python tools/doctor.py

# Start the slideshow with the Pi, unless that was set up (or turned off) before.
sudo loginctl enable-linger "$USER"
[ -e ~/.config/systemd/user/eink_cards.service ] || bin/eink_cards autostart on
