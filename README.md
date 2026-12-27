# Weather for the GitHub Universe 2025 badge

A weather app for the [GitHub Universe 2025 badge](https://github.com/badger/home)
(a custom Pimoroni Tufty 2350). It shows today's weather and the next hours or
days where you are, estimated from your public IP address, and in up to four
cities. It is a port of
[badger-2026-weather-app](https://github.com/torachi/badger-2026-weather-app),
redesigned for the 2025 badge's smaller screen and memory.

[日本語版 README](README.ja.md)

## Features

- **Today at a glance.** Current conditions in words, today's high and low, the
  chance of rain, wind and humidity in turn, and a strip of the next 4 hours (scroll through 24) or days (7).
- **Here + up to 4 cities.** "Here" comes from your public IP address
  ([freeipapi.com](https://freeipapi.com/)) and can be switched off. Cities are
  added on the badge from a built-in list of about 100.
- **Auto switch.** The locations step by themselves from the moment the app
  opens; press UP or DOWN to stop, hold either for 1 s to start again.
- **Auto scroll.** Hold C for 1 s and the hourly or daily strip glides by
  as an endless loop; press A or C to stop. With auto switch on too, it
  goes to the last slot, then on to the next location from Now / Today.
- **°C or °F.**
- **Light by day, dark by night, dim at bedtime.** The theme follows sunrise
  and sunset where you are (or stays light or dark), and each mode sets its
  own backlight.
- **Readable on 160x120.** Text is Mona Sans Bold, whose strokes stay solid at
  small sizes; the big temperature has rounder digits built from Mona Sans.
- **Works offline.** The last forecast and your settings live in `/state`.
  Beside the Open-Meteo.com credit, a blinking dot means refreshing and a
  steady × that the last refresh failed.
- **One small request.** All locations come from one
  [Open-Meteo](https://open-meteo.com/) request, about 2 KB a location.

## Requirements

- A GitHub Universe 2025 badge with its stock firmware (tested on the
  2025-10-20 build, MicroPython 1.26.0).
- Wi-Fi details in `secrets.py` on the badge (`WIFI_SSID`, `WIFI_PASSWORD`).
- Internet access to `api.open-meteo.com` and `free.freeipapi.com`.

This app does not run on the Universe 2026 badge; use
[badger-2026-weather-app](https://github.com/torachi/badger-2026-weather-app)
there.

## Install

1. Connect the badge to your computer with a USB-C cable.
2. Press **RESET** on the back twice quickly. The badge shows the USB Disk Mode
   screen and appears as a drive named **BADGER**.
3. Copy the `weather` folder of this repository into the drive's `apps` folder:

   ```bash
   git clone https://github.com/torachi/badger-2025-weather-app.git
   cp -R badger-2025-weather-app/weather /Volumes/BADGER/apps/
   diskutil eject /Volumes/BADGER      # macOS; then press RESET once
   ```

   On Linux the drive is usually under `/media/$USER/BADGER`; on Windows it is
   a new drive letter.
4. Open **weather** from the badge menu.

## Buttons

The buttons are A, B and C along the bottom and UP and DOWN on the right. As
in the badge's own apps, A is left, B is select and C is right.

| Button | Main screen | Settings |
| --- | --- | --- |
| A | One hour (or day) back. Hold 1 s: refresh | On a value row, the previous value. In a submenu, back |
| B | Tap: switch hourly / daily. Hold 1 s: open the settings | Tap: choose the row. Hold 1 s: back; on the first screen, save and close |
| C | One hour (or day) ahead. Hold 1 s: smooth auto scroll, a slot every 1.5 s, on to Now / Today after the end; a tap of A or C stops it, holding A refreshes without stopping | On a value row, the next value. Elsewhere, open or choose |
| UP / DOWN | Switch location. Auto switch is on when the app opens (AUTO in the header, a bar under it counts to the next switch, hidden at bedtime); a press stops it, holding 1 s starts it in that direction | Choose a row (hold to scroll) |
| HOME | Back to the badge menu | |

The settings screens label A, B and C right above the buttons, and show what
holding B does at the top right.

## Settings

| Item | Values |
| --- | --- |
| Theme | Auto (light from sunrise to sunset), Light, Dark |
| Bedtime from / until | The dim bedtime period; a tap moves 15 minutes, holding moves an hour at a time (default 23:00 to 07:00) |
| Location | On / Off: the IP-based "Here". Off deletes the stored estimate |
| Units | °C / °F. Only the big temperature shows the letter |
| Auto switch | Seconds per location while auto switch runs: 10 (default), 20, 30, 60. Not used during auto scroll, which switches at the end of the strip |
| Auto bar | On (default) / Off: the bar under the header that counts to the next switch (the AUTO tag stays) |
| Cities | Add (by region), move up, move down, remove; up to 4 |

There is always at least one location: the last city stays while Location is
off, and Location stays on while there are no cities. Changes to cities or
Location fetch the forecast again when the settings close.

## Display modes

| Mode | When | Backlight |
| --- | --- | --- |
| Light | Sunrise to sunset (Theme Auto), or always (Theme Light) | 100 % |
| Dark | Night (Theme Auto), or always (Theme Dark) | 75 % |
| Bedtime | Between the bedtime times, whatever the theme | 50 % |

Sunrise, sunset and the bedtime times are those of where you are ("Here"), not
of the city on screen; with Location off, the first city stands in.

At bedtime the first button press only brightens the screen (to 75 % for 30
seconds); it does nothing else.

## Differences from the 2026 app

| | 2026 app | This app |
| --- | --- | --- |
| Screen | 320x240 | 160x120 |
| Locations | Here + 7 cities | Here + 4 cities |
| Strip | 7 slots, 48 hours or 7 days | 4 slots, 24 hours or 7 days |
| Units | °C / °F | °C / °F |
| 12h clock, screenshot | Yes | No (24h) |
| Light theme, bedtime mode | No | Yes |
| Settings | Select opens, Left goes back | Hold B to open and to go back; C chooses, A goes back in submenus |

## How it works

| File | Role |
| --- | --- |
| `weather/__init__.py` | App state, input, refresh scheduling and the view model |
| `weather/net.py` | One refresh as a per-frame state machine: Wi-Fi, NTP, IP location, forecast |
| `weather/memory.py` | Sets memory aside for HTTPS before anything else loads |
| `weather/forecast.py` | Open-Meteo request and parsing, hourly and daily lookups |
| `weather/settings.py`, `weather/buttons.py` | Settings menus; taps, repeats and long presses |
| `weather/places.py`, `weather/catalog.py`, `weather/cities.py` | The city list, the cities offered, the starting list |
| `weather/mode.py` | Light, dark and bedtime, and their backlight |
| `weather/ui.py` | Drawing (160x120) |
| `weather/geo.py`, `weather/clock.py`, `weather/wmo.py` | From the 2026 app: IP location, calendar maths, weather codes |

Things learned on the 2025 badge:

- Apps draw at 160x120, doubled to the 320x240 screen. The badge has no PSRAM
  (its pin is button B), so about 200 KB of RAM is free and a 320x240 frame
  buffer does not fit.
- Small text in the badge's MonaSans Medium is blurry at this size; pixel
  fonts are sharp but thin. Mona Sans Bold with anti-aliasing X4 (about 35 ms
  a frame) read best. The built-in MonaSans flattens the round bottoms of the
  digits, so the big temperature uses its own digits.
- The screen turns off at a backlight of 42 % or less.
- The clock reads 2000-01-01 until it is set, so the app uses NTP, or the
  forecast's own timestamp when NTP fails.

## Security

See [SECURITY.md](SECURITY.md). In short: the badge does not verify TLS
certificates, so the app treats every response as untrusted (size caps, value
checks, no crash on bad data).

## Privacy

| Recipient | What it receives |
| --- | --- |
| [freeipapi.com](https://freeipapi.com/privacy) (only while Location is on) | Your public IP address |
| [Open-Meteo](https://open-meteo.com/en/terms) | Your public IP address and the coordinates of every location shown, including "Here" |

- "Here" is rounded to 2 decimal places (about 1 km) before it is stored or
  sent. It is approximate by nature: usually your provider's nearest point of
  presence, not your address.
- On the badge, `/state/weather.json` holds the "Here" city, its rounded
  coordinates and the cached forecasts; `/state/weather_cfg.json` your
  settings; `/state/weather_cities.json` your cities;
  `/state/weather_log.json` when and why the last 8 failed refreshes failed
  (no location). Turning Location off
  deletes the "Here" entry and stops the lookup.
- The app sends no analytics and has no accounts.

## Development

```bash
python3 -m unittest discover -s tests -v       # logic and settings tests, standard library only
python3 -m pip install -r requirements-dev.txt  # Python 3.10+, only to rebuild the icon font
python3 tools/build_weather_icons.py
python3 tools/build_app_icon.py                 # the menu icon, pixel art; standard library only
python3 tools/build_fonts.py MonaSans-Medium.ttf weather/digits.af       # from github/mona-sans
python3 tools/build_fonts.py MonaSans-Bold.ttf weather/sans-bold.af --ascii
```

The tests drive the settings menus with simulated button presses, so they run
without a badge. To try a change on a badge without disk mode, copy the
`weather` files to a folder on the badge's writable root with `mpremote` and
run them from there.

## Credits and licence

- **Code**: [MIT](LICENSE), © 2026 torachi.
- **Weather data**: [Weather data by Open-Meteo.com](https://open-meteo.com/),
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The app rounds the
  values. The badge credits Open-Meteo.com on every forecast screen.
  Open-Meteo's free API is for [non-commercial use](https://open-meteo.com/en/terms)
  only.
- **IP location**: [freeipapi.com](https://freeipapi.com/) (free plan).
- **Icons**: [Font Awesome Free](https://fontawesome.com/) 7.3.1 by Fonticons,
  Inc., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted by
  `tools/build_weather_icons.py`; see
  [`weather/ICONS_LICENSE.txt`](weather/ICONS_LICENSE.txt). Font Awesome does
  not endorse this project.
- **Test fixtures** contain Open-Meteo data (CC BY 4.0); see
  [`tests/fixtures/README.md`](tests/fixtures/README.md).
- **Fonts**: `weather/digits.af` and `weather/sans-bold.af` are converted
  from [Mona Sans](https://github.com/github/mona-sans) by GitHub,
  [SIL Open Font License 1.1](https://openfontlicense.org/); as modified
  versions they are not named Mona Sans. See
  [`weather/FONT_LICENSE.txt`](weather/FONT_LICENSE.txt). The badge runtime
  comes with the badge firmware and is not included here.
- Built for the badge from [badger/home](https://github.com/badger/home) (MIT)
  and Pimoroni's [Tufty 2350](https://shop.pimoroni.com/products/tufty-2350);
  no code from either is included.
