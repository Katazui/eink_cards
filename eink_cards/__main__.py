"""Command line: eink_cards --help"""

import argparse
import fcntl
import json
import random
import signal
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from PIL import Image

from . import battery, catalog, deck, pick, sample, service, settings, status, web
from .battery import BatteryError
from .display import DisplayError, has_driver, show
from .games import GAMES
from .panels import CHOICES, PANELS, get_panel
from .render import Frame, canvas_size, render, to_frame
from .service import ServiceError
from .web import CatalogError

EXAMPLES = """examples:
  eink_cards show charizard          show a card by name
  eink_cards next                    show the next card
  eink_cards again                   redraw the current card
  eink_cards slideshow               keep changing cards
  eink_cards autostart on            start the slideshow with the Pi
  eink_cards restart                 start that slideshow again, after an update

  eink_cards cards                   see your list
  eink_cards add luffy               add a card by name
  eink_cards add onepiece            add every One Piece card
  eink_cards remove 3                remove card number 3 from your list

  eink_cards download 200            save 200 more cards for later
  eink_cards offline on              use only saved cards
  eink_cards delete                  see how many cards are saved, by game
  eink_cards delete onepiece         delete the saved One Piece cards
  eink_cards delete all              delete every saved card

  eink_cards clear                   blank the panel before storing it
  eink_cards clear --times 5         fade an old picture that will not go away

  eink_cards status                  battery, Wi-Fi and settings, on the panel
  eink_cards battery                 how full the battery is, with a PiSugar fitted
  eink_cards powersave on            on a battery, switch the Pi off between cards
  eink_cards settings low_battery 8  shut down safely with 8% of the battery left

  eink_cards settings                see every setting
  eink_cards settings fit whole      change one
  eink_cards settings night 9pm-9am  change cards less often at night
  eink_cards settings night_minutes 30
  eink_cards flip off                turn cards the other way up
  eink_cards shuffle off             show cards in order
  eink_cards settings source list    only show your list
  eink_cards games onepiece          only show One Piece
  eink_cards kinds                   types of card shown, such as characters or items
  eink_cards kinds pokemon all       show every type of Pokemon card

Use "eink_cards COMMAND --help" for a command's options.
"""
SWITCHES = {"shuffle": "random order", "flip": "turn cards upside down",
            "caption": "show the name, set and rarity",
            "offline": "show only cards saved on this Pi",
            "powersave": "on a battery, switch the Pi off between cards"}
STATE = "state.json"
ROUND = "round.json"  # the shuffled round being shown, written only when it changes
MANY = 1000  # more new cards than this at once is a new choice, not a new set
SPREAD = 4  # new cards are mixed into this many times their number of the cards to come
AGAIN = 3  # times a card that could not be fetched is asked for again before moving on
# What powersave notes before switching off: when the Pi is to wake, and the time on
# the Pi's clock and the board's. tools/pisugar_power.py reads it too, as root.
WAKE = "wake.json"
GRACE = 600  # seconds the Pi stays on after a person switched it on, to log in
# Seconds between the two low readings it takes to act on the battery. The board's
# percent dips while the Pi works hard, so this outlasts drawing a card.
CONFIRM = 20
CHECK = 60  # seconds between looks at the battery while waiting for the next card
SHUTTING = 300  # seconds to keep out of the way while the Pi shuts down
MAX_CLEARS = 10  # more white refreshes than this fade nothing further


def _state() -> dict:
    try:
        return json.loads((web.CACHE / STATE).read_text())
    except (OSError, ValueError):
        return {}


def _remember(state: dict) -> None:
    web.save(web.CACHE / STATE, json.dumps(state).encode())


def _order(cards: list[str], seed: int, balance: bool) -> list[str]:
    """One shuffled round. The same seed always gives the same order.

    Balanced, the games take turns. The round lasts until the largest game is
    done, so smaller games are shuffled again and repeat meanwhile.
    """
    mix = random.Random(seed)
    groups: dict[str, list[str]] = {}
    for card in cards:
        groups.setdefault(card.partition(":")[0] if balance else "", []).append(card)
    names = mix.sample(list(groups), len(groups))
    longest = max(map(len, groups.values()))
    columns = []
    for name in names:
        column: list[str] = []
        while len(column) < longest:
            column += mix.sample(groups[name], len(groups[name]))
        columns.append(column[:longest])
    return [card for turn in zip(*columns) for card in turn]


def _shuffled(cards: list[str], last: str | None, balance: bool = False) -> tuple[int, list[str]]:
    """A random order that does not begin with the card shown last, and its seed."""
    while True:
        seed = random.randrange(2**32)
        order = _order(cards, seed, balance)
        if len(cards) == 1 or order[0] != last:
            return seed, order


def _balanced(args, config: dict) -> bool:
    """Games take turns only among whole games, not in a list someone chose."""
    chosen = getattr(args, "cards", None) or (args.source or config["source"]) == "list"
    return config["balance"] and not chosen


def _lasting(args, config: dict) -> bool:
    """Whether these are the usual cards, whose place is kept between starts.

    A game, a list or cards asked for just this once must not disturb it.
    """
    return (not getattr(args, "cards", None) and not args.game
            and args.source in (None, config["source"]) and args.offline == config["offline"])


def _round(cards: list[str], balance: bool, state: dict) -> tuple[list[str], int]:
    """The round to show from, and the place in it of the next card.

    Cards that came out since the round began are mixed into the next stretch of it:
    about one card in SPREAD is new until all were shown. So a new set starts turning
    up at once and is seen within days, where a round can take months, yet without
    hundreds of its cards in a row and without starting the round again.
    """
    path = web.CACHE / ROUND
    try:
        kept = json.loads(path.read_text())
        known, order = kept["cards"], kept["order"]
        same = kept["balance"] == balance and len(order) == state["round"]
    except (OSError, ValueError, KeyError, TypeError):
        known, order, same = [], [], False
    step = state.get("step", -1) + 1
    if same and known != cards:
        new, now = set(cards) - set(known), set(cards)
        games = {ref.partition(":")[0] for ref in known}
        # Another game, or a kind of card, was switched on: shuffle everything afresh.
        same = len(new) <= MANY and all(ref.partition(":")[0] in games for ref in new)
        left = [ref for ref in order[step:] if ref in now]
        same = same and bool(left)  # at the end of a round, the next one has them anyway
        if same:
            added, old = iter(random.sample(sorted(new), len(new))), iter(left)
            places = [True] * len(new) + [False] * min(len(left), len(new) * (SPREAD - 1))
            random.shuffle(places)
            order, step = [next(added if place else old) for place in places] + list(old), 0
            if new:
                print(f"{len(new)} new card{'s' * (len(new) != 1)}, mixed into the next "
                      f"{len(places)}", flush=True)
            web.save(path, json.dumps({"balance": balance, "cards": cards, "order": order}).encode())
    if not same or step >= len(order):  # a new round, or other choices
        order, step = _shuffled(cards, state.get("last"), balance)[1], 0
        web.save(path, json.dumps({"balance": balance, "cards": cards, "order": order}).encode())
    return order, step


def _put_back(shuffle: bool) -> None:
    """Keep the last card for the next turn, because it could not be fetched.

    Without a connection no card is lost from the round that way. After AGAIN
    tries the round moves on, so one card whose service keeps failing cannot
    hold up all the others.
    """
    state = _state()
    place = "step" if shuffle else "position"
    card, tries = state.get("held") or (None, 0)
    tries = tries + 1 if card == state.get("last") else 1
    if tries > AGAIN or state.get(place, -1) < 0:
        state.pop("held", None)
    else:
        state |= {place: state[place] - 1, "held": [state.get("last"), tries]}
    _remember(state)


def _next_card(cards: list[str], shuffle: bool = False, balance: bool = False) -> str:
    """The card after the last one shown, remembered between runs.

    Shuffled, every card comes up before a new round begins, and the round is kept
    in cache/round.json so that it goes on after the Pi was off.
    """
    state = _state()
    if shuffle:
        order, step = _round(cards, balance, state)
        state |= {"step": step, "round": len(order)}
        card = order[step]
    else:
        state["position"] = (state.get("position", -1) + 1) % len(cards)
        card = cards[state["position"]]
    if (state.get("held") or [card])[0] != card:
        del state["held"]  # the round has moved on from the card that was put back
    state["last"] = card
    _remember(state)
    return card


def _look(args, config: dict):
    chosen = {key: getattr(args, key) for key in CHOICES}
    return settings.look_for(get_panel(args.panel), config, chosen, args.caption)


def _output(frame: Frame, out: str | None) -> None:
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        frame.preview().save(out)
        print(f"Saved {out}")
    else:
        show(frame)


def _draw(image: Image.Image, lines: list[str], args, config: dict,
          unaltered: bool = False) -> None:
    frame = render(image, lines if args.caption else [], get_panel(args.panel),
                   _look(args, config), args.flip, unaltered)
    _output(frame, args.out)


def _show_card(ref: str, args, config: dict) -> bool:
    """Draw a card. False if it turns out to be a kind that is not shown."""
    card = catalog.get_card(ref)
    if not catalog.is_wanted(ref, card, settings.kinds(config)):
        return False
    image = catalog.get_image(card)
    print(f"{card.name} ({card.ref})", flush=True)
    _draw(image, card.lines(), args, config, GAMES[card.game].unaltered)
    if not args.out:
        _remember(_state() | {"current": card.ref, "name": card.name})
    return True


def _games(args, config: dict) -> list[str]:
    return [args.game] if args.game else config["games"]


def _cards(args, config: dict) -> list[str]:
    """The cards `next` and `slideshow` go through."""
    cards = _selection(args, config)
    if not web.offline:
        return cards
    cards = catalog.only_saved(cards, settings.kinds(config))
    if not cards:
        raise ValueError("offline is on, but none of these cards are saved; "
                         "save some with: eink_cards download 100")
    return cards


def _selection(args, config: dict) -> list[str]:
    entries = getattr(args, "cards", None)
    if entries and not args.game:
        # Asked for by name, so show them whatever the game.
        return deck.expand(entries, settings.kinds(config))
    source = args.source or config["source"]
    entries = entries or (["all"] if source == "all" else config["cards"])
    return deck.expand(deck.only(entries, _games(args, config)), settings.kinds(config))


@contextmanager
def _only_slideshow():
    """Two slideshows would fight over the panel."""
    web.CACHE.mkdir(parents=True, exist_ok=True)
    with open(web.CACHE / "slideshow.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("a slideshow is already running; if it started with the Pi, "
                             "stop it with: eink_cards autostart off") from None
        yield


def _slideshow(args, config: dict) -> None:
    least = get_panel(args.panel).cooldown / 60
    if args.minutes < least:
        raise ValueError(f"--minutes must be at least {least:g} to protect the panel")
    cards = _cards(args, config)
    ref, failed = None, 0
    # Asked now, because the next time to wake at replaces this one.
    planned = config["powersave"] and not args.out and _can_powersave() and _woke_itself()
    spare: list[str] = []  # saved cards still to come while there is no connection
    lasting = _lasting(args, config)
    while True:
        if lasting:  # one card, from the round that is kept between starts
            turn = [_next_card(cards, args.shuffle, _balanced(args, config))]
        else:  # shuffle again for every round
            turn = (_shuffled(cards, ref, _balanced(args, config))[1] if args.shuffle else cards)
        for ref in turn:
            try:
                # Before the card, so a warning takes its place and costs one refresh.
                if not (_low_battery(args, config, planned) or _show_card(ref, args, config)):
                    continue
            except web.Unreachable as error:
                # Every card asks the network first, so the show is back to normal
                # with the first card after the connection returns.
                print(f"No connection for {ref}: {error}", file=sys.stderr)
                if lasting:
                    _put_back(args.shuffle)
                if not _show_saved(cards, spare, args, config):
                    time.sleep(30)
                    continue
            except CatalogError as error:
                # One missing card should not end the show. When card after card
                # fails, wait longer each time: the service may be asking us to stop.
                print(f"Skipped {ref}: {error}", file=sys.stderr)
                time.sleep(min(args.minutes * 60, 10 * 2 ** min(failed, 10)))
                failed += 1
                continue
            failed = 0
            wait = _wait(args.minutes, config)
            reading = battery.note()  # None without a battery
            if config["powersave"] and reading and not args.out:
                _power_off(reading, wait, planned)
            _rest(wait, reading, ref, args, config, planned)  # cut short if the Pi is switching off
        if lasting:
            try:
                cards = _cards(args, config)  # the lists look for new cards once a week
            except CatalogError as error:
                print(f"Using the card list from before: {error}", file=sys.stderr)


def _low_battery(args, config: dict, planned: bool = False) -> bool:
    """Act on a battery that is nearly empty. True if the warning was drawn just now,
    which then stands in for a card.

    A Pi that loses power while writing can damage its memory card, so at the
    `low_battery` setting it shuts down properly instead: on a PiSugar 3, once
    tools/powersave_setup.sh has been run. Otherwise it can only warn. The way back
    in is the charger, which switches it on and keeps it on, so being logged in does
    not hold this off. Only GRACE does, so a person who switched it on can still get
    in to change the setting.
    """
    level = config["low_battery"]
    if not level or args.out:
        return False
    reading, state = _reading(), _state()
    if not reading or reading.plugged or reading.percent > level:
        if state.get("low") and reading and (reading.plugged
                                             or reading.percent > level + battery.SLACK):
            _remember(state | {"low": False})
        return False
    time.sleep(CONFIRM)  # one odd answer from the board must not switch the Pi off
    reading = _reading()
    if not reading or reading.plugged or reading.percent > level:
        return False
    can = reading.model == battery.WAKES and service.can_power_off()
    drawn = False
    if not state.get("low"):  # drawn once, not at every look or every start
        print(f"Battery low, {reading.percent:.0f}% left: showing the warning", flush=True)
        panel = get_panel(args.panel)
        picture = status.low(reading, canvas_size(panel, _look(args, config).orientation), can)
        try:
            show(to_frame(picture, panel, "none", args.flip))
            _remember(_state() | {"low": True})
            drawn = True
        except DisplayError as error:  # the shutdown matters more than the picture
            print(f"Could not draw the warning: {error}", file=sys.stderr)
        if not can:
            print("Staying on, and the Pi will lose power when the battery is empty. With a "
                  "PiSugar 3,\nit can shut down safely after: tools/powersave_setup.sh",
                  file=sys.stderr)
    if not can or not (planned or time.monotonic() > GRACE):
        return drawn
    if not _unplugged():
        return drawn
    _forget_wake()  # or a slow shutdown would set the time to wake at again
    try:
        battery.wake_on_charger()
    except BatteryError as error:
        # Still better off than losing power; the PiSugar's button switches it on too.
        print(f"{error}; press its button after plugging in", file=sys.stderr)
    print(f"Battery low, {reading.percent:.0f}% left: shutting down until the charger is "
          "plugged in", flush=True)
    if service.power_off():
        time.sleep(SHUTTING)  # the system stops us on its way down
    else:
        print("Staying on: the Pi could not be switched off. Run tools/powersave_setup.sh",
              file=sys.stderr)
    return drawn


def _reading():
    """The battery now, without noting it. None without a battery."""
    try:
        return battery.read()
    except BatteryError:
        return None


def _rest(wait: float, reading, ref: str, args, config: dict, planned: bool = False) -> None:
    """Wait for the next card, watching a PiSugar 3's button.

    One press ends the wait. Two show the status; the card comes back once the panel
    has rested, unless the next card is due first. Everything is drawn through
    show(), so the panel always gets its rest.
    """
    if not reading or reading.model != battery.WAKES:
        time.sleep(wait)
        return
    back, status_up = 0, False  # seconds until the card returns
    time.sleep(wait % 1)
    for second in range(1, int(wait) + 1):
        time.sleep(1)
        if second % CHECK == 0 and _low_battery(args, config, planned):
            back, status_up = 0, False  # the warning stays until the next card
        presses = battery.presses()
        if presses == 1:
            print("Button pressed: on to the next card", flush=True)
            return
        if presses == 2 and not status_up:  # asking again would only redraw it
            print("Button pressed twice: showing the status", flush=True)
            _status(args, config)
            back, status_up = get_panel(args.panel).cooldown, True
        elif back:
            back -= 1
            if not back:
                status_up = False
                try:
                    _show_card(ref, args, config)
                except CatalogError as error:
                    print(f"Could not bring {ref} back: {error}", file=sys.stderr)


def _unplugged() -> bool:
    """Whether the charger stays away for long enough to switch the Pi off. One
    reading is not enough: see `battery.unplugged`."""
    try:
        if battery.unplugged():
            return True
        print("Staying on: a charger is connected", flush=True)
    except BatteryError as error:
        print(f"Staying on: {error}", file=sys.stderr)
    return False


def _can_powersave() -> bool:
    """Whether powersave, which is on, can work here. If not, say why once, at the
    start: the setting can be put in deck.toml by hand, or the battery changed, and
    a Pi that then stays on gives no other sign of it."""
    try:
        model = battery.read().model
    except BatteryError as error:
        print(f"powersave is on, but the Pi stays on between cards: {error}", file=sys.stderr)
        return False
    if model != battery.WAKES:
        print(f"powersave is on, but the Pi stays on between cards: a {model} cannot switch "
              f"it back on. That needs a {battery.WAKES}.", file=sys.stderr)
    elif not service.can_power_off():
        print("powersave is on, but the Pi stays on between cards. One step first, which "
              "asks for your password: tools/powersave_setup.sh", file=sys.stderr)
    else:
        return True
    return False


def _woke_itself() -> bool:
    """Whether the Pi is on because powersave had it woken for this card."""
    try:
        wake = json.loads((web.CACHE / WAKE).read_text())["wake"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return battery.woke_itself(time.monotonic(), wake)


def _forget_wake() -> None:
    """Take the time to wake at out of the note, where the last step of shutting down
    would find it. The two clocks stay: the Pi's is still worked out from them."""
    try:
        note = json.loads((web.CACHE / WAKE).read_text())
        if isinstance(note, dict) and note.pop("wake", None) is not None:
            web.save(web.CACHE / WAKE, json.dumps(note).encode())
    except (OSError, ValueError):
        pass


def _power_off(reading, wait: float, planned: bool) -> None:
    """Switch the Pi off until the next card is due, if that is safe.

    It stays on with the charger plugged in, while someone is logged in, and for
    the first minutes after a person switched it on, so there is always a way in.
    """
    if (reading.model != battery.WAKES or reading.plugged or service.logged_in()
            or not (planned or time.monotonic() > GRACE) or not _unplugged()):
        return
    try:
        if service.clock_is_right():
            battery.set_clock(time.gmtime())
        now = battery.wake_in(wait)
    except BatteryError as error:
        print(f"Staying on: {error}", file=sys.stderr)
        return
    try:
        # Without this the Pi still wakes; it only stays on longer, as if a person woke it.
        web.save(web.CACHE / WAKE, json.dumps(
            {"wake": now + round(wait), "board": now, "pi": time.time()}).encode())
    except OSError as error:
        print(f"Could not note the time to wake at: {error}", file=sys.stderr)
    print(f"Switching off for {wait / 60:.0f} minutes, until the next card", flush=True)
    if not service.power_off():
        print("Staying on: the Pi could not be switched off. Run tools/powersave_setup.sh",
              file=sys.stderr)


def _wait(minutes: float, config: dict) -> float:
    """Seconds until the next card: longer at night, if the owner set night hours."""
    left = settings.night_left(config)
    if left is None:
        return minutes * 60
    # The last wait of the night ends with it, so the morning starts on time.
    return min(config["night_minutes"] * 60, max(minutes * 60, left))


def _show_saved(cards: list[str], spare: list[str], args, config: dict) -> bool:
    """Show the next saved card while there is no connection. False if there is none.

    `spare` holds the saved cards still to come, so each is shown once before any
    repeats, shuffled like the slideshow itself. It is filled again when empty.
    """
    if not spare:
        saved = catalog.only_saved(cards, settings.kinds(config))
        if saved and args.shuffle:
            saved = _shuffled(saved, _state().get("current"), _balanced(args, config))[1]
        spare += saved
    while spare:
        ref = spare.pop(0)
        try:
            if _show_card(ref, args, config):
                return True
        except CatalogError as error:  # deleted since, or damaged
            print(f"Could not use the saved card {ref}: {error}", file=sys.stderr)
    return False


def _download(args, config: dict) -> None:
    """Save images ahead of time, one a second to go easy on the free services."""
    if args.count < 1 or (catalog.keep and args.count > catalog.keep):
        raise ValueError(f"choose from 1 to {catalog.keep} cards, the most that are kept; to "
                         "keep more: eink_cards settings keep 2000" if catalog.keep else
                         "choose at least 1 card")
    cards = _selection(args, config)
    order = _shuffled(cards, None, _balanced(args, config))[1] if args.shuffle else cards
    have, done, failed = set(catalog.saved()), 0, 0
    for ref in dict.fromkeys(order):
        if done == args.count or failed == 5:
            break
        if ref in have:
            continue
        try:
            card = catalog.get_card(ref)
            if card.ref in have or not catalog.is_wanted(ref, card, settings.kinds(config)):
                continue
            catalog.get_image(card)
        except CatalogError as error:
            failed += 1
            print(f"Skipped {ref}: {error}", file=sys.stderr)
            continue
        failed = 0
        done += 1
        have.add(card.ref)
        print(f"{done}/{args.count}  {card.name} ({card.ref})", flush=True)
        time.sleep(1)
    if failed == 5:
        print("Stopped after 5 problems in a row. Run it again later to continue.", file=sys.stderr)
    elif done < args.count:
        print("There are no more cards to save with these settings.")
    _saved_summary()


def _saved_summary() -> None:
    refs = catalog.saved()
    size = sum(path.stat().st_size for path in web.CACHE.glob("*/images/*"))
    most = (f"newest {catalog.keep} kept" if catalog.keep else
            f"newest {catalog.keep_bytes / 1e9:g} GB kept" if catalog.keep_bytes else "all are kept")
    print(f"{len(refs)} cards are saved on this Pi ({size / 1e6:.0f} MB, {most})")


def _delete(words: list[str], config: dict) -> None:
    """Delete saved images, or say how many there are. Lists and deck.toml stay."""
    if not words:
        files = list(catalog.saved_files().items())
        for game in GAMES.values():
            sizes = [path.stat().st_size for ref, path in files
                     if ref.startswith(f"{game.name}:")]
            print(f"{game.name:12} {len(sizes):5} cards {sum(sizes) / 1e6:5.0f} MB  {game.title}")
        print("\nDelete some with: eink_cards delete onepiece   (a game, a set such as "
              "pokemon:set:base1,\na card's name or id, or all). Your list and settings stay.")
        return
    entries = pick.several(words, list(GAMES))
    refs = list(dict.fromkeys(ref for entry in entries for ref in catalog.saved_among(entry)))
    if not refs:
        raise ValueError("none of those cards are saved on this Pi; see what is with: "
                         "eink_cards delete")
    freed = catalog.delete(refs)
    print(f"Deleted {len(refs)} saved card{'s' * (len(refs) != 1)} ({freed / 1e6:.0f} MB). "
          "They are downloaded again when they are next shown.")
    _saved_summary()
    if config["offline"] and not catalog.saved():
        print("offline is on, and now nothing is saved. Save some with: eink_cards download 100"
              "\nor go back to showing every card with: eink_cards offline off")
    elif config["offline"]:
        _apply()


def _hours(hours: float) -> str:
    return f"{hours / 24:.1f} days" if hours >= 48 else f"{hours:.1f} hours"


def _battery() -> None:
    reading = battery.note() or battery.read()  # read() says what is wrong
    print(reading)
    used = battery.rate(battery.log())
    if not used:
        print("No estimate yet of how long it lasts. The slideshow notes the battery with "
              "each card,\nand can tell after an hour or so unplugged.")
    elif reading.plugged:
        print(f"When last on battery it used about {used:.1f}% an hour, so a full charge "
              f"lasts about {_hours(100 / used)}.")
    else:
        print(f"It is using about {used:.1f}% an hour, so about "
              f"{_hours(reading.percent / used)} are left.")


def _status(args, config: dict) -> None:
    """Draw the battery, Wi-Fi and settings on the panel, and print them."""
    panel = get_panel(args.panel)
    facts = status.gather(config, _state())
    print("\n".join(facts.lines()), flush=True)
    picture = status.draw(facts, canvas_size(panel, _look(args, config).orientation))
    _output(to_frame(picture, panel, "none", args.flip), args.out)


def _clear(args, config: dict) -> None:
    """Blank the panel. Several times over fades a picture that was left on for long."""
    panel = get_panel(args.panel)
    if not 1 <= args.times <= MAX_CLEARS:
        raise ValueError(f"--times can be from 1 to {MAX_CLEARS}")
    blank = Image.new("RGB", canvas_size(panel, _look(args, config).orientation), "white")
    frame = to_frame(blank, panel, "none")
    if args.out or args.times == 1:
        _output(frame, args.out)
        return
    # A slideshow would draw a card between two of these, so it must not be running.
    with _only_slideshow():
        print(f"Clearing {args.times} times takes about "
              f"{(args.times - 1) * panel.cooldown / 60:.0f} minutes, because the panel rests "
              "between refreshes.\nCtrl+C stops it, and the panel is put to sleep either way.")
        for number in range(1, args.times + 1):
            print(f"White {number} of {args.times}", flush=True)
            show(frame)  # takes its turn, waits for the cooldown and ends in sleep
    print("Done. Start the slideshow again with: eink_cards autostart on")


def _list_sets(args, games: list[str]) -> None:
    wanted = " ".join(args.name).lower()
    for game in (GAMES[name] for name in games):
        try:
            for item in game.sets():
                if wanted in item.name.lower():
                    print(f"{game.name + ':set:' + item.id:26} {item.count:4} cards  {item.name}")
        except CatalogError as error:
            # One service being down should not hide the others.
            print(f"No {game.title} results: {error}", file=sys.stderr)


def _list_cards(config: dict) -> None:
    listed = deck.names(settings.DECK)
    for number, (entry, name) in enumerate(listed.items(), 1):
        hidden = entry != "all" and catalog.parse(entry)[0].name not in config["games"]
        print(f"{number:3}  {name or entry}  ({entry})" + ("  hidden" if hidden else ""))
    if not listed:
        print("Your list is empty. Add a card with: eink_cards add charizard")


def _apply() -> bool:
    applied = service.apply_changes()
    if applied:
        print("The running slideshow will use this from its next card.")
    return applied


def _autostart(value: str | None) -> None:
    if value == "on":
        service.turn_on()
        print("The slideshow is running, and will start whenever the Pi turns on.")
        if not service.starts_without_login():
            print("One more step, so it starts before anyone logs in:\n"
                  "  sudo loginctl enable-linger $USER")
    elif value == "off":
        service.turn_off()
        print("The slideshow is stopped, and will not start with the Pi.")
    else:
        print(f"Autostart is {'on' if service.enabled() else 'off'}; the slideshow it starts is "
              f"{'running' if service.running() else 'not running'}")


def _change(name: str, words: list[str]) -> None:
    """Change a setting if a value was given, then print it."""
    if name == "offline":
        _saved_summary()
        if words == ["on"] and not catalog.saved():
            raise ValueError("save some cards first with: eink_cards download 100")
    if name == "powersave" and words == ["on"]:
        if battery.read().model != battery.WAKES:
            raise ValueError("powersave needs a PiSugar 3, the one that can switch the Pi "
                             "back on by itself")
        if not service.can_power_off():
            raise ValueError("one step first, which asks for your password: "
                             "tools/powersave_setup.sh")
    if words:
        settings.change(name, words)
    value = {row[0]: row[1] for row in settings.table(settings.load())}[name]
    print(f"{name} is {value}" if words else f"{name} is {value} (can be: {settings.options(name)})")
    if name == "powersave" and words == ["on"]:
        print("On its battery, the Pi now switches off after each card and back on for the "
              "next.\nTo get in: plug in the charger, or press the PiSugar's button (short, "
              "then long)\nand log in within 10 minutes. It stays on while plugged in or "
              "while you are logged in.")
    elif name == "powersave" and words:
        _forget_wake()
        try:
            battery.no_wake()
        except BatteryError:
            pass  # no board to tell
    if name == "keep" and words:
        cards, size = settings.kept(settings.load()["keep"])
        room = catalog.room()
        if not cards and not size:
            print("Not advised: nothing is deleted until the Pi's disk is nearly full "
                  f"(1 GB is always left free).\nA size is safer, such as: eink_cards settings keep "
                  f"{max(1, int(room / 2e9))}GB")
        elif size > room:
            print(f"This Pi's disk has room for about {max(room, 0) / 1e9:.1f} GB of cards (1 GB is "
                  "always left free),\nso the oldest make way from there on.")
    if name == "panel" and words and not has_driver(get_panel(value)):
        print(f"Now get its driver with: .venv/bin/python tools/fetch_driver.py {value}")
    if words and not _apply() and name in (*CHOICES, "flip", "caption"):
        print("Redraw the current card with: eink_cards again")


def _panel_name(name: str) -> str:
    try:
        return get_panel(name).name
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _list_panels(words: list[str], config: dict) -> None:
    wanted = " ".join(words).lower()
    for panel in PANELS.values():
        if wanted in f"{panel.name} {panel.title}".lower():
            notes = ", ".join(note for note, true in (("yours", panel.name == config["panel"]),
                                                      ("seen working", panel.proven)) if true)
            size = f"{panel.width}x{panel.height}"
            print(f"{panel.name:16} {size:8} {panel.title}" + (f"  <- {notes}" if notes else ""))
    print("\nChoose yours with: eink_cards settings panel NAME   (the name and version are "
          "printed on the back of the panel)\nPanels not marked 'seen working' are checked "
          "against Waveshare's drivers, but not yet on the real thing.")


def _parser(config: dict) -> argparse.ArgumentParser:
    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("--panel", default=config["panel"], type=_panel_name, metavar="PANEL",
                      help="see them with: eink_cards panels")
    for key, values in CHOICES.items():
        look.add_argument(f"--{key}", choices=values, help="default: deck.toml, then the panel's")
    look.add_argument("--flip", action=argparse.BooleanOptionalAction, default=config["flip"])
    look.add_argument("--caption", action=argparse.BooleanOptionalAction,
                      default=config["caption"], help="add the name, set and rarity")
    look.add_argument("--out", metavar="PNG", help="save a preview instead of using the panel")
    mix = argparse.ArgumentParser(add_help=False)
    mix.add_argument("--shuffle", action=argparse.BooleanOptionalAction,
                     default=config["shuffle"], help="random order, without repeats")
    use = argparse.ArgumentParser(add_help=False)
    use.add_argument("--offline", action=argparse.BooleanOptionalAction,
                     default=config["offline"], help="use only cards saved on this Pi")
    source = mix.add_mutually_exclusive_group()
    source.add_argument("--all", dest="source", action="store_const", const="all",
                        help="every card of the games you show")
    source.add_argument("--list", dest="source", action="store_const", const="list",
                        help="only the cards in your list")
    game = argparse.ArgumentParser(add_help=False)
    game.add_argument("--game", choices=GAMES, help="only this game")

    parser = argparse.ArgumentParser(
        prog="eink_cards", description="Show trading cards on an e-ink display.",
        epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    one = commands.add_parser("show", parents=[look], help="show one card")
    one.add_argument("card", nargs="+",
                     help="a name such as charizard, an id, or 'sample' for the offline test card")
    commands.add_parser("next", parents=[look, mix, use, game], help="show the next card")
    commands.add_parser("again", parents=[look], help="redraw the current card")
    slides = commands.add_parser("slideshow", parents=[look, mix, use, game], help="keep changing cards")
    slides.add_argument("--minutes", type=float, default=config["minutes"])
    slides.add_argument("--cards", nargs="+", metavar="CARD",
                        help="use these instead of your list, such as onepiece:set:OP01")
    ahead = commands.add_parser("download", parents=[mix, game],
                                help="save cards now, to show without a connection")
    ahead.add_argument("count", nargs="?", type=int, default=100,
                       help="how many more cards, up to a `keep` in cards (default: 100)")
    gone = commands.add_parser("delete", help="delete saved cards from this Pi, to free space")
    gone.add_argument("what", nargs="*", metavar="WHAT",
                      help="a game, a set such as pokemon:set:base1, a card's name or id, "
                           "or all; leave out to see how many are saved")
    blank = commands.add_parser("clear", parents=[look], help="blank the panel, for storage")
    blank.add_argument("--times", type=int, default=1, metavar="N",
                       help=f"blank it N times, up to {MAX_CLEARS}, to fade a picture that "
                            "was left on for a long time; 5 takes about 12 minutes")
    find = commands.add_parser("search", parents=[game], help="find cards by name")
    find.add_argument("name", nargs="+")
    sets = commands.add_parser("sets", parents=[game], help="list sets")
    sets.add_argument("name", nargs="*", help="only sets whose name contains this")
    more = commands.add_parser("add", help="add cards to your list")
    more.add_argument("entries", nargs="+", metavar="CARD",
                      help="a name, an id, a set such as pokemon:set:base1, a game, or all")
    commands.add_parser("cards", help="see your list")
    less = commands.add_parser("remove", help="remove a card from your list")
    less.add_argument("card", nargs="+", help="its number in the list, id or name")
    kinds = commands.add_parser("kinds", help="choose types of card, such as items or characters")
    kinds.add_argument("game", nargs="?", choices=GAMES, help="leave out to see every game")
    kinds.add_argument("value", nargs="*", metavar="KIND", help="types to show, all, or default")
    values = commands.add_parser("settings", help="see or change settings")
    values.add_argument("name", nargs="?", choices=settings.ABOUT, metavar="SETTING",
                        help=", ".join(settings.ABOUT))
    values.add_argument("value", nargs="*", help="leave out to see what is allowed")
    games = commands.add_parser("games", help="list games, or choose which ones to show")
    games.add_argument("value", nargs="*", metavar="GAME",
                       help=f"{', '.join(GAMES)} or all; leave out to list them")
    for name, about in SWITCHES.items():
        switch = commands.add_parser(name, help=f"{about}: on or off")
        switch.add_argument("value", nargs="*", metavar="on|off", help="leave out to see it")
    auto = commands.add_parser("autostart", help="start the slideshow with the Pi: on or off")
    auto.add_argument("value", nargs="?", choices=("on", "off"), help="leave out to see it")
    commands.add_parser("restart", help="start the background slideshow again")
    commands.add_parser("status", parents=[look],
                        help="show the battery, Wi-Fi and settings on the panel")
    commands.add_parser("battery", help="how full a PiSugar battery is, and how long it lasts")
    panels = commands.add_parser("panels", help="list supported panels")
    panels.add_argument("text", nargs="*", help="only panels with this in their name or "
                        "description, such as 7.5 or red")
    return parser


def _run(args, config: dict) -> None:
    web.offline = getattr(args, "offline", False)
    catalog.keep, catalog.keep_bytes = settings.kept(config["keep"])
    if args.command == "panels":
        _list_panels(args.text, config)
    elif args.command == "games":
        if args.value:
            settings.change("games", args.value)
            config = settings.load()
            _apply()
        for game in GAMES.values():
            state = "shown" if game.name in config["games"] else "hidden"
            print(f"{game.name:12} {state:8} {game.title}")
    elif args.command == "kinds" and args.value:
        _change(f"{args.game}_kinds", args.value)
    elif args.command == "kinds":
        for game in [GAMES[args.game]] if args.game else GAMES.values():
            print(f"{game.title}:")
            for kind in game.kinds:
                state = "shown" if kind in config[f"{game.name}_kinds"] else "hidden"
                print(f"  {kind:14} {state}")
        print("\nChoose with: eink_cards kinds pokemon pokemon supporter   (or all, or default)")
    elif args.command == "autostart":
        _autostart(args.value)
    elif args.command == "battery":
        _battery()
    elif args.command == "status":
        _status(args, config)
    elif args.command == "restart":
        if not service.apply_changes():
            raise ValueError("no slideshow is running in the background; start one with: "
                             "eink_cards autostart on")
        print("The slideshow has started again, and draws a card as soon as the panel "
              "has rested.")
    elif args.command in SWITCHES:
        _change(args.command, args.value)
    elif args.command == "settings" and args.name:
        _change(args.name, args.value)
    elif args.command == "settings":
        for name, value, about in settings.table(config):
            print(f"{name:12} {value:20} {about}")
        print("\nChange one with: eink_cards settings NAME VALUE")
    elif args.command == "search":
        for entry, name, set_name in pick.find(" ".join(args.name),
                                               [args.game] if args.game else config["games"]):
            print(f"{entry:26} {name}, {set_name}")
    elif args.command == "sets":
        _list_sets(args, _games(args, config))
    elif args.command == "cards":
        _list_cards(config)
    elif args.command == "add":
        for entry in pick.several(args.entries, config["games"]):
            name = deck.add(settings.DECK, entry)
            print(f"Added {name} ({entry})" if name else f"{entry} is already in your list")
            game = entry.partition(":")[0]
            if game in GAMES and game not in config["games"]:
                print(f"{GAMES[game].title} is hidden. Show it too with: eink_cards games "
                      f"{' '.join(config['games'])} {game}")
        if config["source"] == "all":
            print("Every card is being shown. For only your list: eink_cards settings source list")
        else:
            _apply()
    elif args.command == "remove":
        print(f"Removed {deck.remove(settings.DECK, ' '.join(args.card))}")
        if config["source"] == "list":
            _apply()
    elif args.command == "clear":
        _clear(args, config)
    elif args.command == "show" and args.card == ["sample"]:
        _draw(sample.sample_card(), sample.LINES, args, config)
    elif args.command == "show":
        _show_card(pick.one(" ".join(args.card), config["games"]), args, config)
    elif args.command == "again":
        current = _state().get("current") or _state().get("last")
        if not current:
            raise ValueError("no card has been shown yet; try: eink_cards next")
        _show_card(current, args, config)
    elif args.command == "next":
        cards = _cards(args, config)
        lasting = _lasting(args, config) or not args.shuffle
        try:
            for _ in range(100):
                # A game or a list for this once gets any card but the one on the
                # panel, and leaves the slideshow's round as it is.
                ref = (_next_card(cards, args.shuffle, _balanced(args, config)) if lasting
                       else _shuffled(cards, _state().get("current"))[1][0])
                if _show_card(ref, args, config):
                    break
        except web.Unreachable as error:
            print(f"No connection: {error}", file=sys.stderr)
            if lasting:
                _put_back(args.shuffle)
            if not _show_saved(cards, [], args, config):
                raise
    elif args.command == "download":
        _download(args, config)
    elif args.command == "delete":
        _delete(args.what, config)
    elif args.command == "slideshow":
        with _only_slideshow():
            _slideshow(args, config)


def _stop(*_) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    # Stop as for Ctrl+C when the system stops us, so the panel is powered off.
    signal.signal(signal.SIGTERM, _stop)
    try:
        config = settings.load()
        parser = _parser(config)
        args = parser.parse_args(argv)
        if args.command:
            _run(args, config)
        else:
            parser.print_help()
    except (BatteryError, CatalogError, DisplayError, ServiceError, ValueError, OSError) as error:
        # OSError covers a full card, a file that may not be written, and the like.
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
