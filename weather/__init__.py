# Weather for the GitHub Universe 2025 badge: today's weather and the next few
# hours where you are (estimated from your public IP address) and in up to four
# cities.
#
# Buttons, as in the badge's own apps (A left, B select, C right):
#   A         back through the hours or days; hold 1 s: refresh
#   B         tap: switch hourly / daily; hold 1 s: open the settings
#   C         ahead through the hours or days; hold 1 s: auto scroll, until
#             a tap of A or C
#   UP / DOWN switch location; hold 1 s: auto switch
#   HOME      back to the menu
# The screen is light by day, dark by night and dim at bedtime.
# Data by Open-Meteo.com (CC BY 4.0); location by freeipapi.com.

# First of all, while the heap is still in one piece.
import memory
memory.drop_leftovers()
memory.reserve()

import gc
import os

from badgeware import io, Image, State, screen, display
from machine import Timer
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
    # the big temperature: digits re-flattened from Mona Sans (tools/build_fonts.py),
    # rounder than the badge's MonaSans-Medium.af
    picovector.Font.load(APP_DIR + "/digits.af"),
    # all other text: Mona Sans Bold, which stays solid at small sizes
    picovector.Font.load(APP_DIR + "/sans-bold.af"),
)

REFRESH_EVERY_MS = 30 * 60 * 1000
GEO_EVERY_MS = 6 * 60 * 60 * 1000
RETRY_MS = (5_000, 60_000, 120_000, 300_000)    # the first one is silent: no error shown
LOG_KEEP = 8            # failed refreshes kept in /state/weather_log.json
STRIP_SLOTS = 4
HOLD_REFRESH_MS = 1000  # hold A this long to refresh
HOLD_SETTINGS_MS = 1000 # hold B this long to open the settings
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
       "location": True, "step": "hour", "cycle": 10, "unit": "C", "bar": True}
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
if cfg.get("cycle") not in settings.CYCLE_SECONDS:
    cfg["cycle"] = 10
if cfg.get("unit") not in ("C", "F"):
    cfg["unit"] = "C"
if not isinstance(cfg.get("bar"), bool):
    cfg["bar"] = True

_saved_cities = {"list": None}
State.load("weather_cities", _saved_cities)
cities = places.from_saved(_saved_cities["list"], CITIES)
del _saved_cities
if not cities and not cfg["location"]:
    cfg["location"] = True      # there must be something to show


def _save(name, data):
    memory.release()        # room for the JSON
    try:
        State.save(name, data)
    except (OSError, MemoryError) as e:
        print("[weather] save %s failed: %r" % (name, e))
    finally:
        memory.reserve()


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
# Auto switch, as on the 2026 badge: hold UP or DOWN for AUTO_HOLD_MS to step
# through the locations in that direction every cfg["cycle"] seconds; the next
# press of UP or DOWN only stops it. It is on (DOWN) whenever the app starts.
AUTO_HOLD_MS = 1000
auto_dir = 1             # 0 off, -1 (UP) or 1 (DOWN)
next_cycle = None        # ticks of the next automatic switch (None: set on the first frame)
# Auto scroll: hold C for AUTO_HOLD_MS to glide the strip ahead as an endless
# belt (Now / Today follows the last slot); letting go of A or C stops it
# (a hold of A refreshes instead). With auto switch on too, the strip ends at its last slot instead, and
# that (not cfg["cycle"]) brings the next location, from Now / Today again.
SCROLL_MS_PER_PX = 40    # 25 px a second: a slot every 1.5 s
SCROLL_PAUSE_MS = 1000   # Now / Today, and the last slot with auto switch, stand still this long
SCROLL_MAX_STEP_MS = 120 # a frame that blocked (HTTPS) must not make it jump
scrolling = False
scroll_ms = 0            # time scrolled from Now / Today; below 0 while pausing
scroll_rest = 0          # time stood still on the last slot (auto switch)
scroll_tick = 0          # ticks of the last frame that moved it
current_mode = None
backlight = None
_stop_press = None          # A or C went down during auto scroll: its release stops it
_b_press = False            # B is down: tap switches hourly / daily, hold opens settings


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

_blinking = False


def _blink(_timer):
    if _blinking and ui.blink():
        display.update()


def step_refresh(ticks):
    """Run the fetcher's next step. Clock and HTTPS steps block for up to a few
    seconds, so a timer keeps the refresh dot blinking meanwhile (nothing else
    draws then)."""
    global _blinking
    if fetcher.state == net.WIFI or menu is not None or current_record()[1] is None:
        fetcher.step(ticks)
        return
    _blinking = True
    timer = Timer(period=100, mode=Timer.PERIODIC, callback=_blink)
    try:
        fetcher.step(ticks)
    finally:
        _blinking = False       # a callback already queued must not draw
        timer.deinit()


def start_refresh(ticks):
    global fetcher, shown_state
    want_geo = last_geo is None or ticks - last_geo > GEO_EVERY_MS
    fetcher = net.Refresh(cache["here"], want_geo, cities, cfg["location"], ticks)
    shown_state = None


def log_failure(ticks):
    """Keep why the last few refreshes failed: connecting a computer to look
    restarts the badge, and the reason would be gone."""
    saved = {"log": []}
    State.load("weather_log", saved)
    log = saved["log"] if isinstance(saved.get("log"), list) else []
    log.append({"at": clock.now(ticks), "up": ticks // 1000, "try": failures + 1,
                "error": fetcher.error, "detail": fetcher.detail,
                "free": gc.mem_free(), "reserve": memory.held()})
    _save("weather_log", {"log": log[-LOG_KEEP:]})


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
        try:
            log_failure(ticks)
        except Exception as e:  # noqa: BLE001 - the log must never stop the app
            print("[weather] log failed:", repr(e))
        if failures:            # one failure is often a passing one: try again first
            error = fetcher.error
        next_refresh = ticks + RETRY_MS[min(failures, len(RETRY_MS) - 1)]
        failures += 1
    fetcher = None
    gc.collect()


# ---- view model ------------------------------------------------------------------

def _temp(value):
    """Open-Meteo gives Celsius; shown in cfg["unit"]. The unit letter is only
    beside the big temperature, so every other one is just "12°"."""
    if value is None:
        return "--"
    if cfg["unit"] == "F":
        value = value * 9 / 5 + 32
    return "%d°" % round(value)


def _date_time(epoch, offset):
    """The location's own date and time, "2026-12-26 15:30"."""
    if epoch is None:
        return None
    t = clock.civil(epoch, offset)
    return "%04d-%02d-%02d %02d:%02d" % t[:5]


def _slot_view(slot, when):
    char, label, key = wmo.lookup(slot["c"], slot["d"] != 0)
    return {"icon": char, "label": label, "tone": key, "day": slot["d"] != 0,
            "temp": _temp(slot.get("t")), "when": when}


def _facts(day, current):
    """[(icon, value, unit, tone)]: today's chance of rain, the wind and the
    humidity now; those the forecast lacks are left out."""
    facts = []
    if day.get("pp") is not None:
        facts.append((wmo.UMBRELLA, "%d%%" % day["pp"], "", "rain"))
    if current.get("w") is not None:
        facts.append((wmo.WIND, "%d" % round(current["w"]), "m/s", "cloud"))
    if current.get("rh") is not None:
        facts.append((wmo.DROPLET, "%d%%" % current["rh"], "", "ice"))
    return facts


FACT_MS = 3000           # each fact shows this long: all three within a 10 s auto switch
_fact_key = None         # the location whose facts are showing...
_fact_since = 0          # ...and since when: each location starts from the first


def _fact_index(key, count, ticks):
    global _fact_key, _fact_since
    if key != _fact_key:
        _fact_key, _fact_since = key, ticks
    return (ticks - _fact_since) // FACT_MS % count if count else 0


def build_view(ticks):
    loc, rec, index, count = current_record()
    now = clock.now(ticks)
    view = {"city": loc["name"] if loc else None,
            "here": bool(loc and loc["here"]),
            "ticks": ticks,
            "busy": fetcher is not None,
            "offline": fetcher is None and bool(error) and rec is not None,
            "unit": cfg["unit"],
            "night": current_mode == mode.SLEEP}
    if auto_dir and next_cycle is not None and len(locations()) > 1:
        # share of the wait to the next switch that has passed, for the header bar
        end = scroll_end(ticks)
        if end is None:
            passed = 1 - (next_cycle - ticks) / (cfg["cycle"] * 1000)
        else:
            passed = (SCROLL_PAUSE_MS + scroll_ms + scroll_rest) / (end + 2 * SCROLL_PAUSE_MS)
        view["auto_bar"] = cfg["bar"]
        view["auto"] = max(0.0, min(1.0, passed))
    if rec is None:
        view["now"] = None
        if error and fetcher is None:
            view["message"], view["failed"] = error, True
            view["lines"] = ("Hold A: try again", "Data: " + forecast.SOURCE)
        else:
            view["message"] = fetcher.label + ".." if fetcher else "Loading.."
            view["lines"] = ("Data: " + forecast.SOURCE,)
        return view

    view["clock"] = _date_time(now, rec["off"])
    current = forecast.current(rec, now)
    view["now"] = _slot_view(current, "Now")
    day = forecast.today(rec, now)
    view["hilo"] = "%s/%s" % (_temp(day.get("hi")), _temp(day.get("lo")))
    view["facts"] = _facts(day, current)
    view["fact"] = _fact_index(loc["key"], len(view["facts"]), ticks)
    daily = cfg["step"] == "day"
    limit = strip_limit(rec, now)
    shown = min(first, limit)
    strip = []
    lookup = forecast.day_strip if daily else forecast.strip
    if scrolling and limit > 0:
        # one more cell than fits: the first one is partly out on the left
        start, view["shift"] = scroll_position(limit)
        slots = [lookup(rec, now, (start + i) % (limit + STRIP_SLOTS), 1)[0]
                 for i in range(STRIP_SLOTS + 1)]
    else:
        slots = lookup(rec, now, shown, STRIP_SLOTS)
    if daily:
        for ahead, slot in slots:
            # "Today", then weekday names; today's cell is highlighted like
            # "Now" in the hourly strip ("Today" is about 28 px of the 32)
            when = "Today" if ahead == 0 else WEEKDAYS[clock.civil(slot["time"], rec["off"])[5]]
            item = _slot_view(slot, when)
            # "12°/3°": high / low, as above the strip (ui drops the low if too wide)
            item["temp"] = "%s/%s" % (_temp(slot["hi"]), _temp(slot["lo"]))
            item["now"] = ahead == 0
            strip.append(item)
    else:
        for ahead, slot in slots:
            when = "Now" if ahead == 0 else "%02d:00" % clock.civil(slot["time"], rec["off"])[3]
            item = _slot_view(slot, when)
            item["now"] = ahead == 0
            strip.append(item)
    view["strip"] = strip
    view["can_left"] = shown > 0 and not scrolling
    view["can_right"] = shown < limit and not scrolling
    return view


# ---- display mode ------------------------------------------------------------------

def home_record():
    """The forecast whose time zone and sun set light / dark / bedtime: where
    the badge is (Here), not whichever city is on screen. With Location off,
    the first city stands in for home; failing that, any forecast at all."""
    recs = cache["recs"]
    if cfg["location"] and places.HERE in recs:
        return recs[places.HERE]
    for loc in cities:
        if loc["key"] in recs:
            return recs[loc["key"]]
    return next(iter(recs.values()), None)


def apply_mode(ticks):
    """Pick light / dark / bedtime, then set the palette and backlight if they changed."""
    global current_mode, backlight
    rec = home_record()
    now = clock.now(ticks)
    if rec is None:
        name = mode.pick(None, 0, None, cfg["sleep_from"], cfg["sleep_to"], cfg["theme"])
    else:
        name = mode.pick(now, rec["off"], rec.get("sun"), cfg["sleep_from"], cfg["sleep_to"], cfg["theme"])
    if name != current_mode:
        current_mode = name
        # bedtime: amber only
        ui.set_theme({mode.LIGHT: "light", mode.SLEEP: "night"}.get(name, "dark"))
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


def start_scroll(ticks):
    global scrolling, scroll_ms, scroll_rest, scroll_tick
    scrolling = True
    scroll_rest = 0
    scroll_ms = first * ui.CELL_PITCH * SCROLL_MS_PER_PX
    scroll_tick = ticks


def restart_scroll():
    global first, scroll_ms, scroll_rest
    first = 0
    scroll_rest = 0
    scroll_ms = -SCROLL_PAUSE_MS


def scroll_end(ticks):
    """The scroll_ms at which the last slot is in, when reaching it switches the
    location (auto scroll and auto switch both on); None otherwise."""
    if not (scrolling and auto_dir) or len(locations()) < 2:
        return None
    rec = current_record()[1]
    limit = strip_limit(rec, clock.now(ticks)) if rec is not None else 0
    return limit * ui.CELL_PITCH * SCROLL_MS_PER_PX if limit > 0 else None


def advance_scroll(ticks):
    global scroll_ms, scroll_rest, scroll_tick
    step = min(ticks - scroll_tick, SCROLL_MAX_STEP_MS)
    scroll_tick = ticks
    if menu is not None:            # stands still while the settings are open
        return
    scroll_ms += step
    end = scroll_end(ticks)
    if end is not None and scroll_ms >= end:
        scroll_rest += scroll_ms - end
        scroll_ms = end
        if scroll_rest >= SCROLL_PAUSE_MS:
            switch_location(auto_dir)
            restart_scroll()


def scroll_position(limit):
    """(first slot, pixels it has moved out to the left) on the belt."""
    if limit <= 0:
        return 0, 0                 # every slot is on screen already
    px = max(0, scroll_ms) // SCROLL_MS_PER_PX % ((limit + STRIP_SLOTS) * ui.CELL_PITCH)
    return px // ui.CELL_PITCH, px % ui.CELL_PITCH


def stop_scroll(rec, ticks):
    """Settle on the nearest slot the strip can start from."""
    global scrolling, first
    scrolling = False
    if rec is not None:
        limit = strip_limit(rec, clock.now(ticks))
        start, shift = scroll_position(limit)
        if shift * 2 >= ui.CELL_PITCH:
            start += 1
        first = 0 if start >= limit + STRIP_SLOTS else min(start, limit)


def main_input(ticks):
    global first, next_refresh, menu, _b_press, _stop_press, auto_dir, next_cycle
    _, rec, _, _ = current_record()
    # As in the badge's own apps: A left, C right, B select.
    if scrolling:
        # letting go stops auto scroll; the press that started it does not count
        for button in (io.BUTTON_A, io.BUTTON_C):
            if buttons.tapped(button):
                _stop_press = button
        if _stop_press is not None and buttons.released(_stop_press):
            _stop_press = None
            stop_scroll(rec, ticks)
    elif rec is not None:
        limit = strip_limit(rec, clock.now(ticks))
        first = min(first, limit)
        if buttons.tapped(io.BUTTON_A):
            first = max(0, first - 1)
        if buttons.tapped(io.BUTTON_C):
            first = min(limit, first + 1)
        elif buttons.long_press(io.BUTTON_C, ticks, AUTO_HOLD_MS):
            start_scroll(ticks)
    # hold A for 1 s to refresh, on any slot; auto scroll goes on
    if buttons.long_press(io.BUTTON_A, ticks, HOLD_REFRESH_MS):
        if _stop_press == io.BUTTON_A:
            _stop_press = None
        if fetcher is None:
            next_refresh = ticks
    # B: tap to switch hourly / daily, hold 1 s for the settings
    if buttons.tapped(io.BUTTON_B):
        _b_press = True
    if _b_press:
        if buttons.long_press(io.BUTTON_B, ticks, HOLD_SETTINGS_MS):
            _b_press = False
            menu = settings.Settings(cfg, cities)
            buttons.swallow((io.BUTTON_B,))     # keep the held B from choosing a row
        elif buttons.released(io.BUTTON_B):
            _b_press = False
            cfg["step"] = "day" if cfg["step"] == "hour" else "hour"
            first = 0
            if scrolling:
                restart_scroll()
    for button, step in ((io.BUTTON_UP, -1), (io.BUTTON_DOWN, 1)):
        if buttons.tapped(button):
            if auto_dir:
                auto_dir = 0                    # this press only stops auto switch
                buttons.swallow((button,))
            else:
                switch_location(step)
        elif buttons.long_press(button, ticks, AUTO_HOLD_MS) and len(locations()) > 1:
            auto_dir = step
            next_cycle = ticks + cfg["cycle"] * 1000
            if scrolling:
                restart_scroll()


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
    global shown_state, woken_until, next_cycle
    ticks = io.ticks

    buttons.track(ticks)
    if io.pressed:
        if current_mode == mode.SLEEP and ticks >= woken_until:
            # At bedtime the first press only lights the screen up.
            buttons.swallow(io.pressed)
        woken_until = ticks + WAKE_MS
    if auto_dir:
        if menu is not None or next_cycle is None or scroll_end(ticks) is not None:
            # wait afresh (start, settings closing, auto scroll stopping)
            next_cycle = ticks + cfg["cycle"] * 1000
        elif ticks >= next_cycle:
            switch_location(auto_dir)
            next_cycle = ticks + cfg["cycle"] * 1000
            if scrolling and len(locations()) > 1:
                restart_scroll()
    if scrolling:
        advance_scroll(ticks)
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
            step_refresh(ticks)
            if fetcher.done:
                finish_refresh(ticks)
        else:
            shown_state = fetcher.state

    apply_mode(ticks)
    if menu is not None:
        ui.menu(menu.view())
    else:
        ui.draw(build_view(ticks))


def on_exit():
    # HOME resets the badge: keep the chosen location and hourly / daily.
    _save("weather", cache)
    _save("weather_cfg", cfg)
