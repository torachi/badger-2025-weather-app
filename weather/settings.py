# The settings screens, as a small stack of menus.
#
#   Settings: Theme, Bedtime from / until, Location, Units, Auto switch,
#             Auto bar, Cities >
#     Cities: each city (> Move up / Move down / Remove), "+ Add city"
#       Add city: region > city (from catalog.py)
#
# Keys as in the badge's own apps (A left, B select, C right); each screen
# labels them just above the buttons:
#   UP / DOWN   choose a row (hold to scroll)
#   A / C       on a value row: the previous / next value (nothing else)
#   B           tap: choose the row (open a submenu or run an action)
#   B (hold)    1 s: back; on the first screen, save and close
#   C / A       in the submenus (no values there): choose / back, like
#               right and left in a list

import sys

import buttons
import memory
import mode
import places
from badgeware import io

SETTING_REPEAT_MS = 250   # an hour per repeat: slow enough to stop on the right time
CYCLE_SECONDS = (10, 20, 30, 60)   # "Auto switch": seconds per location (hold UP / DOWN to start)

HOLD_BACK_MS = 1000       # hold B this long to go back (or close the settings)
VALUE_ROWS = ("theme", "location", "unit", "cycle", "bar")

THEME_NAMES = {mode.AUTO: "Auto", mode.LIGHT: "Light", mode.DARK: "Dark"}


class Settings:
    def __init__(self, cfg, cities):
        self.cfg = cfg
        self.cities = cities          # edited in place
        self.stack = [["main", 0]]    # [screen, selected row], plus data per screen
        self.cities_changed = False
        self.location_changed = False

    # ---- rows ----------------------------------------------------------------

    def _rows(self):
        """[(label, value, action)] for the screen on top of the stack."""
        top = self.stack[-1]
        name = top[0]
        cfg = self.cfg
        if name == "main":
            return [
                ("Theme", THEME_NAMES[cfg["theme"]], "theme"),
                ("Bedtime from", mode.hhmm(cfg["sleep_from"]), "sleep_from"),
                ("Bedtime until", mode.hhmm(cfg["sleep_to"]), "sleep_to"),
                ("Location", "On" if cfg["location"] else "Off", "location"),
                ("Units", "°" + cfg["unit"], "unit"),
                ("Auto switch", "%ds" % cfg["cycle"], "cycle"),
                ("Auto bar", "On" if cfg["bar"] else "Off", "bar"),
                ("Cities", "%d >" % len(self.cities), "open_cities"),
            ]
        rows = []
        if name == "cities":
            rows += [(c["name"], ">", ("city", i)) for i, c in enumerate(self.cities)]
            if len(self.cities) < places.MAX_CITIES:
                rows.append(("+ Add city", "", "add"))
            return rows
        if name == "city":
            return rows + [("Move up", "", "up"), ("Move down", "", "down"), ("Remove", "", "remove")]
        if name == "regions":
            return rows + [(region, ">", ("region", i)) for i, (region, _) in enumerate(_catalog().REGIONS)]
        if name == "pick":
            taken = set(c["name"] for c in self.cities)
            region = _catalog().REGIONS[top[2]][1]
            return rows + [(entry[0], "", ("pick", entry)) for entry in region if entry[0] not in taken]
        return rows

    def _title(self):
        top = self.stack[-1]
        if top[0] == "city":
            return self.cities[top[2]]["name"]
        if top[0] == "pick":
            return _catalog().REGIONS[top[2]][0]
        return {"main": "Settings", "cities": "Cities", "regions": "Add city"}[top[0]]

    # ---- input ---------------------------------------------------------------

    def input(self, ticks):
        """Handle this frame's buttons. Returns "close" when the settings should close."""
        top = self.stack[-1]
        rows = self._rows()
        if not rows:                  # e.g. every city of a region already added
            self._back()
            return None
        if buttons.repeating(io.BUTTON_UP, ticks):
            top[1] = (top[1] - 1) % len(rows)
        if buttons.repeating(io.BUTTON_DOWN, ticks):
            top[1] = (top[1] + 1) % len(rows)
        top[1] = min(top[1], len(rows) - 1)
        action = rows[top[1]][2]

        # B: a tap (let go within HOLD_BACK_MS) chooses, a hold goes back
        if buttons.long_press(io.BUTTON_B, ticks, HOLD_BACK_MS):
            buttons.swallow((io.BUTTON_B,))
            if len(self.stack) == 1:
                _forget_catalog()
                return "close"
            self._back()
        elif buttons.released(io.BUTTON_B):
            self._choose(action)
        elif top[0] == "main" and action != "open_cities":
            self._value_input(action, ticks)
        elif buttons.tapped(io.BUTTON_C):
            buttons.swallow((io.BUTTON_C,))
            self._choose(action)
        elif buttons.tapped(io.BUTTON_A) and top[0] != "main":
            buttons.swallow((io.BUTTON_A,))
            self._back()
        return None

    @staticmethod
    def _step():
        """-1 for a tap of A (left), 1 for C (right), else 0."""
        return (1 if buttons.tapped(io.BUTTON_C) else 0) - (1 if buttons.tapped(io.BUTTON_A) else 0)

    def _value_input(self, action, ticks):
        cfg = self.cfg
        if action == "theme":
            step = self._step()
            if step:
                i = mode.THEMES.index(cfg["theme"])
                cfg["theme"] = mode.THEMES[(i + step) % len(mode.THEMES)]
        elif action in ("sleep_from", "sleep_to"):
            # A tap moves 15 minutes; while held, each repeat moves a whole hour.
            for button, sign in ((io.BUTTON_A, -1), (io.BUTTON_C, 1)):
                if buttons.repeating(button, ticks, SETTING_REPEAT_MS):
                    step = mode.STEP_MIN if buttons.first_press(button) else mode.FAST_STEP_MIN
                    cfg[action] = (cfg[action] + sign * step) % 1440
        elif action == "location":
            if self._step():
                # Keep at least one location: Location can only go off with a city left.
                if not (cfg["location"] and not self.cities):
                    cfg["location"] = not cfg["location"]
                    self.location_changed = True
        elif action == "unit":
            if self._step():
                cfg["unit"] = "F" if cfg["unit"] == "C" else "C"
        elif action == "bar":
            if self._step():
                cfg["bar"] = not cfg["bar"]
        elif action == "cycle":
            step = self._step()
            if step:
                i = CYCLE_SECONDS.index(cfg["cycle"]) if cfg["cycle"] in CYCLE_SECONDS else 0
                cfg["cycle"] = CYCLE_SECONDS[(i + step) % len(CYCLE_SECONDS)]

    def _choose(self, action):
        top = self.stack[-1]
        if action == "open_cities":
            self._push("cities")
        elif action == "add":
            self._push("regions")
        elif isinstance(action, tuple) and action[0] == "city":
            self._push("city", action[1])
        elif isinstance(action, tuple) and action[0] == "region":
            self._push("pick", action[1])
        elif isinstance(action, tuple) and action[0] == "pick":
            name, lat, lon = action[1]
            self.cities.append(places.city(name, lat, lon))
            self.cities_changed = True
            # back to the city list, on the new city
            while self.stack[-1][0] != "cities":
                self.stack.pop()
            self.stack[-1][1] = len(self.cities) - 1
            _forget_catalog()
        elif action in ("up", "down"):
            index = places.move(self.cities, top[2], -1 if action == "up" else 1)
            if index != top[2]:
                self.cities_changed = True
            self.stack.pop()
            self.stack[-1][1] = index
        elif action == "remove":
            # Keep at least one location: the last city stays while Location is off.
            if len(self.cities) > 1 or self.cfg["location"]:
                del self.cities[top[2]]
                self.cities_changed = True
            self.stack.pop()
            self.stack[-1][1] = min(top[2], max(0, len(self.cities) - 1))

    def _push(self, name, data=None):
        self.stack.append([name, 0, data] if data is not None else [name, 0])

    def _back(self):
        if len(self.stack) > 1:
            leaving = self.stack.pop()[0]
            if leaving == "regions":
                _forget_catalog()

    # ---- view ----------------------------------------------------------------

    def view(self):
        top = self.stack[-1]
        rows = self._rows()
        action = rows[top[1]][2] if rows else None
        return {"title": self._title(),
                "hint": "Hold B: Done" if len(self.stack) == 1 else "Hold B: Back",
                "rows": [(label, value) for label, value, _ in rows],
                "selected": top[1], "keys": self._keys(top[0], action)}

    def _keys(self, screen_name, action):
        """Labels for (A, B, C), drawn just above the buttons; "" = unused."""
        if action in ("sleep_from", "sleep_to"):
            return ("-15m", "", "+15m")
        if action in VALUE_ROWS:
            return ("<", "", ">")
        if screen_name == "main":
            return ("", "", "Open")                 # Cities > (C, or B)
        # submenus: A back, C (or B) chooses
        if isinstance(action, tuple) and action[0] == "pick" or action == "add":
            return ("Back", "", "Add")
        if action in ("up", "down", "remove"):
            return ("Back", "", "OK")
        return ("Back", "", "Open")


def _catalog():
    if "catalog" not in sys.modules:
        memory.release()        # room to compile it
        import catalog
        memory.reserve()
    return sys.modules["catalog"]


def _forget_catalog():
    # About 100 cities: free them once the Add city screens are closed.
    sys.modules.pop("catalog", None)
    memory.reserve()            # if it did not fit beside the catalogue
