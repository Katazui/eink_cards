#!/bin/bash
# Prepare a Raspberry Pi for this project. Safe to run again.
#
#     ./setup.sh              # asks which panel is connected, the first time
#     ./setup.sh epd7in3e     # or say so here
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "Error: $*" >&2; exit 1; }

# Stop early, with a reason, on anything this was not written for.
command -v apt-get >/dev/null && command -v raspi-config >/dev/null ||
    fail "this needs Raspberry Pi OS. On another computer you can still make previews; see README.md."
[ "$(id -u)" != 0 ] ||
    fail "run this as yourself, without sudo. It asks for your password when it needs to."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
    fail "this needs Python 3.11 or newer, which comes with Raspberry Pi OS 12 (Bookworm) and later."

sudo apt-get update
# setuptools is for one of Waveshare's drivers, which imports a module newer Pythons lack.
# smbus2 reads a PiSugar battery, for those who fit one.
sudo apt-get install -y git python3-venv python3-spidev python3-gpiozero python3-lgpio \
    python3-setuptools python3-smbus2
# A few of Waveshare's drivers also import RPi.GPIO. Leave it alone if it is there.
python3 -c 'import RPi.GPIO' 2>/dev/null || sudo apt-get install -y python3-rpi-lgpio ||
    echo "RPi.GPIO could not be installed. tools/doctor.py will say if your panel needs it."
sudo raspi-config nonint do_spi 0

# spidev, gpiozero and lgpio come from apt, so the venv must see system packages.
[ -d .venv ] || python3 -m venv --system-site-packages .venv
# Run pip as a module so it still works if the folder is renamed.
.venv/bin/python -m pip install --quiet 'pillow>=11' pytest

# Make the eink_cards command available everywhere.
mkdir -p ~/.local/bin
ln -sfn "$PWD/bin/eink_cards" ~/.local/bin/eink_cards

# The first time, find out which panel is connected. Never guess: a panel driven
# as another model shows rubbish at best.
if [ ! -e deck.toml ]; then
    panel=${1:-}
    check='import sys; from eink_cards.panels import get_panel; get_panel(sys.argv[1])'
    until [ -n "$panel" ] && problem=$(.venv/bin/python -c "$check" "$panel" 2>&1); do
        [ -z "$panel" ] || echo "${problem##*ValueError: }"
        [ -t 0 ] || fail "say which panel is connected, such as: ./setup.sh epd3in7"
        echo
        .venv/bin/python -c 'from eink_cards.panels import PANELS
for panel in PANELS.values():
    print(f"  {panel.name:16} {panel.title}")'
        echo
        echo "Which of these is your panel? The model and version are printed on its back."
        read -r -p "Its name, such as epd3in7: " panel
    done
    bin/eink_cards settings panel "$panel"  # also makes deck.toml, from deck.example.toml
fi

panel=$(.venv/bin/python -c 'import tomllib; print(tomllib.load(open("deck.toml", "rb"))["panel"])')
.venv/bin/python tools/fetch_driver.py "$panel"
.venv/bin/python tools/doctor.py

# Start the slideshow with the Pi, unless that was set up (or turned off) before.
sudo loginctl enable-linger "$(id -un)"
[ -e ~/.config/systemd/user/eink_cards.service ] || bin/eink_cards autostart on

echo
echo "Ready. The first card appears within a minute, and a new one every few minutes."
command -v eink_cards >/dev/null ||
    echo "To use the eink_cards command, log out and in again (or run: source ~/.profile)."
