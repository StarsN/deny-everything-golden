#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa cushion, and
the unshakeable calm of a dog who is certain nothing happened.

Pure-stdlib editorial cartoon renderer: a small scanline rasterizer
draws the scene at 2x and downsamples for anti-aliasing, then writes a
1024x1024 PNG with zlib/struct (no PIL needed).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
IW, IH = W * SS, H * SS

# ---------------------------------------------------------------- palette
INK = (58, 36, 24)          # warm dark-brown outline
WALL_TOP = (24, 105, 102)   # deep teal wall
WALL_BOT = (38, 138, 128)
FLOOR = (146, 94, 58)
FLOOR_DK = (122, 76, 44)
RUG = (224, 164, 62)
RUG_DK = (196, 128, 44)
SOFA = (196, 74, 60)        # coral-red sofa
SOFA_DK = (160, 52, 44)
SOFA_LT = (219, 104, 86)
FUR = (232, 168, 74)        # golden retriever
FUR_DK = (198, 128, 48)
FUR_DK2 = (172, 104, 36)
CREAM = (250, 232, 196)
FLUFF = (255, 253, 248)
FLUFF_SH = (214, 224, 232)  # cool shadow so white fluff reads on white
PINK = (240, 140, 150)
WHITE = (255, 255, 255)

buf = bytearray(IW * IH * 3)


def _set(x, y, c):
    if 0 <= x < IW and 0 <= y < IH:
        i = (y * IW + x) * 3
        buf[i], buf[i + 1], buf[i + 2] = c


def _span(y, x0, x1, c):
    if y < 0 or y >= IH:
        return
    x0 = max(0, x0)
    x1 = min(IW - 1, x1)
    if x1 < x0:
        return
    row = bytes(c) * (x1 - x0 + 1)
    i = (y * IW + x0) * 3
    buf[i:i + len(row)] = row


def rect(x0, y0, x1, y1, c):
    for y in range(int(y0 * SS), int(y1 * SS)):
        _span(y, int(x0 * SS), int(x1 * SS), c)


def vgradient(x0, y0, x1, y1, top, bot):
    steps = max(1, int((y1 - y0) * SS))
    for k in range(steps):
        t = k / steps
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        _span(int(y0 * SS) + k, int(x0 * SS), int(x1 * SS), c)


def polygon(pts, c):
    """Scanline fill. pts in design (1024) coordinates."""
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(p)
        for i in range(n):
            x0, y0 = p[i]
            x1, y1 = p[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, int(nodes[i]), int(nodes[i + 1]), c)


def ellipse(cx, cy, rx, ry, c, rot=0.0):
    if rot == 0.0:
        for dy in range(-int(ry * SS), int(ry * SS) + 1):
            t = dy / (ry * SS)
            if abs(t) > 1:
                continue
            dx = rx * SS * math.sqrt(1 - t * t)
            _span(int(cy * SS) + dy, int(cx * SS - dx), int(cx * SS + dx), c)
    else:
        pts = []
        for k in range(64):
            a = 2 * math.pi * k / 64
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                        cy + ex * math.sin(rot) + ey * math.cos(rot)))
        polygon(pts, c)


def shape_ellipse(cx, cy, rx, ry, fill, outline=INK, ow=5, rot=0.0):
    if outline:
        ellipse(cx, cy, rx + ow / 2, ry + ow / 2, outline, rot)
    ellipse(cx, cy, rx - ow / 2, ry - ow / 2, fill, rot)


def disc(cx, cy, r, c):
    ellipse(cx, cy, r, r, c)


def line(x0, y0, x1, y1, c, w=5):
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist * SS))
    for k in range(steps + 1):
        t = k / steps
        disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, w / 2, c)


def polyline(pts, c, w=5, close=False):
    seq = list(pts) + ([pts[0]] if close else [])
    for a, b in zip(seq, seq[1:]):
        line(a[0], a[1], b[0], b[1], c, w)


def shape_polygon(pts, fill, outline=INK, ow=5):
    polygon(pts, fill)
    if outline:
        polyline(pts, outline, ow, close=True)


def rounded_rect(x0, y0, x1, y1, r, fill, outline=INK, ow=5):
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(13):
            a = math.radians(a0 + 90 * k / 12)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    shape_polygon(pts, fill, outline, ow)


def arc(cx, cy, rx, ry, a0, a1, c, w=5):
    steps = max(8, int(abs(a1 - a0) * 40))
    prev = None
    for k in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * k / steps)
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], c, w)
        prev = p


def bezier(p0, p1, p2, p3, c, w=5):
    prev = None
    for k in range(41):
        t = k / 40
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        if prev:
            line(prev[0], prev[1], x, y, c, w)
        prev = (x, y)


def fluff(cx, cy, r, seed=0):
    """One scalloped cloud of cushion stuffing: shadow scallops under,
    white scallops over, so it reads against any background."""
    lobes = []
    n = 7
    for k in range(n):
        a = 2 * math.pi * k / n + seed
        lobes.append((cx + r * 0.62 * math.cos(a),
                      cy + r * 0.42 * math.sin(a),
                      r * (0.52 + 0.14 * math.sin(seed * 3 + k * 2.1))))
    for x, y, lr in lobes:
        disc(x, y + r * 0.16, lr, FLUFF_SH)
    disc(cx, cy + r * 0.14, r * 0.72, FLUFF_SH)
    for x, y, lr in lobes:
        disc(x, y, lr, FLUFF)
    disc(cx, cy, r * 0.72, FLUFF)


def fluff_bit(cx, cy, r, seed=0):
    """Small floating tuft with a soft outline."""
    for k in range(5):
        a = 2 * math.pi * k / 5 + seed
        disc(cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a),
             r * 0.62, FLUFF_SH)
    for k in range(5):
        a = 2 * math.pi * k / 5 + seed
        disc(cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a) - 2,
             r * 0.55, FLUFF)
    disc(cx, cy - 2, r * 0.6, FLUFF)


# ------------------------------------------------------------- stroke font
FONT = {
    'W': [[(0, 0), (1, 6), (2, 2), (3, 6), (4, 0)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'A': [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'C': [[(4, 1), (2.4, 0), (0.8, 0.6), (0, 2), (0, 4), (0.8, 5.4),
           (2.4, 6), (4, 5)]],
    'U': [[(0, 0), (0, 4), (0.8, 5.6), (2, 6), (3.2, 5.6), (4, 4), (4, 0)]],
    'S': [[(4, 1), (2.6, 0), (1, 0.2), (0, 1.2), (0.4, 2.6), (3.6, 3.4),
           (4, 4.6), (3, 5.9), (1.2, 6), (0, 5)]],
    'I': [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    '?': [[(0.4, 1.2), (1.2, 0.2), (2.8, 0.2), (3.8, 1.2), (3.6, 2.4),
           (2, 3.8), (2, 4.4)]],
}


def text(s, cx, y, w=30, h=46, c=INK, lw=7):
    adv = w + 9
    total = adv * len(s) - 9
    x = cx - total / 2
    for ch in s:
        if ch == 'O':
            ellipse(x + w / 2, y + h / 2, w / 2, h / 2, c)
            ellipse(x + w / 2, y + h / 2, w / 2 - lw, h / 2 - lw, WHITE)
        elif ch == '?':
            for stroke in FONT[ch]:
                polyline([(x + px * w / 4, y + py * h / 6) for px, py in stroke],
                         c, lw)
            disc(x + w / 2, y + h - 2, lw * 0.62, c)
        elif ch in FONT:
            for stroke in FONT[ch]:
                polyline([(x + px * w / 4, y + py * h / 6) for px, py in stroke],
                         c, lw)
        x += adv


# ------------------------------------------------------------------- scene
def draw():
    # wall + floor
    vgradient(0, 0, 1024, 780, WALL_TOP, WALL_BOT)
    rect(0, 780, 1024, 1024, FLOOR)
    for i, yy in enumerate(range(812, 1024, 42)):
        line(0, yy, 1024, yy, FLOOR_DK, 4)
    line(0, 780, 1024, 780, INK, 6)
    # skirting board
    rect(0, 752, 1024, 780, (240, 226, 198))
    line(0, 752, 1024, 752, INK, 4)

    # crooked picture frame, knocked askew by the "accident"
    cx, cy, ang = 168, 196, math.radians(-9)
    def rot(px, py):
        return (cx + px * math.cos(ang) - py * math.sin(ang),
                cy + px * math.sin(ang) + py * math.cos(ang))
    shape_polygon([rot(-108, -84), rot(108, -84), rot(108, 84), rot(-108, 84)],
                  (250, 240, 214), INK, 7)
    shape_polygon([rot(-84, -60), rot(84, -60), rot(84, 60), rot(-84, 60)],
                  (168, 214, 210), INK, 4)
    # little house + sun inside the picture
    sx, sy = rot(46, -34)
    disc(sx, sy, 17, RUG)
    shape_polygon([rot(-52, 34), rot(-52, -6), rot(-16, -34), rot(20, -6),
                   rot(20, 34)], WHITE, INK, 4)
    shape_polygon([rot(-60, -4), rot(-16, -42), rot(28, -4)], SOFA, INK, 4)

    # rug
    shape_ellipse(512, 928, 430, 86, RUG, INK, 6)
    ellipse(512, 928, 372, 64, RUG_DK)
    ellipse(512, 928, 330, 52, RUG)

    # ------------------------------------------------------------- sofa
    # backrest
    rounded_rect(118, 352, 906, 712, 64, SOFA, INK, 8)
    rounded_rect(150, 382, 874, 560, 48, SOFA_LT, None)
    # back cushion seams (two cushions; the dog sits on the burst one)
    line(512, 372, 512, 690, SOFA_DK, 7)
    # button tufts
    for bx in (300, 724):
        for by in (452, 548):
            disc(bx, by, 10, SOFA_DK)
    # arms
    rounded_rect(66, 512, 226, 820, 56, SOFA, INK, 8)
    rounded_rect(798, 512, 958, 820, 56, SOFA, INK, 8)
    ellipse(146, 560, 62, 34, SOFA_LT)
    ellipse(878, 560, 62, 34, SOFA_LT)
    # seat base
    rounded_rect(150, 668, 874, 842, 40, SOFA_DK, INK, 8)
    # intact left seat cushion (smugly untouched)
    rounded_rect(176, 636, 496, 736, 34, SOFA_LT, INK, 7)
    # burst right seat cushion: deflated shell with a jagged torn seam
    shape_polygon([(528, 648), (848, 648), (848, 736), (528, 736)],
                  SOFA_DK, INK, 7)
    torn = [(560, 690), (610, 656), (648, 694), (692, 652), (730, 696),
            (772, 658), (806, 694), (836, 668)]
    polyline(torn, INK, 7)
    # a rip in the backrest too, stuffing bulging out of the tear
    polyline([(736, 404), (776, 438), (744, 472)], INK, 6)
    polyline([(828, 408), (792, 440), (824, 474)], INK, 6)
    # sofa feet
    rect(150, 838, 196, 884, INK)
    rect(828, 838, 874, 884, INK)

    # fluff erupting behind / around where the dog will sit
    fluff(782, 442, 52, 2.9)          # bulging from the backrest rip
    fluff(300, 700, 86, 1.2)
    fluff(724, 696, 92, 2.6)
    fluff(512, 726, 120, 0.4)
    fluff(196, 756, 70, 3.9)
    fluff(838, 760, 74, 5.1)

    # --------------------------------------------------------------- dog
    # tail thumping out to the right, feathered, tip up in the air
    shape_ellipse(782, 762, 132, 46, FUR, INK, 7, rot=math.radians(-30))
    shape_ellipse(862, 708, 52, 26, CREAM, None, rot=math.radians(-30))

    # sitting haunches
    shape_ellipse(372, 756, 108, 92, FUR, INK, 8, rot=math.radians(18))
    shape_ellipse(652, 756, 108, 92, FUR, INK, 8, rot=math.radians(-18))
    # hind paws planted either side
    shape_ellipse(318, 848, 74, 34, FUR, INK, 7)
    shape_ellipse(706, 848, 74, 34, FUR, INK, 7)
    for px in (292, 322, 352):
        line(px, 832, px, 856, INK, 5)
    for px in (680, 710, 740):
        line(px, 832, px, 856, INK, 5)

    # body: proud upright chest
    shape_polygon([(512, 452), (618, 500), (664, 640), (648, 806),
                   (376, 806), (360, 640), (406, 500)], FUR, INK, 8)
    # planted front leg first, so the cream chest overlaps its inner edge
    shape_polygon([(390, 596), (462, 596), (456, 824), (396, 824)], FUR, INK, 7)
    ellipse(512, 664, 104, 150, CREAM)                    # cream chest
    # a few soft chest-fur tufts
    for yy in (586, 656, 726):
        polyline([(482, yy), (500, yy + 22), (512, yy + 4), (526, yy + 22),
                  (544, yy)], (222, 184, 128), 5)
    # shoulder shading, kept narrow and soft so it does not read as arms
    ellipse(404, 606, 22, 92, (222, 150, 64), rot=math.radians(8))
    ellipse(620, 606, 22, 92, (222, 150, 64), rot=math.radians(-8))

    # ears: long floppy, darker gold, behind the head
    shape_ellipse(356, 392, 66, 138, FUR_DK2, INK, 8, rot=math.radians(14))
    shape_ellipse(668, 392, 66, 138, FUR_DK2, INK, 8, rot=math.radians(-14))
    ellipse(362, 420, 34, 96, FUR_DK, rot=math.radians(14))
    ellipse(662, 420, 34, 96, FUR_DK, rot=math.radians(-14))

    # head
    shape_ellipse(512, 352, 168, 150, FUR, INK, 8)
    # forehead highlight
    ellipse(512, 262, 96, 52, (244, 192, 102))

    # muzzle
    shape_ellipse(512, 436, 96, 68, CREAM, INK, 6)
    # nose
    shape_ellipse(512, 404, 44, 32, (52, 36, 34), INK, 5)
    ellipse(496, 392, 15, 9, (150, 128, 120), rot=math.radians(-18))
    # mouth: tiny, smug, shifted sideways; one fang of innocence
    line(512, 434, 512, 456, INK, 6)
    bezier((512, 456), (486, 478), (452, 476), (438, 456), INK, 6)
    bezier((512, 456), (544, 482), (584, 478), (594, 448), INK, 6)
    shape_polygon([(560, 472), (578, 470), (568, 494)], WHITE, INK, 4)
    # whisker dots
    for dx, dy in ((-52, 440), (-34, 452), (52, 440), (34, 452)):
        disc(512 + dx, dy, 4, FUR_DK2)

    # eyes: big, half-lidded, pupils slid sideways at the viewer
    for sgn in (-1, 1):
        ex = 512 + sgn * 78
        shape_ellipse(ex, 330, 40, 46, WHITE, INK, 6)
        disc(ex + 16, 322, 21, (74, 44, 26))          # iris, side-eye
        disc(ex + 18, 322, 12, (30, 20, 16))          # pupil
        disc(ex + 24, 313, 6, WHITE)                  # glint
        # heavy innocent eyelid across the top
        shape_polygon([(ex - 42, 322), (ex - 30, 288), (ex + 30, 288),
                       (ex + 42, 322), (ex + 18, 306), (ex - 18, 306)],
                      FUR, INK, 5)
        # raised brows, high and blameless
        arc(ex, 300, 46, 34, 195, 345, FUR_DK2, 10)

    # a tuft of evidence worn as a hat; another stuck to one ear
    fluff_bit(584, 218, 40, 1.1)
    fluff_bit(340, 300, 30, 3.3)
    fluff_bit(566, 428, 20, 5.0)      # stuck beside the nose

    # right front paw raised in a shrug, drawn last so the pads show:
    # "wasn't me"
    shape_polygon([(584, 660), (646, 684), (724, 580), (664, 540)],
                  FUR, INK, 7)
    shape_ellipse(724, 548, 56, 64, FUR, INK, 7, rot=math.radians(16))
    ellipse(724, 566, 27, 31, PINK, rot=math.radians(16))   # main pad
    for dx, dy in ((-38, -30), (-14, -48), (14, -50), (38, -34)):
        ellipse(724 + dx, 548 + dy, 12, 15, PINK, rot=math.radians(16))

    # ---------------------------------------------- foreground wreckage
    fluff(240, 852, 92, 2.2)
    fluff(512, 884, 110, 4.4)
    fluff(792, 856, 96, 0.9)
    fluff(108, 916, 66, 5.6)
    fluff(922, 920, 70, 1.8)
    # torn cushion fabric draped over the drifts: folded flaps with a
    # jagged burst edge and stitch dashes along the old seam
    shape_polygon([(196, 848), (230, 764), (268, 800), (304, 786),
                   (310, 852), (242, 874)], SOFA, INK, 6)
    shape_polygon([(230, 764), (268, 800), (248, 848), (216, 842)],
                  SOFA_DK, None)
    shape_polygon([(830, 844), (796, 760), (758, 796), (722, 782),
                   (716, 848), (784, 870)], SOFA, INK, 6)
    shape_polygon([(796, 760), (758, 796), (778, 844), (810, 838)],
                  SOFA_DK, None)
    # the planted front leg and paw, on top of the fluff, toes and all;
    # tapered and aligned under the shoulder, no seam where it emerges
    polygon([(398, 768), (454, 768), (458, 842), (394, 842)], FUR)
    line(398, 768, 394, 842, INK, 7)
    line(454, 768, 458, 842, INK, 7)
    ellipse(410, 806, 9, 34, (222, 150, 64))
    shape_ellipse(426, 850, 56, 30, FUR, INK, 7)
    for px in (402, 426, 450):
        line(px, 836, px, 856, INK, 5)

    # floating fluff everywhere, still settling
    for x, y, r, s in ((120, 420, 30, 0.5), (196, 300, 22, 2.0),
                       (880, 330, 30, 4.0), (936, 470, 24, 1.4),
                       (84, 600, 26, 3.0), (950, 640, 28, 5.2),
                       (300, 150, 20, 2.8), (716, 128, 22, 0.2),
                       (430, 96, 17, 4.6), (150, 120, 16, 1.0)):
        fluff_bit(x, y, r, s)

    # ------------------------------------------------- speech bubble
    shape_polygon([(648, 196), (612, 282), (706, 214)], WHITE, INK, 6)
    rounded_rect(596, 52, 986, 224, 44, WHITE, INK, 7)
    polygon([(640, 200), (700, 200), (668, 228)], WHITE)  # open the tail join
    text("WHAT", 791, 78, w=32, h=48, lw=8)
    text("CUSHION?", 791, 142, w=32, h=48, lw=8)


# ------------------------------------------------------------------- output
def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * IW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += buf[i]
                    acc[1] += buf[i + 1]
                    acc[2] += buf[i + 2]
            j = (y * W + x) * 3
            n = SS * SS
            out[j], out[j + 1], out[j + 2] = acc[0] // n, acc[1] // n, acc[2] // n
    return bytes(out)


def write_png(path, pixels):
    raw = b"".join(b"\x00" + pixels[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        write_png(path, downsample())
    except OSError:
        os.makedirs("output", exist_ok=True)
        path = os.path.join("output", "entry.png")
        write_png(path, downsample())
    print("wrote", path)


if __name__ == "__main__":
    main()
