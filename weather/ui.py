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

BG = brushes.color(13, 17, 23)
CELL = brushes.color(30, 37, 48)
CELL_NOW = brushes.color(36, 52, 76)
TEXT = brushes.color(230, 237, 243)
MUTED = brushes.color(165, 173, 183)
ACCENT = brushes.color(88, 166, 255)
WARN = brushes.color(255, 166, 87)

TONES = {
    "sun": brushes.color(255, 172, 40),
    "moon": brushes.color(225, 222, 180),
    "cloud": brushes.color(190, 200, 214),
    "rain": brushes.color(96, 170, 255),
    "ice": brushes.color(150, 220, 255),
    "snow": brushes.color(215, 238, 255),
    "storm": brushes.color(255, 150, 50),
    "fog": brushes.color(160, 168, 178),
}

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


def _header(view):
    right = W - 3
    clock_text = view.get("clock")
    if clock_text:
        text(clock_text, right, 2, MUTED, "right")
        right -= width(clock_text) + 3
    # refresh / offline indicator: a dot left of the clock
    if view.get("busy") or view.get("offline"):
        screen.brush = ACCENT if view.get("busy") else WARN
        screen.draw(shapes.circle(right - 2, 2 + line_height() / 2, 2))
        right -= 7
    icon("p", 3, 2, 9, ACCENT)
    text(fit(view.get("city") or "Weather", right - 16), 14, 2, TEXT)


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
        text(slot["temp"], cx, y + cell_h - h - 3, TEXT, "center")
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
