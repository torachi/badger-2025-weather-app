# The settings screens, as a small stack of menus.
#
#   Settings: Theme, Bedtime from / until, Location, Cities >
#     Cities: each city (> Move up / Move down / Remove) and "+ Add city"
#       Add city: region > city (from catalog.py)
#
# Keys (A, B, C = Left, Right, Select on the 2026 badge); each screen labels
# them just above the buttons:
#   UP / DOWN   choose a row (hold to scroll)
#   A / B       on a value row: change it (A back, B forward)
#   B           open a submenu, or choose the row
#   A           in a submenu: back
#   C           done: close the settings from any screen

import sys

import buttons
import mode
import places
from badgeware import io

SETTING_REPEAT_MS = 250   # an hour per repeat: slow enough to stop on the right time
CYCLE_SECONDS = (10, 20, 30, 60)   # "Auto switch": seconds per location (hold UP / DOWN to start)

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
                ("Cities", "%d >" % len(self.cities), "open_cities"),
            ]
        if name == "cities":
            rows = [(c["name"], ">", ("city", i)) for i, c in enumerate(self.cities)]
            if len(self.cities) < places.MAX_CITIES:
                rows.append(("+ Add city", "", "add"))
            return rows
        if name == "city":
            return [("Move up", "", "up"), ("Move down", "", "down"), ("Remove", "", "remove")]
        if name == "regions":
            return [(region, ">", ("region", i)) for i, (region, _) in enumerate(_catalog().REGIONS)]
        if name == "pick":
            taken = set(c["name"] for c in self.cities)
            region = _catalog().REGIONS[top[2]][1]
            return [(entry[0], "", ("pick", entry)) for entry in region if entry[0] not in taken]
        return []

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
        if not rows:
            self._back()
            return None
        if buttons.repeating(io.BUTTON_UP, ticks):
            top[1] = (top[1] - 1) % len(rows)
        if buttons.repeating(io.BUTTON_DOWN, ticks):
            top[1] = (top[1] + 1) % len(rows)
        top[1] = min(top[1], len(rows) - 1)
        action = rows[top[1]][2]

        if buttons.tapped(io.BUTTON_C):
            buttons.swallow((io.BUTTON_C,))
            _forget_catalog()
            return "close"
        if top[0] == "main":
            self._main_input(action, ticks)
        elif buttons.tapped(io.BUTTON_A):
            self._back()
        elif buttons.tapped(io.BUTTON_B):
            self._choose(action)
        return None

    def _main_input(self, action, ticks):
        cfg = self.cfg
        if action == "theme":
            step = (1 if buttons.tapped(io.BUTTON_B) else 0) - (1 if buttons.tapped(io.BUTTON_A) else 0)
            if step:
                i = mode.THEMES.index(cfg["theme"])
                cfg["theme"] = mode.THEMES[(i + step) % len(mode.THEMES)]
        elif action in ("sleep_from", "sleep_to"):
            # A tap moves 15 minutes; while held, each repeat moves a whole hour.
            for button, sign in ((io.BUTTON_A, -1), (io.BUTTON_B, 1)):
                if buttons.repeating(button, ticks, SETTING_REPEAT_MS):
                    step = mode.STEP_MIN if buttons.first_press(button) else mode.FAST_STEP_MIN
                    cfg[action] = (cfg[action] + sign * step) % 1440
        elif action == "location":
            if buttons.tapped(io.BUTTON_A) or buttons.tapped(io.BUTTON_B):
                # Keep at least one location: Location can only go off with a city left.
                if not (cfg["location"] and not self.cities):
                    cfg["location"] = not cfg["location"]
                    self.location_changed = True
        elif action == "unit":
            if buttons.tapped(io.BUTTON_A) or buttons.tapped(io.BUTTON_B):
                cfg["unit"] = "F" if cfg["unit"] == "C" else "C"
        elif action == "cycle":
            step = (1 if buttons.tapped(io.BUTTON_B) else 0) - (1 if buttons.tapped(io.BUTTON_A) else 0)
            if step:
                i = CYCLE_SECONDS.index(cfg["cycle"]) if cfg["cycle"] in CYCLE_SECONDS else 0
                cfg["cycle"] = CYCLE_SECONDS[(i + step) % len(CYCLE_SECONDS)]
        elif action == "open_cities":
            if buttons.tapped(io.BUTTON_B):
                self._push("cities")

    def _choose(self, action):
        top = self.stack[-1]
        if action == "add":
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
        buttons.swallow((io.BUTTON_B,))
        self.stack.append([name, 0, data] if data is not None else [name, 0])

    def _back(self):
        buttons.swallow((io.BUTTON_A,))
        if len(self.stack) > 1:
            leaving = self.stack.pop()[0]
            if leaving == "regions":
                _forget_catalog()

    # ---- view ----------------------------------------------------------------

    def view(self, mode_name):
        top = self.stack[-1]
        rows = self._rows()
        action = rows[top[1]][2] if rows else None
        return {"title": self._title(), "right": mode_name if top[0] == "main" else "",
                "rows": [(label, value) for label, value, _ in rows],
                "selected": top[1], "keys": self._keys(top[0], action)}

    def _keys(self, screen_name, action):
        """Labels for (A, B, C), drawn just above the buttons; "" = unused."""
        if screen_name == "main":
            if action in ("sleep_from", "sleep_to"):
                return ("-15m", "+15m", "Done")
            if action == "open_cities":
                return ("", "Open", "Done")
            return ("<", ">", "Done")
        if isinstance(action, tuple) and action[0] == "pick" or action == "add":
            return ("Back", "Add", "Done")
        if action in ("up", "down", "remove"):
            return ("Back", "OK", "Done")
        return ("Back", "Open", "Done")


def _catalog():
    import catalog
    return catalog


def _forget_catalog():
    # About 100 cities: free them once the Add city screens are closed.
    sys.modules.pop("catalog", None)
