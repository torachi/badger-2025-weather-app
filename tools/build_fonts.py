"""Build the app's Mona Sans fonts: weather/digits.af (big temperature) and weather/sans-bold.af (all other text).

The badge's own MonaSans-Medium.af is flattened coarsely: the round bottom of
an "8" is a straight run of about 7 pixels at size 38. This re-flattens the
outlines of "0"-"9" and "-" from the original font with a fine tolerance.

Coordinates keep the badge font's scale (the digit "1" is 80 units tall, 128
units per font size, baseline at y = 0, y pointing down), so sizes and
positions match the built-in font.

The source is the static MonaSans-Medium.ttf from
https://github.com/github/mona-sans (SIL Open Font License 1.1, Reserved Font
Name "Mona Sans"); the output is a modified version and so is not named Mona Sans.

Usage: python3 tools/build_fonts.py MonaSans-Medium.ttf weather/digits.af [--ascii]
(--ascii: every printable ASCII character instead of just the digits)
Requires: fonttools.
"""

import struct
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).parent))
from build_weather_icons import FlattenPen, _dedupe, _drop_collinear  # noqa: E402

CHARS = "-0123456789"
ONE_HEIGHT = 80           # units, as in the badge's MonaSans-Medium.af
TOLERANCE_UNITS = 0.25    # max chord error, in output units (128 per font size)


def build(ttf_path, chars=CHARS):
    font = TTFont(ttf_path)
    glyphset = font.getGlyphSet()
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]

    pen = FlattenPen(glyphset, 1)
    glyphset[cmap[ord("1")]].draw(pen)
    ys = [y for c in pen.contours for _, y in c]
    scale = ONE_HEIGHT / (max(ys) - min(ys))

    glyphs = []
    for ch in chars:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        pen = FlattenPen(glyphset, TOLERANCE_UNITS / scale)
        glyphset[name].draw(pen)
        contours = []
        for contour in pen.contours:
            pts = _drop_collinear(_dedupe([(round(x * scale), round(-y * scale)) for x, y in contour]))
            if len(pts) > 2:
                contours.append(pts)
        advance = round(hmtx[name][0] * scale)
        glyphs.append((ord(ch), advance, contours))
    return glyphs


def encode(glyphs):
    paths = sum(len(c) for _, _, c in glyphs)
    points = sum(len(p) for _, _, c in glyphs for p in c)
    out = bytearray(b"af!?")
    out += struct.pack(">HHHH", 1, len(glyphs), paths, points)
    for cp, advance, contours in glyphs:
        xs = [x for c in contours for x, _ in c] or [0]
        ys = [y for c in contours for _, y in c] or [0]
        out += struct.pack(">HbbBBBB", cp, min(xs), -max(ys), max(xs) - min(xs), max(ys) - min(ys),
                           advance, len(contours))
    for _, _, contours in glyphs:
        for contour in contours:
            out += struct.pack(">H", len(contour))
    for _, _, contours in glyphs:
        for contour in contours:
            for x, y in contour:
                out += struct.pack(">bb", x, y)
    return bytes(out)


if __name__ == "__main__":
    chars = "".join(map(chr, range(32, 127))) if "--ascii" in sys.argv else CHARS
    data = encode(build(sys.argv[1], chars))
    Path(sys.argv[2]).write_bytes(data)
    print(f"{sys.argv[2]}: {len(data)} bytes")
