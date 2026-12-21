# Drawing for the Weather app on the 2025 badge (160x120 logical pixels,
# shown pixel-doubled on the 320x240 LCD). Everything here reads a plain
# `view` dict built by __init__.py.

from badgeware import screen, brushes, shapes

W, H = 160, 120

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


def init(icons, sans):
    _fonts["icons"] = icons
    _fonts["sans"] = sans


def tone(key, is_day=True):
    if key == "sun" and is_day is not None and not is_day:
        key = "moon"
    return TONES.get(key, TONES["cloud"])


# ---- primitives ------------------------------------------------------------------

def icon(char, x, y, size, brush):
    screen.font = _fonts["icons"]
    screen.brush = brush
    screen.text(char, x, y, size)


def width(text, size):
    screen.font = _fonts["sans"]
    return screen.measure_text(text, size)[0]


def sans(text, x, y, size, brush, align="left"):
    screen.font = _fonts["sans"]
    screen.brush = brush
    if align != "left":
        w = screen.measure_text(text, size)[0]
        x = x - w if align == "right" else x - w / 2
    screen.text(text, x, y, size)


def box(x, y, w, h, brush, radius=3):
    screen.brush = brush
    screen.draw(shapes.rounded_rectangle(x, y, w, h, radius))


def fit(text, size, room):
    if width(text, size) <= room:
        return text
    while len(text) > 1 and width(text + "...", size) > room:
        text = text[:-1]
    return text.rstrip() + "..."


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
    _footer(view)


def _header(view):
    clock_text = view.get("clock") or ""
    right = W - 4
    if clock_text:
        sans(clock_text, right, 2, 9, MUTED, "right")
        right -= width(clock_text, 9) + 6
    icon("p", 3, 2, 9, ACCENT)
    sans(fit(view.get("city") or "Weather", 9, right - 14), 14, 2, 9, TEXT)


def _empty(view):
    message = view.get("message") or "Loading..."
    sans(message, W / 2, 52, 10, WARN if view.get("failed") else MUTED, "center")
    hint = view.get("hint")
    if hint:
        sans(hint, W / 2, 68, 7, MUTED, "center")


def _hero(now, today):
    icon(now["icon"], 6, 18, 40, tone(now["tone"], now["day"]))
    x = 54
    sans(now["temp"], x, 15, 28, TEXT)
    label_x = x + width(now["temp"], 28) + 4
    sans(fit(now["label"], 8, W - 4 - label_x), label_x, 27, 8, TEXT)
    sans(today["hilo"], x, 44, 7, MUTED)
    if today["rain"]:
        sans(today["rain"], x, 53, 7, TONES["rain"])


def _strip(slots, can_left, can_right):
    y, cell_w, cell_h, gap = 66, 28, 40, 2
    x0 = (W - (len(slots) * cell_w + (len(slots) - 1) * gap)) / 2 if slots else 6
    for i, slot in enumerate(slots):
        x = x0 + i * (cell_w + gap)
        box(x, y, cell_w, cell_h, CELL_NOW if slot["now"] else CELL)
        cx = x + cell_w / 2
        sans(slot["when"], cx, y + 2, 7, MUTED, "center")
        icon(slot["icon"], cx - 7, y + 12, 14, tone(slot["tone"], slot["day"]))
        sans(slot["temp"], cx, y + 28, 8, TEXT, "center")
    # small arrows show that A / C scroll the strip
    my = y + cell_h / 2
    if can_left:
        _chevron(3, my, -1)
    if can_right:
        _chevron(W - 3, my, 1)


def _chevron(x, y, direction):
    screen.brush = MUTED
    tip = x + direction * 1.5
    screen.draw(shapes.line(tip - direction * 3, y - 3, tip, y, 1))
    screen.draw(shapes.line(tip, y, tip - direction * 3, y + 3, 1))


def _footer(view):
    sans("Open-Meteo.com", 4, 110, 6, MUTED)
    status = view.get("status") or ""
    if status:
        sans(status, W - 4, 110, 6, WARN if view.get("offline") else MUTED, "right")
