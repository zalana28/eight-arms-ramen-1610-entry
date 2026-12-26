#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

Pure Python standard library. A small shape rasterizer (gradients,
ellipses, scanline polygons, tapered bezier strokes) paints the scene
into a 2x supersampled buffer, box-downsamples it, and encodes a
1024x1024 PNG with zlib + struct. No text anywhere in the picture.
Fully deterministic: no randomness, no clock.
"""

import math
import os
import struct
import zlib

OUT = 1024
SS = 2
W = OUT * SS


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)
        self._tables = {}

    # ---- low level row span (coords already in buffer pixels) ----
    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        i0 = (y * W + x0) * 3
        i1 = (y * W + x1) * 3
        if alpha >= 1.0:
            self.buf[i0:i1] = bytes(color) * (x1 - x0)
        else:
            # per-channel lookup tables: same blend math, C-speed apply
            key = (color, alpha)
            tables = self._tables.get(key)
            if tables is None:
                ia = 1.0 - alpha
                tables = [bytes(int(color[ch] * alpha + v * ia)
                                for v in range(256)) for ch in range(3)]
                self._tables[key] = tables
            buf = self.buf
            for ch in range(3):
                buf[i0 + ch:i1:3] = bytes(buf[i0 + ch:i1:3]).translate(
                    tables[ch])

    # ---- shapes (coords in 1024 space) ----
    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS), color, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        rows = max(1, int((y1 - y0) * SS))
        for k in range(rows):
            y = int(y0 * SS) + k
            self._span(y, int(x0 * SS), int(x1 * SS),
                       mix(top, bottom, k / rows), 1.0)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        CX, CY, RX, RY = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(int(CY - RY), int(CY + RY) + 1):
            t = (y + 0.5 - CY) / RY
            if abs(t) >= 1.0:
                continue
            half = RX * math.sqrt(1.0 - t * t)
            self._span(y, int(CX - half), int(CX + half) + 1, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def poly(self, pts, color, alpha=1.0):
        P = [(x * SS, y * SS) for x, y in pts]
        n = len(P)
        ys = [p[1] for p in P]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x0, y0 = P[i]
                x1, y1 = P[(i + 1) % n]
                if (y0 <= yc < y1) or (y1 <= yc < y0):
                    nodes.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[k]), int(nodes[k + 1]) + 1,
                           color, alpha)

    def rellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0):
        """Rotated ellipse as a 44-gon."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(44):
            t = 2.0 * math.pi * i / 44
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        width / 2.0, color, alpha)

    def curve(self, p0, p1, p2, p3, w0, w1, color, alpha=1.0):
        """Cubic bezier stroke, width tapering w0 -> w1."""
        approx = (abs(p3[0]-p0[0]) + abs(p3[1]-p0[1]) + 200)
        steps = max(40, int(approx / max(2.0, min(w0, w1) * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            x = (u**3 * p0[0] + 3 * u * u * t * p1[0]
                 + 3 * u * t * t * p2[0] + t**3 * p3[0])
            y = (u**3 * p0[1] + 3 * u * u * t * p1[1]
                 + 3 * u * t * t * p2[1] + t**3 * p3[1])
            self.circle(x, y, (w0 + (w1 - w0) * t) / 2.0, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * 1.2))
        prev = None
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, color, alpha)
            prev = p

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0):
        self.arc(cx, cy, rx, ry, 0, 360, width, color, alpha)



# ---------------------------------------------------------------- palette
INK = (52, 34, 34)
CORAL = (236, 112, 90)
CORAL_D = (198, 78, 66)
CORAL_L = (250, 150, 124)
CREAM = (255, 242, 220)
RED = (206, 62, 54)
WOOD = (176, 116, 70)
WOOD_D = (128, 78, 46)
WOOD_L = (214, 156, 98)
BROTH = (244, 178, 92)
NOODLE = (250, 216, 140)
GREEN = (96, 168, 92)
TEAL = (44, 110, 112)


def bez(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u**3 * p0[0] + 3 * u * u * t * p1[0]
            + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1]
            + 3 * u * t * t * p2[1] + t**3 * p3[1])


def tentacle(c, p0, p1, p2, p3, w0=56, w1=28):
    """Tapered arm with darker outline and pale suckers underneath."""
    c.curve(p0, p1, p2, p3, w0 + 11, w1 + 11, CORAL_D)
    c.curve(p0, p1, p2, p3, w0, w1, CORAL)
    for i in range(2, 10):
        t = i / 10.0
        x, y = bez(p0, p1, p2, p3, t)
        r = (w0 + (w1 - w0) * t) * 0.20
        c.circle(x, y + r * 1.15, r, (255, 205, 180), 0.9)
    # curled tip
    tx, ty = p3
    c.circle(tx, ty, w1 / 2.0, CORAL)


def steam(c, x, y, h=110, alpha=0.85):
    c.curve((x, y), (x - 22, y - h * 0.35), (x + 22, y - h * 0.65),
            (x - 6, y - h), 11, 6, (255, 252, 246), alpha)


def bowl(c, cx, cy, rx, body, broth=BROTH):
    """Steaming ramen bowl centred at (cx, cy) on its rim line."""
    ry = rx * 0.62
    c.ellipse(cx, cy + ry * 0.42, rx * 0.42, ry * 0.22, INK, 0.25)
    c.ellipse(cx, cy + ry * 0.28, rx, ry * 0.78, body)          # body
    c.arc(cx, cy + ry * 0.28, rx, ry * 0.78, 15, 165, 6, INK, 0.35)
    c.rect(cx - rx * 0.34, cy + ry * 0.92, cx + rx * 0.34,
           cy + ry * 1.08, body)                                  # foot
    c.ellipse(cx, cy, rx, ry * 0.40, broth)                      # soup
    c.ring(cx, cy, rx, ry * 0.40, 6, CREAM)
    # noodle swirls
    for dx, dy, r in ((-0.38, 0.02, 0.30), (0.05, -0.10, 0.34),
                      (0.42, 0.06, 0.26)):
        c.arc(cx + dx * rx, cy + dy * ry, r * rx, r * ry * 0.55,
              0, 320, 7, NOODLE)
    # egg half, greens, nori sheet (plain shapes, no lettering)
    c.ellipse(cx - rx * 0.52, cy - ry * 0.06, rx * 0.20, ry * 0.20, CREAM)
    c.circle(cx - rx * 0.52, cy - ry * 0.06, rx * 0.10, (244, 156, 48))
    for dx, dy in ((0.30, -0.16), (0.48, 0.10), (0.14, 0.14), (-0.10, 0.18)):
        c.circle(cx + dx * rx, cy + dy * ry, rx * 0.055, GREEN)
    c.poly([(cx + rx * 0.52, cy - ry * 0.55), (cx + rx * 0.86, cy - ry * 0.30),
            (cx + rx * 0.72, cy + ry * 0.22), (cx + rx * 0.42, cy - ry * 0.02)],
           (38, 74, 58))
    steam(c, cx - rx * 0.3, cy - ry * 0.5, rx * 0.55, 0.7)
    steam(c, cx + rx * 0.28, cy - ry * 0.55, rx * 0.65, 0.55)


def backdrop(c):
    c.vgrad(0, 0, 1024, 740, (52, 92, 94), (34, 66, 70))
    # warm glow behind the chef
    c.circle(512, 440, 360, (255, 196, 120), 0.16)
    c.circle(512, 440, 250, (255, 210, 140), 0.16)
    # wooden wall slats
    for x in range(24, 1024, 64):
        c.rect(x, 150, x + 4, 740, (26, 52, 56), 0.55)
    # noren curtain: indigo panels with plain white discs
    for i in range(5):
        x = 28 + i * 198
        c.rect(x, 0, x + 172, 158, (44, 62, 110))
        c.rect(x, 146, x + 172, 158, (34, 48, 88))
        c.circle(x + 86, 76, 34, CREAM)
        c.circle(x + 86, 76, 34, CREAM)
        c.ring(x + 86, 76, 34, 34, 5, (44, 62, 110))
    c.rect(0, 158, 1024, 168, WOOD_D)
    # paper lanterns
    for cx, cy in ((118, 300), (906, 300)):
        c.line(cx, 168, cx, cy - 74, 5, INK)
        c.circle(cx, cy, 104, (255, 190, 110), 0.20)
        c.ellipse(cx, cy, 62, 76, (244, 140, 72))
        c.ellipse(cx, cy, 44, 76, (250, 166, 88))
        for dy in (-46, -22, 0, 22, 46):
            c.arc(cx, cy + dy, 60 - abs(dy) * 0.28, 13, 0, 180, 4,
                  (206, 96, 52), 0.8)
        c.rect(cx - 20, cy - 84, cx + 20, cy - 70, INK)
        c.rect(cx - 20, cy + 70, cx + 20, cy + 84, INK)
        c.line(cx, cy + 84, cx, cy + 122, 5, RED)
        c.circle(cx, cy + 130, 9, RED)
    # side shelves with stacked bowls and jars
    for sx in (36, 812):
        c.rect(sx, 520, sx + 176, 534, WOOD_D)
        for k in range(3):
            c.ellipse(sx + 44, 512 - k * 22, 36, 15, (232, 226, 214))
            c.ring(sx + 44, 506 - k * 22, 36, 12, 4, TEAL)
        c.rect(sx + 104, 452, sx + 150, 520, (214, 150, 96))
        c.rect(sx + 100, 438, sx + 154, 452, WOOD_D)
        c.rect(sx + 112, 478, sx + 142, 500, CREAM)


def pot_and_stove(c):
    # burner flames
    for fx in (150, 205, 260):
        c.poly([(fx - 20, 736), (fx, 690), (fx + 20, 736)], (96, 170, 240))
        c.poly([(fx - 10, 736), (fx, 706), (fx + 10, 736)], (250, 176, 80))
    c.rect(96, 730, 318, 748, (60, 60, 68))
    # big stock pot
    c.rect(104, 584, 310, 706, (148, 152, 160))
    c.ellipse(207, 706, 103, 30, (128, 132, 142))
    c.rect(104, 584, 132, 706, (176, 180, 188))
    c.arc(104, 626, 26, 30, 90, 270, 11, (104, 108, 118))
    c.arc(310, 626, 26, 30, -90, 90, 11, (104, 108, 118))
    c.ellipse(207, 584, 106, 30, (104, 108, 118))
    c.ellipse(207, 582, 94, 24, BROTH)
    for dx, dy in ((-44, -4), (6, 4), (48, -6)):
        c.arc(207 + dx, 582 + dy, 26, 9, 0, 320, 6, NOODLE)
    steam(c, 160, 548, 120, 0.8)
    steam(c, 252, 544, 140, 0.65)


def octopus(c):
    # --- back arms (behind head) ---
    # L1: chopsticks lifting a noodle bundle from the pot
    tentacle(c, (392, 470), (300, 392), (252, 392), (232, 448), 52, 26)
    # R1: sprinkling hand high right
    tentacle(c, (632, 460), (716, 392), (742, 420), (724, 486), 52, 26)
    # R2: arm out to the kettle
    tentacle(c, (648, 540), (748, 512), (800, 520), (828, 562), 54, 28)

    # --- body + head ---
    c.ellipse(512, 688, 178, 140, CORAL)
    c.ellipse(512, 716, 118, 96, CORAL_L)
    c.ellipse(512, 428, 192, 182, CORAL)
    c.ellipse(512, 486, 150, 118, CORAL_L)          # face lightening
    for x, y, r in ((382, 372, 17), (648, 356, 20), (668, 452, 13),
                    (356, 462, 12), (596, 300, 12)):
        c.circle(x, y, r, CORAL_D, 0.55)             # spots
    c.ellipse(452, 330, 74, 40, (255, 190, 160), 0.65)   # sheen

    # chef headband (hachimaki) with flowing tails
    c.poly([(330, 356), (694, 356), (688, 288), (336, 288)], CREAM)
    c.arc(512, 356, 182, 26, 0, 180, 8, (226, 210, 188))
    c.circle(512, 322, 30, RED)
    c.circle(512, 322, 30, RED)
    c.curve((686, 318), (762, 292), (800, 330), (856, 306),
            30, 18, CREAM)
    c.curve((688, 344), (756, 348), (796, 382), (846, 372),
            26, 15, (244, 232, 210))
    c.circle(512, 322, 30, RED)

    # focused face: brows down, eyes tracking the pot, mouth set
    c.line(396, 424, 472, 444, 15, INK)
    c.line(628, 424, 552, 444, 15, INK)
    for ex in (436, 588):
        c.ellipse(ex, 478, 37, 42, (255, 255, 252))
        c.circle(ex - 13, 486, 19, INK)              # pupils toward pot
        c.circle(ex - 19, 478, 7, (255, 255, 255))
    c.ellipse(512, 562, 30, 22, (122, 48, 44))       # open mouth, mid-call
    c.ellipse(512, 572, 19, 11, (214, 110, 104))
    c.ellipse(392, 540, 30, 17, (244, 140, 128), 0.85)
    c.ellipse(632, 540, 30, 17, (244, 140, 128), 0.85)
    # sweat of concentration
    for x, y, s in ((322, 420, 14), (706, 414, 12)):
        c.poly([(x, y - s * 1.5), (x + s * 0.75, y + s * 0.5),
                (x - s * 0.75, y + s * 0.5)], (140, 210, 240))
        c.circle(x, y + s * 0.45, s * 0.72, (140, 210, 240))

    # --- front arms ---
    # L2: ladle dipping toward the pot
    tentacle(c, (372, 566), (300, 560), (282, 596), (300, 636), 54, 28)
    c.line(300, 636, 322, 592, 10, WOOD_D)           # ladle handle
    c.ellipse(328, 582, 30, 17, (170, 174, 182))
    c.ellipse(328, 578, 23, 12, BROTH)
    c.line(328, 598, 328, 622, 5, BROTH)             # drip
    # L4: small plate of eggs, low left
    tentacle(c, (398, 660), (326, 684), (306, 700), (330, 720), 50, 26)
    c.ellipse(322, 714, 58, 16, CREAM)
    c.ring(322, 712, 58, 16, 5, TEAL)
    for dx in (-26, 2, 28):
        c.ellipse(322 + dx, 702, 17, 13, CREAM)
        c.circle(322 + dx, 702, 8, (244, 156, 48))
    # R4: stack of fresh bowls, low right
    tentacle(c, (626, 660), (698, 684), (718, 700), (694, 720), 50, 26)
    for k in range(3):
        c.ellipse(702, 708 - k * 24, 52, 19, (238, 232, 220))
        c.ring(702, 702 - k * 24, 52, 16, 5, RED if k % 2 else TEAL)


def tools_in_hands(c):
    # noodle bundle hanging from L1 chopsticks into the pot
    c.line(232, 448, 168, 392, 8, WOOD_D)
    c.line(238, 462, 178, 398, 8, (104, 64, 38))
    for dx in range(-34, 40, 12):
        c.curve((196 + dx, 404), (188 + dx, 470), (208 + dx, 520),
                (198 + dx, 578), 7, 6, NOODLE)
    c.ellipse(198, 404, 46, 17, NOODLE)
    # green onions raining from R1 onto the right bowl
    for x, y in ((772, 560), (798, 592), (764, 622), (806, 644),
                 (780, 680), (820, 576)):
        c.circle(x, y, 7, GREEN)
        c.circle(x, y, 3, (190, 230, 170))
    # kettle in R2's grip, pouring a broth stream
    c.arc(858, 548, 42, 36, 180, 360, 10, INK)
    c.ellipse(858, 612, 62, 56, (84, 96, 104))
    c.ellipse(838, 592, 30, 34, (116, 130, 140))
    c.poly([(806, 588), (756, 640), (782, 656), (818, 622)], (84, 96, 104))
    c.circle(858, 556, 13, INK)
    c.curve((764, 648), (758, 682), (762, 712), (768, 742),
            8, 6, BROTH, 0.95)


def counter_and_service(c):
    # counter top + front
    c.poly([(0, 748), (1024, 748), (1024, 1024), (0, 1024)], WOOD)
    c.vgrad(0, 748, 1024, 1024, WOOD_L, WOOD)
    c.rect(0, 748, 1024, 766, (232, 180, 118))
    c.rect(0, 812, 1024, 1024, WOOD_D)
    c.rect(0, 804, 1024, 814, (104, 62, 36))
    for x in range(70, 1024, 118):
        c.rect(x, 826, x + 5, 1024, (104, 62, 36), 0.7)
    # serving arms reaching over the counter, bowls in hand
    tentacle(c, (420, 716), (300, 760), (238, 772), (196, 796), 52, 28)
    tentacle(c, (604, 716), (724, 760), (786, 772), (828, 796), 52, 28)
    bowl(c, 176, 764, 104, RED)
    bowl(c, 848, 764, 104, TEAL)
    # centre bowl being finished (onion rain + kettle stream land here)
    bowl(c, 512, 786, 118, (52, 84, 130))
    # chopsticks resting across the centre bowl
    c.line(430, 742, 596, 726, 8, WOOD_D)
    c.line(434, 756, 598, 742, 8, (104, 64, 38))
    # motion arcs + sparkles for bustle
    for x, y, s in ((300, 300, 15), (736, 286, 13), (512, 210, 12)):
        c.poly([(x, y - s), (x + s * 0.28, y - s * 0.28), (x + s, y),
                (x + s * 0.28, y + s * 0.28), (x, y + s),
                (x - s * 0.28, y + s * 0.28), (x - s, y),
                (x - s * 0.28, y - s * 0.28)], (255, 220, 130))
    # customers' heads from behind, bottom corners (bustling counter)
    c.circle(120, 1006, 86, (66, 48, 54))            # cat-eared regular
    c.poly([(58, 962), (66, 892), (112, 940)], (66, 48, 54))
    c.poly([(182, 962), (174, 892), (128, 940)], (66, 48, 54))
    c.poly([(70, 948), (74, 912), (98, 938)], (214, 140, 140))
    c.poly([(170, 948), (166, 912), (142, 938)], (214, 140, 140))
    c.circle(904, 1012, 84, (84, 58, 44))            # bun-haired regular
    c.circle(904, 922, 34, (84, 58, 44))
    c.circle(904, 922, 12, RED)


def finish(c):
    buf = c.buf
    half = OUT / 2.0
    dx2 = [((ox - half) / half) ** 2 for ox in range(OUT)]
    stride = W * 3
    raw = bytearray()
    for oy in range(OUT):
        dy = (oy - half) / half
        dy2 = dy * dy
        row = [0]
        base = oy * SS * stride
        for ox in range(OUT):
            d2 = dx2[ox] + dy2
            v = 0.25 * (1.0 - 0.26 * (d2 - 0.6)) if d2 > 0.6 else 0.25
            i = base + ox * 6
            j = i + stride
            row.append(int((buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) * v))
            row.append(int((buf[i + 1] + buf[i + 4] + buf[j + 1]
                            + buf[j + 4]) * v))
            row.append(int((buf[i + 2] + buf[i + 5] + buf[j + 2]
                            + buf[j + 5]) * v))
        raw += bytes(row)
    return bytes(raw)


def png_bytes(raw):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    c = Canvas()
    backdrop(c)
    pot_and_stove(c)
    octopus(c)
    tools_in_hands(c)
    counter_and_service(c)
    data = png_bytes(finish(c))

    path = os.environ.get("OUTPUT_PATH")
    if not path:
        out_dir = os.environ.get("OUTPUT_DIR")
        if out_dir:
            path = os.path.join(out_dir, "entry.png")
        elif os.path.isdir("/output"):
            path = "/output/entry.png"
        else:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "entry.png")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print(path)


if __name__ == "__main__":
    main()
