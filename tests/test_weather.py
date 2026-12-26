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
import mode  # noqa: E402
import net  # noqa: E402
import places  # noqa: E402
import wmo  # noqa: E402


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


OM = load("open_meteo.json")


class ForecastTest(unittest.TestCase):
    def setUp(self):
        self.rec = forecast.parse(OM)
        self.now = OM["current"]["time"]

    def test_url_is_small_and_rounded(self):
        url = forecast.build_url([(35.6812, 139.7671)])
        self.assertIn("latitude=35.68&longitude=139.77", url)
        two = forecast.build_url([(35.68, 139.69), (34.69, 135.5)])
        self.assertIn("latitude=35.68,34.69&longitude=139.69,135.5", two)
        self.assertIn("forecast_hours=24&forecast_days=7", url)

    def test_parse_many(self):
        self.assertEqual(len(forecast.parse_many(OM, 1)), 1)
        self.assertEqual(len(forecast.parse_many([OM, OM], 2)), 2)
        with self.assertRaises(ValueError):
            forecast.parse_many([OM], 2)

    def test_parse_shape(self):
        self.assertEqual(self.rec["off"], 32400)
        self.assertEqual(len(self.rec["h"]["time"]), 24)
        self.assertTrue(forecast.valid(self.rec))
        self.assertEqual(len(self.rec["days"]["time"]), 7)
        self.assertEqual(set(forecast.today(self.rec, self.now)), {"time", "c", "hi", "lo", "pp", "d"})

    def test_survives_json_round_trip(self):
        # The record is cached in /state as JSON.
        self.assertTrue(forecast.valid(json.loads(json.dumps(self.rec))))

    def test_current_prefers_live_block(self):
        slot = forecast.current(self.rec, self.now)
        self.assertEqual(slot["t"], round(OM["current"]["temperature_2m"], 1))
        self.assertEqual(slot["c"], OM["current"]["weather_code"])

    def test_wind_and_humidity_only_with_the_live_block(self):
        self.assertIn("wind_speed_10m", forecast.build_url([(1, 2)]))
        self.assertIn("wind_speed_unit=ms", forecast.build_url([(1, 2)]))
        live = dict(OM["current"], relative_humidity_2m=45, wind_speed_10m=3.24)
        rec = forecast.parse(dict(OM, current=live))
        slot = forecast.current(rec, self.now)
        self.assertEqual((slot["rh"], slot["w"]), (45, 3.2))
        self.assertIsNone(forecast.current(rec, self.now + 7200).get("w"))
        self.assertIsNone(forecast.current(self.rec, self.now).get("rh"))   # an older cache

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


class DailyTest(unittest.TestCase):
    def setUp(self):
        self.rec = forecast.parse(OM)
        self.now = OM["current"]["time"]

    def test_today_is_first_day(self):
        self.assertEqual(forecast.day_index(self.rec, self.now), 0)
        self.assertEqual(forecast.today(self.rec, self.now)["hi"], round(OM["daily"]["temperature_2m_max"][0], 1))

    def test_cached_record_moves_to_later_days(self):
        self.assertEqual(forecast.day_index(self.rec, self.now + 2 * 86400), 2)
        self.assertEqual(forecast.day_index(self.rec, self.now + 30 * 86400), 6)   # clamped

    def test_day_strip_scrolls(self):
        strip = forecast.day_strip(self.rec, self.now, 0, 4)
        self.assertEqual([a for a, _ in strip], [0, 1, 2, 3])
        last = forecast.max_first_day(self.rec, self.now, 4)
        self.assertEqual(last, 3)
        self.assertEqual(len(forecast.day_strip(self.rec, self.now, last, 4)), 4)

    def test_old_cache_without_days_is_invalid(self):
        old = json.loads(json.dumps(self.rec))
        del old["days"]
        self.assertFalse(forecast.valid(old))


class SunTest(unittest.TestCase):
    def test_sunrise_sunset_parsed(self):
        rec = forecast.parse(OM)
        self.assertEqual(rec["sun"], [OM["daily"]["sunrise"][0], OM["daily"]["sunset"][0]])

    def test_missing_sun_is_none(self):
        data = json.loads(json.dumps(OM))
        del data["daily"]["sunset"]
        self.assertIsNone(forecast.parse(data)["sun"])


JST = 32400
# 2026-12-21 00:00 JST
MIDNIGHT = 1797778800
SUN = [OM["daily"]["sunrise"][0], OM["daily"]["sunset"][0]]   # about 06:47 and 16:31 JST


def at(hour, minute=0, days=0):
    return MIDNIGHT + days * 86400 + hour * 3600 + minute * 60


class ModeTest(unittest.TestCase):
    def pick(self, now, start=23 * 60, end=7 * 60):
        return mode.pick(now, JST, SUN, start, end)

    def test_day_night_bedtime(self):
        self.assertEqual(self.pick(at(12)), mode.LIGHT)
        self.assertEqual(self.pick(at(18)), mode.DARK)
        self.assertEqual(self.pick(at(23, 30)), mode.SLEEP)
        self.assertEqual(self.pick(at(3)), mode.SLEEP)
        self.assertEqual(self.pick(at(7)), mode.LIGHT)     # bedtime ends at 07:00, sun is up

    def test_cached_sun_works_on_later_days(self):
        self.assertEqual(self.pick(at(12, days=3)), mode.LIGHT)
        self.assertEqual(self.pick(at(20, days=3)), mode.DARK)

    def test_window_not_wrapping_and_empty(self):
        self.assertEqual(self.pick(at(13), 12 * 60, 14 * 60), mode.SLEEP)
        self.assertEqual(self.pick(at(3), 0, 0), mode.DARK)

    def test_unknown_clock_or_sun(self):
        self.assertEqual(mode.pick(None, JST, SUN, 0, 60), mode.DARK)
        self.assertEqual(mode.pick(at(12), JST, None, 23 * 60, 7 * 60), mode.DARK)

    def test_fixed_themes(self):
        self.assertEqual(self.pick_theme(at(18), mode.LIGHT), mode.LIGHT)
        self.assertEqual(self.pick_theme(at(12), mode.DARK), mode.DARK)
        self.assertEqual(self.pick_theme(at(23, 30), mode.LIGHT), mode.SLEEP)   # bedtime still wins
        self.assertEqual(mode.pick(None, JST, None, 0, 60, mode.LIGHT), mode.LIGHT)

    def pick_theme(self, now, theme):
        return mode.pick(now, JST, SUN, 23 * 60, 7 * 60, theme)

    def test_valid_minute(self):
        self.assertTrue(mode.valid_minute(1410))
        self.assertTrue(mode.valid_minute(15))
        for bad in (1440, -30, 10, True, "60", None):
            self.assertFalse(mode.valid_minute(bad))


class PlacesTest(unittest.TestCase):
    DEFAULTS = [("Tokyo", 35.69, 139.69), ("Osaka", 34.69, 135.5)]

    def test_defaults_only_when_never_saved(self):
        self.assertEqual([c["name"] for c in places.from_saved(None, self.DEFAULTS)], ["Tokyo", "Osaka"])
        self.assertEqual(places.from_saved([], self.DEFAULTS), [])

    def test_bad_entries_skipped_and_capped(self):
        saved = [["A", 1, 2], ["A", 3, 4], ["here", 1, 1], ["B", 100, 0], ["C", True, 0],
                 "junk", ["D", 1, 1], ["E", 1, 1], ["F", 1, 1], ["G", 1, 1]]
        names = [c["name"] for c in places.from_saved(saved, self.DEFAULTS)]
        self.assertEqual(names, ["A", "D", "E", "F"])   # at most MAX_CITIES

    def test_round_trip(self):
        cities = places.from_saved(None, self.DEFAULTS)
        self.assertEqual(places.from_saved(places.to_saved(cities), []), cities)

    def test_locations_order(self):
        cities = places.from_saved(None, self.DEFAULTS)
        here = {"lat": 35.0, "lon": 139.0, "city": "Shinjuku"}
        keys = [l["key"] for l in places.locations(here, True, cities)]
        self.assertEqual(keys, [places.HERE, "Tokyo", "Osaka"])
        self.assertEqual(len(places.locations(here, False, cities)), 2)
        self.assertEqual(len(places.locations(None, True, cities)), 2)

    def test_move(self):
        cities = places.from_saved(None, self.DEFAULTS)
        self.assertEqual(places.move(cities, 1, -1), 0)
        self.assertEqual(cities[0]["name"], "Osaka")
        self.assertEqual(places.move(cities, 0, -1), 0)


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
