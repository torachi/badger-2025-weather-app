"""Holding A (refresh) and C (auto scroll) on the main screen, driven through the app's own update()."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]

# The app module needs its own stand-in for badgeware and keeps its state in
# globals, so each scenario runs in a fresh interpreter.
PRELUDE = '''
import sys, types
from unittest.mock import MagicMock
sys.path.insert(0, ".")
io = types.SimpleNamespace(BUTTON_A="A", BUTTON_B="B", BUTTON_C="C", BUTTON_UP="UP",
                           BUTTON_DOWN="DOWN", pressed=(), held=(), released=(), ticks=0)
sys.modules["badgeware"] = MagicMock(io=io)
sys.modules["picovector"] = MagicMock()
sys.modules["machine"] = MagicMock()
sys.modules["ui"] = MagicMock(CELL_PITCH=38)
import importlib.util
spec = importlib.util.spec_from_file_location("app", "__init__.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
LIMIT = 5
app.current_record = lambda: ({}, {}, 0, 1)
app.strip_limit = lambda rec, now: LIMIT
app.build_view = lambda ticks: {}
app.apply_mode = lambda ticks: None
app.next_refresh = 1 << 60
app.auto_dir = 0

def frame(*down):
    io.ticks += 20
    was = io.held
    io.held = down
    io.pressed = tuple(b for b in down if b not in was)
    io.released = tuple(b for b in was if b not in down)
    app.update()

def run(ms, *down):
    for _ in range(ms // 20):
        frame(*down)

def tap(button):
    frame(button)
    frame()

out = []
def note():
    out.append([app.scrolling, app.first])

def where():
    out.append(list(app.scroll_position(LIMIT)))
'''


def scenario(body):
    code = PRELUDE + body + "\nimport json\nprint(json.dumps(out))\n"
    done = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT / "weather"),
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                          capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout.splitlines()[-1])


class AutoScrollTest(unittest.TestCase):
    def test_tap_moves_one_and_does_not_start(self):
        self.assertEqual(scenario("tap('C'); note(); run(5000); note()"), [[False, 1], [False, 1]])

    def test_hold_glides_pixel_by_pixel(self):
        # 40 ms a pixel; the tap part of the hold moved to slot 1 first
        self.assertEqual(
            scenario("run(900, 'C'); note(); run(120, 'C'); note(); where();"
                     "run(40); where(); run(400); where(); run(38 * 40); where()"),
            [[False, 1], [True, 1], [1, 0], [1, 1], [1, 11], [2, 11]])

    def test_belt_runs_on_from_the_last_slot_to_the_first(self):
        # LIMIT + 4 = 9 slots of 38 px
        self.assertEqual(
            scenario("app.start_scroll(io.ticks); app.scroll_ms = (9 * 38 - 1) * 40; where();"
                     "run(40); where()"),
            [[8, 37], [0, 0]])

    def test_a_blocked_frame_does_not_jump(self):
        self.assertEqual(
            scenario("app.start_scroll(io.ticks); io.ticks += 5000; frame(); where()"), [[0, 3]])

    def test_letting_go_of_a_or_c_stops_on_the_nearest_slot(self):
        for button in "AC":
            for px, slot in ((2 * 38 + 10, 2), (2 * 38 + 30, 3), (7 * 38, 5), (8 * 38 + 30, 0)):
                with self.subTest(button=button, px=px):
                    self.assertEqual(
                        scenario("app.start_scroll(io.ticks); app.scroll_ms = %d * 40;"
                                 "frame(%r); out.append(app.scrolling); frame(); note();"
                                 "run(3000); note(); out.append(app.next_refresh == 1 << 60)"
                                 % (px, button)),
                        [True, [False, slot], [False, slot], True])

    def test_scroll_goes_on_until_the_button_comes_up(self):
        self.assertEqual(
            scenario("app.start_scroll(io.ticks); run(800, 'A'); where(); frame(); note();"
                     "app.first = 0; app.start_scroll(io.ticks); run(2000, 'C'); where(); frame(); note()"),
            [[0, 20], [False, 1], [1, 12], [False, 1]])

    def test_letting_go_of_the_starting_hold_does_not_stop(self):
        self.assertEqual(scenario("run(1500, 'C'); frame(); run(100); out.append(app.scrolling)"),
                         [True])

    def test_holding_a_while_scrolling_refreshes_and_scrolls_on(self):
        self.assertEqual(
            scenario("app.start_refresh = lambda ticks: (out.append('refresh'),"
                     " setattr(app, 'next_refresh', 1 << 60));"
                     "app.start_scroll(io.ticks); run(2000, 'A'); where(); frame(); run(380);"
                     "where(); out.append(app.scrolling); tap('A'); out.append(app.scrolling)"),
            ["refresh", [1, 12], [1, 22], True, False])

    TWO = "app.locations = lambda: [{'key': 'a'}, {'key': 'b'}]; app.auto_dir = 1;"

    def test_auto_switch_waits_for_the_end_of_the_strip(self):
        # LIMIT * 38 px * 40 ms = 7600 ms to the end, whatever the cycle
        # time, 1 s there, then Now of the next location, 1 s there, then on
        self.assertEqual(
            scenario(self.TWO + "app.cfg['cycle'] = 1; app.start_scroll(io.ticks);"
                     "run(7600); where(); run(980); where(); out.append(app.cache['last']);"
                     "run(20); where(); out.append(app.cache['last']);"
                     "run(1000); where(); run(400); where()"),
            [[5, 0], [5, 0], None, [0, 0], "b", [0, 0], [0, 10]])

    def test_stopping_the_scroll_returns_to_the_timed_switch(self):
        self.assertEqual(
            scenario(self.TWO + "app.start_scroll(io.ticks); run(7000); tap('A'); note();"
                     "run(9900); out.append(app.cache['last']); run(200);"
                     "out.append(app.cache['last'])"),
            [[False, 5], None, "b"])

    def test_stopping_auto_switch_at_the_end_runs_on_without_a_jump(self):
        self.assertEqual(
            scenario(self.TWO + "app.start_scroll(io.ticks); run(8200); where(); tap('DOWN');"
                     "where(); run(400); where()"), [[5, 0], [5, 0], [5, 10]])

    def test_starting_auto_switch_while_scrolling_starts_over(self):
        self.assertEqual(
            scenario(self.TWO + "app.auto_dir = 0; app.start_scroll(io.ticks); run(40000);"
                     "tap('DOWN'); run(1100, 'DOWN'); frame(); where();"
                     "out.append(app.auto_dir)"), [[0, 0], 1])

    def test_facts_take_turns_and_start_over_with_a_new_location(self):
        self.assertEqual(
            scenario("full = app._facts({'pp': 91}, {'w': 3.6, 'rh': 45});"
                     "out += [[f[1] + f[2] for f in full], len(app._facts({}, {'rh': 45}))];"
                     "out += [app._fact_index('a', 3, t) for t in (1000, 3900, 4000, 7000, 10000)];"
                     "out += [app._fact_index('b', 3, t) for t in (14000, 17000)];"
                     "out.append(app._fact_index('b', 0, 18000))"),
            [["91%", "4m/s", "45%"], 1, 0, 0, 1, 2, 0, 0, 1, 0])

    def test_strip_that_fits_uses_the_timer(self):
        self.assertEqual(
            scenario(self.TWO + "app.strip_limit = lambda rec, now: 0; app.start_scroll(io.ticks);"
                     "app.next_cycle = io.ticks + 1000; run(980); out.append(app.cache['last']);"
                     "run(20); out.append(app.cache['last'])"), [None, "b"])

    def test_auto_switch_with_one_location_keeps_going(self):
        self.assertEqual(
            scenario("app.locations = lambda: [{'key': 'a'}];"
                     "app.first = 3; app.start_scroll(io.ticks); app.auto_dir = 1;"
                     "app.next_cycle = io.ticks + 1000; run(1520); where()"), [[4, 0]])

    def test_auto_switch_without_scrolling_keeps_the_slot(self):
        self.assertEqual(
            scenario("app.locations = lambda: [{'key': 'a'}, {'key': 'b'}];"
                     "app.first = 3; app.auto_dir = 1; app.next_cycle = io.ticks + 100;"
                     "run(1000); note()"), [[False, 3]])

    def test_hold_a_refreshes_on_any_slot(self):
        for start, after in ((0, 0), (3, 2)):
            with self.subTest(start):
                self.assertEqual(
                    scenario("app.start_refresh = lambda ticks: (out.append('refresh'),"
                             " setattr(app, 'next_refresh', 1 << 60));"
                             "app.first = %d; run(900, 'A'); note(); run(2000, 'A'); note()" % start),
                    [[False, after], "refresh", [False, after]])

    def test_waits_while_the_settings_are_open(self):
        self.assertEqual(
            scenario("app.start_scroll(io.ticks); run(1100, 'B'); frame(); where();"
                     "run(6000); where(); out.append(app.menu is not None)"),
            [[0, 25], [0, 25], True])


class FailedRefreshTest(unittest.TestCase):
    SETUP = '''
import gc
gc.mem_free = lambda: 1000
stored = {}
app.State.load = lambda name, data: data.update(stored.get(name, {}))
app.State.save = lambda name, data: stored.__setitem__(name, data)
app.clock.now = lambda ticks: None
def fail(ticks):
    app.start_refresh(ticks)
    app.fetcher._fail("No Wi-Fi", "status 1")
    app.finish_refresh(ticks)
'''

    def test_first_failure_is_retried_before_it_shows(self):
        self.assertEqual(scenario(self.SETUP + """
for t in (0, 5000, 65000):
    fail(t); out.append([app.error, app.next_refresh - t])
"""), [[None, 5000], ["No Wi-Fi", 60000], ["No Wi-Fi", 120000]])

    def test_the_reasons_are_kept_but_only_the_last_few(self):
        first, last, count = scenario(self.SETUP + """
fail(7000)
out.append(stored["weather_log"]["log"][0])
for t in range(10): fail(t * 1000)
log = stored["weather_log"]["log"]
out.extend([log[-1]["try"], len(log)])
""")
        self.assertEqual((first["error"], first["detail"], first["up"], first["try"]),
                         ("No Wi-Fi", "Connecting Wi-Fi: status 1", 7, 1))
        self.assertEqual((last, count), (11, 8))

    def test_wifi_is_joined_again_when_the_first_try_fails(self):
        self.assertEqual(scenario("""
class Wlan:
    joins, at = 0, 0
    def active(self, on): pass
    def connect(self, *creds): self.joins += 1; self.at = now
    def status(self): return 1 if now - self.at < 3000 else (3 if self.joins > 1 else -1)
    def isconnected(self): return self.status() == 3
wlan = Wlan()
app.net.network = types.SimpleNamespace(WLAN=lambda _: wlan, STA_IF=0)
app.net.wifi_secrets = lambda: ("name", "secret")
refresh = app.net.Refresh(None, True, [], True, 0)
for now in range(0, 20000, 100):
    refresh.step(now)
    if refresh.state != app.net.WIFI: break
out.extend([refresh.state == app.net.SYNC, wlan.joins, now])
"""), [True, 2, 6000])

    def test_a_damaged_log_is_replaced(self):
        self.assertEqual(scenario(self.SETUP + """
stored["weather_log"] = {"log": "x"}
fail(0); out.append(len(stored["weather_log"]["log"]))
"""), [1])


if __name__ == "__main__":
    unittest.main()
