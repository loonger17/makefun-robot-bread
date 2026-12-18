"""A Little Proofer — procedural make.fun illustration, Python 3 stdlib."""

import math
import os
from pathlib import Path
import random
import struct
import zlib

N = 1024
INK = "#263e43"


def rgb(s):
    return tuple(bytes.fromhex(s.lstrip("#")))


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ramp(*stops, slope=0):
    """预先算好颜色；slope 控制渐变向右下或左下倾斜。"""
    table = [rgb(stops[0][1])] * (N * 3)
    for (lo, a), (hi, b) in zip(stops, stops[1:]):
        a, b = rgb(a), rgb(b)
        for i in range(lo, hi + 1):
            table[N + i] = mix(a, b, (i - lo) / (hi - lo))
    hi, b = stops[-1]
    table[N + hi:] = [rgb(b)] * (2 * N - hi)
    return table, slope


class Canvas:
    def __init__(self):
        self.data = bytearray(N * N * 3)
        wall = [bytes(mix(rgb("#fff7de"), rgb("#edc3a0"), i / 255))
                for i in range(256)]
        counter = [bytes(mix(rgb("#f6d5aa"), rgb("#e7ad89"), i / 255))
                   for i in range(256)]
        for y in range(N):
            row = bytearray()
            dy = ((y - 419) / 650) ** 2
            for x in range(N):
                dx = ((x - 488) / 698) ** 2
                if y < 799:
                    color = wall[min(255, int(250 * (dx + dy)))]
                else:
                    color = counter[min(255, int(390 * dx + .61 * (y - 799)))]
                row.extend(color)
            self.data[y * N * 3:(y + 1) * N * 3] = row

    def poly(self, points, paint, alpha=1):
        # 纵向取四条子扫描线，横向累加实际像素覆盖率。
        buckets = {}
        end = 0
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
            if y0 == y1:
                continue
            if y0 > y1:
                x0, x1, y0, y1 = x1, x0, y1, y0
            first = max(0, math.ceil(y0 * 4 - .5))
            last = min(N * 4, math.ceil(y1 * 4 - .5))
            if first < last:
                step = (x1 - x0) / ((y1 - y0) * 4)
                base = x0 + (.5 - y0 * 4) * step
                buckets.setdefault(first, []).append((last, base, step))
                end = max(end, last)
        if not buckets:
            return
        xlo = max(0, math.floor(min(x for x, _ in points)))
        xhi = min(N, math.ceil(max(x for x, _ in points)))
        if xlo >= xhi:
            return
        solid = isinstance(paint, str)
        if solid:
            color = rgb(paint)
        else:
            table, slope = paint
        data = self.data
        active = []
        for row in range(min(buckets) // 4, (end + 3) // 4):
            dif = [0.0] * (xhi - xlo + 1)
            for sy in range(row * 4, row * 4 + 4):
                active = [e for e in active if e[0] > sy]
                active.extend(buckets.get(sy, ()))
                xs = sorted(base + step * sy for _, base, step in active)
                for left, right in zip(xs[::2], xs[1::2]):
                    left = max(xlo, left)
                    right = min(xhi, right)
                    if left >= right:
                        continue
                    p = int(left) - xlo
                    q = min(xhi - 1, int(right)) - xlo
                    if p == q:
                        dif[p] += right - left
                        dif[p + 1] -= right - left
                    else:
                        for j, value in ((p, p + xlo + 1 - left),
                                         (q, right - q - xlo)):
                            dif[j] += value
                            dif[j + 1] -= value
                        dif[p + 1] += 1
                        dif[q] -= 1
            cov = 0.0
            idx = (row * N + xlo) * 3
            for j in range(xhi - xlo):
                cov += dif[j]
                if cov > .0001:
                    if not solid:
                        color = table[N + row + int(slope * (xlo + j - 512))]
                    if cov > 3.9999 and alpha == 1:
                        data[idx], data[idx + 1], data[idx + 2] = color
                    else:
                        a = min(1, cov * .25) * alpha
                        for k in range(3):
                            old = data[idx + k]
                            data[idx + k] = round(old + (color[k] - old) * a)
                idx += 3

    def oval(self, x, y, rx, ry, paint, angle=0, alpha=1):
        co, si = math.cos(angle), math.sin(angle)
        n = max(20, min(160, int(math.sqrt(max(rx, ry)) * 9)))
        pts = [(rx * math.cos(i * math.tau / n), ry * math.sin(i * math.tau / n))
               for i in range(n)]
        self.poly([(x + u * co - v * si, y + u * si + v * co) for u, v in pts],
                  paint, alpha)

    def shape(self, paint, start, *segments, alpha=1):
        self.poly(curve(start, segments), paint, alpha)

    def stroke(self, paint, width, start, *segments, alpha=1):
        pts = curve(start, segments)
        r = width / 2
        left, right = [], []
        for i, (x, y) in enumerate(pts):
            a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            d = math.hypot(dx, dy) or 1
            u, v = -dy * r / d, dx * r / d
            left.append((x + u, y + v))
            right.append((x - u, y - v))
        # 用半圆封闭描边，两端合成一次，低透明度的蒸汽也没有接缝。
        def cap(p, a):
            t = math.atan2(a[1] - p[1], a[0] - p[0])
            return [(p[0] + r * math.cos(t - i * math.pi / 12),
                     p[1] + r * math.sin(t - i * math.pi / 12))
                    for i in range(1, 12)]
        self.poly(left + cap(pts[-1], left[-1]) + right[::-1]
                  + cap(pts[0], right[0]), paint, alpha)


def curve(start, segments):
    points = [start]
    for seg in segments:
        if len(seg) == 2:
            points.append(seg)
            continue
        x, y = points[-1]
        a, b, c, d, e, f = seg
        count = max(8, math.ceil((math.hypot(a-x, b-y) + math.hypot(c-a, d-b)
                                  + math.hypot(e-c, f-d)) / 5))
        for i in range(1, count + 1):
            t = i / count
            u = 1 - t
            points.append((u**3*x + 3*u*u*t*a + 3*u*t*t*c + t**3*e,
                           u**3*y + 3*u*u*t*b + 3*u*t*t*d + t**3*f))
    return points


def star(c, x, y, radius, color, alpha=1):
    r = radius
    c.shape(color, (x, y-r), (x+r*.23, y-r*.17, x+r*.29, y-r*.13, x+r*.74, y),
            (x+r*.24, y+r*.12, x+r*.15, y+r*.23, x, y+r),
            (x-r*.17, y+r*.22, x-r*.26, y+r*.13, x-r*.74, y),
            (x-r*.27, y-r*.12, x-r*.17, y-r*.20, x, y-r), alpha=alpha)


def heart(c, x, y, s, color):
    def at(*coords):
        return tuple(v * s + (x, y)[i % 2] for i, v in enumerate(coords))
    c.shape(color, at(0, 1), at(-.24, .81, -1.32, .20, -.99, -.43),
            at(-.78, -.87, -.28, -.9, 0, -.45),
            at(.32, -.92, .86, -.83, 1, -.41),
            at(1.19, .21, .46, .74, 0, 1))


def kitchen(c):
    p, e, s = c.shape, c.oval, c.stroke
    # 低对比度的拱窗、香草盆和搁架，给角色与面包留出最清晰的剪影。
    p("#d3aa88", (72, 462), (72, 310), (72, 185, 251, 176, 260, 302),
      (260, 462), alpha=.42)
    p("#fff5d8", (84, 450), (84, 309), (84, 198, 238, 193, 247, 305),
      (247, 450))
    p("#f4dda9", (94, 439), (94, 310), (94, 212, 229, 207, 236, 307),
      (236, 439))
    e(138, 295, 17, 17, "#fff4d5")
    p("#edc99f", (94, 382), (121, 351, 138, 363, 164, 382),
      (199, 343, 216, 356, 236, 375), (236, 439), (94, 439))
    s("#fff5d8", 8, (165, 233), (165, 444))
    s("#fff5d8", 8, (91, 337), (239, 337))
    s("#edd1a5", 14, (66, 461), (260, 461))
    for start, end in [((128, 690), (104, 633)), ((128, 690), (140, 617)),
                       ((131, 690), (164, 651))]:
        s("#c8b68c", 5, start, end)
    for x, y, a in [(101, 638, -.75), (139, 624, .32), (159, 652, .79),
                    (118, 660, -.85), (139, 653, .57)]:
        e(x, y, 9, 20, "#cec49a", a)
    p("#e1b695", (102, 683), (155, 683), (149, 732),
      (143, 740, 113, 740, 108, 732))
    s("#edccaa", 8, (100, 683), (156, 683))
    s("#dcb38f", 14, (833, 442), (978, 442))
    s("#f4d8b7", 5, (832, 437), (977, 437))
    for x, y, w in [(857, 375, 24), (931, 364, 28)]:
        p("#e9c9a6", (x-w, 431), (x-w, y+10), (x-w, y, x-w+6, y, x-w+10, y),
          (x+w-10, y), (x+w, y, x+w, y+5, x+w, y+10), (x+w, 431))
        s("#d8b691", 8, (x-w+2, y), (x+w-2, y))
        s("#f5ddbd", 4, (x-w+7, y+15), (x-w+7, 418))
    for x in (860, 939):
        s("#cfac8d", 3, (x, 452), (x, 486), alpha=.65)
    s("#ebc49e", 3, (0, 800), (1024, 800))
    s("#ffe6bd", 2, (0, 804), (1024, 804))
    for x, y, length in [(53, 880, 116), (824, 853, 104), (838, 953, 140),
                         (56, 976, 125), (211, 934, 133), (677, 889, 98)]:
        s("#c8896b", 2, (x, y), (x+length, y), alpha=.21)


def floor(c, rng):
    e, p = c.oval, c.shape
    for i in range(16):
        e(520, 853, 224-i*5.8, 41-i*1.52, "#866047", alpha=.023)
    for x, y, rx in [(220, 919, 15), (262, 877, 14), (309, 901, 15),
                     (352, 858, 15)]:
        e(x+1, y+2, rx, 7, "#b57f64", -.28, .23)
        e(x, y, rx, 7, "#fff0d6", -.28, .96)
        for i in range(3):
            e(x+8+i*4, y-8+i*1.7, 2.7, 1.8, "#fff3dd", -.28)
    p("#fff0d5", (568, 852), (608, 839, 603, 830, 643, 835),
      (662, 840, 677, 827, 704, 834), (730, 842, 722, 846, 753, 848),
      (803, 854, 781, 871, 756, 870), (715, 865, 720, 880, 679, 876),
      (645, 871, 627, 879, 607, 874), (578, 864, 548, 868, 568, 852))
    for _ in range(125):
        x, y = rng.gauss(675, 60), rng.gauss(859, 15)
        r = rng.uniform(.65, 2.5)
        e(x, y, r*1.5, r*.75, rng.choice(("#fff7e2", "#e7b995", "#ffedcf")),
          -.2, .8)


def robot(c, rng):
    p, e, s = c.shape, c.oval, c.stroke
    metal = ramp((415, "#fff8df"), (493, "#e0f2d5"), (590, "#9cd6be"),
                 (700, "#60aa9c"), slope=.21)
    face = ramp((506, "#fbfff1"), (589, "#e9f4dc"), (687, "#add7bc"), slope=.13)
    body = ramp((674, "#c8e8ce"), (765, "#8bc6ad"), (830, "#5b9e91"), slope=.3)
    for x in (473, 579):
        e(x, 854, 51, 10, "#80583e", alpha=.17)
    for x, dx in [(468, -15), (557, 17)]:
        s(INK, 26, (x, 787), (x+dx, 839))
        s("#7ebcac", 13, (x-2, 789), (x+dx-2, 836))
        e(x+dx, 833, 39, 20, INK, -.13 if dx < 0 else .13)
        e(x+dx, 829, 33, 14, "#80bcad", -.13 if dx < 0 else .13)
        s("#d1ecce", 4, (x+dx-22, 827), (x+dx-10, 822, x+dx+3, 822, x+dx+11, 823))
    s(INK, 25, (424, 727), (363, 733, 319, 696, 323, 636),
      (326, 586, 355, 516, 360, 424))
    s("#7bb6a9", 13, (423, 724), (363, 730, 318, 692, 326, 637),
      (330, 585, 359, 515, 363, 424))
    s(INK, 27, (600, 724), (670, 724, 699, 654, 702, 599),
      (705, 543, 714, 506, 733, 458))
    s("#87bfad", 14, (600, 721), (670, 720, 696, 652, 699, 595),
      (701, 544, 711, 503, 730, 457))
    for x, y in [(327, 635), (701, 588)]:
        e(x, y, 15, 15, INK)
        e(x-1, y-2, 10, 10, "#b2dcc3")
        e(x-3, y-4, 3.8, 3.8, "#e4f2d9")
    p(INK, (464, 679), (493, 673, 541, 674, 565, 688),
      (597, 704, 618, 759, 615, 793), (612, 829, 568, 837, 521, 835),
      (477, 836, 420, 826, 415, 796), (408, 760, 426, 695, 464, 679))
    p(body, (468, 686), (493, 679, 538, 681, 563, 694),
      (591, 710, 611, 762, 608, 791), (604, 821, 568, 828, 521, 828),
      (478, 829, 428, 822, 422, 794), (416, 764, 434, 703, 468, 686))
    apron = ramp((715, "#fff1d2"), (767, "#ffe4b9"), (835, "#eeb68f"))
    s("#d8836d", 12, (451, 711), (468, 726, 477, 742, 486, 758))
    s("#d8836d", 12, (569, 707), (555, 724, 549, 739, 544, 754))
    p("#a26c61", (474, 738), (490, 748, 532, 745, 548, 736),
      (564, 737, 564, 766, 570, 780), (578, 794), (581, 813, 573, 819, 561, 822),
      (534, 830, 479, 828, 463, 815), (455, 810, 458, 796, 462, 784),
      (468, 767, 464, 744, 474, 738))
    p(apron, (476, 743), (498, 752, 534, 749, 550, 741),
      (559, 739, 559, 766, 565, 783), (579, 807, 576, 817, 550, 820),
      (522, 824, 481, 824, 467, 813), (460, 808, 463, 797, 467, 784),
      (473, 767, 470, 748, 476, 743))
    p("#dd967f", (488, 778), (518, 783, 541, 781, 552, 776),
      (554, 802, 535, 810, 519, 810), (500, 810, 490, 802, 488, 778))
    s("#fff0cd", 2, (495, 785), (507, 788, 535, 788, 545, 784))
    heart(c, 521, 794, 6, "#fff0cd")

    # 头部外轮廓、耳盖和脸板沿不同的曲线走，让壳体有厚度。
    s(INK, 12, (444, 486), (438, 477, 427, 471, 417, 463))
    s("#9bcfba", 4, (441, 481), (435, 474, 425, 468, 418, 462))
    heart(c, 415, 457, 15, "#8b464e")
    heart(c, 415, 456, 11.6, "#ee7873")
    e(410, 452, 2.8, 1.8, "#ffb5a2", -.6)
    for x, y, a in [(363, 593, -.15), (666, 573, .17)]:
        e(x, y, 31, 49, INK, a)
        e(x, y-2, 24, 42, "#75b5a5", a)
        e(x, y-3, 13, 30, "#b9dec5", a)
        s("#eaf3d9", 3, (x-2, y-17), (x-4, y-8, x-4, y, x-3, y+6))
    p(INK, (350, 566), (353, 502, 403, 458, 473, 447),
      (563, 429, 641, 456, 674, 514), (704, 567, 692, 656, 643, 691),
      (592, 731, 470, 735, 408, 704), (366, 683, 343, 641, 350, 566))
    p(metal, (357, 565), (360, 505, 407, 466, 475, 454),
      (559, 437, 640, 465, 668, 518), (696, 570, 685, 650, 638, 685),
      (589, 722, 469, 727, 412, 697), (371, 675, 350, 638, 357, 565))
    s("#fff9df", 6, (378, 532), (395, 502, 425, 484, 451, 478), alpha=.9)
    p("#518e85", (375, 575), (379, 525, 427, 511, 484, 502),
      (552, 492, 619, 501, 649, 541), (678, 578, 673, 640, 636, 670),
      (587, 707, 482, 712, 420, 688), (384, 674, 368, 633, 375, 575))
    p(face, (380, 575), (384, 530, 431, 517, 484, 508),
      (552, 497, 616, 508, 645, 544), (674, 579, 668, 636, 632, 666),
      (586, 701, 484, 706, 423, 683), (390, 670, 373, 632, 380, 575))
    for x, y, rx, ry in [(451, 584, 48, 53), (575, 566, 53, 57)]:
        e(x+1, y+4, rx+3, ry+2, "#84af9d", -.15, .55)
        e(x, y, rx, ry, "#fffbe9", -.15)
        px, py = x+10, y-12
        eye = ramp((int(py-42), "#175358"), (int(py-7), "#22363f"),
                   (int(py+11), "#223842"), (int(py+40), "#438e87"))
        e(px, py, rx*.72, ry*.78, INK, -.15)
        e(px, py, rx*.65, ry*.72, eye, -.15)
        e(px-11, py-15, 12.5, 10.5, "#ffffff", -.48)
        e(px+12, py+11, 4.7, 5.3, "#c1f1dc", .19)
        e(px+1, py+23, 3, 1.6, "#7bc9b5", -.2)
    for x, y in [(414, 634), (628, 618)]:
        e(x, y, 23, 11, "#eea08b", -.14)
        for i in range(3):
            e(x-8+i*8, y+1-i*1.25, 1.9, 1.9, "#be6f66")
    p(INK, (488, 635), (505, 640, 523, 638, 543, 628),
      (548, 628, 548, 641, 543, 651), (534, 671, 507, 675, 493, 659),
      (484, 650, 482, 634, 488, 635))
    p("#f08e83", (501, 659), (509, 649, 532, 649, 538, 655),
      (532, 669, 510, 670, 501, 659))
    s("#fff7df", 4, (500, 686), (514, 688, 526, 686, 537, 682), alpha=.76)

    for x, y, spread, count in [(416, 500, 27, 24), (622, 491, 20, 15),
                                (440, 774, 14, 15), (350, 530, 10, 12),
                                (709, 529, 9, 13), (577, 792, 13, 9)]:
        for _ in range(count):
            theta = rng.random() * math.tau
            d = spread * math.sqrt(rng.random())
            r = rng.uniform(.85, 3.4)
            e(x + d*math.cos(theta), y + d*.62*math.sin(theta), r, r*.69,
              rng.choice(("#fff7dc", "#fffbe9", "#f6e8ca")), -.3, .88)


def flour_dust(c, rng):
    """Add a compact, upward drifting cloud where the robot handles dough."""
    e = c.oval
    for _ in range(34):
        x = rng.gauss(566, 44)
        y = rng.gauss(706, 25) - max(0, x - 566) * .16
        r = rng.uniform(1.1, 3.8)
        e(x, y, r * 1.45, r * .72,
          rng.choice(("#fff9e7", "#fff4d5", "#f8e8c9")),
          rng.uniform(-.45, .45), rng.uniform(.48, .82))
    for x, y, r in [(520, 681, 2.8), (552, 662, 2.2), (590, 674, 3.1),
                    (616, 699, 2.4), (575, 721, 1.8)]:
        e(x, y, r, r, "#fffdf0", alpha=.92)


def bread(c, rng):
    p, e, s = c.shape, c.oval, c.stroke
    for x, y in [(358, 423), (730, 460)]:
        e(x, y, 30, 30, INK, -.2)
        e(x, y-2, 23, 24, "#a9d8bd", -.2)
    # 左端窄而低，右端被发酵撑成一座山；缺口在山顶右坡。
    p("#66392d", (246, 357), (244, 301, 313, 270, 381, 267),
      (434, 264, 466, 293, 508, 286), (551, 280, 574, 208, 632, 178),
      (695, 145, 750, 172, 788, 208), (778, 211, 776, 222, 783, 229),
      (785, 239, 797, 245, 807, 239), (816, 249, 823, 267, 836, 290),
      (869, 348, 856, 411, 811, 449), (745, 504, 630, 477, 552, 451),
      (489, 431, 439, 448, 379, 437), (310, 426, 251, 412, 246, 357))
    crust = ramp((150, "#f7b75e"), (248, "#ed9e4b"), (339, "#dc8037"),
                 (404, "#b86130"), (482, "#914b2e"), slope=-.10)
    p(crust, (254, 356), (250, 306, 317, 277, 382, 275),
      (435, 272, 466, 301, 510, 294), (555, 287, 582, 215, 637, 185),
      (692, 155, 744, 176, 778, 207), (770, 213, 769, 225, 775, 231),
      (778, 244, 794, 252, 805, 247), (813, 259, 823, 283, 829, 294),
      (861, 350, 847, 407, 806, 442), (744, 495, 634, 469, 555, 443),
      (489, 422, 438, 439, 381, 429), (309, 418, 259, 405, 254, 356))
    p("#9b4d2e", (257, 371), (296, 403, 370, 409, 427, 410),
      (490, 412, 523, 400, 594, 430), (676, 464, 782, 462, 832, 405),
      (821, 440, 775, 468, 730, 471), (675, 475, 610, 461, 555, 443),
      (496, 424, 438, 440, 381, 429), (317, 418, 268, 404, 257, 371), alpha=.61)
    p("#ffd28a", (264, 339), (281, 312, 332, 286, 382, 286),
      (426, 285, 449, 304, 480, 308), (449, 320, 420, 303, 380, 305),
      (335, 307, 297, 320, 264, 339), alpha=.58)
    p("#ffd38b", (543, 289), (570, 260, 592, 218, 643, 193),
      (685, 172, 728, 185, 739, 201), (699, 190, 671, 197, 648, 207),
      (604, 226, 583, 274, 543, 289), alpha=.58)
    # 割纹呈向右攀升的一排，裂开的内层用浅金色，与焦边区分。
    for x, y, scale in [(291, 351, .78), (365, 365, .93), (449, 372, .96),
                        (540, 356, 1.12), (621, 325, 1.29), (698, 307, 1.05)]:
        def at(*coords):
            return tuple(v*scale + (x, y)[i % 2] for i, v in enumerate(coords))
        p("#a7542d", at(0, 19), at(8, 1, 48, -32, 87, -32),
          at(80, -11, 43, 13, 0, 19))
        p("#fee0a1", at(3, 14), at(23, -6, 61, -29, 85, -30),
          at(70, -9, 40, 4, 3, 14))
        s("#fff0bd", 2.2*scale, at(19, 5), at(38, -7, 62, -21, 75, -24),
          alpha=.72)
    p("#fbd49a", (775, 208), (768, 216, 773, 226, 778, 231),
      (780, 242, 795, 251, 805, 244), (809, 251, 811, 256, 812, 261),
      (795, 263, 785, 254, 778, 250), (767, 246, 760, 225, 775, 208))
    for x, y in [(777, 232), (784, 244), (797, 254), (770, 227)]:
        e(x, y, 2.6, 1.65, "#d78d52", .55)
    # 只在几个明确的表面区域布置小气泡，保留大色块。
    for cx, cy, rx, ry, n in [(351, 385, 76, 19, 90), (470, 324, 58, 15, 43),
                               (601, 387, 73, 34, 91), (733, 366, 85, 47, 150),
                               (688, 222, 39, 21, 60), (746, 421, 57, 19, 58)]:
        for _ in range(n):
            t = rng.random() * math.tau
            d = math.sqrt(rng.random())
            x, y = cx+rx*d*math.cos(t), cy+ry*d*math.sin(t)
            r = rng.uniform(.6, 2.65)
            e(x, y, r*1.3, r, rng.choice(("#ffe2a0", "#8d452b", "#fff2ca", "#b96533")),
              -.35, rng.uniform(.18, .64))
    for x, y, flip in [(350, 426, -1), (739, 461, 1)]:
        for i in range(3):
            xx, yy = x + flip*i*11, y + (i-1)**2*2
            e(xx, yy, 8.5, 13, INK, flip*.38)
            e(xx, yy-2, 6.1, 9.5, "#c4e7ca", flip*.38)
    for x, y in [(330, 464), (338, 480), (319, 497), (776, 478), (785, 500)]:
        e(x, y, 3.1, 4.5, "#c27b4e", .38, .77)


def draw():
    c = Canvas()
    rng = random.Random(231219)
    kitchen(c)
    floor(c, rng)
    robot(c, rng)
    bread(c, rng)
    flour_dust(c, rng)
    # 两道蒸汽向缺口上方回卷；亮边和短落影让它在奶油背景上仍可读。
    for width, start, segments in [
        (8, (791, 214), ((832, 186, 807, 168, 790, 155),
                         (774, 142, 785, 123, 807, 120))),
        (6, (824, 225), ((855, 204, 856, 186, 844, 172),
                         (832, 159, 834, 148, 844, 139))),
    ]:
        c.stroke("#d3a184", width+3, (start[0]+2, start[1]+3),
                 *(tuple(v+(2, 3)[j % 2] for j, v in enumerate(seg))
                   for seg in segments), alpha=.30)
        c.stroke("#fff7df", width, start, *segments, alpha=.98)
        c.stroke("#ffffff", max(2, width // 3),
                 (start[0] - 1, start[1] - 2),
                 *(tuple(v + (-1, -2)[j % 2] for j, v in enumerate(seg))
                   for seg in segments), alpha=.58)
    for x, y, r in [(258, 228, 15), (294, 254, 8), (482, 230, 14),
                    (882, 302, 16), (900, 331, 7), (279, 527, 18),
                    (301, 559, 9), (788, 568, 17), (762, 600, 8),
                    (251, 742, 11), (795, 742, 10)]:
        star(c, x+1, y+2, r, "#d99c67", .60)
        star(c, x, y, r, "#fff8e2")
    for x, y, r in [(285, 212, 3.3), (467, 254, 2.9), (875, 277, 3.8),
                    (909, 289, 2.7), (254, 552, 4.3), (302, 510, 3.1),
                    (813, 550, 3.0), (808, 589, 4.0), (235, 710, 3.2),
                    (773, 722, 3.3), (527, 123, 3.4), (554, 151, 3.1)]:
        c.oval(x, y, r, r, "#fff7e1")
    return c.data


def chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload
            + struct.pack(">I", zlib.crc32(kind + payload)))


def png(pixels):
    # PNG Sub：相邻像素颜色接近，逐通道差值有利于压缩。
    stride = N * 3
    scan = bytearray((stride + 1) * N)
    for y in range(N):
        off = y * stride
        pos = off + y
        row = pixels[off:off + stride]
        scan[pos] = 1
        scan[pos + 1:pos + 4] = row[:3]
        scan[pos + 4:pos + 1 + stride] = bytes(
            (b - a) & 255 for a, b in zip(row, row[3:]))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scan, 9))
            + chunk(b"IEND", b""))


def main():
    dest = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    image = png(draw())
    if len(image) >= 1024**2:
        raise ValueError(f"PNG exceeds the entry limit: {len(image)} bytes")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "entry.png").write_bytes(image)


if __name__ == "__main__":
    main()
