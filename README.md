# GoveeHome

A small, open source desktop app for Govee lights. It does what you open the official app
for (switching lights, colours, scenes, screen sync, music sync) without the account, the
cloud and the clutter. It talks to your lights directly over your own network, starts
quickly and stays out of the way.

Runs on **Windows**, **Linux** and **macOS**.

![Screen sync](docs/screenshots/screen-sync.png)

## Why

Govee's own desktop app is big, wants an account, routes simple things through the cloud and
keeps adding things most people never use. GoveeHome is the opposite:

- **Local first.** Lights are found and controlled over your network with Govee's LAN API.
  No login, nothing sent to a server. An API key is optional, for lights that only work
  through the cloud.
- **Just the useful parts.** Light control, screen sync, music sync, effects, segment
  colours, schedules. No feeds, no shop, no AI features.
- **Native.** A GTK 4 app, not a web page in a browser engine. Close the window and it's
  gone, unless you ask it to keep a light show running in the background.
- **Open source.** Every line is in this repository, under the Eclipse Public License 2.0.

Independent project, not made by or affiliated with Govee.

## Download

| System | How |
| --- | --- |
| Windows 10 / 11 | `GoveeHome-Setup-<version>.exe` from the [releases page](https://github.com/Vanquish1905/GoveeHome-For-Linux/releases). Updates itself from the app menu. |
| Linux (any distribution) | `GoveeHome-<version>.flatpak` from the releases page: double-click it, or `flatpak install --user GoveeHome-<version>.flatpak` |
| Fedora, Ubuntu, Arch, openSUSE | or `git clone` this repository and run `./install.sh` (below) |
| macOS 12 or newer | `GoveeHome-<version>-macOS-apple-silicon.dmg` from the releases page (M1 and newer), then drag GoveeHome to Applications. Intel Macs: run it from the repository (SETUP.md) |

Then switch on **LAN Control** for each light in the Govee Home phone app (light settings →
LAN Control). That's the step most people miss. Step by step instructions for every system,
the firewall and screen sync are in **[SETUP.md](SETUP.md)**.

## Features

**Your lights**
- Found on the network by themselves; power, brightness, colour, white, saved colours and
  sleep timers
- **Segment colours**: give every segment of a strip its own colour, with gradients,
  rainbow and alternating fills, brightness per segment and saved presets. The light keeps
  them after the app is closed
- **Animations**: paint frame by frame, or let *Make it run along* move your colours around
  the strip. Import and export them as a file to keep or share
- **Groups**, including an *All lights* group
- **Schedules**: lights on or off, a colour, a light show, or wake up with a sunrise, on
  chosen days
- **Block a light that isn't yours**, like a neighbour's on the same network: it's hidden
  and your computer never sends it anything again

**Screen sync**: the lights follow your screen. The picture is split into 50 parts (or 9),
and each segment shows the part of the screen it sits next to. About 35 ms from screen to
light in testing, films with black bars and videos in a window are handled, and colours stay
colourful instead of washing out to white. Three styles, mounting presets for TV
backlights, monitors and light bars, a colour test and an identify test per light.

**Music sync**: the lights react to whatever the computer plays, straight from the sound
output, no microphone. Six modes, 25 palettes or your own colours, *flowing* or *jumpy*.

**Effects**: 143 effects that run on the computer, with live previews: slow and smooth
ones, animations, patterns, moods, seasons, and your own paintings.

**Around it**
- Themes (Graphite, Ocean, Forest, Ember, Rose, Sand, Midnight or the classic look), light
  and dark mode, and an optional glass look, all in *Preferences → Appearance*
- Starts with the computer if you like and keeps a light show going in the background;
  lights follow the computer to sleep and back
- Settings, presets and animations are backed up before every update and never touched by it
- Optional Govee API key (lights without LAN Control, scenes, the lights' own music modes)
  and optional Bluetooth
- `goveehome-cli` for scripts and keyboard shortcuts

| Effects | Music |
| --- | --- |
| ![Effects](docs/screenshots/effects.png) | ![Music](docs/screenshots/music.png) |
| **A light** | **Appearance** |
| ![Light page](docs/screenshots/light.png) | ![Appearance](docs/screenshots/appearance.png) |

![Light mode with the Ocean theme](docs/screenshots/light-theme.png)

## Install on Linux

```bash
git clone https://github.com/Vanquish1905/GoveeHome-For-Linux.git
```

```bash
cd GoveeHome-For-Linux
```

```bash
./install.sh
```

The installer sets up everything it needs (Python 3.10+, GTK 4.10+, libadwaita 1.4+,
PyGObject, numpy, Pillow, GStreamer) with `dnf`, `apt`, `pacman` or `zypper`. Already
installed? Use *Check for Updates…* in the app menu.

## Install on macOS

```bash
brew install python gtk4 libadwaita pygobject3 adwaita-icon-theme numpy pillow
```

```bash
python3 -m pip install --user --break-system-packages mss soundcard
```

```bash
python3 -m goveehome
```

Music sync on a Mac needs the free BlackHole audio driver to hear what the Mac plays; see
[SETUP.md](SETUP.md#macos).

## Lights

Any Govee RGB light with *LAN Control* works for control and every light show; so do lights
with Bluetooth (with Bluetooth turned on in Preferences):

| The light can… | Screen sync, music and effects send |
| --- | --- |
| take segment streaming over LAN (DreamView / Razer) | one colour per segment |
| take plain colours over LAN (every light with LAN Control) | one colour + its brightness |
| only be reached over Bluetooth | one colour + its brightness, over Bluetooth |
| only be reached through the Govee cloud | nothing: the cloud allows about 10 000 requests a day, too few to follow a screen. Turn on LAN Control for it |

Which way a light takes colours is found out with the *colour test* on its page. Models the app knows
get the right segment count and mounting preset out of the box, among them:

| Kind | Models |
| --- | --- |
| TV / monitor backlights | H6199, H6198, H6097, H6168, H604A, H604B, H604C, H66A0, H66A1, H61B2 |
| Light bar pairs | H6046, H6047, H6056, H6057 |
| Strips | H618A–H618F, H619A–H619Z, H61A0–H61A8, H61BA–H61BE, H61C3/C5, H61D3/D5, H61E0/E1, H6609, H6608 |
| Lamps and panels | H6072, H6076, H6078, H607C, H6061–H6069, H610A, H610B |
| Bulbs and others | H6008, H6009, H600D, H6052, H6022, outdoor lights and more |

Segment streaming is switched on by default only where it's known to work (DreamView
backlights, light bars, gaming strips). For any other light, run the *colour test* on its
page once: if the light understands streaming, it gets one colour per segment, otherwise it
gets one strong colour. Anything not in the table shows up as "Govee H…" with safe
defaults; set the segments and mounting on the light's page and use *Identify* to check them. With an API key, the segment count comes
from your Govee account.

## Command line

```bash
goveehome-cli list
goveehome-cli on "Desk lamp"
goveehome-cli color "TV backlight" "#ff7a00"
goveehome-cli color all 255 0 80
goveehome-cli brightness all 40
goveehome-cli temp 192.168.1.42 3000
goveehome-cli segments "Neon rope" 1-5=red 6-10=#0080ff all=white   # later ones win
goveehome-cli segments "Neon rope" --fill gradient red blue
goveehome-cli segments "Neon rope" --preset Sunset
goveehome-cli paintings export my-paintings.json   # or: import, list
goveehome-cli effect "My animation"                # play one of your animations
goveehome-cli sync                                  # screen sync until Ctrl+C
goveehome-cli sync "Flow Plus" "TV"                 # only these lights
goveehome-cli music --mode mirror --palette neon
goveehome-cli music --colors "#ff0050;#00b4ff"      # your own colours
goveehome-cli effect list
goveehome-cli effect aurora --speed 0.5
goveehome-cli effect meteor --color "#ff2000" --size 40 --reverse
goveehome-cli diagnose                              # check screen capture, its colours and the lights
goveehome-cli test-light all                        # find out how each light takes colours
goveehome-cli update                                # install the newest version from GitHub
goveehome-cli block "Neighbour's strip"             # hide it, never contact it again (unblock, blocked)
```

Targets can be a name (or part of one), an IP address, a device id, or `all`.
`--host 192.168.1.42` asks a light directly if multicast discovery doesn't reach it.

## How screen sync works

**Parts of the screen (default).** The frame (see 1. below) loses the panel / taskbar strip
and black bars at the top and bottom, and is split into 10×5 = 50 parts (*Detailed* on) or
3×3 = 9 parts. Each part's colour is picked like in *Whole light* (dominant or average) and
strengthened. A light that streams segments gets, for every segment, the colour of the part
its zone falls into (from its mounting; zones at an edge of the screen take the part right
at that edge, *Whole screen* lights run around the screen). The colour stays at full
strength; its brightness is the brightness of the screen mixed 60/40 with that of the part,
so dark parts are a little dimmer without turning grey. Other lights get one colour and the
brightness of the screen, as in the *Whole light* style. Smoothing and sending as there.

**Whole light.** Like GoveeScreen: the frame is captured (see 1. below), black bars
at the top and bottom and the panel / taskbar strip are left out, and the rest is averaged
(or its dominant vivid hue is taken, sliding back to the average when little of the picture
is colourful). The colour is sent with a plain colour command, at full strength unless
*Colour strength* is off (the brightness already travels separately, so the colour doesn't
have to carry it), and the light's brightness is set separately to the brightness of the picture (×0.5, ×1, ×2 or full with
*Intensity*). Changes are smoothed (35 % per 33 ms), sent at most 30 times a second and only
when they're big enough to see.

**Zones per segment.**

1. **Capture.** On Wayland the screen comes through `xdg-desktop-portal` and PipeWire, on X11
   through X shared memory, both in a GStreamer pipeline; on Windows and macOS it's read with
   `mss`. A leaky queue makes sure only the
   newest frame is ever processed, so delay can't build up. Lanczos scaling shrinks the
   frame to 640×360 using every screen pixel, then it's averaged down to 160×90.
2. **Find the picture.** If the capture comes out washed out (KDE with HDR, pale content),
   its saturation is restored first. A single black frame (which capture sometimes produces) is ignored,
   so the lights don't flash off. The app tracks where the picture moves; when a video plays
   in a window, the zones are laid over the video instead of the whole screen, so the white
   page around it doesn't turn the lights white. Letterbox bars of films are cut off.
3. **Zones.** Each light gets one zone per segment, depending on how it's mounted.
4. **Colour.** Within each zone the app looks for the strongest colour family: pixels are
   grouped by hue and weighted by how saturated and bright they are, and only the winning
   group is averaged (in linear light). Averaging everything would turn a colourful picture
   into grey, because different colours cancel out, and white pages wash it out further. A
   zone that really is white or grey stays that way. Lights that can only show one colour
   get the strongest colour of all their zones the same way.
5. **Vividness.** Picture colours are rarely pure: skin, sky and grass have all three
   channels on. Lights with white LEDs show that shared part as white, so they look pale or
   white. Like Govee's own sync, the saturation is pushed towards pure colours while grey
   and white stay neutral and brightness is kept.
6. **Smoothing.** Time based, 40 ms by default, and big jumps like scene cuts go through at
   once.
7. **Output.** Colours are gamma corrected for LEDs and white balanced per light. Segment
   capable lights get a DreamView/Razer frame over UDP with one colour per segment; the
   streaming mode is switched on once, not over and over. Other lights get a plain colour
   command, capped at 15 per second.

Everything stays on your network. The cloud API is never used for light shows; it's rate
limited and far too slow.

## Development

```bash
python3 -m goveehome                      # run from the checkout
python3 -m pytest                         # tests
python3 tools/fake_light.py --count 4     # pretend to be four lights on 127.0.0.x
python3 packaging/windows/build.py        # Windows installer, built on Linux
sh packaging/macos/build-app.sh           # macOS app and .dmg
```

With the fake lights running, the app and the CLI behave as if real lights were on the
network (a TV backlight, H6056 light bars, a bulb and a neon strip), and the fake lights
print every command and streaming frame they receive. The test pattern capture source
(Screen sync → Capture → Source) is useful together with them.

Layout of the code:

```
goveehome/
  protocol/   lan.py (UDP API), razer.py (segment frames), ble.py, cloud.py
  capture/    gst.py (shared GStreamer pipeline), portal.py (Wayland), x11.py, grim.py,
              screen.py (Windows, macOS), pattern.py
  sync/       engine.py (light show loop), zones.py (screen layouts), colors.py (colour picking,
              gamma, smoothing), letterbox.py, music.py, effects.py, palettes.py
  manager.py  device list and groups, picks LAN / Bluetooth / cloud per light
  skus.py     what the app knows about each model
  power.py    follows sleep / shutdown through logind
  platform.py what differs between Linux, Windows and macOS
  updater.py  checks GitHub and installs new versions
  ui/         GTK 4 + libadwaita interface, theme.py has the themes and the glass look
  cli.py      goveehome-cli
```

Protocol notes are in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Prior work

These projects and docs made this possible and are worth a look:

- Govee's own [LAN API documentation](https://app-h5.govee.com/user-manual/wlan-guide) and
  [developer API](https://developer.govee.com/)
- [govee2mqtt](https://github.com/wez/govee2mqtt) (Home Assistant bridge, great notes on
  the LAN and cloud APIs)
- [homebridge-govee](https://github.com/homebridge-plugins/homebridge-govee) (Bluetooth and
  LAN command reference)
- The HyperHDR and Hyperion communities, for figuring out the DreamView streaming frames
- [GoveeScreen](https://github.com/Baba0bab/GoveeScreen), the Windows app whose screen sync the
  *Whole light* style is ported from
- [govee-h6056](https://tessl.io/registry/jbaruch/govee-h6056) notes on the H6056 segment
  layout

None of them is a complete desktop app with screen sync, which is the gap this fills.

## Disclaimer

Independent project, not affiliated with or endorsed by Govee. "Govee" and "DreamView" are
trademarks of their owner and are only used to describe compatibility.

## License

Eclipse Public License 2.0, see [LICENSE](LICENSE).
