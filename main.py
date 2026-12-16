#!/usr/bin/env python3
"""Sofa Fluff Denial: a proud golden retriever amid exploded cushion fluff.

Pure-stdlib editorial-cartoon renderer. Everything is drawn at twice the
final size with simple scanline shapes, then box-downsampled to a crisp
1024x1024 PNG written with zlib/struct only.
"""

import math
import os
import struct
import zlib

W = 1024
SS = 2
CW = W * SS
CH = W * SS


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, color, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(color)
            else:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - alpha)
                                         + color[k] * alpha)

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        if alpha >= 1.0:
            row = bytes(color) * (x1 - x0 + 1)
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row
        else:
            for x in range(x0, x1 + 1):
                self.set(x, y, color, alpha)

    def rect(self, x, y, w, h, color, alpha=1.0):
        for yy in range(int(y), int(y + h)):
            self.span(yy, x, x + w - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        if rot == 0.0:
            for yy in range(int(cy - ry), int(cy + ry) + 1):
                t = (yy - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(yy, cx - dx, cx + dx, color, alpha)
            return
        ca, sa = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 2
        ey = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 2
        for yy in range(int(cy - ey), int(cy + ey) + 1):
            for xx in range(int(cx - ext), int(cx + ext) + 1):
                dx, dy = xx - cx, yy - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1.0:
                    self.set(xx, yy, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ring(self, cx, cy, rx, ry, thick, color, alpha=1.0,
             a0=0.0, a1=math.tau):
        steps = max(24, int(max(rx, ry) * 2.2))
        for s in range(steps + 1):
            ang = a0 + (a1 - a0) * s / steps
            x = cx + rx * math.cos(ang)
            y = cy + ry * math.sin(ang)
            self.circle(x, y, thick / 2, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for j in range(0, len(nodes) - 1, 2):
                self.span(yy, nodes[j], nodes[j + 1], color, alpha)

    def line(self, x1, y1, x2, y2, thick, color, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * 1.6))
        for s in range(steps + 1):
            t = s / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        thick / 2, color, alpha)

    def curve(self, pts, thick, color, alpha=1.0):
        # Quadratic-ish smooth path through control points (Catmull-Rom).
        p = [pts[0]] + list(pts) + [pts[-1]]
        for i in range(len(p) - 3):
            for s in range(25):
                t = s / 24
                t2, t3 = t * t, t * t * t
                x = 0.5 * ((2 * p[i + 1][0])
                           + (-p[i][0] + p[i + 2][0]) * t
                           + (2 * p[i][0] - 5 * p[i + 1][0]
                              + 4 * p[i + 2][0] - p[i + 3][0]) * t2
                           + (-p[i][0] + 3 * p[i + 1][0]
                              - 3 * p[i + 2][0] + p[i + 3][0]) * t3)
                y = 0.5 * ((2 * p[i + 1][1])
                           + (-p[i][1] + p[i + 2][1]) * t
                           + (2 * p[i][1] - 5 * p[i + 1][1]
                              + 4 * p[i + 2][1] - p[i + 3][1]) * t2
                           + (-p[i][1] + 3 * p[i + 1][1]
                              - 3 * p[i + 2][1] + p[i + 3][1]) * t3)
                self.circle(x, y, thick / 2, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=1.0):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def rrect_outline(self, x, y, w, h, r, thick, color, alpha=1.0):
        self.rrect(x, y, w, h, r, color, alpha)
        # caller redraws the interior; this helper only lays the shell


# Palette: warm room, teal sofa, golden dog, white fluff.
WALL_TOP = (250, 231, 199)
WALL_BOT = (243, 205, 158)
FLOOR = (176, 118, 72)
FLOOR_D = (146, 92, 52)
RUG = (178, 64, 58)
RUG_RING = (240, 203, 140)
SOFA = (38, 122, 133)
SOFA_D = (26, 92, 104)
SOFA_L = (64, 152, 160)
CUSHION = (238, 165, 66)
CUSHION_D = (205, 128, 42)
FLUFF = (255, 252, 244)
FLUFF_SH = (216, 222, 226)
FLUFF_LINE = (172, 186, 194)
GOLD = (232, 168, 74)
GOLD_D = (196, 128, 48)
GOLD_DD = (160, 98, 36)
CREAM = (252, 231, 190)
INK = (52, 36, 28)
PINK = (240, 130, 140)
WHITE = (255, 255, 255)


def s(v):
    return v * SS


def puff(cv, cx, cy, r, seed=0):
    """One cloud of cushion stuffing: shaded lobes with a soft outline."""
    lobes = [(-0.55, 0.18, 0.62), (0.0, -0.28, 0.78), (0.58, 0.15, 0.60),
             (-0.25, 0.34, 0.55), (0.30, 0.36, 0.52), (0.02, 0.05, 0.85)]
    for i, (ox, oy, orr) in enumerate(lobes):
        wob = math.sin(seed * 1.7 + i * 2.3) * 0.07
        cv.circle(s(cx + (ox + wob) * r), s(cy + oy * r),
                  s(r * orr), FLUFF_LINE)
    for i, (ox, oy, orr) in enumerate(lobes):
        wob = math.sin(seed * 1.7 + i * 2.3) * 0.07
        cv.circle(s(cx + (ox + wob) * r), s(cy + (oy - 0.06) * r),
                  s(r * orr * 0.92), FLUFF)
    cv.ellipse(s(cx - r * 0.18), s(cy - r * 0.34), s(r * 0.34),
               s(r * 0.16), WHITE, 0.85)
    cv.ellipse(s(cx + r * 0.30), s(cy + r * 0.42), s(r * 0.36),
               s(r * 0.15), FLUFF_SH, 0.55)


def torn_cushion(cv, cx, cy, w, h, rot, seed=0):
    """A ripped orange cushion shell with stuffing bursting out."""
    ca, sa = math.cos(rot), math.sin(rot)

    def pt(x, y):
        return (s(cx + x * ca - y * sa), s(cy + x * sa + y * ca))

    shell = [pt(-w / 2, -h / 2), pt(w / 2, -h / 2 + 8), pt(w / 2 - 10, h / 2),
             pt(-w / 2 + 12, h / 2)]
    cv.polygon(shell, CUSHION_D)
    inner = [pt(-w / 2 + 14, -h / 2 + 14), pt(w / 2 - 16, -h / 2 + 20),
             pt(w / 2 - 24, h / 2 - 14), pt(-w / 2 + 26, h / 2 - 14)]
    cv.polygon(inner, CUSHION)
    # jagged rip down the middle
    rip = []
    for i in range(9):
        t = i / 8
        jag = (18 if i % 2 else -18) * (1 - abs(t - 0.5))
        rip.append(pt(jag, -h / 2 + 16 + t * (h - 32)))
    for i in range(len(rip) - 1):
        cv.line(rip[i][0], rip[i][1], rip[i + 1][0], rip[i + 1][1],
                s(13), (122, 72, 30))
    for i in range(len(rip) - 1):
        cv.line(rip[i][0], rip[i][1], rip[i + 1][0], rip[i + 1][1],
                s(7), FLUFF)
    puff(cv, cx, cy - h * 0.08, w * 0.30, seed)
    puff(cv, cx - w * 0.28, cy + h * 0.22, w * 0.20, seed + 3)
    puff(cv, cx + w * 0.30, cy + h * 0.18, w * 0.18, seed + 5)


def draw_room(cv):
    for y in range(CH):
        t = y / CH
        if t < 0.72:
            col = mix(WALL_TOP, WALL_BOT, t / 0.72)
        else:
            col = mix(FLOOR, FLOOR_D, (t - 0.72) / 0.28)
        cv.span(y, 0, CW - 1, col)
    # skirting board and floor planks
    cv.rect(0, s(724), CW, s(16), (252, 240, 216))
    cv.rect(0, s(738), CW, s(5), (196, 150, 104))
    for i, yy in enumerate(range(782, 1024, 58)):
        cv.rect(0, s(yy), CW, s(4), FLOOR_D, 0.65)
        for xx in range((i * 173) % 420, 1024, 420):
            cv.rect(s(xx), s(yy - 54), s(4), s(54), FLOOR_D, 0.45)
    # window, left, with daylight and curtains
    cv.rrect(s(56), s(64), s(238), s(330), s(16), (120, 82, 52))
    cv.rrect(s(72), s(80), s(206), s(298), s(10), (186, 226, 238))
    cv.circle(s(228), s(140), s(34), (255, 238, 160))
    cv.ellipse(s(140), s(150), s(52), s(20), WHITE, 0.9)
    cv.ellipse(s(196), s(196), s(62), s(22), WHITE, 0.75)
    cv.polygon([(s(72), s(378)), (s(150), s(268)), (s(226), s(378))],
               (140, 196, 140))
    cv.polygon([(s(150), s(378)), (s(232), s(288)), (s(278), s(378))],
               (112, 176, 122))
    cv.rect(s(168), s(80), s(10), s(298), (120, 82, 52))
    cv.rect(s(72), s(220), s(206), s(10), (120, 82, 52))
    for side, x0 in ((0, 44), (1, 272)):
        for i in range(5):
            cv.ellipse(s(x0 + i * 9), s(232), s(13), s(178),
                       (198, 84, 78) if i % 2 else (216, 104, 92))
    cv.rect(s(36), s(48), s(282), s(12), (104, 68, 42))
    # crooked picture frame, right: the blast knocked it askew
    cx, cy, rot = 838, 196, 0.16
    ca, sa = math.cos(rot), math.sin(rot)

    def fp(x, y):
        return (s(cx + x * ca - y * sa), s(cy + x * sa + y * ca))

    cv.polygon([fp(-118, -92), fp(118, -92), fp(118, 92), fp(-118, 92)],
               (104, 68, 42))
    cv.polygon([fp(-100, -74), fp(100, -74), fp(100, 74), fp(-100, 74)],
               (214, 236, 228))
    cv.polygon([fp(-100, 74), fp(-30, -6), fp(28, 74)], (126, 184, 138))
    cv.polygon([fp(-8, 74), fp(56, 8), fp(100, 74)], (96, 160, 118))
    sun = fp(58, -42)
    cv.circle(sun[0], sun[1], s(22), (250, 204, 92))
    cv.line(s(838), s(74), s(838), s(104), s(5), INK, 0.6)
    # rug
    cv.ellipse(s(512), s(918), s(472), s(104), RUG)
    cv.ellipse(s(512), s(918), s(430), s(88), RUG_RING)
    cv.ellipse(s(512), s(918), s(392), s(74), (196, 84, 72))
    for i in range(15):
        ang = i / 15 * math.tau
        cv.circle(s(512 + 410 * math.cos(ang)), s(918 + 80 * math.sin(ang)),
                  s(7), RUG_RING)


def draw_sofa(cv):
    # soft shadow under the sofa
    cv.ellipse(s(512), s(812), s(430), s(52), (90, 52, 34), 0.35)
    # backrest
    cv.rrect(s(150), s(352), s(724), s(300), s(56), SOFA_D)
    cv.rrect(s(168), s(366), s(688), s(268), s(48), SOFA)
    # three back cushions; the middle one is gutted
    for i, x in enumerate((196, 414, 632)):
        cv.rrect(s(x), s(392), s(196), s(196), s(34), SOFA_D)
        cv.rrect(s(x + 10), s(402), s(176), s(176), s(28),
                 SOFA_L if i != 1 else (30, 104, 116))
    # gutted middle cushion: dark cavity, torn flaps, stuffing fountain
    cv.ellipse(s(512), s(492), s(74), s(66), (18, 58, 68))
    for ang in (-2.6, -2.0, -1.2, -0.5, 0.1, 0.8, 1.5, 2.3):
        x2 = 512 + 96 * math.cos(ang)
        y2 = 492 + 84 * math.sin(ang)
        cv.polygon([(s(512), s(492)),
                    (s(512 + 62 * math.cos(ang - 0.24)),
                     s(492 + 54 * math.sin(ang - 0.24))),
                    (s(x2), s(y2))], SOFA_L)
    puff(cv, 512, 470, 74, 11)
    puff(cv, 452, 512, 46, 12)
    puff(cv, 574, 508, 48, 13)
    puff(cv, 512, 408, 44, 14)
    # seat base and two seat cushions, one slid sideways
    cv.rrect(s(150), s(596), s(724), s(170), s(40), SOFA_D)
    cv.rrect(s(196), s(592), s(300), s(96), s(30), SOFA_L)
    cv.rrect(s(516), s(606), s(300), s(96), s(30), SOFA)
    cv.rrect(s(516), s(606), s(300), s(26), s(13), SOFA_L, 0.7)
    # arms
    for x in (118, 812):
        cv.rrect(s(x), s(486), s(104), s(286), s(44), SOFA_D)
        cv.rrect(s(x + 12), s(498), s(80), s(262), s(36), SOFA)
        cv.ellipse(s(x + 52), s(520), s(38), s(30), SOFA_L)
    # little wooden feet
    for x in (196, 786):
        cv.polygon([(s(x), s(766)), (s(x + 34), s(766)),
                    (s(x + 28), s(806)), (s(x + 6), s(806))], (104, 68, 42))
    # stuffing bursting over both shoulders of the seat
    puff(cv, 286, 448, 66, 17)
    puff(cv, 738, 448, 66, 18)
    puff(cv, 512, 352, 52, 19)
    # ripped throw pillow slumped on the left seat
    torn_cushion(cv, 262, 566, 178, 148, -0.30, 21)
    # its exploded twin on the floor, right, fully in view
    cv.ellipse(s(856), s(916), s(128), s(26), (90, 52, 34), 0.30)
    torn_cushion(cv, 856, 862, 208, 158, 0.34, 31)


def draw_dog(cv):
    # throne of fluff the culprit is sitting in
    cv.ellipse(s(512), s(934), s(330), s(66), (90, 52, 34), 0.28)
    for cx, cy, r, seed in ((300, 884, 86, 41), (420, 916, 104, 42),
                            (560, 924, 112, 43), (700, 900, 92, 44),
                            (786, 862, 62, 45), (238, 846, 58, 46),
                            (512, 884, 118, 47)):
        puff(cv, cx, cy, r, seed)
    # tail sweeping out to the right, mid-wag, with motion arcs
    cv.curve([(s(640), s(828)), (s(756), s(846)), (s(842), s(792)),
              (s(866), s(706))], s(52), GOLD_D)
    cv.curve([(s(640), s(828)), (s(756), s(846)), (s(842), s(792)),
              (s(866), s(706))], s(34), GOLD)
    cv.ellipse(s(862), s(700), s(30), s(46), CREAM, 1.0, 0.5)
    for r in (58, 92):
        cv.ring(s(852), s(724), s(r), s(r * 0.8), s(7), INK, 0.35,
                -1.15, -0.25)
    # hind legs splayed either side, big paws forward
    for side in (-1, 1):
        cv.ellipse(s(512 + side * 168), s(838), s(96), s(62), GOLD_D,
                   1.0, side * 0.35)
        cv.ellipse(s(512 + side * 196), s(884), s(78), s(40), GOLD,
                   1.0, side * 0.12)
        for toe in (-34, 0, 34):
            cv.line(s(512 + side * 196 + toe), s(862),
                    s(512 + side * 196 + toe), s(892), s(6), GOLD_DD, 0.8)
    # proud pear-shaped body, chest out
    cv.ellipse(s(512), s(726), s(168), s(196), GOLD_D)
    cv.ellipse(s(512), s(718), s(154), s(186), GOLD)
    cv.ellipse(s(512), s(752), s(102), s(150), CREAM)
    cv.ellipse(s(512), s(676), s(84), s(96), (254, 240, 208))
    # chest fur zigzags
    for i, yy in enumerate(range(640, 790, 36)):
        wob = 26 - i * 2
        cv.polygon([(s(512 - wob), s(yy)), (s(512 + wob), s(yy)),
                    (s(512), s(yy + 30))], CREAM)
    # straight front legs planted like a statue, paws together
    for side in (-1, 1):
        cv.rrect(s(512 + side * 74 - 34), s(726), s(68), s(168), s(30),
                 GOLD)
        cv.ellipse(s(512 + side * 74), s(898), s(52), s(30), GOLD)
        cv.ellipse(s(512 + side * 74), s(890), s(44), s(22), CREAM, 0.55)
        for toe in (-20, 0, 20):
            cv.line(s(512 + side * 74 + toe), s(884),
                    s(512 + side * 74 + toe), s(908), s(6), GOLD_DD, 0.85)
    # red collar with a gold tag: a good boy, allegedly
    cv.ring(s(512), s(548), s(104), s(58), s(30), (198, 52, 52),
            1.0, 0.15 * math.pi, 0.85 * math.pi)
    cv.circle(s(512), s(614), s(24), (244, 196, 84))
    cv.circle(s(512), s(614), s(24), INK, 0.0)
    cv.ring(s(512), s(614), s(24), s(24), s(5), (186, 140, 52))
    cv.circle(s(512), s(608), s(6), (186, 140, 52))
    # floppy ears behind the head
    for side in (-1, 1):
        cv.ellipse(s(512 + side * 150), s(448), s(52), s(150), GOLD_DD,
                   1.0, side * 0.16)
        cv.ellipse(s(512 + side * 144), s(456), s(40), s(132), GOLD_D,
                   1.0, side * 0.16)
        cv.ellipse(s(512 + side * 138), s(480), s(24), s(92),
                   (214, 152, 84), 0.8, side * 0.16)
    # big proud head, chin up
    cv.ellipse(s(512), s(404), s(160), s(156), GOLD_D)
    cv.ellipse(s(512), s(396), s(149), s(146), GOLD)
    cv.ellipse(s(512), s(330), s(118), s(74), (240, 186, 102))
    # cheek fluff
    for side in (-1, 1):
        cv.ellipse(s(512 + side * 128), s(472), s(56), s(66), GOLD)
    # muzzle
    cv.ellipse(s(512), s(482), s(96), s(70), CREAM)
    cv.ellipse(s(512), s(462), s(72), s(48), (254, 242, 214))
    # nose with a guilty speck of fluff stuck on it
    cv.ellipse(s(512), s(440), s(40), s(28), (58, 40, 36))
    cv.ellipse(s(498), s(430), s(14), s(8), (150, 120, 112))
    puff(cv, 548, 424, 24, 51)
    # smug sideways smile, one fang of innocence, tongue tip
    cv.curve([(s(512), s(466)), (s(512), s(492)), (s(478), s(508)),
              (s(444), s(496))], s(8), INK)
    cv.curve([(s(512), s(492)), (s(548), s(510)), (s(584), s(498))],
            s(8), INK)
    cv.polygon([(s(556), s(504)), (s(574), s(502)), (s(564), s(528))],
               WHITE)
    cv.ellipse(s(512), s(524), s(30), s(20), PINK)
    cv.line(s(512), s(508), s(512), s(536), s(5), (206, 96, 110))
    # eyes glancing sideways, away from the evidence; raised brows
    for side in (-1, 1):
        ex = 512 + side * 76
        cv.ellipse(s(ex), s(382), s(34), s(38), WHITE)
        cv.circle(s(ex - 13), s(376), s(19), (84, 52, 30))
        cv.circle(s(ex - 13), s(376), s(11), INK)
        cv.circle(s(ex - 19), s(368), s(6), WHITE)
        cv.ring(s(ex), s(382), s(34), s(38), s(6), INK, 0.9,
                math.pi * 1.02, math.pi * 1.98)
        cv.curve([(s(ex - 40), s(322)), (s(ex - 6), s(302)),
                  (s(ex + 36), s(314))], s(11), GOLD_DD)
    # blush of pure innocence
    for side in (-1, 1):
        cv.ellipse(s(512 + side * 124), s(462), s(30), s(17), PINK, 0.55)
    # a tuft of fluff worn like a hat, plus one on the ear
    puff(cv, 512, 252, 58, 61)
    puff(cv, 382, 330, 34, 62)
    puff(cv, 664, 812, 40, 63)
    puff(cv, 356, 796, 36, 64)


GLYPHS = {
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, scale, color):
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    for ch in text:
        rows = GLYPHS[ch]
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    cv.rect(s(x + rx * scale), s(cy + ry * scale),
                            s(scale + 0.6), s(scale + 0.6), color)
        x += 6 * scale


def draw_airborne(cv):
    # fluff still raining down everywhere
    spots = [(120, 470, 30), (196, 300, 22), (330, 180, 26), (452, 120, 20),
             (640, 150, 24), (742, 262, 30), (902, 420, 26), (948, 600, 20),
             (88, 640, 24), (168, 760, 28), (700, 420, 20), (318, 420, 18),
             (586, 262, 18), (812, 560, 22), (240, 540, 16), (904, 726, 18)]
    for i, (x, y, r) in enumerate(spots):
        puff(cv, x, y, r, 70 + i)
    # tiny drifting fibres
    for i in range(90):
        x = (i * 197 + 61) % 1000 + 12
        y = (i * 131 + 47) % 880 + 40
        r = 3 + (i * 7) % 6
        cv.circle(s(x), s(y), s(r), FLUFF, 0.85)
    # proud sparkles around the hero
    for cx, cy, r in ((318, 268, 26), (706, 300, 30), (748, 620, 22),
                      (272, 626, 20)):
        cv.polygon([(s(cx), s(cy - r)), (s(cx + r * 0.26), s(cy - r * 0.26)),
                    (s(cx + r), s(cy)), (s(cx + r * 0.26), s(cy + r * 0.26)),
                    (s(cx), s(cy + r)), (s(cx - r * 0.26), s(cy + r * 0.26)),
                    (s(cx - r), s(cy)), (s(cx - r * 0.26), s(cy - r * 0.26))],
                   (250, 204, 92))
    # speech bubble: the denial itself
    cv.polygon([(s(688), s(196)), (s(612), s(286)), (s(726), s(232))],
               WHITE)
    cv.rrect(s(636), s(58), s(352), s(150), s(44), INK)
    cv.rrect(s(644), s(66), s(336), s(134), s(38), WHITE)
    draw_text(cv, "WHAT", 812, 84, 9, INK)
    draw_text(cv, "CUSHION?", 812, 150, 7, (198, 52, 52))


def downsample(cv):
    out = bytearray(W * W * 3)
    for y in range(W):
        for x in range(W):
            i = (y * W + x) * 3
            for k in range(3):
                total = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * CW + x * SS) * 3 + k
                    for dx in range(SS):
                        total += cv.px[base + dx * 3]
                out[i + k] = total // (SS * SS)
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas(CW, CH)
    draw_room(cv)
    draw_sofa(cv)
    draw_dog(cv)
    draw_airborne(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if not os.path.isdir(out_dir):
        out_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, downsample(cv))
    print("wrote", path, W, "x", W, size, "bytes")


if __name__ == "__main__":
    main()
