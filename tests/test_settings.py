"""Settings menus driven by simulated button presses (no badge needed)."""

from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "weather"))

# A stand-in for the badge's badgeware.io: tests set pressed / held per frame.
io = types.SimpleNamespace(BUTTON_A="A", BUTTON_B="B", BUTTON_C="C",
                           BUTTON_UP="UP", BUTTON_DOWN="DOWN", pressed=(), held=(), released=())
sys.modules.setdefault("badgeware", types.SimpleNamespace(io=io))
io = sys.modules["badgeware"].io

import buttons  # noqa: E402
import mode  # noqa: E402
import places  # noqa: E402
import settings  # noqa: E402


class Menu:
    def __init__(self, cities=None, location=True):
        self.cfg = {"sleep_from": 1380, "sleep_to": 420, "theme": mode.AUTO, "location": location,
                    "cycle": 10, "unit": "C", "bar": True}
        self.cities = cities if cities is not None else [places.city("Tokyo", 35.69, 139.69)]
        self.menu = settings.Settings(self.cfg, self.cities)
        self.ticks = 0
        self.result = None

    def frame(self, pressed=(), held=()):
        self.ticks += 20
        was_down = set(io.held)
        io.pressed, io.held = tuple(pressed), tuple(held) + tuple(pressed)
        io.released = tuple(b for b in was_down if b not in io.held)
        buttons.track(self.ticks)
        self.result = self.menu.input(self.ticks)

    def tap(self, button):
        self.frame((button,))
        self.frame()      # release

    def hold(self, button, ms):
        self.frame((button,))
        for _ in range(ms // 20):
            self.frame(held=(button,))
        self.frame()

    def row(self):
        view = self.menu.view()
        return view["title"], view["rows"][view["selected"]]


class ButtonsTest(unittest.TestCase):
    def test_release_of_a_swallowed_press_is_ignored(self):
        m = Menu()
        m.frame(("A",))
        buttons.swallow(("A",))
        m.frame()
        self.assertFalse(buttons.released("A"))
        m.frame(("A",))
        m.frame()
        self.assertTrue(buttons.released("A"))


class SettingsTest(unittest.TestCase):
    def go_to(self, m, label):
        for _ in range(10):
            if m.row()[1][0] == label:
                return
            m.tap("DOWN")
        self.fail("no row " + label)

    def test_bedtime_tap_15_hold_hours(self):
        m = Menu()
        self.go_to(m, "Bedtime from")
        m.tap("C")
        self.assertEqual(m.cfg["sleep_from"], 23 * 60 + 15)
        m.tap("A")
        m.tap("A")
        self.assertEqual(m.cfg["sleep_from"], 22 * 60 + 45)
        m.hold("C", 1000)          # 380 ms delay, then an hour every 250 ms
        self.assertEqual(m.cfg["sleep_from"], (22 * 60 + 45 + 15 + 3 * 60) % 1440)

    def test_theme_cycles_both_ways(self):
        m = Menu()
        self.go_to(m, "Theme")
        m.tap("C")
        self.assertEqual(m.cfg["theme"], mode.LIGHT)
        m.tap("A")
        m.tap("A")
        self.assertEqual(m.cfg["theme"], mode.DARK)

    def test_b_does_not_change_values(self):
        m = Menu()
        self.go_to(m, "Theme")
        m.tap("B")
        self.assertEqual(m.cfg["theme"], mode.AUTO)
        self.assertIsNone(m.result)

    def test_units_toggle(self):
        m = Menu()
        self.go_to(m, "Units")
        self.assertEqual(m.row(), ("Settings", ("Units", "°C")))
        m.tap("C")
        self.assertEqual(m.cfg["unit"], "F")
        m.tap("A")
        self.assertEqual(m.cfg["unit"], "C")

    def test_auto_switch_interval_cycles_both_ways(self):
        m = Menu()
        self.go_to(m, "Auto switch")
        self.assertEqual(m.row(), ("Settings", ("Auto switch", "10s")))
        m.tap("C")
        self.assertEqual(m.cfg["cycle"], 20)
        m.tap("A")
        m.tap("A")
        self.assertEqual(m.cfg["cycle"], 60)

    def test_auto_bar_toggles(self):
        m = Menu()
        self.go_to(m, "Auto bar")
        self.assertEqual(m.row(), ("Settings", ("Auto bar", "On")))
        m.tap("C")
        self.assertFalse(m.cfg["bar"])
        m.tap("A")
        self.assertTrue(m.cfg["bar"])

    def test_hold_b_closes(self):
        m = Menu()
        self.assertEqual(m.row(), ("Settings", ("Theme", "Auto")))
        m.frame(("B",))
        for _ in range(1000 // 20):
            m.frame(held=("B",))
            if m.result:
                break
        self.assertEqual(m.result, "close")

    def test_c_and_a_do_not_close(self):
        m = Menu()
        m.tap("C")
        m.tap("A")
        self.assertIsNone(m.result)

    def test_add_city_from_catalog(self):
        m = Menu()
        self.go_to(m, "Cities")
        m.tap("B")
        self.assertEqual(m.row(), ("Cities", ("Tokyo", ">")))
        self.go_to(m, "+ Add city")
        m.tap("B")
        self.assertEqual(m.row(), ("Add city", ("Japan", ">")))
        m.tap("B")
        self.assertEqual(m.row()[0], "Japan")
        m.tap("B")                 # first Japanese city not yet registered
        self.assertEqual([c["name"] for c in m.cities], ["Tokyo", "Sapporo"])
        self.assertTrue(m.menu.cities_changed)
        self.assertEqual(m.row(), ("Cities", ("Sapporo", ">")))
        self.assertNotIn("catalog", sys.modules)

    def test_registered_cities_not_offered(self):
        m = Menu()
        self.go_to(m, "Cities")
        m.tap("B")
        self.go_to(m, "+ Add city")
        m.tap("B")
        m.tap("B")
        names = [label for label, _ in m.menu.view()["rows"]]
        self.assertNotIn("Tokyo", names)

    def test_no_add_row_at_limit(self):
        full = [places.city(n, 1, 1) for n in "ABCD"]
        m = Menu(cities=full)
        self.go_to(m, "Cities")
        m.tap("B")
        self.assertNotIn("+ Add city", [label for label, _ in m.menu.view()["rows"]])

    def test_move_and_remove(self):
        m = Menu(cities=[places.city("A", 1, 1), places.city("B", 2, 2)])
        self.go_to(m, "Cities")
        m.tap("B")
        m.tap("DOWN")              # B
        m.tap("B")
        self.assertEqual(m.row()[0], "B")
        m.tap("B")                 # Move up
        self.assertEqual([c["name"] for c in m.cities], ["B", "A"])
        self.assertEqual(m.row(), ("Cities", ("B", ">")))
        m.tap("B")
        self.go_to(m, "Remove")
        m.tap("B")
        self.assertEqual([c["name"] for c in m.cities], ["A"])
        self.assertEqual(m.row(), ("Cities", ("A", ">")))

    def test_keep_one_location(self):
        m = Menu(location=False)
        self.go_to(m, "Cities")
        m.tap("B")
        m.tap("B")                 # Tokyo
        self.go_to(m, "Remove")
        m.tap("B")
        self.assertEqual(len(m.cities), 1)          # last city stays while Location is off

        m = Menu(cities=[])
        self.go_to(m, "Location")
        m.tap("C")
        self.assertTrue(m.cfg["location"])           # no city: Location stays on

    def test_hold_b_goes_back(self):
        m = Menu()
        self.go_to(m, "Cities")
        m.tap("B")
        m.tap("B")                 # into Tokyo's actions
        self.assertEqual(m.row()[0], "Tokyo")
        m.hold("B", 1100)
        self.assertEqual(m.row()[0], "Cities")
        self.assertEqual([c["name"] for c in m.cities], ["Tokyo"])   # the hold chose nothing
        m.hold("B", 1100)
        self.assertEqual(m.row()[0], "Settings")
        self.assertIsNone(m.result)
        self.assertEqual(m.menu.view()["hint"], "Hold B: Done")

    def test_c_chooses_and_a_goes_back_in_submenus(self):
        m = Menu()
        self.go_to(m, "Cities")
        m.tap("C")                 # open Cities
        self.assertEqual(m.row()[0], "Cities")
        m.tap("C")                 # open Tokyo
        self.assertEqual(m.row()[0], "Tokyo")
        m.tap("A")
        self.assertEqual(m.row()[0], "Cities")
        m.tap("A")
        self.assertEqual(m.row()[0], "Settings")
        m.tap("A")                 # on the first screen A is "previous value" only
        self.assertIsNone(m.result)

    def test_key_labels(self):
        m = Menu()
        self.assertEqual(m.menu.view()["keys"], ("<", "", ">"))
        self.go_to(m, "Bedtime from")
        self.assertEqual(m.menu.view()["keys"], ("-15m", "", "+15m"))
        self.go_to(m, "Cities")
        self.assertEqual(m.menu.view()["keys"], ("", "", "Open"))
        m.tap("B")
        self.assertEqual(m.menu.view()["keys"], ("Back", "", "Open"))
        self.assertEqual(m.menu.view()["hint"], "Hold B: Back")


if __name__ == "__main__":
    unittest.main()
