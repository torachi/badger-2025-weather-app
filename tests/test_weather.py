"""Weather app logic: Open-Meteo parsing, lookups, IP location and net helpers.

tests/fixtures/open_meteo.json is a real response for Tokyo (35.68, 139.69)
fetched with the app's request on 2026-12-21; freeipapi.json is a real
location response with identifying fields replaced.
"""

import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT / "weather"))

import clock  # noqa: E402
import forecast  # noqa: E402
import geo  # noqa: E402
import net  # noqa: E402
import wmo  # noqa: E402


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


OM = load("open_meteo.json")


class ForecastTest(unittest.TestCase):
    def setUp(self):
        self.rec = forecast.parse(OM)
        self.now = OM["current"]["time"]

    def test_url_is_small_and_rounded(self):
        url = forecast.build_url(35.6812, 139.7671)
        self.assertIn("latitude=35.68&longitude=139.77", url)
        self.assertIn("forecast_hours=24&forecast_days=1", url)

    def test_parse_shape(self):
        self.assertEqual(self.rec["off"], 32400)
        self.assertEqual(len(self.rec["h"]["time"]), 24)
        self.assertTrue(forecast.valid(self.rec))
        self.assertEqual(set(self.rec["day"]), {"time", "hi", "lo", "pp"})

    def test_survives_json_round_trip(self):
        # The record is cached in /state as JSON.
        self.assertTrue(forecast.valid(json.loads(json.dumps(self.rec))))

    def test_current_prefers_live_block(self):
        slot = forecast.current(self.rec, self.now)
        self.assertEqual(slot["t"], round(OM["current"]["temperature_2m"], 1))
        self.assertEqual(slot["c"], OM["current"]["weather_code"])

    def test_current_without_clock(self):
        self.assertIsNotNone(forecast.current(self.rec, None))

    def test_strip_starts_now_and_scrolls(self):
        strip = forecast.strip(self.rec, self.now, 0, 5)
        self.assertEqual([a for a, _ in strip], [0, 1, 2, 3, 4])
        last = forecast.max_first(self.rec, self.now, 5)
        tail = forecast.strip(self.rec, self.now, last, 5)
        self.assertEqual(len(tail), 5)
        self.assertEqual(tail[-1][1]["time"], self.rec["h"]["time"][-1])

    def test_rejects_garbage(self):
        for bad in (None, [], {"error": True, "reason": "x"}, {"utc_offset_seconds": 10 ** 9}):
            with self.assertRaises(ValueError):
                forecast.parse(bad)
        self.assertFalse(forecast.valid({"h": {}}))
        self.assertFalse(forecast.valid(None))

    def test_bad_numbers_become_none(self):
        data = json.loads(json.dumps(OM))
        data["hourly"]["temperature_2m"][0] = 1e300
        data["hourly"]["weather_code"][1] = True
        rec = forecast.parse(data)
        self.assertIsNone(rec["h"]["t"][0])
        self.assertIsNone(rec["h"]["c"][1])


class GeoTest(unittest.TestCase):
    def test_parse_rounds(self):
        place = geo.parse(load("freeipapi.json"))
        self.assertIsNotNone(place)
        self.assertEqual(place["lat"], round(place["lat"], 2))

    def test_rejects(self):
        self.assertIsNone(geo.parse({"latitude": 0, "longitude": 0}))
        self.assertIsNone(geo.parse({"latitude": "x", "longitude": 1}))


class ClockTest(unittest.TestCase):
    def test_civil(self):
        # 2026-12-21 10:30 JST
        self.assertEqual(clock.civil(1797816600, 32400)[:5], (2026, 12, 21, 10, 30))


class NetTest(unittest.TestCase):
    def test_read_limited(self):
        self.assertEqual(net.read_limited(io.BytesIO(b"x" * 1000), 2000), b"x" * 1000)
        with self.assertRaises(ValueError):
            net.read_limited(io.BytesIO(b"x" * 3000), 2000)


class WmoTest(unittest.TestCase):
    def test_night_icon(self):
        self.assertEqual(wmo.lookup(0, False)[0], wmo.MOON)
        self.assertEqual(wmo.lookup(None)[1], "--")


if __name__ == "__main__":
    unittest.main()
