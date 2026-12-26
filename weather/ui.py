# Drawing for the Weather app on the 2025 badge (160x120 logical pixels,
# shown pixel-doubled on the 320x240 LCD). Everything here reads a plain
# `view` dict built by __init__.py.
#
# Text is vector Mona Sans Bold; the big temperature has its own digits font.

import time

from badgeware import screen, brushes, shapes, Image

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
    end_glide()                 # drawn in the old colours
    theme = THEMES[name]
    c = theme["ui"]
    BG, CELL, CELL_NOW = c["bg"], c["cell"], c["cell_now"]
    TEXT, MUTED, ACCENT, WARN = c["text"], c["muted"], c["accent"], c["warn"]
    TONES = theme["tones"]


# While the panel glides (auto scroll) a full redraw, about 85 ms, would show as
# jerks. So each cell is drawn once into a small image that is then copied to
# its place (0.2 ms), and the hero and the footer are redrawn only when they
# change: the screen keeps the last frame. The images (6 KB each) are made once,
# in init(): made as needed, they broke the heap into pieces that left TLS
# hardly any block of the size it needs.
_images = []
_glide = {"hero": None, "footer": None, "fact": None, "cells": {}}


def end_glide():
    """Forget what is on screen and in the cell images."""
    _glide["hero"] = None
    _glide["cells"] = {}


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
    for _ in range(GLIDE_CELLS):
        image = Image(0, 0, CELL_W, CELL_H)
        image.antialias = Image.X4
        _images.append(image)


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
    if view.get("shift") is not None:
        _draw_glide(view)
        return
    end_glide()
    screen.brush = BG
    screen.clear()
    _header(view)
    _footer(view)
    if view.get("now") is None:
        _empty(view)
    else:
        _dot(view)
        _hero(view["now"], view["hilo"], view["facts"], view.get("unit", ""))
        _fact(view)
        _strip(view["strip"], view["can_left"], view["can_right"])


def _draw_glide(view):
    hero = (view["now"], view["hilo"], view["facts"], view.get("unit", ""))
    screen.brush = BG
    if hero != _glide["hero"]:
        screen.clear()
        _hero(*hero)
        _glide["hero"] = hero
        _glide["footer"] = _glide["fact"] = None
    else:
        screen.draw(shapes.rectangle(0, 0, W, HEADER_H))
    _header(view)
    if view["fact"] != _glide["fact"]:
        _fact(view)
        _glide["fact"] = view["fact"]
    footer = _footer_key(view)
    if footer != _glide["footer"]:
        screen.brush = BG
        screen.draw(shapes.rectangle(0, FOOTER_Y, W, H - FOOTER_Y))
        _footer(view)
        _glide["footer"] = footer
    _dot(view)
    _strip_glide(view["strip"], view["shift"])


HEADER_H = 17       # rows of the header, with the auto switch bar
FOOTER_Y = 107      # the credit, the refresh dot and the date


# A city name that does not fit beside the clock scrolls slowly within its
# space: a pause at the start, 20 px a second to the end, a pause, then back.
SCROLL_PAUSE_MS = 1500
SCROLL_MS_PER_PX = 50


def _scroll_offset(overflow, ticks):
    cycle = 2 * SCROLL_PAUSE_MS + overflow * SCROLL_MS_PER_PX
    t = ticks % cycle - SCROLL_PAUSE_MS
    return max(0, min(overflow, t // SCROLL_MS_PER_PX))


def _header(view):
    name = view.get("city") or "Weather"
    here = view.get("here")
    x = 14 if here else 4
    auto = view.get("auto")
    right = W - 3
    if auto is not None:
        with small_font():
            tag_w = width("AUTO") + 6
        right -= tag_w + 3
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
    if here:
        icon("p", 3, 2, 9, ACCENT)
    if auto is not None:
        # "AUTO" while locations switch by themselves (hold UP / DOWN)
        tag_x = W - 3 - tag_w
        box(tag_x, 2, tag_w, 12, ACCENT, 2)
        with small_font():
            text("AUTO", tag_x + 3, 4, BG)
    # the time to the next automatic switch, as a bar under the header; not at
    # bedtime, nor when Settings > Auto bar is Off
    if auto is not None and view.get("auto_bar", True) and not view.get("night"):
        screen.brush = ACCENT
        screen.draw(shapes.rectangle(0, 16, int(W * auto), 1))


def _footer_key(view):
    return view.get("clock"), view.get("now") is not None


def _footer(view):
    """Under the panel, on one baseline: the data source on the left, the date
    and time on the right."""
    base = FOOTER_Y + 10
    if view.get("now") is not None:
        # credited on every forecast screen (CC BY 4.0); without a forecast,
        # _empty() names the source
        with small_font("tiny"):
            text(SOURCE, 4, base - baseline_offset(), MUTED)
    if view.get("clock"):
        with small_font():
            text(view["clock"], W - 3, base - baseline_offset(), MUTED, "right")


BLINK_MS = 400
DOT_X, DOT_Y = 71, FOOTER_Y + 7     # between the credit (ends at 67) and the date (74)
_dot_on = None


def _dot(view):
    """Right of the credit: a blinking dot while refreshing, a steady cross when
    the last refresh failed. The shapes differ because at bedtime all is amber."""
    if view.get("busy"):
        _draw_dot(_blink_phase(), ACCENT)
    else:
        _draw_dot(False, ACCENT)
        if view.get("offline"):
            screen.brush = WARN
            for i in range(5):
                screen.draw(shapes.rectangle(DOT_X - 2 + i, DOT_Y - 2 + i, 1, 1))
                screen.draw(shapes.rectangle(DOT_X + 2 - i, DOT_Y - 2 + i, 1, 1))


def _blink_phase():
    return time.ticks_ms() // BLINK_MS % 2 == 0


def _draw_dot(on, brush):
    global _dot_on
    _dot_on = on
    screen.brush = BG
    screen.draw(shapes.rectangle(DOT_X - 2, DOT_Y - 2, 5, 5))
    if on:
        screen.brush = brush
        screen.draw(shapes.circle(DOT_X + 0.5, DOT_Y + 0.5, 2))


def blink():
    """Keep the refresh dot blinking between frames; True if the screen changed."""
    on = _blink_phase()
    if on == _dot_on:
        return False
    _draw_dot(on, ACCENT)
    return True


def _empty(view):
    h = line_height()
    y = 46
    text(view.get("message") or "Loading..", W // 2, y, WARN if view.get("failed") else TEXT, "center")
    for line in view.get("lines") or ():
        y += h + 3
        text(line, W // 2, y, MUTED, "center")


# The hourly / daily panel above the footer, sized to its contents; the hero
# above gets the rest.
STRIP_Y = 62
CELL_W, CELL_GAP, CELL_PAD, CELL_ICON = 34, 4, 3, 18
CELL_PITCH = CELL_W + CELL_GAP


BIG_Y, BIG_SIZE = 5, 38    # the big temperature's text origin and full size


def _fact_width(fact):
    """Icon, value and unit (in the small style, so "12m/s" stays short)."""
    w = 13 + width(fact[1])
    if fact[2]:
        with small_font():
            w += 1 + width(fact[2])
    return w


def _fact(view):
    """Under the high / low, on the big digits' baseline: the chance of rain,
    the wind and the humidity in turn."""
    facts = view["facts"]
    if not facts:
        return
    base = BIG_Y + BIG_SIZE
    x = W - 3
    room = max(_fact_width(fact) for fact in facts)
    screen.brush = BG
    screen.draw(shapes.rectangle(x - room, base - 11, W - x + room, 14))
    char, value, unit, key = facts[view["fact"]]
    if unit:
        with small_font():
            text(unit, x, base - baseline_offset(), TONES[key], "right")
            x -= width(unit) + 1
    text(value, x, base - baseline_offset(), TONES[key], "right")
    icon(char, x - width(value) - 13, base - 10, 10, TONES[key])


def _hero(now, hilo, facts, unit):
    icon(now["icon"], 5, 18, 42, tone(now["tone"], now["day"]))
    # the right column's widest line limits the big temperature: step down
    # from 38 until "-12°" and the like fit beside it
    room = W - 3 - max([width(hilo)] + [_fact_width(fact) for fact in facts]) - 6 - 53
    size = BIG_SIZE
    while size > 20 and big_width(now["temp"], size, unit) > room:
        size -= 2
    # a smaller size keeps the baseline, so it still lines up with the facts
    base = BIG_Y + BIG_SIZE
    big(now["temp"], 53, base - size, size, TEXT, unit)
    # today's high / low and the facts (see _fact) span the big digits at full
    # size: the high / low's cap top on the digits' top, the facts' baseline
    # on their baseline (fixed, so a shrunken "-40°F" cannot squeeze them)
    col = W - 3
    top = BIG_Y + BIG_SIZE * 3 // 8
    text(hilo, col, top - cap_offset(), TEXT, "right")
    # the weather in words under the big temperature
    text(fit(now["label"], W - 3 - 54), 54, STRIP_Y - line_height() - 2, TEXT)


CELL_H = FOOTER_Y - STRIP_Y - 1
GLIDE_CELLS = (W + CELL_GAP) // CELL_PITCH + 1     # those that fit, and one coming in


def _strip(slots, can_left, can_right):
    total = len(slots) * CELL_PITCH - CELL_GAP
    x0 = (W - total) // 2
    with small_font():
        for i, slot in enumerate(slots):
            _cell(slot, x0 + i * CELL_PITCH, STRIP_Y)
    mid = STRIP_Y + CELL_H // 2
    if can_left:
        _chevron(x0 - 3, mid, -1)
    if can_right:
        _chevron(x0 + total + 3, mid, 1)


def _strip_glide(slots, shift):
    """The panel moved `shift` pixels to the left, with one cell more than fits."""
    total = (len(slots) - 1) * CELL_PITCH - CELL_GAP
    panel = screen.window((W - total) // 2, STRIP_Y, total, CELL_H)   # clips the cells
    panel.brush = BG
    panel.clear()
    for i, image in enumerate(_cell_images(slots)):
        panel.blit(image, i * CELL_PITCH - shift, 0)


def _cell_images(slots):
    """An image of each slot's cell; those that left the panel are drawn over."""
    global screen
    old = _glide["cells"]
    keys = [tuple(sorted(slot.items())) for slot in slots]
    cells = _glide["cells"] = {key: old[key] for key in keys if key in old}
    used = list(cells.values())
    spare = [image for image in _images if not any(image is u for u in used)]
    for key, slot in zip(keys, slots):
        if key in cells:
            continue
        image = cells[key] = spare.pop()
        image.brush = BG
        image.clear()
        target, screen = screen, image      # the drawing functions use `screen`
        try:
            with small_font():
                _cell(slot, 0, 0)
        finally:
            screen = target
    return [cells[key] for key in keys]


def _cell(slot, x, y):
    h = line_height()
    cell_w, cell_h = CELL_W, CELL_H
    icon_size, pad = CELL_ICON, CELL_PAD
    # time at the top, temperature at the bottom, the icon centred between
    icon_y = y + (cell_h - icon_size) // 2 - 1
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
    end_glide()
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
