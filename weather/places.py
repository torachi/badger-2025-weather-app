# The locations the app shows: "Here" (estimated from the public IP address,
# while Settings > Location is on) followed by up to MAX_CITIES cities.
#
# The city list lives in /state/weather_cities.json as [[name, lat, lon], ...].
# It is edited in Settings > Cities; cities.py is only the starting list.

MAX_CITIES = 4
HERE = "here"     # the key of the IP-based location


def city(name, lat, lon):
    return {"key": name, "name": name, "lat": lat, "lon": lon, "here": False}


def here(place):
    """The "Here" location from a geo.parse() result."""
    return {"key": HERE, "name": place.get("city") or "Here", "lat": place["lat"],
            "lon": place["lon"], "here": True}


def _ok_entry(entry, seen):
    return (isinstance(entry, (list, tuple)) and len(entry) == 3
            and isinstance(entry[0], str) and 0 < len(entry[0]) <= 24
            and entry[0] not in seen and entry[0] != HERE
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in entry[1:])
            and -90 <= entry[1] <= 90 and -180 <= entry[2] <= 180)


def from_saved(entries, defaults):
    """Cities from the saved list; anything odd is skipped. None/empty -> defaults."""
    out, seen = [], set()
    for entry in entries if isinstance(entries, list) else ():
        if _ok_entry(entry, seen):
            seen.add(entry[0])
            out.append(city(*entry))
    if not out and entries is None:
        out = [city(*c) for c in defaults]
    return out[:MAX_CITIES]


def to_saved(cities):
    return [[c["name"], c["lat"], c["lon"]] for c in cities]


def locations(here_place, location_on, cities):
    """Every location in display order: Here first (when on and known), then the cities."""
    out = []
    if location_on and here_place:
        out.append(here(here_place))
    out.extend(cities)
    return out


def move(cities, index, step):
    """Move cities[index] by step (-1 up, +1 down); returns its new index."""
    target = index + step
    if 0 <= index < len(cities) and 0 <= target < len(cities):
        cities[index], cities[target] = cities[target], cities[index]
        return target
    return index
