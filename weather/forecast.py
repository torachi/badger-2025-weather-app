# Open-Meteo forecast: request building, parsing into compact per-location
# records, and the lookups behind the screen.
#
# All locations come from one request (comma-separated coordinates); Open-Meteo
# then answers with a JSON array in request order (an object for one location).
#
# Times are requested as Unix seconds (timeformat=unixtime) and shown using the
# location's utc_offset_seconds (timezone=auto). The request is kept small
# (about 1.4 KB a location) because the 2025 badge has about 200 KB of RAM.
# Data: Open-Meteo.com, CC BY 4.0.

BASE = "https://api.open-meteo.com/v1/forecast"
SOURCE = "Open-Meteo.com"
HOURS = 24          # hourly slots fetched (the strip scrolls through them)
DAYS = 7            # daily slots fetched (the strip's daily view)

CURRENT = ("temperature_2m", "weather_code", "is_day", "relative_humidity_2m", "wind_speed_10m")
HOURLY = ("temperature_2m", "weather_code", "is_day", "precipitation_probability")
DAILY = ("weather_code", "temperature_2m_max", "temperature_2m_min", "precipitation_probability_max")
# Sunrise and sunset (Unix seconds) pick the light or dark theme.
SUN = ("sunrise", "sunset")

# Short keys keep the cached JSON and the in-memory lists small.
_SHORT = {
    "temperature_2m": "t", "weather_code": "c", "is_day": "d",
    "precipitation_probability": "pp", "temperature_2m_max": "hi",
    "temperature_2m_min": "lo", "precipitation_probability_max": "pp",
    "relative_humidity_2m": "rh", "wind_speed_10m": "w",
}
_INTS = ("c", "d", "pp", "rh")


def _fmt_coord(value):
    text = "%.2f" % value
    return text.rstrip("0").rstrip(".") if "." in text else text


def build_url(points):
    """points: [(lat, lon), ...] -> one forecast URL for all of them."""
    lats = ",".join(_fmt_coord(p[0]) for p in points)
    lons = ",".join(_fmt_coord(p[1]) for p in points)
    return (BASE + "?latitude=" + lats + "&longitude=" + lons +
            "&current=" + ",".join(CURRENT) +
            "&hourly=" + ",".join(HOURLY) +
            "&daily=" + ",".join(DAILY + SUN) +
            "&forecast_hours=%d&forecast_days=%d" % (HOURS, DAYS) +
            "&wind_speed_unit=ms&timezone=auto&timeformat=unixtime")


# Responses are untrusted (see net.py): keep only finite values in a range no
# real forecast leaves, so formatting can never fail on inf, nan or 1e300.
_LIMIT = 10000


def _num(value, key):
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    if value - value != 0 or not -_LIMIT < value < _LIMIT:   # nan or inf, or absurd
        return None
    if key in _INTS:
        return int(value)
    return round(value, 1)


def _time(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value - value != 0:
        raise ValueError("bad time value")
    value = int(value)
    if not 0 < value < 4102444800:   # 1970 .. 2100
        raise ValueError("time out of range")
    return value


def _series(block, names, limit):
    if not isinstance(block, dict) or not isinstance(block.get("time"), list):
        raise ValueError("missing time series")
    times = [_time(t) for t in block["time"][:limit]]
    if not times:
        raise ValueError("empty time series")
    out = {"time": times}
    for name in names:
        values = block.get(name)
        key = _SHORT[name]
        if not isinstance(values, list) or len(values) < len(times):
            values = [None] * len(times)
        out[key] = [_num(v, key) for v in values[:len(times)]]
    return out


def _sun(daily):
    """[sunrise, sunset] for the first day, or None (polar day/night, bad data)."""
    out = []
    for name in SUN:
        values = daily.get(name) if isinstance(daily, dict) else None
        try:
            out.append(_time(values[0]))
        except (TypeError, IndexError, ValueError):
            return None
    return out if out[0] < out[1] else None


def parse_many(payload, count):
    """Open-Meteo JSON for `count` locations -> list of records, in request order."""
    if isinstance(payload, dict) and payload.get("error"):
        raise ValueError(str(payload.get("reason", "API error"))[:60])
    entries = payload if isinstance(payload, list) else [payload]
    if len(entries) != count:
        raise ValueError("expected %d locations, got %d" % (count, len(entries)))
    return [parse(entry) for entry in entries]


def parse(payload):
    """Open-Meteo JSON for one location -> record {off, now, h, day, sun}."""
    if not isinstance(payload, dict):
        raise ValueError("forecast is not an object")
    if payload.get("error"):
        raise ValueError(str(payload.get("reason", "API error"))[:60])
    offset = payload.get("utc_offset_seconds")
    if isinstance(offset, bool) or not isinstance(offset, int) or not -50400 <= offset <= 50400:
        raise ValueError("bad utc offset")
    record = {
        "off": offset,
        "h": _series(payload.get("hourly"), HOURLY, HOURS),
        "days": _series(payload.get("daily"), DAILY, DAYS),
        "sun": _sun(payload.get("daily")),
        "now": None,
    }
    current = payload.get("current")
    if isinstance(current, dict) and current.get("time") is not None:
        now = {"time": _time(current["time"])}
        for name in CURRENT:
            key = _SHORT[name]
            now[key] = _num(current.get(name), key)
        record["now"] = now
    return record


def valid(record):
    """True if a cached record (from /state) still has the expected shape."""
    try:
        h = record["h"]
        n = len(h["time"])
        days = record["days"]
        m = len(days["time"])
        return (n > 0 and all(len(h[k]) == n for k in ("t", "c", "d", "pp"))
                and m > 0 and all(len(days[k]) == m for k in ("c", "hi", "lo", "pp"))
                and isinstance(record["off"], int))
    except (KeyError, TypeError):
        return False


# ---- lookups --------------------------------------------------------------------

def hour_index(record, now):
    """Index of the hourly slot containing `now` (clamped), 0 when time is unknown."""
    times = record["h"]["time"]
    if now is None:
        return 0
    return max(0, min(len(times) - 1, (now - times[0]) // 3600))


def hour_slot(record, index):
    h = record["h"]
    index = max(0, min(len(h["time"]) - 1, index))
    return {"time": h["time"][index], "t": h["t"][index], "c": h["c"][index],
            "d": h["d"][index], "pp": h["pp"][index]}


def current(record, now):
    """Conditions now: the API's "current" block if fresh, else the hourly slot
    (which has no humidity "rh" or wind "w")."""
    cur = record.get("now")
    if cur and (now is None or abs(now - cur["time"]) < 5400):
        slot = hour_slot(record, hour_index(record, now))
        for key in ("t", "c", "d", "rh", "w"):
            if cur.get(key) is not None:
                slot[key] = cur[key]
        slot["time"] = cur["time"]
        return slot
    return hour_slot(record, hour_index(record, now))


def strip(record, now, first, count):
    """[(index, slot), ...] for `count` hours starting `first` hours after now."""
    base = hour_index(record, now)
    last = len(record["h"]["time"]) - 1
    out = []
    for index in range(base + first, min(base + first + count, last + 1)):
        out.append((index - base, hour_slot(record, index)))
    return out


def max_first(record, now, count):
    """Largest strip start so the strip stays full."""
    return max(0, len(record["h"]["time"]) - hour_index(record, now) - count)


# ---- daily -------------------------------------------------------------------------

def day_index(record, now):
    """Index of today's daily slot (clamped), 0 when time is unknown.

    Daily times are local midnights as Unix seconds, so compare local dates."""
    times = record["days"]["time"]
    if now is None:
        return 0
    off = record["off"]
    index = (now + off) // 86400 - (times[0] + off) // 86400
    return max(0, min(len(times) - 1, index))


def day_slot(record, index):
    days = record["days"]
    index = max(0, min(len(days["time"]) - 1, index))
    return {"time": days["time"][index], "c": days["c"][index], "hi": days["hi"][index],
            "lo": days["lo"][index], "pp": days["pp"][index], "d": 1}


def today(record, now):
    return day_slot(record, day_index(record, now))


def day_strip(record, now, first, count):
    """[(days ahead, slot), ...] for `count` days starting `first` days after today."""
    base = day_index(record, now)
    last = len(record["days"]["time"]) - 1
    return [(i - base, day_slot(record, i))
            for i in range(base + first, min(base + first + count, last + 1))]


def max_first_day(record, now, count):
    return max(0, len(record["days"]["time"]) - day_index(record, now) - count)
