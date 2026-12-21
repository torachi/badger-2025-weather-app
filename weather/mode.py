# Display modes: light by day, dark by night, and a dim bedtime mode between
# two times the user sets. Each mode has its own screen brightness.
#
# Day and night come from Open-Meteo's sunrise and sunset. They are compared
# as local times of day, so a forecast cached yesterday still works today.

import clock

LIGHT, DARK, SLEEP = "light", "dark", "sleep"
AUTO = "auto"
THEMES = (AUTO, LIGHT, DARK)   # Settings > Theme: follow the sun, or fixed

# Backlight, 0..1. On the 2025 badge the screen goes dark at 0.42 and below,
# so the usable range is about 0.43..1.0. Bedtime 0.45 (amber only) was judged comfortable
# on the badge; dark sits between it and the full brightness of light mode.
BRIGHTNESS = {LIGHT: 1.0, DARK: 0.75, SLEEP: 0.45}

STEP_MIN = 15                 # bedtime times: a tap moves 15 minutes...
FAST_STEP_MIN = 60            # ...and holding the button moves an hour at a time
DEFAULT_FROM = 23 * 60        # 23:00
DEFAULT_TO = 7 * 60           # 07:00


def minute_of_day(epoch, offset):
    t = clock.civil(epoch, offset)
    return t[3] * 60 + t[4]


def in_window(minute, start, end):
    """True if `minute` is in [start, end), which may wrap past midnight."""
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def pick(now, offset, sun, sleep_from, sleep_to, theme=AUTO):
    """The mode for Unix time `now` (None when the clock is unknown).

    Bedtime wins over every theme; a fixed theme skips the sunrise check."""
    if now is not None and in_window(minute_of_day(now, offset), sleep_from, sleep_to):
        return SLEEP
    if theme in (LIGHT, DARK):
        return theme
    if now is None:
        return DARK
    minute = minute_of_day(now, offset)
    if sun:
        rise = minute_of_day(sun[0], offset)
        set_ = minute_of_day(sun[1], offset)
        if in_window(minute, rise, set_):
            return LIGHT
    return DARK


def hhmm(minute):
    return "%02d:%02d" % (minute // 60, minute % 60)


def valid_minute(value):
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1440 and value % STEP_MIN == 0
