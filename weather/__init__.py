# Weather for the GitHub Universe 2025 badge: today's weather and the next few
# hours where you are (estimated from your public IP address).
#
# Buttons: A / C scroll the hourly strip, B refreshes now, HOME returns to the
# menu. Data by Open-Meteo.com (CC BY 4.0); location by freeipapi.com.

import gc
import os

from badgeware import io, Image, State, screen
import picovector

import clock
import forecast
import net
import ui
import wmo

APP_DIR = os.getcwd()   # main.py changes into the app's folder before importing it

screen.antialias = Image.X2
ui.init(
    picovector.Font.load(APP_DIR + "/weather-icons.af"),
    picovector.Font.load("/system/assets/fonts/MonaSans-Medium.af"),
)

REFRESH_EVERY_MS = 30 * 60 * 1000
GEO_EVERY_MS = 6 * 60 * 60 * 1000
RETRY_MS = (60_000, 120_000, 300_000)
STRIP_SLOTS = 5
STRIP_STEP = 3          # hours per A / C press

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

fetcher = None
shown_state = None       # the refresh step whose label is on screen
failures = 0
next_refresh = 0         # ticks; 0 = refresh as soon as the app starts
last_geo = None          # ticks of the last location lookup
fresh = False            # True once a refresh succeeded in this session
error = None
first = 0                # strip start, in hours after now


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
    view = {"city": place["city"] if place else None}
    if fetcher is not None:
        view["status"] = fetcher.label + "..."
    elif error and rec:
        view["status"] = "Offline"
        view["offline"] = True
        if cache["at"]:
            view["status"] += " · " + _hhmm(cache["at"], rec["off"])
    elif rec and cache["at"]:
        view["status"] = ("Updated " if fresh else "Saved ") + _hhmm(cache["at"], rec["off"])
    if rec is None:
        view["now"] = None
        if error:
            view["message"], view["failed"] = error, True
            view["hint"] = "B: try again"
        else:
            view["message"] = "Loading..."
        return view

    view["clock"] = _hhmm(now, rec["off"])
    view["now"] = _slot_view(forecast.current(rec, now), "Now")
    day = rec["day"]
    view["today"] = {
        "hilo": "H %s  L %s" % (_temp(day.get("hi")), _temp(day.get("lo"))),
        "rain": None if day.get("pp") is None else "Rain %d%%" % day["pp"],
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


# ---- app entry points --------------------------------------------------------------

def init():
    pass


def update():
    global first, shown_state, next_refresh
    ticks = io.ticks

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

    ui.draw(build_view(ticks))


def on_exit():
    pass
