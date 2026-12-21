# Drawing for the Weather app on the 2025 badge (160x120 logical pixels,
# shown pixel-doubled on the 320x240 LCD). Everything here reads a plain
# `view` dict built by __init__.py.
#
# Small vector text turns to mush at this resolution, so all text is set in a
# pixel font at whole-pixel positions; only the big temperature and the icons
# are vector.

from badgeware import screen, brushes, shapes, PixelFont

W, H = 160, 120
FONT_DIR = "/system/assets/fonts/"
PIXEL_FONTS = ("ark", "nope", "torch", "kobold", "loser", "match", "teatime")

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

BG = CELL = CELL_NOW = TEXT = MUTED = ACCENT = WARN = None
TONES = {}


def set_theme(name):
    """Switch every colour below to the "light" or "dark" palette."""
    global BG, CELL, CELL_NOW, TEXT, MUTED, ACCENT, WARN, TONES
    theme = THEMES[name]
    c = theme["ui"]
    BG, CELL, CELL_NOW = c["bg"], c["cell"], c["cell_now"]
    TEXT, MUTED, ACCENT, WARN = c["text"], c["muted"], c["accent"], c["warn"]
    TONES = theme["tones"]


set_theme("dark")

_fonts = {}
_pixel = {"name": None, "h": 11}


def init(icons, sans, pixel="ark"):
    _fonts["icons"] = icons
    _fonts["sans"] = sans
    use(pixel)


def use(name):
    """Switch the pixel font used for all small text."""
    if name not in _fonts:
        _fonts[name] = PixelFont.load(FONT_DIR + name + ".ppf")
    _pixel["name"] = name
    screen.font = _fonts[name]
    _pixel["h"] = int(screen.measure_text("Ag")[1])


def line_height():
    return _pixel["h"]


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
    # The pixel fonts have no degree sign: a crisp 3x3 ring instead.
    screen.brush = brush
    screen.draw(shapes.rectangle(x, y, 3, 1))
    screen.draw(shapes.rectangle(x, y + 2, 3, 1))
    screen.draw(shapes.rectangle(x, y + 1, 1, 1))
    screen.draw(shapes.rectangle(x + 2, y + 1, 1, 1))


def width(value):
    screen.font = _fonts[_pixel["name"]]
    degree = value.endswith("°")
    if degree:
        value = value[:-1]
    return int(screen.measure_text(value)[0]) + (4 if degree else 0)


def text(value, x, y, brush, align="left"):
    """Pixel-font text at whole pixels; a trailing "°" is drawn as a ring."""
    w = width(value)
    if align == "right":
        x -= w
    elif align == "center":
        x -= w // 2
    x, y = int(x), int(y)
    degree = value.endswith("°")
    if degree:
        value = value[:-1]
    screen.font = _fonts[_pixel["name"]]
    screen.brush = brush
    screen.text(value, x, y)
    if degree:
        _degree(x + w - 3, y + 1, brush)


def big(value, x, y, size, brush):
    screen.font = _fonts["sans"]
    screen.brush = brush
    screen.text(value, x, y, size)
    return screen.measure_text(value, size)[0]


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
        _hero(view["now"], view["today"])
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

    right = W - 3
    if clock_text:
        right -= width(clock_text) + 3
    if dot:
        right -= 7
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


def _empty(view):
    h = line_height()
    y = 46
    text(view.get("message") or "Loading..", W // 2, y, WARN if view.get("failed") else TEXT, "center")
    for line in view.get("lines") or ():
        y += h + 3
        text(line, W // 2, y, MUTED, "center")


def _hero(now, today):
    h = line_height()
    icon(now["icon"], 4, 18, 40, tone(now["tone"], now["day"]))
    temp_w = big(now["temp"], 48, 14, 32, TEXT)
    # today's high / low and rain chance, right-aligned in a column
    col = W - 3
    y = 17
    text(today["hi"], col, y, TEXT, "right")
    text(today["lo"], col, y + h + 2, MUTED, "right")
    if today["rain"]:
        ry = y + 2 * (h + 2)
        text(today["rain"], col, ry, TONES["rain"], "right")
        icon("o", col - width(today["rain"]) - 11, ry + 1, 9, TONES["rain"])
    left = 48
    label_room = W - 3 - left - max(width(today["hi"]), width(today["lo"])) - 4
    text(fit(now["label"], max(label_room, int(temp_w))), left, 48, MUTED)


def _strip(slots, can_left, can_right):
    h = line_height()
    y, cell_w, gap = 64, 34, 4
    cell_h = H - y - 2
    total = len(slots) * cell_w + (len(slots) - 1) * gap
    x0 = (W - total) // 2
    for i, slot in enumerate(slots):
        x = x0 + i * (cell_w + gap)
        box(x, y, cell_w, cell_h, CELL_NOW if slot["now"] else CELL)
        cx = x + cell_w // 2
        when = slot["when"]
        if width(when) > cell_w - 2:
            when = when.split(":")[0]
        text(when, cx, y + 3, MUTED, "center")
        icon(slot["icon"], cx - 9, y + h + 6, 18, tone(slot["tone"], slot["day"]))
        temp = slot["temp"]
        if "/" in temp and width(temp) > cell_w - 2:
            temp = temp.split("/")[0] + "°"     # "-5/-12" is too wide: the high only
        text(temp, cx, y + cell_h - h - 3, TEXT, "center")
    mid = y + cell_h // 2
    if can_left:
        _chevron(x0 - 3, mid, -1)
    if can_right:
        _chevron(x0 + total + 3, mid, 1)


def _chevron(x, y, direction):
    # crisp 3-step arrow made of single pixels
    screen.brush = MUTED
    for i in range(3):
        px = x - direction * i
        screen.draw(shapes.rectangle(px, y - 2 + i, 1, 1))
        screen.draw(shapes.rectangle(px, y + 2 - i, 1, 1))


# ---- menus ------------------------------------------------------------------------

def menu(view):
    """A scrolling list: view = {title, right, rows: [(label, value)], selected, hint}."""
    screen.brush = BG
    screen.clear()
    h = line_height()
    text(fit(view["title"], 100), 5, 3, TEXT)
    if view.get("right"):
        text(view["right"], W - 5, 3, MUTED, "right")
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
