# One refresh as a small state machine: Wi-Fi, NTP, IP location, forecast.
#
# The app calls step() once per frame, so the screen can show what is
# happening between steps. Wi-Fi is polled without blocking; NTP and each
# HTTPS request block for a few seconds (the responses are small).
#
# Responses are untrusted: the badge does not verify TLS certificates, so on a
# hostile network anyone can answer. Every body is size-capped and validated.

import gc
import json

import clock
import forecast
import geo
import memory
import places

MAX_FORECAST_BYTES = 32 * 1024    # a real response is about 1.4 KB a location
MAX_GEO_BYTES = 4 * 1024          # a real response is about 0.4 KB
CHUNK = 512
WIFI_TIMEOUT_MS = 20000
WIFI_AGAIN_MS = 2000              # at least this long between two tries to join

WIFI, SYNC, GEO, FORECAST, DONE, FAILED = range(6)
LABELS = {
    WIFI: "Connecting Wi-Fi",
    SYNC: "Syncing clock",
    GEO: "Finding location",
    FORECAST: "Getting forecast",
}

try:
    import network
    from urllib.urequest import urlopen
except ImportError:  # desktop tests
    network = None
    urlopen = None

_ntp_done = False


def read_chunks(stream, limit):
    """The body in pieces, but never more than `limit` bytes (ValueError if longer)."""
    parts = []
    size = 0
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        size += len(chunk)
        if size > limit:
            raise ValueError("response too large")
        parts.append(chunk)
    return parts


def read_limited(stream, limit):
    return b"".join(read_chunks(stream, limit))


def get_json(url, limit):
    memory.release()        # room for TLS
    try:
        return _fetch_json(url, limit)
    finally:
        memory.reserve()


def _fetch_json(url, limit):
    stream = urlopen(url)
    try:
        parts = read_chunks(stream, limit)
    finally:
        stream.close()
    # Five locations are about 10 KB: join them only once TLS has let go of its
    # buffers, or there is no block of that size.
    stream = None
    gc.collect()
    body = b"".join(parts)
    parts = None
    return json.loads(body)


def wifi_secrets():
    # secrets.py lives in / (or /system); the app runs from its own folder.
    import sys
    for folder in ("/", "/system"):
        if folder not in sys.path:
            sys.path.append(folder)
    try:
        from secrets import WIFI_SSID, WIFI_PASSWORD
    except ImportError:
        return None
    if not WIFI_SSID:
        return None
    return WIFI_SSID, WIFI_PASSWORD


class Refresh:
    """Fetch the forecast for "Here" (when location_on) and the cities in one request.

    `place` is the last known "Here" ({lat, lon, city}); it is looked up again
    first when want_geo is set or it is unknown. Results: place, keys, records."""

    def __init__(self, place, want_geo, cities, location_on, ticks):
        self.state = WIFI
        self.place = place
        self.cities = list(cities)
        self.location_on = location_on
        self.want_geo = location_on and (want_geo or place is None)
        self.keys = []
        self.records = []
        self.error = None
        self.detail = ""        # what went wrong and where, for the failure log
        self._started = ticks
        self._wlan = None
        self._joins = 0
        self._joined = ticks
        self._ticks = ticks

    @property
    def done(self):
        return self.state in (DONE, FAILED)

    @property
    def label(self):
        return LABELS.get(self.state, "")

    def step(self, ticks):
        self._ticks = ticks
        try:
            if self.state == WIFI:
                self._step_wifi(ticks)
            elif self.state == SYNC:
                self._step_sync()
            elif self.state == GEO:
                self._step_geo()
            elif self.state == FORECAST:
                self._step_forecast()
        except Exception as e:  # noqa: BLE001 - never crash the app on network trouble
            print("[weather] refresh failed:", repr(e))
            self._fail("Network error", repr(e))

    def _step_wifi(self, ticks):
        if network is None:
            raise OSError("no network module")
        if self._wlan is None:
            creds = wifi_secrets()
            if creds is None:
                self._fail("No Wi-Fi in secrets.py")
                return
            self._wlan = network.WLAN(network.STA_IF)
            self._wlan.active(True)
            if not self._wlan.isconnected():
                self._join(creds, ticks)
        if self._wlan.isconnected():
            self.state = SYNC
        elif ticks - self._started > WIFI_TIMEOUT_MS:
            self._fail("No Wi-Fi", "status %s, %d tries" % (self._wlan.status(), self._joins))
        elif self._wlan.status() < 0 and ticks - self._joined >= WIFI_AGAIN_MS:
            # Joining often fails once after a reset (3 times in 7 on the badge,
            # after 3 s) and the radio does not try again by itself.
            self._join(wifi_secrets(), ticks)

    def _join(self, creds, ticks):
        self._joins += 1
        self._joined = ticks
        self._wlan.connect(*creds)

    def _step_sync(self):
        global _ntp_done
        if not _ntp_done:
            try:
                import ntptime
                ntptime.settime()
                _ntp_done = True
                clock.mark_synced()
            except Exception as e:  # noqa: BLE001 - the forecast time is the fallback
                print("[weather] ntp failed:", repr(e))
        self.state = GEO if self.want_geo else FORECAST

    def _step_geo(self):
        found = None
        try:
            found = geo.parse(get_json(geo.URL, MAX_GEO_BYTES))
        except Exception as e:  # noqa: BLE001
            print("[weather] geo failed:", repr(e))
        if found is not None:
            self.place = found
        elif self.place is None and not self.cities:
            self._fail("Location not found")
            return
        # Without a location the cities still load; "Here" is simply missing.
        self.state = FORECAST

    def _step_forecast(self):
        locs = places.locations(self.place, self.location_on, self.cities)
        if not locs:
            self._fail("No locations")
            return
        url = forecast.build_url([(loc["lat"], loc["lon"]) for loc in locs])
        self.records = forecast.parse_many(get_json(url, MAX_FORECAST_BYTES), len(locs))
        self.keys = [loc["key"] for loc in locs]
        first = self.records[0]
        if first["now"]:
            clock.anchor(first["now"]["time"], self._ticks)
        self.state = DONE

    def _fail(self, message, detail=""):
        self.error = message
        self.detail = ("%s: %s" % (self.label, detail))[:80]
        self.state = FAILED
