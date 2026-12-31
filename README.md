# 🃏 eink_cards

<h2 align="center">🙏 Inspired by <a href="https://www.youtube.com/@zeroshotrobots">zeroshot</a></h2>

<p align="center">
  <b>🎬 <a href="https://www.youtube.com/watch?v=YPbzR0cAHUI">I built an e-ink Pokemon card that holds EVERY card</a></b><br>
  The idea is zeroshot's, and that video is the reason this exists. <b>Go and watch it first.</b>
</p>

---

**Turn a Raspberry Pi and an e-ink screen into a little frame that shows trading cards.** One card at a time, a new one every few minutes, no glow and almost no power. Pokémon and One Piece out of the box, Magic, Yu-Gi-Oh! and Disney Lorcana when you switch them on.

<p align="center">
  <img src="docs/build.png" width="340" alt="A white 3D-printed case holding a 3.7 inch e-ink panel that shows a One Piece card in four grays">
</p>

<p align="center"><i>My build: a Raspberry Pi 3A+ behind a Waveshare 3.7" panel, in the <a href="#-the-case">printed case</a>.</i></p>

![The made-up sample card as six kinds of panel show it](docs/panels.png)

*The built-in sample card, as six kinds of panel show it. No card image files are in this project; the photo above is the only place a real card appears, on the screen of my own build.*

- 🎴 **Every card, or just yours.** Shuffle through whole games, or keep a list of favourites.
- 🖥️ **85 Waveshare panels.** Black and white, grays, red, yellow, and 4, 6 or 7 colours.
- 📴 **Works offline.** Save cards ahead of time and it carries on without Wi-Fi.
- 🛟 **Kind to the panel.** It rests between refreshes and always powers the panel down.
- 🤝 **Kind to the card sites.** One image at a time, saved once, never asked for twice.
- 🏠 **For personal use only.** Free to build, change and share, never to sell. See the [licence](#%EF%B8%8F-licence-and-small-print).

## 👀 At a glance

**Which cards.** Every card that these free services have a picture for, in five games:

| Game | On at first | Types shown at first | Cards and pictures from |
|---|---|---|---|
| Pokémon | ✅ yes | Pokémon | [TCGdex](https://tcgdex.dev) |
| One Piece | ✅ yes | leaders and characters | [DotGG](https://onepiece.gg) |
| Magic: The Gathering | switch it on | creatures and planeswalkers | [Scryfall](https://scryfall.com) |
| Yu-Gi-Oh! | switch it on | monsters | [YGOPRODeck](https://ygoprodeck.com) |
| Disney Lorcana | switch it on | characters | [Lorcast](https://lorcast.com) |

More in [games and types](#-choose-games-and-types-of-card).

**Two sources of cards.** The `source` setting decides what comes up:

| `source` | What comes up |
|---|---|
| `all` (as installed) | Every card of the games you switched on, of the types you chose |
| `list` | Only [your list](#-your-list): single cards, whole sets or whole games that you added |

**Online or offline.** Two ways to run it:

| | 🌐 Online (as installed) | 📴 Offline |
|---|---|---|
| Where a card comes from | Downloaded as it comes up, one at a time, then saved on the Pi | Only from the cards already saved on the Pi |
| Needs Wi-Fi | Yes | No |
| How many cards | Everything in your games, or your list | What you saved. The newest 1,000 are kept unless you ask for more, by number or by size. |
| How to switch to it | `eink_cards offline off` | `eink_cards download 200`, then `eink_cards offline on` |
| If Wi-Fi drops | It carries on with saved cards until Wi-Fi is back | Nothing changes |

More in [without a connection](#-without-a-connection).

## 📑 Contents

[What you need](#-what-you-need) · [The case](#-the-case) · [Set up](#-set-up) · [Show cards](#-show-cards) · [On a battery](#-on-a-battery) · [Your list](#-your-list) · [Games and types](#-choose-games-and-types-of-card) · [Settings](#%EF%B8%8F-settings) · [Fit and dither](#-fit-and-dither-in-pictures) · [Supported panels](#%EF%B8%8F-supported-panels) · [Looking after the panel](#-looking-after-the-panel) · [Leaving it on](#-leaving-it-on-all-the-time) · [Problems](#-when-something-goes-wrong) · [Try it without a Pi](#-try-it-without-a-pi) · [How it works](#-how-it-works) · [Add a game or a panel](#-add-a-game-or-a-panel) · [Thanks](#-thanks) · [Licence](#%EF%B8%8F-licence-and-small-print)

## 🛒 What you need

| | |
|---|---|
| 🍓 A Raspberry Pi with the 40-pin header | Built on a Pi 3A+. A Zero 2 W, 3, 4 or 5 should work the same way. |
| 🖥️ A Waveshare e-Paper panel | One of the [supported panels](#%EF%B8%8F-supported-panels), as a HAT or with its driver board. |
| 💾 A microSD card | With Raspberry Pi OS 12 (Bookworm) or newer. The Lite version is enough. |
| 🔌 A power supply for your Pi | The panel takes its power from the Pi, so it needs none of its own. |
| 📶 Wi-Fi | To fetch cards. After that it can run [without](#-without-a-connection). |

### 🔩 The build in the photo

This is the combination everything was built on, so it is the safest to copy.

| Part | What I used |
|---|---|
| 🍓 Computer | Raspberry Pi 3 Model A+: 512 MB of memory, Wi-Fi built in, 40-pin header already soldered on |
| 🖥️ Panel | Waveshare 3.7inch e-Paper HAT: 480 × 280, four grays (black, dark gray, light gray, white). It plugs straight onto the 40 pins, no wires. Its name here is `epd3in7`. |
| 💾 Storage | A microSD card with Raspberry Pi OS (Debian 13, Python 3.13) |
| 🔌 Power | A 5 V micro-USB supply. Raspberry Pi recommends 2.5 A for the 3A+. |
| 📦 Case | 3D printed from [`case/e-ink-card-display-case.stl`](case/e-ink-card-display-case.stl) |
| 🪛 Screws | Two M2.5 screws, about 6 mm long, to hold the case together |

### ✅ Requirements

- **Raspberry Pi OS 12 (Bookworm) or newer**, which brings Python 3.11 or newer. `setup.sh` checks this and stops with a reason if it is older.
- **The 40-pin header**, because the panel talks to the Pi over SPI. `setup.sh` turns SPI on for you.
- **An internet connection** for setting up and for fetching cards. Saved cards then work [without one](#-without-a-connection).
- **A user who can use `sudo`**, as on a fresh Raspberry Pi OS. Setting up installs a few packages.
- **512 MB of memory is enough.** It was built on exactly that.

### 🧩 Compatibility

| | |
|---|---|
| 🍓 **Raspberry Pi** | **3A+: seen working.** Zero 2 W, 3B, 3B+, 4 and 5 should work the same way but have not been tried. A Zero 2 W needs its header soldered on (the Zero 2 WH comes with it). |
| 🚫 **Other boards** | A Pico, ESP32 or Arduino will not work. It needs a Pi that runs Raspberry Pi OS. |
| 🖥️ **Panels** | Waveshare only: [85 of them](#%EF%B8%8F-supported-panels). The 3.7" and the 2.13" (V3) have been seen working; the others are checked against Waveshare's own drivers. Panels from other makers are not supported. |
| 🎮 **Games** | Pokémon and One Piece from the start. Magic, Yu-Gi-Oh! and Disney Lorcana when you [switch them on](#-choose-games-and-types-of-card). |
| 📦 **Case** | Only the Pi 3A+ with the 3.7" HAT. Other sizes need their own. |

If you try another Pi or panel, please [say how it went](https://github.com/Katazui/eink_cards/issues), working or not.

### 📦 The case

[`case/e-ink-card-display-case.stl`](case/e-ink-card-display-case.stl) is the case in the photo, for a Pi 3A+ with the 3.7" HAT plugged onto it. Click it on GitHub to turn it around in 3D.

- **Two parts in one file**, laid flat and in millimetres: a front frame with the window, and a back shell.
- **Two M2.5 screws hold it together.** They go in through the end of the back shell, 45 mm apart, and bite into two blocks on the frame. About 6 mm long is right: the holes leave room for 8 mm under the head. The heads sit in recesses, so nothing sticks out.
- **Mind the glass and the ribbon cable** when closing it. Nothing should press on either.

Want to design your own? [`case/HANDOFF.md`](case/HANDOFF.md) is the brief this one was made from, with the measurements of the 3.7" panel on a Pi 3A+.

## 🚀 Set up

**1. Connect the panel**, with the Pi switched off. A HAT plugs straight onto the 40 pins. With loose wires:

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

**2. Download and install.** On the Pi:

```bash
sudo apt-get install -y git
git clone https://github.com/Katazui/eink_cards.git
cd eink_cards
./setup.sh
```

`setup.sh` asks **which panel you have**. Look at the back of the panel for the size, the letter and the version, such as *7.5inch e-Paper (B) V2*, and type the matching name from the list it shows. Then it installs what is needed, turns on SPI, downloads Waveshare's driver for that panel, checks the result, and starts the slideshow.

> ⚠️ Pick the exact model **and version**. Two panels of one size can need different drivers, and the wrong one shows rubbish or nothing.

**3. Check the picture.** Run `.venv/bin/python tools/test_pattern.py`. You should see one labelled bar for each of your panel's inks.

That is it. 🎉 A card appears within a minute, and from now on the slideshow starts whenever the Pi does.

If `eink_cards` is "not found" straight after setting up, log out and in again once.

## 🎴 Show cards

These work from any folder. `eink_cards --help` lists every command.

```bash
eink_cards show charizard                    # by name; pick from a list if several match
eink_cards next                              # the next card
eink_cards again                             # redraw the current card
eink_cards slideshow                         # keep changing cards
eink_cards slideshow --list                  # only the cards in your list
eink_cards slideshow --cards pokemon:set:base1
eink_cards clear                             # blank the panel before storing it
eink_cards clear --times 5                   # fade a picture left on for too long (12 minutes)
```

Add `--out card.png` to save a picture instead of using the panel.

⏳ The panel rests at least 3 minutes between refreshes, as Waveshare advises. If you run a command sooner, even from another terminal, it waits its turn and then draws.

### 📴 Without a connection

Each image is downloaded once and then reused, so the cards on the Pi grow as the slideshow runs. The newest 1,000 are kept, about 300 MB. `eink_cards settings keep 3000` keeps more, and `keep 24GB` sets a size instead: the oldest make way when it is reached. `keep all` never deletes any, which is not advised. Whatever you choose, 1 GB of the Pi's disk is left free. To stock up while you have a connection:

```bash
eink_cards download 200                      # save 200 more cards, about one a second
eink_cards download 50 --game onepiece
eink_cards download --list                   # the cards in your list
eink_cards offline                           # how many are saved
eink_cards offline on                        # use only saved cards
eink_cards offline off
eink_cards delete                            # how many are saved, by game
eink_cards delete onepiece                   # delete the saved One Piece cards
eink_cards delete pokemon:set:base1          # or one set, or a card by name or id
eink_cards delete all                        # delete every saved card
```

`delete` only frees space: your list and settings stay, and a deleted card is downloaded again the next time it comes up. (`remove` takes a card off your list, and `clear` blanks the panel.)

`download` follows your settings for games, types and shuffle. If the connection drops during a slideshow, it shows saved cards until the connection is back, even with `offline` off.

### 🔁 Start with the Pi

`./setup.sh` makes the slideshow start by itself whenever the Pi turns on. By default it goes through every card in random order.

```bash
eink_cards autostart                         # is it on?
eink_cards autostart off                     # stop it, now and in future
eink_cards autostart on
eink_cards restart                           # start it again, such as after an update
journalctl --user -u eink_cards -n 20        # what it has been doing
```

Other commands still work while it runs, and it picks up changed settings by itself.

### 🔋 On a battery

A [PiSugar](https://www.pisugar.com) battery board under the Pi lets it run without a cable, and carries on when the power is cut. Fit it with the Pi switched off, turn on I2C (how the board reports) once, and ask:

```bash
sudo raspi-config nonint do_i2c 0            # once
eink_cards battery
```

```
PiSugar 3: 78% full, 3.98 V, on battery, 31°C
It is using about 8.0% an hour, so about 9.8 hours are left.
```

The slideshow notes the battery with each card, so the estimate is measured on your own Pi and appears after an hour or so unplugged. The PiSugar 2 and 3 are read (the S models cannot report). The 3, 3 Plus and 3 Air all answer as "PiSugar 3" and work alike. Reading the battery and the button have been seen working on a PiSugar 3; the PiSugar 2 has not been tried.

With a PiSugar 3, its button works the slideshow:

- **One press** skips to the next card.
- **Two presses** show the status: battery, Wi-Fi, the card being shown and your main settings. The card comes back by itself.
- **A long press** is the PiSugar's own power switch, and cuts the power at once.

The panel still gets its 3 minutes of rest between pictures, so **a press can take up to 3 minutes to show**: soon after a card, it takes effect when the rest is up. The status then stays for 3 minutes. `eink_cards status` shows the same screen from the command line, and `eink_cards status --out out/status.png` saves it as a picture.

#### 🪫 When the battery runs low

A Pi that loses power while it is writing can damage its memory card. So with **8%** of the battery left, the slideshow draws a "Battery low" screen in place of the card and shuts the Pi down properly. Plug in the charger and it switches itself on and carries on; it never shuts down while the charger is in.

```bash
tools/powersave_setup.sh                     # once; asks for your password
eink_cards settings low_battery 15           # shut down sooner
eink_cards settings low_battery off          # never shut down for this
```

- The battery is looked at before every card and once a minute in between, and two readings 20 seconds apart must both be low. The PiSugar's percent dips while the Pi works hard, so heavy work on a nearly empty battery can bring the shutdown on a little early.
- Shutting down needs a PiSugar 3 and the setup step above (the same one as for [off between cards](#-off-between-cards); `powersave` itself can stay off). Without them the screen is only a warning, and the Pi runs until the battery is empty.
- It shuts down even while you are logged in, since the battery will not wait. If you switch the Pi on with the button while it is still low and unplugged, it stays on for 10 minutes and then shuts down again.
- It is the slideshow that keeps watch, so it must be running (`eink_cards autostart on`).

⚠️ Like switching off between cards, this is new and has not yet been seen on a real board all the way down to 8%.

#### 💤 Off between cards

Left on, a Pi 3A+ empties a 5000 mAh battery in about half a day, nearly all of it spent waiting. A PiSugar 3 has a clock that can switch the Pi on, so the Pi can show a card, switch itself off, and be woken for the next one. Every PiSugar 3 has that clock: the 3, the 3 Plus and the 3 Air. No other board can do this here: the S models have no clock and cannot report, and the PiSugar 2's clock is a different one that this project does not set. With those, `powersave on` says so and changes nothing, and the Pi simply stays on.

```bash
tools/powersave_setup.sh                     # once; asks for your password
eink_cards powersave on
eink_cards powersave off
tools/powersave_setup.sh remove              # take the setup step back out
```

Each card then costs about a minute of power instead of the whole wait, so the longer the gap between cards, the longer a charge lasts. `eink_cards offline on` makes each wake shorter still, since nothing waits for Wi-Fi.

The Pi is off most of the time, so there are three ways to get back in:

- 🔌 **Plug in the charger.** It switches on and stays on for as long as it is plugged in. Use a cable and charger that really charge it: with one that gives too little, the PiSugar shows the charger only now and then, so the slideshow watches for it for up to 6 seconds before it switches the Pi off.
- 🔘 **Press the PiSugar's button** (short, then long). It stays on for 10 minutes, and for as long as you are then logged in.
- 👤 **Stay logged in.** It never switches off under someone who is logged in.

The Pi is only switched off once the PiSugar has confirmed the time to wake at and its clock is seen to be running. If either fails, or the setting is on without the right board or the setup step, the Pi stays on and `journalctl --user -u eink_cards` says why.

⚠️ This part is new and has not yet been seen through a full night on a real board, so try it first with the charger within reach. The setup step lets your user switch the Pi off without a password, cuts the PiSugar's power once the Pi has shut down, and takes the time from the PiSugar's clock when the Pi starts.

## 📋 Your list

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

## 🎮 Choose games and types of card

| Game | Name in commands | Shown at first | Cards and images from |
|---|---|---|---|
| Pokémon | `pokemon` | yes | [TCGdex](https://tcgdex.dev) |
| One Piece | `onepiece` | yes | [DotGG](https://onepiece.gg) |
| Magic: The Gathering | `magic` | no | [Scryfall](https://scryfall.com) |
| Yu-Gi-Oh! | `yugioh` | no | [YGOPRODeck](https://ygoprodeck.com) |
| Disney Lorcana | `lorcana` | no | [Lorcast](https://lorcast.com) |

These services are free and need no account.

```bash
eink_cards games                             # which games are shown
eink_cards games pokemon onepiece magic      # show these
eink_cards games all

eink_cards kinds                             # which types of card are shown
eink_cards kinds pokemon pokemon supporter   # Pokémon and supporters
eink_cards kinds onepiece all                # every type of One Piece card
eink_cards kinds onepiece default            # back to the start
```

| Game | Types | Shown at first |
|---|---|---|
| `pokemon` | `pokemon` `supporter` `item` `tool` `stadium` `energy` `other` | `pokemon` |
| `onepiece` | `leader` `character` `event` `stage` | `leader` `character` |
| `magic` | `creature` `planeswalker` `battle` `land` `artifact` `enchantment` `instant` `sorcery` `other` | `creature` `planeswalker` |
| `yugioh` | `monster` `spell` `trap` `other` | `monster` |
| `lorcana` | `character` `action` `item` `location` | `character` |

Types apply to `next` and `slideshow`. Cards you added to your list one by one are always shown. `other` for Pokémon is mostly trainers from the oldest sets, which have no type.

Magic cards always keep their own shape, whatever `fit` says, because Scryfall asks that its images are not stretched, cropped or sharpened.

## ⚙️ Settings

```bash
eink_cards settings                          # see them all
eink_cards settings fit                      # see what one can be
eink_cards settings fit whole                # change it
eink_cards settings fit default              # back to the panel's own look
```

| Setting | Choices |
|---|---|
| `panel` | the connected panel (see [below](#%EF%B8%8F-supported-panels)) |
| `games` | which games `next` and `slideshow` show, or `all` |
| `source` | `all` for every card of those games, `list` for only your list |
| `shuffle` | `on` for random order, each card once before any repeats (except with `balance`). It keeps its place when the Pi restarts, and new cards, looked for once a week, are mixed into the cards that come next |
| `balance` | `on` makes the games take turns when every card is shuffled; smaller games then repeat sooner |
| `offline` | `on` shows only cards saved on the Pi |
| `night` | hours when cards change less often, such as `21:00-09:00` or `9pm-9am`, or `off` |
| `night_minutes` | minutes between cards in those hours |
| `keep` | how many saved cards to keep before the oldest are deleted, a size such as `24GB`, or `all` |
| `powersave` | `on` switches the Pi off between cards, with a [PiSugar 3 battery](#-off-between-cards) |
| `low_battery` | percent of battery left at which the Pi [shuts down safely](#-when-the-battery-runs-low), 8 unless you change it, or `off` |
| `minutes` | time between slideshow cards, at least 3 |
| `flip` | `on` turns the card 180°; choose what suits how your panel is mounted |
| `caption` | `on` adds the name, set and rarity to a whole card |
| `fit` | `whole` (nothing cut), `crop` (cuts the edges), `stretch` (changes the shape) |
| `background` | `white` or `black`, around a whole card |
| `dither` | `floyd` (smooth), `atkinson` (more contrast), `bayer` (regular pattern), `none` |
| `orientation` | `portrait` or `landscape` |

`games`, `shuffle`, `flip` and `caption` also work on their own, such as `eink_cards flip off`. For one command only, add an option such as `--flip`, `--fit whole` or `--game onepiece`.

`fit`, `background`, `dither` and `orientation` start with what suits the panel best; the 3.7" panel stretches cards to fill its screen. [Fit and dither, in pictures](#-fit-and-dither-in-pictures) shows what each choice does.

The defaults are every card, shuffled, turned 180°, every 10 minutes.

📝 Everything is stored in `deck.toml`, which you can also edit by hand. It is yours: it is made from `deck.example.toml` the first time, and updating the project never touches it.

### 🎨 Fit and dither, in pictures

These are previews of the built-in sample card, made by the same code that draws on the panel. A real panel is a little softer, and its colours here are estimates.

**`fit` and `background`** decide how a card sits on a screen that is not the card's shape. Here on the 3.7" panel:

![The sample card on the 3.7 inch panel four ways: whole on white, whole on black, cropped and stretched](docs/fits.png)

| Fit | What you get |
|---|---|
| `whole` | The whole card in its own shape, with a band of `background` (white or black) where screen is left over. The only fit with room for a `caption`. |
| `crop` | The screen filled, the card in its own shape, and the edges that do not fit cut off. |
| `stretch` | The screen filled with the whole card, a little taller or wider than it really is. |

**`dither`** decides where the dots go. A panel has only a few inks, so every shade in between is made of dots of the inks it has. Each picture has the whole screen on top and a part of it three times larger below.

On four grays (the 3.7" panel):

![The sample card on a 4-gray panel with each of the four dithers, and a part of each enlarged](docs/dither-grays.png)

On black and white (the 3.52" panel), where the choice matters most:

![The sample card on a black and white panel with each of the four dithers, and a part of each enlarged](docs/dither-mono.png)

On six colours (the 4" panel):

![The sample card on a 6-colour panel with each of the four dithers, and a part of each enlarged](docs/dither-colours.png)

| Dither | How it looks |
|---|---|
| `floyd` | The finest grain and the smoothest shading, with a light speckle in pale flat areas. Every panel starts with it. |
| `atkinson` | Leaves a little of each shade out, so bright areas stay clean and dark ones solid: more contrast, fewer faint tones. The slowest to work out, about 2.5 seconds on a Pi 3A+ against 0.3 for `floyd`. |
| `bayer` | A regular woven pattern in place of scattered dots. |
| `none` | No dots: every pixel becomes the nearest ink. The crispest text and outlines, but shading turns into flat bands, and a shade with no ink near it becomes another colour (the grays turn green on six colours). |

To see them on a card of your own, on your own panel:

```bash
eink_cards show onepiece:OP01-001 --dither atkinson --out out/card.png   # one look, as a picture
.venv/bin/python tools/compare_dithers.py onepiece:OP01-001              # every dither, in out/dithers.png
.venv/bin/python tools/compare_fits.py onepiece:OP01-001                 # every fit, in out/fits.png
eink_cards settings dither atkinson                                      # keep the one you like
```

Pictures of real cards are saved in `out/`, which stays on your computer and never goes into git.

## 🖥️ Supported panels

**85 panels**: every one that Waveshare publishes a Raspberry Pi Python driver for and that uses the usual wiring.

```bash
eink_cards panels                            # all of them
eink_cards panels 7.5                        # only those that mention 7.5
eink_cards panels red
eink_cards settings panel epd7in3e           # change yours
.venv/bin/python tools/fetch_driver.py epd7in3e    # then download its driver
```

| Inks | Waveshare's letter | Panels |
|---|---|---|
| ⚫⚪ Black and white | none, or D | 17 |
| ⚫🔘⚪ Four grays | none, or K | 13 |
| ⚫⚪🔴 Black, white and red | B | 22 |
| ⚫⚪🟡 Black, white and yellow | C | 6 |
| ⚫⚪🟡🔴 Four colours | G, H | 21 |
| ⚫⚪🟡🔴🔵🟢 Six colours (Spectra 6) | E | 3 |
| ⚫⚪🟢🔵🔴🟡🟠 Seven colours (ACeP) | F | 3 |

**How sure is "supported"?** ✅ marks a panel that someone has seen working on the real thing. So far that is the 3.7" and the 2.13" (V3). Every other panel is checked by running Waveshare's real driver against a pretend connection: the picture has the right size, every ink reaches the driver as something different, and white is what the driver itself calls white. That catches wiring-in-software mistakes, but it is not the same as seeing it. **If you try one, please [say how it went](https://github.com/Katazui/eink_cards/issues)**, working or not.

**How small is too small?** The 2.13" (V3) shows a card in 122 × 170 black or white dots. From across a room that looks good. Up close you see the dots, and a card's small print is only two or three dots tall, which no `dither` can make readable. For a card you can read at arm's length, choose a larger panel or one with grays.

<details>
<summary><b>⚫⚪ Black and white (17)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 1.02" black/white | `epd1in02` | 80 × 128 |
| 1.54" black/white (V1) | `epd1in54` | 200 × 200 |
| 1.54" black/white (V2) | `epd1in54_V2` | 200 × 200 |
| 2.13" black/white (V1) | `epd2in13` | 122 × 250 |
| 2.13" black/white (V2) | `epd2in13_V2` | 122 × 250 |
| 2.13" black/white (V3) ✅ | `epd2in13_V3` | 122 × 250 |
| 2.13" black/white (V4) | `epd2in13_V4` | 122 × 250 |
| 2.13" black/white, flexible (D) | `epd2in13d` | 104 × 212 |
| 2.66" black/white | `epd2in66` | 152 × 296 |
| 2.9" black/white (V1) | `epd2in9` | 128 × 296 |
| 2.9" black/white, flexible (D) | `epd2in9d` | 128 × 296 |
| 3.52" black/white | `epd3in52` | 240 × 360 |
| 5" black/white | `epd5in0` | 960 × 552 |
| 5.83" black/white (V1) | `epd5in83` | 600 × 448 |
| 7.5" black/white (V1) | `epd7in5` | 640 × 384 |
| 7.5" black/white (V2, older) | `epd7in5_V2_old` | 800 × 480 |
| 7.5" black/white (HD) | `epd7in5_HD` | 880 × 528 |

</details>

<details>
<summary><b>⚫🔘⚪ Four grays (13)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 2.7" 4 grays (V1) | `epd2in7` | 176 × 264 |
| 2.7" 4 grays (V2) | `epd2in7_V2` | 176 × 264 |
| 2.9" 4 grays (V2) | `epd2in9_V2` | 128 × 296 |
| 2.9" 4 grays (V3) | `epd2in9_V3` | 128 × 296 |
| 3.7" 4 grays ✅ | `epd3in7` | 280 × 480 |
| 3.97" 4 grays | `epd3in97` | 800 × 480 |
| 4.2" 4 grays (V1) | `epd4in2` | 400 × 300 |
| 4.2" 4 grays (V2) | `epd4in2_V2` | 400 × 300 |
| 4.26" 4 grays | `epd4in26` | 800 × 480 |
| 5.79" 4 grays | `epd5in79` | 792 × 272 |
| 5.83" 4 grays (V2) | `epd5in83_V2` | 648 × 480 |
| 7.5" 4 grays (V2) | `epd7in5_V2` | 800 × 480 |
| 13.3" 4 grays (K) | `epd13in3k` | 960 × 680 |

</details>

<details>
<summary><b>⚫⚪🔴 Black, white and red (22)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 1.54" black/white/red (B, V1) | `epd1in54b` | 200 × 200 |
| 1.54" black/white/red (B, V2) | `epd1in54b_V2` | 200 × 200 |
| 2.13" black/white/red (B, V1) | `epd2in13bc` | 104 × 212 |
| 2.13" black/white/red (B, V3) | `epd2in13b_V3` | 104 × 212 |
| 2.13" black/white/red (B, V4) | `epd2in13b_V4` | 122 × 250 |
| 2.15" black/white/red (B) | `epd2in15b` | 160 × 296 |
| 2.66" black/white/red (B) | `epd2in66b` | 152 × 296 |
| 2.7" black/white/red (B, V1) | `epd2in7b` | 176 × 264 |
| 2.7" black/white/red (B, V2) | `epd2in7b_V2` | 176 × 264 |
| 2.9" black/white/red (B, V1) | `epd2in9bc` | 128 × 296 |
| 2.9" black/white/red (B, V3) | `epd2in9b_V3` | 128 × 296 |
| 2.9" black/white/red (B, V4) | `epd2in9b_V4` | 128 × 296 |
| 3.52" black/white/red (B) | `epd3in52b` | 240 × 360 |
| 4.2" black/white/red (B, V1) | `epd4in2bc` | 400 × 300 |
| 5.79" black/white/red (B) | `epd5in79b` | 792 × 272 |
| 5.83" black/white/red (B, V1) | `epd5in83bc` | 600 × 448 |
| 5.83" black/white/red (B, V2) | `epd5in83b_V2` | 648 × 480 |
| 7.5" black/white/red (B, V1) | `epd7in5bc` | 640 × 384 |
| 7.5" black/white/red (B, V2, older) | `epd7in5b_V2_old` | 800 × 480 |
| 7.5" black/white/red (B, V2) | `epd7in5b_V2` | 800 × 480 |
| 7.5" black/white/red (B, HD) | `epd7in5b_HD` | 880 × 528 |
| 13.3" black/white/red (B) | `epd13in3b` | 960 × 680 |

</details>

<details>
<summary><b>⚫⚪🟡 Black, white and yellow (6)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 1.54" black/white/yellow (C) | `epd1in54c` | 152 × 152 |
| 2.13" black/white/yellow (C) | `epd2in13c` | 104 × 212 |
| 2.9" black/white/yellow (C) | `epd2in9c` | 128 × 296 |
| 4.2" black/white/yellow (C) | `epd4in2c` | 400 × 300 |
| 5.83" black/white/yellow (C) | `epd5in83c` | 600 × 448 |
| 7.5" black/white/yellow (C) | `epd7in5c` | 640 × 384 |

</details>

<details>
<summary><b>⚫⚪🟡🔴 Four colours (21)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 1.54" 4 colours (G, V1) | `epd1in54g` | 200 × 200 |
| 1.54" 4 colours (G, V2) | `epd1in54g_V2` | 200 × 200 |
| 1.64" 4 colours (G) | `epd1in64g` | 168 × 168 |
| 2.13" 4 colours (G, V1) | `epd2in13g` | 122 × 250 |
| 2.13" 4 colours (G, V2) | `epd2in13g_V2` | 122 × 250 |
| 2.15" 4 colours (G) | `epd2in15g` | 160 × 296 |
| 2.36" 4 colours (G) | `epd2in36g` | 168 × 296 |
| 2.66" 4 colours (G) | `epd2in66g` | 184 × 360 |
| 2.9" 4 colours (G) | `epd2in9g` | 128 × 296 |
| 3.0" 4 colours (G) | `epd3in0g` | 168 × 400 |
| 3.5" 4 colours (G, V1) | `epd3in5g` | 184 × 384 |
| 3.5" 4 colours (G, V2) | `epd3in5g_V2` | 184 × 384 |
| 3.7" 4 colours (G) | `epd3in7g` | 240 × 416 |
| 4.2" 4 colours (G) | `epd4in2g` | 400 × 300 |
| 4.37" 4 colours (G) | `epd4in37g` | 512 × 368 |
| 5.79" 4 colours (G) | `epd5in79g` | 792 × 272 |
| 5.83" 4 colours (G) | `epd5in83g` | 648 × 480 |
| 7.3" 4 colours (G) | `epd7in3g` | 800 × 480 |
| 7.5" 4 colours (H, V1) | `epd7in5h` | 800 × 480 |
| 7.5" 4 colours (H, V2) | `epd7in5h_V2` | 800 × 480 |
| 10.2" 4 colours (G) | `epd10in2g` | 960 × 640 |

</details>

<details>
<summary><b>🌈 Six and seven colours (6)</b></summary>

| Panel | Name to use | Pixels |
|---|---|---|
| 3.6" 6 colours (E) | `epd3in6e` | 400 × 600 |
| 4" 6 colours (E) | `epd4in0e` | 400 × 600 |
| 7.3" 6 colours (E) | `epd7in3e` | 800 × 480 |
| 4.01" 7 colours (F) | `epd4in01f` | 640 × 400 |
| 5.65" 7 colours (F) | `epd5in65f` | 600 × 448 |
| 7.3" 7 colours (F) | `epd7in3f` | 800 × 480 |

</details>

**Not supported**, and why:

- **4.2" (B) V2** needs a compiled library of Waveshare's that this project does not download. The older 4.2" (B) works.
- **3.97" (G)**: Waveshare's Python driver for it stops with an error while starting.
- **10.85" and 13.3" (E)** come with their own connection code, which differs from the rest.
- **The 12.48" and panels driven by an IT8951 board** are not part of the Waveshare library this project uses.

## 🛟 Looking after the panel

E-ink is tough in some ways and fragile in others. The project does the first three for you:

- ⏳ **It waits 3 minutes between refreshes.** Waveshare advises at least 180 seconds. Every command shares one timer, so you cannot refresh too fast by accident.
- 😴 **It always puts the panel to sleep** and cuts its power after drawing, also when something goes wrong or the Pi shuts down. A panel left powered can be damaged for good.
- 🛑 **It gives up on a panel that does not answer**, instead of hanging with the power on.
- 🔄 **Let it change at least once a day.** Waveshare advises a refresh every 24 hours. A running slideshow does that by itself.
- 📦 **Before storing it, run `eink_cards clear`.** A picture left for months can leave a ghost.
- 🌡️ **Keep it at room temperature**, out of the sun. Colour panels are fussier than black and white ones; the 7-colour ones are rated for 15 to 35 °C. Your panel's page on [Waveshare's wiki](https://www.waveshare.com/wiki/Main_Page) has its numbers.
- 🤏 **The glass is thin and the ribbon cable tears.** Do not press on the screen or fold the cable.

### 🔋 Leaving it on all the time

It is made to stay plugged in and cycling. Each card shown is one refresh, so the time between cards decides how hard the panel works:

![Refreshes a day for six settings, from 480 at every 3 minutes down to 24 at every hour](docs/refreshes.svg)

Waveshare says of the 3.7" panel that ["ideally, with normal use, it can be refreshed 1,000,000 times"](https://www.waveshare.com/wiki/3.7inch_e-Paper_HAT_Manual). That is an ideal and not a promise, and nobody has run this project for years yet, but it gives a sense of scale:

![Years of cycling before a million refreshes, from 5.7 at every 3 minutes to 114 at every hour](docs/lifetime.svg)

- 🕰️ **The number of refreshes is unlikely to be what ends it.** As installed, a card every 10 minutes, the count reaches a million after about 19 years.
- 😴 **The panel is switched off between cards.** E-ink keeps its picture without power. Waveshare lists about 50 mW for the 3 seconds a refresh takes and almost nothing in between, which at 144 refreshes a day comes to about 2 Wh a year.
- 🔌 **The Pi is what uses the electricity.** Raspberry Pi lists 350 mA as typical for a bare 3A+. That is 1.75 W, or about 15 kWh a year. This is the maker's figure, not a measurement of this build.
- 🐢 **Slowing it down is free.** `eink_cards settings minutes 30` shows a card every half hour, and `eink_cards settings night 9pm-9am` slows it only while you sleep.
- ⏻ **Shut the Pi down before unplugging it**, with `sudo poweroff`. Pulling the plug while it is writing can damage the microSD card, which is the usual weak point of a Pi that is always on.

The charts are drawn by `tools/refresh_charts.py` from the project's own settings.

## 🩺 When something goes wrong

Start here. It checks SPI, permissions, libraries and the driver, and says how to fix each one:

```bash
.venv/bin/python tools/doctor.py
```

| What you see | What to do |
|---|---|
| Nothing changes on the panel | `journalctl --user -u eink_cards -n 20` shows what the slideshow last said. |
| `the panel did not finish in …s` | Check the cable, and that `eink_cards settings panel` is your exact model and version. |
| `driver missing` | `.venv/bin/python tools/fetch_driver.py` and your panel's name. |
| `Drawing in 140s` | Nothing is wrong. It is waiting out the 3 minutes. |
| Rubbish, stripes or a faint picture | Usually the wrong panel version. Try the other versions of your size. |
| Upside down | `eink_cards flip off` (or `on`). |
| Shades or colours look off | Compare with `tools/test_pattern.py`, and see [share the best look](#share-the-best-look-for-your-panel). |
| `a slideshow is already running` | It started with the Pi. Stop it with `eink_cards autostart off`. |
| `eink_cards: command not found` | Log out and in again, or use `bin/eink_cards` from the project folder. |
| `no PiSugar answered` | Switch the Pi off and seat the battery board again: its gold pins must touch the underside of the pin header. |
| `deck.toml has a mistake` | A slip while editing by hand. The message says where. To start over, delete `deck.toml`. |

### 🔄 Updating

```bash
cd eink_cards
./update.sh
```

It fetches the new version, runs `./setup.sh` for anything new that version needs (so it asks for your password), and starts the slideshow again with it. Your `deck.toml` and your saved cards stay as they are, and the slideshow goes on with new settings at their defaults.

On a Pi set up before `update.sh` existed, fetch it once by hand with `git pull`, then run `./update.sh`.

With `powersave` on, the Pi is off between cards. Plug in the charger first: that switches it on and keeps it on while you log in and update.

## 💻 Try it without a Pi

Everything except the panel itself runs on any computer with Python 3.11 or newer, which is handy for trying looks and for working on the code:

```bash
git clone https://github.com/Katazui/eink_cards.git
cd eink_cards
python3 -m venv .venv
.venv/bin/python -m pip install 'pillow>=11' pytest
bin/eink_cards show sample --out out/sample.png              # the made-up test card
bin/eink_cards show charizard --panel epd7in3e --out out/card.png
.venv/bin/python tools/preview_panels.py                     # the test card on every panel
.venv/bin/python tools/fetch_driver.py all                   # Waveshare's drivers, for the tests
.venv/bin/python -m pytest -q                                # no panel or network needed
```

## 🧠 How it works

A card goes through the files in this order:

```
you type a name          pick.py      turns it into an entry such as onepiece:OP01-001
   │
deck.toml ──────────►    deck.py      your list, edited one line at a time so comments survive
   │                     settings.py  every setting, checked; decides the look
   ▼
catalog.py               finds cards and images in any game, and keeps the saved images tidy
   │
games/*.py               one file per game: pokemon, onepiece, magic, yugioh, lorcana
   │                     web.py       downloads politely and saves everything in cache/
   ▼
render.py                fits the card on a canvas the size of your panel, lifts the contrast
   │
dither.py                reduces it to the few inks the panel has
   ▼
display.py               hands it to Waveshare's driver, waits its turn, powers the panel down
                         (or --out saves a PNG instead)
```

| File | What it is for |
|---|---|
| `eink_cards/__main__.py` | The commands. |
| `eink_cards/panels.py` | Every panel: size, inks, calling style and best look. One line each. |
| `eink_cards/display.py` | The only code that touches the hardware. The 3-minute rest lives here. |
| `eink_cards/service.py` | Starting with the Pi, as a systemd service of your user. |
| `eink_cards/sample.py` | The made-up card used by tests and previews. |
| `deck.example.toml` | What a new `deck.toml` starts as. |
| `tests/test_project.py` | The tests, including every panel's real driver on a pretend connection. |
| `tools/` | Helpers, listed below. |
| `cache/`, `vendor/`, `out/` | Saved cards, Waveshare's drivers, previews. Made as needed, never in git. |

| Tool | What it does |
|---|---|
| `tools/doctor.py` | Checks SPI, permissions, libraries and the driver |
| `tools/test_pattern.py` | Shows every ink, to check wiring and shades |
| `tools/preview_panels.py` | Saves the test card as each panel would show it |
| `tools/compare_fits.py` | Saves whole, cropped and stretched versions side by side |
| `tools/compare_dithers.py` | Saves every dither side by side, each with a part enlarged |
| `tools/fetch_driver.py` | Downloads a panel's Waveshare driver, or `all` of them |

[`CLAUDE.md`](CLAUDE.md) has the finer points, for people and for coding assistants.

## 🧩 Add a game or a panel

### Share the best look for your panel

If you own a panel, please send in what works best on it. In `eink_cards/panels.py`, add a `look` to its entry, and `proven=True` once you have seen it work:

```python
Panel("epd3in7", '3.7" 4 grays', 280, 480, GRAY4, "gray4_3in7",
      look=Look(fit="stretch"), proven=True),
```

You can also set `cooldown`, the least seconds between refreshes, if the maker advises something other than 180. If shades or colours look wrong, compare the panel with `tools/test_pattern.py` and correct the `seen` values.

### Add a panel

A panel that is not listed needs one entry in `eink_cards/panels.py`: its Waveshare driver name, size, inks and calling style. Most new panels call their driver like one that is already there. If Waveshare keeps the driver outside its main library, also add its folder to `ELSEWHERE` in `tools/fetch_driver.py`. Then run the tests; they try your entry against the real driver.

### Add a game

1. Copy `eink_cards/games/pokemon.py` and fill in the functions described in `eink_cards/games/base.py` for the new service.
2. List the class in `eink_cards/games/__init__.py`.

Everything else (commands, settings, caching and drawing) then works with it. Read the service's rules on request limits and images first. If it does not allow images to be altered, set `unaltered = True`.

Ideas, fixes and photos of your build are all welcome as [issues](https://github.com/Katazui/eink_cards/issues) or pull requests. Please run `.venv/bin/python -m pytest -q` first.

## 🙏 Thanks

- 🎬 **[zeroshot](https://www.youtube.com/@zeroshotrobots)**, whose video [*I built an e-ink Pokemon card that holds EVERY card*](https://www.youtube.com/watch?v=YPbzR0cAHUI) started all this.
- 🖥️ **[Waveshare](https://github.com/waveshareteam/e-Paper)**, for the panels and for publishing their drivers. They are downloaded when you set up, not copied into this project.
- 🗂️ **[TCGdex](https://tcgdex.dev)**, **[DotGG](https://onepiece.gg)**, **[Scryfall](https://scryfall.com)**, **[YGOPRODeck](https://ygoprodeck.com)** and **[Lorcast](https://lorcast.com)**, who run free card databases for everyone. If you enjoy this, consider supporting them.

## ⚖️ Licence and small print

**For personal, non-commercial use only.** Everything here (the code, the documents and the case design) is © 2026 Katazui and offered under the [PolyForm Noncommercial License 1.0.0](LICENSE).

- ✅ **Build it, change it, share it**, for yourself and for free. Hobby projects, learning and gifts are all fine.
- 🙏 **Keep the credit.** Every copy and every changed version must come with the [licence](LICENSE) and this line: `Required Notice: Copyright (c) 2026 Katazui (https://github.com/Katazui/eink_cards)`. If you changed it, please say what you changed.
- 🚫 **No commercial use.** Do not sell it, sell devices that run it, or make it part of a paid product or service.

That is a summary; the [licence](LICENSE) itself is what counts. If you show off something made with it, a link back to this page is much appreciated. 💛

**The cards are not mine, or yours.** Card names, artwork and logos belong to their owners. No card image files are part of this project: each one is downloaded to your own Pi when it is shown, and stays there. The one photo of my build shows a card on its screen, and that card belongs to its owners like any other. Please keep it personal: do not sell devices loaded with card art, and do not use this to copy a whole catalogue.

This is an unofficial fan project. It is not affiliated with, endorsed or sponsored by The Pokémon Company, Nintendo, Creatures, GAME FREAK, Bandai, Shueisha, Toei Animation, Konami, Wizards of the Coast, Waveshare, or any of the card services above. All trademarks belong to their owners.

eink_cards is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

The software comes with no warranty. E-ink panels can be damaged by careless use; the safeguards above reduce that risk but cannot remove it.
