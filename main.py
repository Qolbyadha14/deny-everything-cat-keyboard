#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

One deterministic, stdlib-only picture-book gag: a huge orange cat sits
squarely on a keyboard, one paw still planted on the keys, the other raised
palm-out in denial under a tilted halo, while the glowing monitor behind it
shows the gibberish it just typed -- already SENT.

Drawn with an own scanline rasteriser at 2x supersampling, box-downsampled
to 1024x1024, written as PNG with zlib. No network, no random, no clock,
no model call, no Pillow: the grader image only needs the standard library.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024
SS = 2                      # supersampling factor
W = SIZE * SS

INK = (43, 26, 18)          # warm near-black outline
NAVY = (22, 38, 61)
NAVY2 = (16, 28, 47)
SLATE = (52, 64, 84)
SCREEN = (191, 243, 226)
SCREEN_DK = (20, 92, 84)
ORANGE = (245, 155, 60)
ORANGE_DK = (214, 116, 32)
CREAM = (255, 240, 214)
PINK = (244, 150, 160)
RED = (226, 54, 54)
GOLD = (255, 205, 64)
KEY = (238, 232, 216)
KEY_DK = (196, 188, 166)
WHITE = (255, 255, 255)
TEAL = (24, 130, 120)


class Canvas:
    """RGB framebuffer in 1024-space coordinates, stored at SS resolution."""

    def __init__(self):
        self.px = bytearray(W * W * 3)

    def span(self, y, x0, x1, colour):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        row = y * W * 3
        self.px[row + x0 * 3:row + (x1 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, colour):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS) - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour, rot=0.0):
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        reach = max(rx, ry)
        for yy in range(int((cy - reach) * SS), int((cy + reach) * SS) + 1):
            dy = yy / SS - cy
            # Solve the rotated-ellipse row extent analytically.
            a = (cos_r / rx) ** 2 + (sin_r / ry) ** 2
            b = 2 * dy * sin_r * cos_r * (1 / rx ** 2 - 1 / ry ** 2)
            c = dy * dy * ((sin_r / rx) ** 2 + (cos_r / ry) ** 2) - 1
            disc = b * b - 4 * a * c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-b - root) / (2 * a)
            x1 = cx + (-b + root) / (2 * a)
            self.span(yy, int(x0 * SS), int(x1 * SS), colour)

    def polygon(self, points, colour):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for i in range(len(points)):
                x1, y1 = points[i]
                x2, y2 = points[(i + 1) % len(points)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, int(nodes[i] * SS), int(nodes[i + 1] * SS), colour)

    def capsule(self, x1, y1, x2, y2, radius, colour):
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy or 1.0
        reach = radius + 2
        for yy in range(int((min(y1, y2) - reach) * SS),
                        int((max(y1, y2) + reach) * SS) + 1):
            y = yy / SS
            # Sample the row coarsely, then refine the two edges.
            lo = hi = None
            x = min(x1, x2) - reach
            end = max(x1, x2) + reach
            while x <= end:
                t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
                px, py = x1 + t * dx, y1 + t * dy
                if (x - px) ** 2 + (y - py) ** 2 <= radius * radius:
                    if lo is None:
                        lo = x
                    hi = x
                x += 2.0
            if lo is not None:
                self.span(yy, int(lo * SS), int(hi * SS), colour)

    def ring(self, cx, cy, rx, ry, width, colour, rot=0.0):
        """Ellipse outline band (halo, brows) via two nested ellipses is not
        possible with painter fills, so test the normalised radius per row
        segment: draw outer ellipse, then punch with the background colour
        is wrong over art -- instead scan x in steps along each row."""
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        reach = max(rx, ry) + width
        for yy in range(int((cy - reach) * SS), int((cy + reach) * SS) + 1):
            y = yy / SS
            lo = hi = None
            x = cx - reach
            while x <= cx + reach:
                dx, dy = x - cx, y - cy
                u = (dx * cos_r + dy * sin_r) / rx
                v = (-dx * sin_r + dy * cos_r) / ry
                r = math.sqrt(u * u + v * v)
                if abs(r - 1.0) * min(rx, ry) <= width / 2:
                    if lo is None:
                        lo = x
                    hi = x
                elif lo is not None:
                    self.span(yy, int(lo * SS), int(hi * SS), colour)
                    lo = hi = None
                x += 2.0
            if lo is not None:
                self.span(yy, int(lo * SS), int(hi * SS), colour)

    # -- outlined helpers: dark shape first, colour inset on top -----------
    def o_ellipse(self, cx, cy, rx, ry, colour, rot=0.0, outline=9):
        self.ellipse(cx, cy, rx + outline, ry + outline, INK, rot)
        self.ellipse(cx, cy, rx, ry, colour, rot)

    def o_capsule(self, x1, y1, x2, y2, radius, colour, outline=8):
        self.capsule(x1, y1, x2, y2, radius + outline, INK)
        self.capsule(x1, y1, x2, y2, radius, colour)

    def o_polygon(self, points, colour, outline=8):
        self.polygon(points, colour)
        for i in range(len(points)):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % len(points)]
            self.capsule(x1, y1, x2, y2, outline / 2, INK)

    def o_rrect(self, x, y, w, h, radius, colour, outline=9):
        self.rrect(x - outline, y - outline, w + 2 * outline,
                   h + 2 * outline, radius + outline, INK)
        self.rrect(x, y, w, h, radius, colour)

    def rrect(self, x, y, w, h, radius, colour):
        self.rect(x + radius, y, w - 2 * radius, h, colour)
        self.rect(x, y + radius, w, h - 2 * radius, colour)
        for cx, cy in ((x + radius, y + radius), (x + w - radius, y + radius),
                       (x + radius, y + h - radius),
                       (x + w - radius, y + h - radius)):
            self.ellipse(cx, cy, radius, radius, colour)


# 5x7 block glyphs, only the letters the gag needs.
GLYPHS = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00000", "00100"),
    " ": ("00000",) * 7,
}


def text(c, x, y, s, scale, colour):
    """Block text; returns the x just past the last glyph."""
    for ch in s:
        glyph = GLYPHS[ch]
        for row_i, row in enumerate(glyph):
            run = None
            for col_i, bit in enumerate(row + "0"):
                if bit == "1" and run is None:
                    run = col_i
                elif bit == "0" and run is not None:
                    c.rect(x + run * scale, y + row_i * scale,
                           (col_i - run) * scale, scale, colour)
                    run = None
        x += 6 * scale
    return x - scale


def draw_scene(c):
    # Night room: vertical gradient bands.
    for i in range(32):
        t = i / 31
        col = tuple(int(NAVY[k] + (NAVY2[k] - NAVY[k]) * t) for k in range(3))
        c.rect(0, i * 32, SIZE, 32, col)

    # Monitor: bezel, glowing screen, gibberish, SENT badge.
    c.o_rrect(64, 48, 896, 452, 36, SLATE, outline=10)
    c.rrect(100, 84, 824, 380, 24, SCREEN)
    text(c, 140, 124, "ASDFGHJKL", 10, SCREEN_DK)
    text(c, 140, 222, "QWERTYUIOP", 10, SCREEN_DK)
    end = text(c, 140, 320, "ZXCVBNM MEOW", 10, TEAL)
    c.rect(end + 14, 320, 30, 70, RED)          # cursor, still inside screen
    # Red SENT! pill overlapping the bezel corner: the twist, and it must
    # not swallow the last gibberish letter.
    c.o_rrect(692, 66, 228, 84, 42, RED, outline=8)
    text(c, 712, 84, "SENT!", 7, WHITE)
    # Monitor stand, mostly hidden behind the cat.
    c.rect(462, 500, 100, 90, SLATE)
    c.o_rrect(372, 578, 280, 34, 16, SLATE, outline=7)

    # Keyboard base: wide trapezoid filling the bottom of frame.
    c.o_polygon([(36, 1024), (988, 1024), (896, 776), (128, 776)], SLATE,
                outline=10)
    # Key rows in shallow perspective (sides stay visible beside the cat).
    for row, (y, h, inset) in enumerate(((796, 52, 150), (862, 58, 118),
                                         (934, 64, 84))):
        x = inset
        while x < SIZE - inset - 60:
            w = 78 if row < 2 else 86
            c.o_rrect(x, y, w, h, 10, KEY, outline=5)
            x += w + 16

    # Tail curling over the keys on the right, striped tip.
    c.o_capsule(700, 900, 852, 946, 44, ORANGE)
    c.o_capsule(852, 946, 920, 872, 40, ORANGE)
    c.capsule(886, 916, 920, 872, 30, ORANGE_DK)
    c.capsule(838, 934, 872, 952, 26, ORANGE_DK)

    # Body sitting squarely on the keyboard, cream belly.
    c.o_ellipse(512, 838, 262, 205, ORANGE, outline=11)
    c.ellipse(512, 884, 150, 128, CREAM)
    # Haunches either side.
    c.o_ellipse(282, 912, 96, 84, ORANGE, rot=0.35, outline=10)
    c.o_ellipse(742, 912, 96, 84, ORANGE, rot=-0.35, outline=10)

    # Ears, then the huge head.
    c.o_polygon([(322, 470), (300, 268), (478, 368)], ORANGE, outline=10)
    c.o_polygon([(702, 470), (724, 268), (546, 368)], ORANGE, outline=10)
    c.polygon([(340, 428), (330, 322), (432, 382)], PINK)
    c.polygon([(684, 428), (694, 322), (592, 382)], PINK)
    c.o_ellipse(512, 586, 252, 218, ORANGE, outline=11)
    # Forehead stripes and cheek tufts.
    for dx in (-84, 0, 84):
        c.capsule(512 + dx, 392, 512 + dx, 446, 13, ORANGE_DK)
    c.capsule(282, 640, 340, 668, 12, ORANGE_DK)
    c.capsule(742, 640, 684, 668, 12, ORANGE_DK)
    # Cream muzzle.
    c.ellipse(512, 692, 128, 84, CREAM)

    # Tilted halo: innocence, performed.
    c.ring(512, 330, 158, 42, 26, INK, rot=-0.16)
    c.ring(512, 330, 158, 42, 17, GOLD, rot=-0.16)

    # Face: huge wide eyes, pupils slid sideways toward the viewer-left,
    # raised brows, tiny flat mouth -- caught, denying everything.
    for cx in (414, 610):
        c.o_ellipse(cx, 572, 64, 80, WHITE, outline=8)
        c.ellipse(cx - 30, 548, 17, 23, INK)
        c.ellipse(cx - 36, 540, 6, 8, WHITE)
    c.capsule(352, 462, 452, 440, 11, INK)      # brows high, inner ends up
    c.capsule(672, 462, 572, 440, 11, INK)
    c.o_polygon([(488, 656), (536, 656), (512, 686)], PINK, outline=6)
    c.capsule(512, 686, 512, 706, 6, INK)
    c.capsule(466, 722, 558, 716, 7, INK)       # flat, tight, innocent mouth
    for side in (-1, 1):                        # whiskers
        for dy, tilt in ((-26, -14), (0, 0), (26, 14)):
            c.capsule(512 + side * 120, 680 + dy,
                      512 + side * 300, 680 + dy + tilt, 5, INK)
    c.ellipse(340, 668, 40, 24, PINK)           # blush
    c.ellipse(684, 668, 40, 24, PINK)
    # Sweat drop flying off: the reaction.
    c.o_polygon([(806, 396), (766, 472), (846, 472)], (120, 205, 240),
                outline=7)
    c.ellipse(806, 478, 40, 34, (120, 205, 240))

    # A keycap stuck to the belly fur: evidence, denied anyway.
    c.o_polygon([(448, 848), (516, 862), (504, 930), (436, 916)], KEY,
                outline=7)
    text(c, 458, 868, "?", 6, SCREEN_DK)

    # Left forepaw planted hard on the keys: red pressed key + click burst.
    c.o_rrect(172, 908, 176, 72, 12, RED, outline=7)
    c.o_capsule(392, 800, 300, 896, 52, ORANGE, outline=10)
    c.o_ellipse(284, 916, 78, 56, ORANGE, rot=0.25, outline=10)
    for dx in (-38, 0, 38):
        c.capsule(284 + dx, 936, 284 + dx, 958, 6, INK)
    for ang in (-2.6, -2.0, -1.4, 2.6, 2.0):
        x1 = 196 + 66 * math.cos(ang)
        y1 = 884 + 66 * math.sin(ang)
        c.capsule(x1, y1, 196 + 104 * math.cos(ang),
                  884 + 104 * math.sin(ang), 8, GOLD)

    # Right forepaw raised palm-out: "not me." Toe beans to camera.
    c.o_capsule(636, 796, 800, 668, 52, ORANGE, outline=10)
    c.o_ellipse(824, 622, 74, 84, ORANGE, rot=-0.2, outline=10)
    c.ellipse(824, 648, 34, 28, PINK)
    for dx, dy in ((-44, -34), (-15, -52), (15, -52), (44, -34)):
        c.ellipse(824 + dx, 622 + dy, 15, 19, PINK)

    # Front key row overlapping the body's bottom edge: sitting ON it.
    x = 52
    while x < SIZE - 120:
        w = 260 if 360 < x < 420 else 96
        c.o_rrect(x, 982, w, 42, 9, KEY, outline=6)
        x += w + 16


def downsample(c):
    """Box-downsample SSx to SIZE, returning rows of RGB bytes."""
    rows = []
    for y in range(SIZE):
        row = bytearray(SIZE * 3)
        for x in range(SIZE):
            for ch in range(3):
                total = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * W + x * SS) * 3 + ch
                    for dx in range(SS):
                        total += c.px[base + dx * 3]
                row[x * 3 + ch] = total // (SS * SS)
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main(argv):
    if len(argv) > 1:
        out_path = argv[1]
    else:
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
        out_path = os.path.join(out_dir, "entry.png")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    canvas = Canvas()
    draw_scene(canvas)
    size = write_png(out_path, downsample(canvas))
    print(f"wrote {out_path}: {SIZE}x{SIZE} PNG, {size} bytes")


if __name__ == "__main__":
    main(sys.argv)
