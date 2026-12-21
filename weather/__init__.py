# Weather for the GitHub Universe 2025 badge: today's weather and the next few
# hours where you are (estimated from your public IP address).
#
# Buttons: A / C scroll the hourly strip, B refreshes now, UP opens the
# bedtime settings, HOME returns to the menu. The screen is light by day, dark
# by night and dim at bedtime. Data by Open-Meteo.com (CC BY 4.0); location by freeipapi.com.

import gc
import os

from badgeware import io, Image, State, screen, display
import picovector

import clock
import forecast
import mode
import net
import ui
import wmo

APP_DIR = os.getcwd()   # main.py changes into the app's folder before importing it

# X4 measured sharpest on the badge (about 35 ms a frame, vs 28 ms at X2).
screen.antialias = Image.X4
ui.init(
    picovector.Font.load(APP_DIR + "/weather-icons.af"),
    picovector.Font.load("/system/assets/fonts/MonaSans-Medium.af"),
    "nope",
)

REFRESH_EVERY_MS = 30 * 60 * 1000
GEO_EVERY_MS = 6 * 60 * 60 * 1000
RETRY_MS = (60_000, 120_000, 300_000)
STRIP_SLOTS = 4
STRIP_STEP = 3          # hours per A / C press
WAKE_MS = 30_000        # a button press brightens the bedtime screen this long

# ---- state ----------------------------------------------------------------------

cache = {"place": None, "rec": None, "at": None}
State.load("weather", cache)
# A damaged or hand-edited state file must not stop the app.
if not (isinstance(cache.get("place"), dict) and "lat" in cache["place"] and "lon" in cache["place"]):
    cache["place"] = None
if not forecast.valid(cache.get("rec")):
    cache["rec"] = None
if not isinstance(cache.get("at"), int):
    cache["at"] = None

cfg = {"sleep_from": mode.DEFAULT_FROM, "sleep_to": mode.DEFAULT_TO}
State.load("weather_cfg", cfg)
for _key, _default in (("sleep_from", mode.DEFAULT_FROM), ("sleep_to", mode.DEFAULT_TO)):
    if not mode.valid_minute(cfg.get(_key)):
        cfg[_key] = _default

fetcher = None
shown_state = None       # the refresh step whose label is on screen
failures = 0
next_refresh = 0         # ticks; 0 = refresh as soon as the app starts
last_geo = None          # ticks of the last location lookup
fresh = False            # True once a refresh succeeded in this session
error = None
first = 0                # strip start, in hours after now
settings_open = False
selected = 0             # settings row
woken_until = 0          # ticks; brightened bedtime screen until then
current_mode = None
backlight = None


def start_refresh(ticks):
    global fetcher, shown_state
    want_geo = last_geo is None or ticks - last_geo > GEO_EVERY_MS
    fetcher = net.Refresh(cache["place"], want_geo, ticks)
    shown_state = None


def finish_refresh(ticks):
    global fetcher, failures, next_refresh, last_geo, fresh, error
    if fetcher.state == net.DONE:
        if fetcher.want_geo:
            last_geo = ticks
        cache["place"] = fetcher.place
        cache["rec"] = fetcher.record
        cache["at"] = clock.now(ticks)
        try:
            State.save("weather", cache)
        except OSError as e:
            print("[weather] save failed:", repr(e))
        failures = 0
        fresh = True
        error = None
        next_refresh = ticks + REFRESH_EVERY_MS
    else:
        error = fetcher.error
        next_refresh = ticks + RETRY_MS[min(failures, len(RETRY_MS) - 1)]
        failures += 1
    fetcher = None
    gc.collect()


# ---- view model ------------------------------------------------------------------

def _temp(value):
    return "--" if value is None else "%d°" % round(value)


def _hhmm(epoch, offset):
    if epoch is None:
        return None
    t = clock.civil(epoch, offset)
    return "%02d:%02d" % (t[3], t[4])


def _slot_view(slot, when):
    char, label, key = wmo.lookup(slot["c"], slot["d"] != 0)
    return {"icon": char, "label": label, "tone": key, "day": slot["d"] != 0,
            "temp": _temp(slot["t"]), "when": when}


def build_view(ticks):
    rec, place = cache["rec"], cache["place"]
    now = clock.now(ticks)
    view = {"city": place["city"] if place else None,
            "busy": fetcher is not None,
            "offline": fetcher is None and bool(error) and rec is not None}
    if rec is None:
        view["now"] = None
        if error:
            view["message"], view["failed"] = error, True
            view["lines"] = ("B: try again", "Data: " + forecast.SOURCE)
        else:
            view["message"] = fetcher.label + ".." if fetcher else "Loading.."
            view["lines"] = ("Data: " + forecast.SOURCE,)
        return view

    view["clock"] = _hhmm(now, rec["off"])
    view["now"] = _slot_view(forecast.current(rec, now), "Now")
    day = rec["day"]
    view["today"] = {
        "hi": "H " + _temp(day.get("hi")),
        "lo": "L " + _temp(day.get("lo")),
        "rain": None if day.get("pp") is None else "%d%%" % day["pp"],
    }
    strip = []
    for ahead, slot in forecast.strip(rec, now, first, STRIP_SLOTS):
        when = "Now" if ahead == 0 else "%02d:00" % clock.civil(slot["time"], rec["off"])[3]
        item = _slot_view(slot, when)
        item["now"] = ahead == 0
        strip.append(item)
    view["strip"] = strip
    view["can_left"] = first > 0
    view["can_right"] = first < forecast.max_first(rec, now, STRIP_SLOTS)
    return view


# ---- display mode ------------------------------------------------------------------

def apply_mode(ticks):
    """Pick light / dark / bedtime, then set the palette and backlight if they changed."""
    global current_mode, backlight
    rec = cache["rec"]
    now = clock.now(ticks)
    if rec is None:
        name = mode.pick(None, 0, None, cfg["sleep_from"], cfg["sleep_to"])
    else:
        name = mode.pick(now, rec["off"], rec.get("sun"), cfg["sleep_from"], cfg["sleep_to"])
    if name != current_mode:
        current_mode = name
        ui.set_theme("light" if name == mode.LIGHT else "dark")
    level = mode.BRIGHTNESS[name]
    if name == mode.SLEEP and ticks < woken_until:
        level = mode.BRIGHTNESS[mode.DARK]
    if level != backlight:
        backlight = level
        display.backlight(level)


SETTINGS_ROWS = (("Bedtime from", "sleep_from"), ("Bedtime until", "sleep_to"))
MODE_NAMES = {mode.LIGHT: "Light", mode.DARK: "Dark", mode.SLEEP: "Bedtime"}


def settings_input():
    global settings_open, selected
    if io.BUTTON_UP in io.pressed:
        selected = (selected - 1) % len(SETTINGS_ROWS)
    if io.BUTTON_DOWN in io.pressed:
        selected = (selected + 1) % len(SETTINGS_ROWS)
    key = SETTINGS_ROWS[selected][1]
    if io.BUTTON_A in io.pressed:
        cfg[key] = (cfg[key] - mode.STEP_MIN) % 1440
    if io.BUTTON_C in io.pressed:
        cfg[key] = (cfg[key] + mode.STEP_MIN) % 1440
    if io.BUTTON_B in io.pressed:
        settings_open = False
        try:
            State.save("weather_cfg", cfg)
        except OSError as e:
            print("[weather] save settings failed:", repr(e))


def settings_view():
    return {"rows": [(label, mode.hhmm(cfg[key])) for label, key in SETTINGS_ROWS],
            "selected": selected, "mode": MODE_NAMES.get(current_mode, "")}


def main_input(ticks):
    global first, next_refresh, settings_open, selected
    rec = cache["rec"]
    if rec is not None:
        limit = forecast.max_first(rec, clock.now(ticks), STRIP_SLOTS)
        if io.BUTTON_A in io.pressed:
            first = max(0, first - STRIP_STEP)
        if io.BUTTON_C in io.pressed:
            first = min(limit, first + STRIP_STEP)
        first = min(first, limit)
    if io.BUTTON_B in io.pressed and fetcher is None:
        next_refresh = ticks
    if io.BUTTON_UP in io.pressed:
        settings_open = True
        selected = 0


# ---- app entry points --------------------------------------------------------------

def init():
    pass


def update():
    global shown_state, woken_until
    ticks = io.ticks

    if io.pressed:
        if current_mode == mode.SLEEP and ticks >= woken_until:
            # At bedtime the first press only lights the screen up.
            woken_until = ticks + WAKE_MS
        else:
            woken_until = ticks + WAKE_MS
            if settings_open:
                settings_input()
            else:
                main_input(ticks)

    if fetcher is None and ticks >= next_refresh:
        start_refresh(ticks)
    if fetcher is not None:
        # Show each step's label for one frame before running it: HTTPS calls block.
        if shown_state == fetcher.state:
            fetcher.step(ticks)
            if fetcher.done:
                finish_refresh(ticks)
        else:
            shown_state = fetcher.state

    apply_mode(ticks)
    if settings_open:
        ui.settings(settings_view())
    else:
        ui.draw(build_view(ticks))


def on_exit():
    pass
