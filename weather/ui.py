# Drawing for the Weather app on the 2025 badge (160x120 logical pixels,
# shown pixel-doubled on the 320x240 LCD). Everything here reads a plain
# `view` dict built by __init__.py.
#
# Text is vector Mona Sans Bold; the big temperature has its own digits font.

from badgeware import screen, brushes, shapes

W, H = 160, 120
SOURCE = "Open-Meteo.com"

def _rgb(values):
    return {key: brushes.color(*rgb) for key, rgb in values.items()}


# Dark is the 2026 app's palette. Light keeps every text colour at 4.5:1 or
# better on its background, and darkens the icon tones so they read on white.
THEMES = {
    "dark": {
        "ui": _rgb({"bg": (13, 17, 23), "cell": (30, 37, 48), "cell_now": (36, 52, 76),
                    "text": (230, 237, 243), "muted": (165, 173, 183),
                    "accent": (88, 166, 255), "warn": (255, 166, 87)}),
        "tones": _rgb({"sun": (255, 172, 40), "moon": (225, 222, 180), "cloud": (190, 200, 214),
                       "rain": (96, 170, 255), "ice": (150, 220, 255), "snow": (215, 238, 255),
                       "storm": (255, 150, 50), "fog": (160, 168, 178)}),
    },
    "light": {
        "ui": _rgb({"bg": (246, 248, 250), "cell": (225, 230, 237), "cell_now": (205, 224, 247),
                    "text": (20, 24, 30), "muted": (80, 88, 98),
                    "accent": (9, 105, 218), "warn": (188, 76, 0)}),
        "tones": _rgb({"sun": (220, 128, 0), "moon": (120, 112, 60), "cloud": (100, 112, 128),
                       "rain": (20, 104, 214), "ice": (0, 128, 176), "snow": (70, 128, 184),
                       "storm": (200, 90, 0), "fog": (110, 118, 128)}),
    },
}

# Bedtime: one amber for every letter and icon, on near-black; only the panel
# cells keep a faint amber so the strip and the chosen menu row still show.
_AMBER = (255, 168, 40)
THEMES["night"] = {
    "ui": _rgb({"bg": (8, 5, 0), "cell": (30, 19, 4), "cell_now": (58, 37, 8),
                "text": _AMBER, "muted": _AMBER, "accent": _AMBER, "warn": _AMBER}),
    "tones": _rgb({key: _AMBER for key in
                   ("sun", "moon", "cloud", "rain", "ice", "snow", "storm", "fog")}),
}

BG = CELL = CELL_NOW = TEXT = MUTED = ACCENT = WARN = None
TONES = {}


def set_theme(name):
    """Switch every colour below to the "light", "dark" or "night" palette."""
    global BG, CELL, CELL_NOW, TEXT, MUTED, ACCENT, WARN, TONES
    theme = THEMES[name]
    c = theme["ui"]
    BG, CELL, CELL_NOW = c["bg"], c["cell"], c["cell_now"]
    TEXT, MUTED, ACCENT, WARN = c["text"], c["muted"], c["accent"], c["warn"]
    TONES = theme["tones"]


set_theme("dark")

_fonts = {}

# Text is set in Mona Sans Bold (sans-bold.af, built by tools/build_fonts.py):
# at this resolution the bold strokes stay solid where lighter weights blur.
# Each style has a font size and a line height; layout works in line heights,
# and the baseline sits at 80% of the line.
STYLES = {"normal": (13, 13), "small": (11, 9), "tiny": (9, 8)}   # (font size, line height)
_style = {"name": "normal"}


def init(icons, digits, sans):
    _fonts["icons"] = icons
    _fonts["digits"] = digits
    _fonts["text"] = sans


class small_font:
    """`with small_font():` sets text in the smaller style of the hourly /
    daily panel (or `small_font("tiny")`, the credit's), and restores the
    previous style afterwards."""

    def __init__(self, name="small"):
        self.name = name

    def __enter__(self):
        self.saved = _style["name"]
        _style["name"] = self.name

    def __exit__(self, *exc):
        _style["name"] = self.saved


def line_height():
    return STYLES[_style["name"]][1]


def tone(key, is_day=True):
    if key == "sun" and is_day is not None and not is_day:
        key = "moon"
    return TONES.get(key, TONES["cloud"])


# ---- primitives ------------------------------------------------------------------

def icon(char, x, y, size, brush):
    screen.font = _fonts["icons"]
    screen.brush = brush
    screen.text(char, x, y, size)


def _degree(x, y, brush):
    # The text font has no degree sign: a crisp 3x3 ring instead.
    screen.brush = brush
    screen.draw(shapes.rectangle(x, y, 3, 1))
    screen.draw(shapes.rectangle(x, y + 2, 3, 1))
    screen.draw(shapes.rectangle(x, y + 1, 1, 1))
    screen.draw(shapes.rectangle(x + 2, y + 1, 1, 1))


def baseline_offset():
    """Rows from a text line's y to its baseline."""
    return int(line_height() * 0.8)


def cap_offset():
    """Rows from a text line's y to the top of its capitals and digits
    (5/8 of the font size above the baseline)."""
    size = STYLES[_style["name"]][0]
    return baseline_offset() - (size * 5 + 4) // 8


def _measure(part, size):
    screen.font = _fonts["text"]
    return int(screen.measure_text(part, size)[0] + 0.5)


def width(value):
    """Text width; each "°" counts as a 3-pixel ring plus a gap."""
    size = STYLES[_style["name"]][0]
    total = 0
    parts = value.split("°")
    for i, part in enumerate(parts):
        if part:
            total += _measure(part, size)
        if i < len(parts) - 1:
            total += 4
    return total


def text(value, x, y, brush, align="left"):
    """Text whose line starts at y; each "°" is drawn as a ring."""
    size, h = STYLES[_style["name"]]
    w = width(value)
    if align == "right":
        x -= w
    elif align == "center":
        x -= w // 2
    x = int(x)
    base = int(y) + baseline_offset()
    parts = value.split("°")
    for i, part in enumerate(parts):
        if part:
            screen.font = _fonts["text"]
            screen.brush = brush
            screen.text(part, x, base - size, size)
            x += _measure(part, size)
        if i < len(parts) - 1:
            _degree(x + 1, base - int(size * 0.62), brush)
            x += 4


def _unit_size(size):
    return size * 9 // 20


def big_width(value, size, unit=""):
    screen.font = _fonts["digits"]
    w = screen.measure_text(value.rstrip("°"), size)[0]
    if value.endswith("°"):
        w += size / 5 + 2
        if unit:
            screen.font = _fonts["text"]
            w += screen.measure_text(unit, _unit_size(size))[0]
    return w


def big(value, x, y, size, brush, unit=""):
    """Big digits; a trailing "°" (not in the font) becomes a drawn ring, and
    `unit` ("C" / "F") follows it, its top level with the digits'."""
    degree = value.endswith("°")
    value = value.rstrip("°")
    screen.font = _fonts["digits"]
    screen.brush = brush
    screen.text(value, x, y, size)
    w = screen.measure_text(value, size)[0]
    if degree:
        r = size / 10
        top = y + size * 3 // 8           # the digits' top edge
        cx, cy = x + w + r + 1, top + r
        screen.draw(shapes.circle(cx, cy, r))
        screen.brush = BG
        screen.draw(shapes.circle(cx, cy, r * 0.45))
        w += 2 * r + 2
        if unit:
            us = _unit_size(size)
            screen.font = _fonts["text"]
            screen.brush = brush
            # cap height is 5/8 of the size: put the cap top on the digits' top
            screen.text(unit, x + w, top - us * 3 // 8, us)
            w += screen.measure_text(unit, us)[0]
    return w


def box(x, y, w, h, brush, radius=3):
    screen.brush = brush
    screen.draw(shapes.rounded_rectangle(x, y, w, h, radius))


def fit(value, room):
    if width(value) <= room:
        return value
    while len(value) > 1 and width(value + "..") > room:
        value = value[:-1]
    return value.rstrip() + ".."


# ---- screen ----------------------------------------------------------------------

def draw(view):
    screen.brush = BG
    screen.clear()
    _header(view)
    if view.get("now") is None:
        _empty(view)
    else:
        _hero(view["now"], view["today"], view.get("unit", ""))
        _strip(view["strip"], view["can_left"], view["can_right"])


# A city name that does not fit beside the clock scrolls slowly within its
# space: a pause at the start, 20 px a second to the end, a pause, then back.
SCROLL_PAUSE_MS = 1500
SCROLL_MS_PER_PX = 50


def _scroll_offset(overflow, ticks):
    cycle = 2 * SCROLL_PAUSE_MS + overflow * SCROLL_MS_PER_PX
    t = ticks % cycle - SCROLL_PAUSE_MS
    return max(0, min(overflow, t // SCROLL_MS_PER_PX))


def _header(view):
    clock_text = view.get("clock") or ""
    dot = view.get("busy") or view.get("offline")
    name = view.get("city") or "Weather"
    here = view.get("here")
    x = 14 if here else 4

    auto = view.get("auto")
    right = W - 3
    if clock_text:
        right -= width(clock_text) + 3
    if dot:
        right -= 7
    tag_x = right
    if auto is not None:
        with small_font():
            tag_w = width("AUTO") + 6
        tag_x = right - tag_w
        right = tag_x - 3
    room = right - 2 - x

    overflow = width(name) - room
    if overflow > 0:
        text(name, x - _scroll_offset(overflow, view.get("ticks", 0)), 2, TEXT)
        # cover whatever runs outside the name's space
        screen.brush = BG
        screen.draw(shapes.rectangle(0, 0, x, 16))
        screen.draw(shapes.rectangle(x + room, 0, W - x - room, 16))
    else:
        text(name, x, 2, TEXT)

    if clock_text:
        text(clock_text, W - 3, 2, MUTED, "right")
    # refresh / offline indicator: a dot left of the clock
    if dot:
        screen.brush = ACCENT if view.get("busy") else WARN
        screen.draw(shapes.circle(right + 5, 2 + line_height() / 2, 2))
    if here:
        icon("p", 3, 2, 9, ACCENT)
    if auto is not None:
        # "AUTO" while locations switch by themselves (hold UP / DOWN), and the
        # time to the next switch as a bar under the header
        box(tag_x, 2, tag_w, 12, ACCENT, 2)
        with small_font():
            text("AUTO", tag_x + 3, 4, BG)
        # no moving bar at bedtime, nor when Settings > Auto bar is Off
        if view.get("auto_bar", True) and not view.get("night"):
            screen.brush = ACCENT
            screen.draw(shapes.rectangle(0, 16, int(W * auto), 1))


def _empty(view):
    h = line_height()
    y = 46
    text(view.get("message") or "Loading..", W // 2, y, WARN if view.get("failed") else TEXT, "center")
    for line in view.get("lines") or ():
        y += h + 3
        text(line, W // 2, y, MUTED, "center")


# The hourly / daily panel along the bottom, sized to its contents; the hero
# above gets the rest.
STRIP_Y = 74
CELL_W, CELL_GAP, CELL_PAD, CELL_ICON = 34, 4, 3, 18


BIG_Y, BIG_SIZE = 17, 38    # the big temperature's text origin and full size


def _hero(now, today, unit):
    h = line_height()
    icon(now["icon"], 3, 20, 46, tone(now["tone"], now["day"]))
    # the right column's widest line limits the big temperature: step down
    # from 38 until "-12°" and the like fit beside it
    room = W - 3 - max(width(today["hilo"]), width(today["rain"] or "") + 13) - 6 - 53
    size = BIG_SIZE
    while size > 20 and big_width(now["temp"], size, unit) > room:
        size -= 2
    # a smaller size keeps the baseline, so it still lines up with the rain
    base = BIG_Y + BIG_SIZE
    big(now["temp"], 53, base - size, size, TEXT, unit)
    # today's high / low and the rain chance span the big digits at full
    # size: the high / low's cap top on the digits' top, the rain's baseline
    # on their baseline (fixed, so a shrunken "-40°F" cannot squeeze them)
    col = W - 3
    top = BIG_Y + BIG_SIZE * 3 // 8
    text(today["hilo"], col, top - cap_offset(), TEXT, "right")
    if today["rain"]:
        ry = base - baseline_offset()
        text(today["rain"], col, ry, TONES["rain"], "right")
        icon("o", col - width(today["rain"]) - 13, base - 10, 10, TONES["rain"])
    # the weather in words under the big temperature
    text(fit(now["label"], W - 3 - 54), 54, STRIP_Y - line_height() - 2, TEXT)
    # the data source, credited on every forecast screen (CC BY 4.0), small,
    # at the top right of the hero above the high / low
    with small_font("tiny"):
        text(SOURCE, col, 19, MUTED, "right")


def _strip(slots, can_left, can_right):
    with small_font():
        _strip_cells(slots)
    y, cell_h = STRIP_Y, H - STRIP_Y - 2
    total = len(slots) * CELL_W + (len(slots) - 1) * CELL_GAP
    x0 = (W - total) // 2
    mid = y + cell_h // 2
    if can_left:
        _chevron(x0 - 3, mid, -1)
    if can_right:
        _chevron(x0 + total + 3, mid, 1)


def _strip_cells(slots):
    h = line_height()
    y, cell_w, gap = STRIP_Y, CELL_W, CELL_GAP
    cell_h = H - y - 2
    total = len(slots) * cell_w + (len(slots) - 1) * gap
    x0 = (W - total) // 2
    icon_size, pad = CELL_ICON, CELL_PAD
    # time at the top, temperature at the bottom, the icon centred between
    icon_y = y + (cell_h - icon_size) // 2 - 1
    for i, slot in enumerate(slots):
        x = x0 + i * (cell_w + gap)
        box(x, y, cell_w, cell_h, CELL_NOW if slot["now"] else CELL)
        cx = x + cell_w // 2
        when = slot["when"]
        if width(when) > cell_w - 2:
            when = when.split(":")[0]
        text(when, cx, y + pad, MUTED, "center")
        icon(slot["icon"], cx - icon_size // 2, icon_y, icon_size, tone(slot["tone"], slot["day"]))
        temp = slot["temp"]
        if "/" in temp and width(temp) > cell_w - 2:
            temp = temp.replace("°", "")        # "21°/12°" is too wide: "21/12"
        if "/" in temp and width(temp) > cell_w - 2:
            temp = temp.split("/")[0] + "°"     # "-5/-12" still is: the high only
        text(temp, cx, y + cell_h - pad - h, TEXT, "center")


def _chevron(x, y, direction):
    # crisp 3-step arrow made of single pixels
    screen.brush = MUTED
    for i in range(3):
        px = x + direction * i
        screen.draw(shapes.rectangle(px, y - 2 + i, 1, 1))
        screen.draw(shapes.rectangle(px, y + 2 - i, 1, 1))


# ---- menus ------------------------------------------------------------------------

def menu(view):
    """A scrolling list: view = {title, hint, rows: [(label, value)], selected, keys}."""
    screen.brush = BG
    screen.clear()
    h = line_height()
    text(fit(view["title"], 80), 5, 3, TEXT)
    if view.get("hint"):
        # how to leave this screen, small at the top right
        with small_font():
            text(view["hint"], W - 5, 5, MUTED, "right")
    top, row_h = 20, h + 5
    keys_y = H - h - 5           # key labels, with a small arrow under each
    visible = max(1, (keys_y - 2 - top) // row_h)
    rows, selected = view["rows"], view["selected"]
    # keep the selected row in view, roughly centred
    first = max(0, min(selected - visible // 2, len(rows) - visible))
    for i in range(first, min(len(rows), first + visible)):
        label, value = rows[i]
        y = top + (i - first) * row_h
        chosen = i == selected
        if chosen:
            box(3, y, W - 6, row_h - 1, CELL_NOW)
        value_w = width(value) + 6 if value else 0
        text(fit(label, W - 16 - value_w), 8, y + 2, TEXT if chosen else MUTED)
        if value:
            text(value, W - 8, y + 2, ACCENT if chosen else TEXT, "right")
    # scroll marks
    if first > 0:
        _chevron_up(W - 4, top - 4, -1)
    if first + visible < len(rows):
        _chevron_up(W - 4, top + visible * row_h, 1)
    keys(view["keys"], keys_y)


# Centres of the A, B and C buttons under the screen. Started from where the
# badge's own Mona Pet app puts its labels (29, 80, 131), then matched to the
# buttons by eye on the badge: C 0.6 of a symbol (6 px in nope) to the left,
# B half that.
KEY_X = (29, 78, 127)


def keys(labels, y):
    """Label each of A, B, C right above its button; "" leaves a button unlabelled."""
    h = line_height()
    for x, label in zip(KEY_X, labels):
        if not label:
            continue
        text(label, x, y, TEXT, "center")
        _chevron_up(x, y + h + 1, 1)


def _chevron_up(x, y, direction):
    # a small 3-pixel-tall arrow pointing up (-1) or down (1)
    screen.brush = MUTED
    for i in range(3):
        row = y + (i if direction > 0 else 2 - i)
        screen.draw(shapes.rectangle(x - 2 + i, row, 5 - 2 * i, 1))
