# The starting city list. Once you change the list in Settings > Cities it is
# kept in /state/weather_cities.json and this file is no longer read.
#
# Each entry is (display name, latitude, longitude). Names must be plain ASCII
# (the badge fonts have no Japanese glyphs). At most 4 entries are used; with
# "Here" (the location estimated from the public IP address) that makes 5
# locations, fetched from Open-Meteo in one request.

CITIES = [
    ("Tokyo", 35.6895, 139.69171),
    ("Osaka", 34.69379, 135.50107),
]
