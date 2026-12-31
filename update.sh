#!/bin/bash
# Bring this Pi up to date with the project, and start the slideshow again with it.
#
#     ./update.sh
#
# Your deck.toml and your saved cards stay as they are. It asks for your password,
# because it runs setup.sh for anything new that the update needs.
set -euo pipefail
cd "$(dirname "$0")"

fail() { echo "Error: $*" >&2; exit 1; }

[ "$(id -u)" != 0 ] ||
    fail "run this as yourself, without sudo. It asks for your password when it needs to."

if [ "${1:-}" != --fetched ]; then
    git rev-parse --git-dir >/dev/null 2>&1 ||
        fail "this folder was not made with git clone, so it cannot fetch updates. Clone the project
into a new folder and copy your deck.toml (and the cache folder, for saved cards) into it."
    before=$(git rev-parse HEAD)
    git pull --ff-only ||
        fail "the update could not be fetched; git's own reason is above, and nothing was changed.
Without a connection, try again later. If files of the project were changed on this Pi,
see which with: git status   and put them aside with: git stash   then run this again."
    # The rest is done by the version just fetched, which knows what it needs.
    exec ./update.sh --fetched "$before"
fi
before=${2:-}

echo
if [ -z "$before" ] || [ "$before" = "$(git rev-parse HEAD)" ]; then
    echo "There is no newer version. Making sure this Pi runs the one it has."
else
    echo "New in this version:"
    git log --format='  %s' "$before..HEAD" | head -n 20
fi
echo

# From here on a problem is told and the rest still done: the new files are in
# place, so the slideshow should run them rather than be left as it was.
problems=0
./setup.sh || { problems=1; echo "setup.sh did not finish; what it said is above." >&2; }

# Powersave keeps its own copy of one file, owned by root. Renew it if it changed.
hook=${EINK_CARDS_HOOK:-/usr/lib/systemd/system-shutdown/eink_cards}  # elsewhere only in tests
if [ -e "$hook" ] && ! cmp -s tools/pisugar_power.py "$hook"; then
    echo
    echo "Renewing the part that switches the Pi off between cards."
    tools/powersave_setup.sh || {
        problems=1
        echo "That did not work. With the battery fitted, run: tools/powersave_setup.sh" >&2
    }
fi

echo
if systemctl --user is-enabled --quiet eink_cards.service 2>/dev/null; then
    # Also writes the service's own file again, in case the update changed it.
    if bin/eink_cards autostart on; then
        echo "It draws its next card as soon as the panel has rested."
    else
        problems=1
    fi
else
    echo "The slideshow does not start with the Pi here, so it was not started."
    echo "If one is running, stop it with Ctrl+C and start it again to use the new version."
fi

echo
[ "$problems" = 0 ] || fail "updated, but with the problems above. Run ./update.sh again once they are fixed."
echo "Up to date."
