"""Starts the slideshow with the Pi, as a systemd service of the current user."""

import getpass
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "eink_cards.service"
# Put there by tools/powersave_setup.sh: it cuts a PiSugar's power once the Pi has shut down.
HOOK = Path("/usr/lib/systemd/system-shutdown/eink_cards")
POWER_OFF = ("/usr/bin/systemctl", "poweroff")
UNIT = Path.home() / ".config" / "systemd" / "user" / NAME
HERE = str(ROOT).replace("%", "%%")  # systemd reads % as the start of a code
TEXT = f"""[Unit]
Description=Trading card slideshow on the e-ink panel
StartLimitIntervalSec=0

[Service]
WorkingDirectory={HERE}
Environment=PYTHONUNBUFFERED=1
ExecStart="{HERE}/bin/eink_cards" slideshow
SuccessExitStatus=130
Restart=on-failure
RestartSec=60

[Install]
WantedBy=default.target
"""


class ServiceError(Exception):
    """The slideshow service could not be changed."""


def _run(*command: str) -> tuple[bool, str]:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def _systemctl(*words: str) -> tuple[bool, str]:
    return _run("systemctl", "--user", *words)


def _must(*words: str) -> None:
    worked, output = _systemctl(*words)
    if not worked:
        raise ServiceError(f"could not change the slideshow service: {output}")


def running() -> bool:
    return _systemctl("is-active", NAME)[0]


def enabled() -> bool:
    return _systemctl("is-enabled", NAME)[0]


def starts_without_login() -> bool:
    """Whether the Pi runs this user's services before anyone logs in."""
    user = getpass.getuser()
    if _run("loginctl", "show-user", user, "-p", "Linger")[1] == "Linger=yes":
        return True
    return _run("loginctl", "--no-ask-password", "enable-linger", user)[0]


def turn_on() -> None:
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    UNIT.write_text(TEXT)
    _must("daemon-reload")
    _must("enable", NAME)
    _must("restart", NAME)


def turn_off() -> None:
    # The file stays, so setup.sh can tell that this was a choice.
    if UNIT.exists():
        _must("disable", "--now", NAME)


def apply_changes() -> bool:
    """Restart a running slideshow so it uses the new settings."""
    return running() and _systemctl("restart", NAME)[0]


def can_power_off() -> bool:
    """Whether tools/powersave_setup.sh has been run, so this user may switch the Pi off."""
    return HOOK.exists() and _run("sudo", "-n", "-l", *POWER_OFF)[0]


def power_off() -> bool:
    return _run("sudo", "-n", *POWER_OFF)[0]


def logged_in() -> bool:
    """Whether anyone is logged in, who would be cut off."""
    return bool(_run("who")[1])


def clock_is_right() -> bool:
    """Whether the Pi has had the time from the internet since it started."""
    return _run("timedatectl", "show", "-p", "NTPSynchronized", "--value")[1] == "yes"
