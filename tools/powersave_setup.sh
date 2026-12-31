#!/bin/bash
# Lets the Pi switch itself off between cards, with a PiSugar 3 battery. Run it
# once; safe to run again. Then: eink_cards powersave on
#
# It adds three things that need your password:
#   - you may switch the Pi off without typing a password (and nothing else)
#   - when the Pi has shut down, the PiSugar's power is cut, so its clock can wake it
#   - when the Pi starts, it takes the time from the PiSugar's clock, or works it out
#     from how long that clock says the Pi was off
# Undo it all with: tools/powersave_setup.sh remove
set -euo pipefail
cd "$(dirname "$0")/.."

fail() { echo "Error: $*" >&2; exit 1; }
[ "$(id -u)" != 0 ] || fail "run this as yourself, without sudo. It asks for your password."

rule=/etc/sudoers.d/eink_cards
hook=/usr/lib/systemd/system-shutdown/eink_cards
unit=/etc/systemd/system/eink_cards-clock.service
# Where powersave notes both clocks before switching off; % is systemd's own sign.
note=$(pwd)/cache/wake.json
note=${note//%/%%}

if [ "${1:-}" = remove ]; then
    bin/eink_cards powersave off || true
    sudo systemctl disable --now eink_cards-clock.service 2>/dev/null || true
    sudo rm -f "$rule" "$hook" "$unit"
    sudo systemctl daemon-reload
    echo "Removed. The Pi no longer switches itself off."
    exit
fi

bin/eink_cards battery | grep -q "PiSugar 3" ||
    fail "this needs a PiSugar 3, the one that can switch the Pi back on. See: eink_cards battery"
sudo apt-get install -y python3-smbus2

# Checked before it is put in place: a mistake in this folder can lock sudo.
line=$(mktemp)
echo "$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff" > "$line"
sudo visudo -cf "$line" >/dev/null || fail "the rule for switching off was not accepted"
sudo install -m 0440 -o root -g root "$line" "$rule"
rm -f "$line"

# A copy, owned by root: root must not run a file that others can change.
sudo install -D -m 0755 -o root -g root tools/pisugar_power.py "$hook"
sudo tee "$unit" >/dev/null <<UNIT
[Unit]
Description=Take the time from the PiSugar's clock
Before=systemd-user-sessions.service

[Service]
Type=oneshot
ExecStart=$hook clock "$note"
TimeoutStartSec=30

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable eink_cards-clock.service

echo
echo "Ready. Turn it on with: eink_cards powersave on"
