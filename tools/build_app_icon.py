#!/usr/bin/env python3
"""Build the badge menu's icon for the app, weather/icon.png (24x24).

Drawn like the badge's own app icons: hard-edged pixel art with a dark outline,
two or three tones a surface, and a white one-pixel border. The border is what
makes it stand out, as the menu picks the tile's colour (one of six bright
ones) by the app's position. Edit PIXELS, then run this; it adds the border.

Usage:  python3 tools/build_app_icon.py        (standard library only)
"""

from pathlib import Path
import struct
import zlib

OUTPUT = Path(__file__).resolve().parents[1] / "weather" / "icon.png"
SIZE = 24

COLOURS = {
    "o": (226, 112, 10),    # sun: outline and rays
    "Y": (255, 184, 28),    #      body
    "y": (255, 226, 110),   #      lit side
    "n": (30, 52, 104),     # cloud: outline
    "w": (240, 247, 255),   #        lit top
    "c": (190, 214, 244),   #        body
    "s": (134, 168, 216),   #        shaded base
    "b": (24, 104, 224),    # rain
}
BORDER = (255, 255, 255)

# "." is transparent; keep the outermost pixels free for the border.
PIXELS = """
........................
...............o........
...............o........
.........o...........o..
..........o..ooooo..o...
............oyyyYYo.....
...........oyyyYYYYo....
...........oyyYYYYYo....
.......oo..oyYYYYYYo.oo.
.........nnnnYYYYYYo....
.......nnwwwwnnYYYYo....
......nwwwwwwwwnYYo.....
....nnnwwwwwwwwcnnn.o...
...nwwwwwwwwwwcccccn.o..
..nwwwwwcwwwcccccccwn...
..nwwccccccccccccccccn..
..nccccccccccccccccccn..
..nssccsssscccssssccsn..
...nssssssssssssssssn...
....nnnnnnnnnnnnnnnn....
........................
......bb....bb....bb....
.....bb....bb....bb.....
........................
"""


def pixels():
    """{(x, y): rgb} of the drawing and its border."""
    rows = PIXELS.split()
    assert len(rows) == SIZE and all(len(row) == SIZE for row in rows), "PIXELS must be 24x24"
    art = {(x, y): COLOURS[char] for y, row in enumerate(rows)
           for x, char in enumerate(row) if char != "."}
    out = dict(art)
    for x, y in art:
        for spot in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            assert 0 <= min(spot) and max(spot) < SIZE, "no room for the border at %r" % ((x, y),)
            out.setdefault(spot, BORDER)
    return out


def png(drawing):
    raw = b"".join(
        b"\0" + b"".join(bytes(drawing[x, y]) + b"\xff" if (x, y) in drawing else bytes(4)
                         for x in range(SIZE))
        for y in range(SIZE))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


if __name__ == "__main__":
    OUTPUT.write_bytes(png(pixels()))
    print("wrote", OUTPUT)
