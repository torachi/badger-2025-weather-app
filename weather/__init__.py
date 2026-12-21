# Weather for the GitHub Universe 2025 badge: today's weather and the next few
# hours where you are (estimated from your public IP address) and in up to four
# cities.
#
# Buttons follow the 2026 app, position for position (A, B, C = Left, Right,
# Select):
#   A / B     move through the hours or days (hold to scroll); on the first
#             slot, tap A to switch hourly / daily, hold it 1 s to refresh
#   UP / DOWN switch location
#   C         open the settings (theme, bedtime, location, cities)
#   HOME      back to the menu
# The screen is light by day, dark by night and dim at bedtime.
# Data by Open-Meteo.com (CC BY 4.0); location by freeipapi.com.

import gc
import os

from badgeware import io, Image, State, screen, display
import picovector

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

import buttons
import clock
import forecast
import mode
import net
import places
import settings
import ui
import wmo
from cities import CITIES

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
HOLD_REFRESH_MS = 1000  # hold A this long on the first hour to refresh
WAKE_MS = 30_000        # a button press brightens the bedtime screen this long

# ---- saved state ------------------------------------------------------------------
# A damaged or hand-edited state file must never stop the app: check everything.

def _ok_place(place):
    return (isinstance(place, dict) and isinstance(place.get("lat"), (int, float))
            and isinstance(place.get("lon"), (int, float)))


cache = {"here": None, "recs": None, "at": None, "last": None}
State.load("weather", cache)
if _ok_place(cache.get("place")) and not cache.get("here"):
    cache["here"] = cache["place"]          # saved by the first, single-location version
    if forecast.valid(cache.get("rec")):
        cache["recs"] = {places.HERE: cache["rec"]}
cache.pop("place", None)
cache.pop("rec", None)
if not _ok_place(cache.get("here")):
    cache["here"] = None
recs = cache.get("recs")
cache["recs"] = {k: r for k, r in recs.items() if forecast.valid(r)} if isinstance(recs, dict) else {}
if not isinstance(cache.get("at"), int):
    cache["at"] = None
if not isinstance(cache.get("last"), str):
    cache["last"] = None

cfg = {"sleep_from": mode.DEFAULT_FROM, "sleep_to": mode.DEFAULT_TO, "theme": mode.AUTO,
       "location": True, "step": "hour"}
State.load("weather_cfg", cfg)
if cfg.get("theme") not in mode.THEMES:
    cfg["theme"] = mode.AUTO
for _key, _default in (("sleep_from", mode.DEFAULT_FROM), ("sleep_to", mode.DEFAULT_TO)):
    if not mode.valid_minute(cfg.get(_key)):
        cfg[_key] = _default
if not isinstance(cfg.get("location"), bool):
    cfg["location"] = True
if cfg.get("step") not in ("hour", "day"):
    cfg["step"] = "hour"

_saved_cities = {"list": None}
State.load("weather_cities", _saved_cities)
cities = places.from_saved(_saved_cities["list"], CITIES)
del _saved_cities
if not cities and not cfg["location"]:
    cfg["location"] = True      # there must be something to show


def _save(name, data):
    try:
        State.save(name, data)
    except OSError as e:
        print("[weather] save %s failed: %r" % (name, e))


# ---- runtime state -----------------------------------------------------------------

fetcher = None
shown_state = None       # the refresh step whose label is on screen
failures = 0
next_refresh = 0         # ticks; 0 = refresh as soon as the app starts
last_geo = None          # ticks of the last location lookup
fresh = False            # True once a refresh succeeded in this session
error = None
first = 0                # strip start, in hours (or days) ahead; kept when switching city
menu = None              # a settings.Settings while the settings are open
woken_until = 0          # ticks; brightened bedtime screen until then
current_mode = None
backlight = None
_first_slot_press = False   # A went down on the first slot: tap toggles, hold refreshes


def locations():
    return places.locations(cache["here"], cfg["location"], cities)


def current_index(locs):
    for i, loc in enumerate(locs):
        if loc["key"] == cache["last"]:
            return i
    return 0


def current_record():
    locs = locations()
    if not locs:
        return None, None, 0, 0
    i = current_index(locs)
    return locs[i], cache["recs"].get(locs[i]["key"]), i, len(locs)


# ---- refresh ------------------------------------------------------------------------

def start_refresh(ticks):
    global fetcher, shown_state
    want_geo = last_geo is None or ticks - last_geo > GEO_EVERY_MS
    fetcher = net.Refresh(cache["here"], want_geo, cities, cfg["location"], ticks)
    shown_state = None


def finish_refresh(ticks):
    global fetcher, failures, next_refresh, last_geo, fresh, error
    if fetcher.state == net.DONE:
        if fetcher.want_geo:
            last_geo = ticks
        if cfg["location"]:
            cache["here"] = fetcher.place
        cache["recs"] = dict(zip(fetcher.keys, fetcher.records))
        cache["at"] = clock.now(ticks)
        _save("weather", cache)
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
            "temp": _temp(slot.get("t")), "when": when}


def build_view(ticks):
    loc, rec, index, count = current_record()
    now = clock.now(ticks)
    view = {"city": loc["name"] if loc else None,
            "here": bool(loc and loc["here"]),
            "pos": "%d/%d" % (index + 1, count) if count > 1 else None,
            "busy": fetcher is not None,
            "offline": fetcher is None and bool(error) and rec is not None}
    if rec is None:
        view["now"] = None
        if error and fetcher is None:
            view["message"], view["failed"] = error, True
            view["lines"] = ("Hold A: try again", "Data: " + forecast.SOURCE)
        else:
            view["message"] = fetcher.label + ".." if fetcher else "Loading.."
            view["lines"] = ("Data: " + forecast.SOURCE,)
        return view

    view["clock"] = _hhmm(now, rec["off"])
    view["now"] = _slot_view(forecast.current(rec, now), "Now")
    day = forecast.today(rec, now)
    view["today"] = {
        "hi": "H " + _temp(day.get("hi")),
        "lo": "L " + _temp(day.get("lo")),
        "rain": None if day.get("pp") is None else "%d%%" % day["pp"],
    }
    daily = cfg["step"] == "day"
    limit = strip_limit(rec, now)
    shown = min(first, limit)
    strip = []
    if daily:
        for ahead, slot in forecast.day_strip(rec, now, shown, STRIP_SLOTS):
            # weekday names for every day ("Today" does not fit the cell);
            # today's cell is highlighted like "Now" in the hourly strip
            when = WEEKDAYS[clock.civil(slot["time"], rec["off"])[5]]
            item = _slot_view(slot, when)
            # "12/3": high / low, without degree signs to fit the cell
            hi, lo = slot["hi"], slot["lo"]
            item["temp"] = "%s/%s" % ("--" if hi is None else round(hi), "--" if lo is None else round(lo))
            item["now"] = ahead == 0
            strip.append(item)
    else:
        for ahead, slot in forecast.strip(rec, now, shown, STRIP_SLOTS):
            when = "Now" if ahead == 0 else "%02d:00" % clock.civil(slot["time"], rec["off"])[3]
            item = _slot_view(slot, when)
            item["now"] = ahead == 0
            strip.append(item)
    view["strip"] = strip
    view["can_left"] = shown > 0
    view["can_right"] = shown < limit
    return view


# ---- display mode ------------------------------------------------------------------

MODE_NAMES = {mode.LIGHT: "Light", mode.DARK: "Dark", mode.SLEEP: "Bedtime"}


def apply_mode(ticks):
    """Pick light / dark / bedtime, then set the palette and backlight if they changed."""
    global current_mode, backlight
    _, rec, _, _ = current_record()
    if rec is None:   # any forecast will do for the time zone and the sun
        rec = next(iter(cache["recs"].values()), None)
    now = clock.now(ticks)
    if rec is None:
        name = mode.pick(None, 0, None, cfg["sleep_from"], cfg["sleep_to"], cfg["theme"])
    else:
        name = mode.pick(now, rec["off"], rec.get("sun"), cfg["sleep_from"], cfg["sleep_to"], cfg["theme"])
    if name != current_mode:
        current_mode = name
        ui.set_theme("light" if name == mode.LIGHT else "dark")
    level = mode.BRIGHTNESS[name]
    if name == mode.SLEEP and ticks < woken_until:
        level = mode.BRIGHTNESS[mode.DARK]
    if level != backlight:
        backlight = level
        display.backlight(level)


# ---- input ------------------------------------------------------------------------

def strip_limit(rec, now):
    if cfg["step"] == "day":
        return forecast.max_first_day(rec, now, STRIP_SLOTS)
    return forecast.max_first(rec, now, STRIP_SLOTS)


def switch_location(step):
    locs = locations()
    if len(locs) > 1:
        cache["last"] = locs[(current_index(locs) + step) % len(locs)]["key"]


def main_input(ticks):
    global first, next_refresh, menu, _first_slot_press
    _, rec, _, _ = current_record()
    if buttons.tapped(io.BUTTON_A):
        _first_slot_press = first == 0
    if rec is not None:
        limit = strip_limit(rec, clock.now(ticks))
        first = min(first, limit)
        if first > 0 and buttons.repeating(io.BUTTON_A, ticks):
            first -= 1
        if buttons.repeating(io.BUTTON_B, ticks):
            first = min(limit, first + 1)
    # Like the 2026 app, on the first slot: hold A for 1 s to refresh, or tap
    # it (let go sooner) to switch between hourly and daily.
    if _first_slot_press:
        if buttons.long_press(io.BUTTON_A, ticks, HOLD_REFRESH_MS):
            _first_slot_press = False
            if fetcher is None:
                next_refresh = ticks
        elif buttons.released(io.BUTTON_A):
            _first_slot_press = False
            cfg["step"] = "day" if cfg["step"] == "hour" else "hour"
            first = 0
    if buttons.tapped(io.BUTTON_UP):
        switch_location(-1)
    if buttons.tapped(io.BUTTON_DOWN):
        switch_location(1)
    if buttons.tapped(io.BUTTON_C):
        menu = settings.Settings(cfg, cities)
        buttons.swallow((io.BUTTON_C,))     # keep holding C from changing a setting


def close_settings(ticks):
    global menu, next_refresh, last_geo
    _save("weather_cfg", cfg)
    if menu.cities_changed:
        _save("weather_cities", {"list": places.to_saved(cities)})
    if menu.location_changed:
        if cfg["location"]:
            last_geo = None                 # look "Here" up again
        else:
            cache["here"] = None            # forget the estimate, as the 2026 app does
            cache["recs"].pop(places.HERE, None)
            _save("weather", cache)
    if (menu.cities_changed or menu.location_changed) and fetcher is None:
        next_refresh = ticks                # fetch the new set of locations now
    menu = None
    gc.collect()


# ---- app entry points --------------------------------------------------------------

def init():
    pass


def update():
    global shown_state, woken_until
    ticks = io.ticks

    buttons.track(ticks)
    if io.pressed:
        if current_mode == mode.SLEEP and ticks >= woken_until:
            # At bedtime the first press only lights the screen up.
            buttons.swallow(io.pressed)
        woken_until = ticks + WAKE_MS
    if buttons.any_activity():
        if io.held:
            woken_until = max(woken_until, ticks + WAKE_MS)
        if menu is not None:
            if menu.input(ticks) == "close":
                close_settings(ticks)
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
    if menu is not None:
        ui.menu(menu.view(MODE_NAMES.get(current_mode, "")))
    else:
        ui.draw(build_view(ticks))


def on_exit():
    # HOME resets the badge: keep the chosen location and hourly / daily.
    _save("weather", cache)
    _save("weather_cfg", cfg)
