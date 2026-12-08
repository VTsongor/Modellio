"""Small anti-aliased icons drawn in pure Python (no image files, no PIL).

Every icon is drawn on a 24 x 24 design grid with 4x supersampling and then
shrunk to the requested size, so the same drawing works for the palette,
the model tree and the toolbar.
"""
import math
import tkinter as tk

import theme


def hex2rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _col(c):
    return hex2rgb(c) if isinstance(c, str) else c


class Raster:
    SS = 4

    def __init__(self, px):
        self.px = px
        self.N = px * self.SS
        self.k = self.N / 24.0
        self.buf = [None] * (self.N * self.N)

    # ---- primitives (coordinates in the 24 x 24 design grid) ----------
    def poly(self, pts, color):
        col = _col(color)
        k, N = self.k, self.N
        P = [(x * k, y * k) for x, y in pts]
        ys = [p[1] for p in P]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(N - 1, int(math.ceil(max(ys))))
        n = len(P)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                ax, ay = P[i]
                bx, by = P[(i + 1) % n]
                if ay == by:
                    continue
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            base = y * N
            for j in range(0, len(xs) - 1, 2):
                xa = max(0, int(round(xs[j])))
                xb = min(N, int(round(xs[j + 1])))
                for x in range(xa, xb):
                    self.buf[base + x] = col

    def ellipse(self, cx, cy, rx, ry, color, fill=None, w=1.5):
        k, N = self.k, self.N
        col = _col(color)
        fcol = _col(fill) if fill else None
        x0 = max(0, int((cx - rx - 1) * k))
        x1 = min(N - 1, int((cx + rx + 1) * k))
        y0 = max(0, int((cy - ry - 1) * k))
        y1 = min(N - 1, int((cy + ry + 1) * k))
        irx, iry = max(rx - w, 0.01), max(ry - w, 0.01)
        for y in range(y0, y1 + 1):
            py = (y + 0.5) / k
            for x in range(x0, x1 + 1):
                px = (x + 0.5) / k
                u = ((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2
                if u > 1:
                    continue
                inner = ((px - cx) / irx) ** 2 + ((py - cy) / iry) ** 2
                if inner > 1:
                    self.buf[y * N + x] = col
                elif fcol is not None:
                    self.buf[y * N + x] = fcol

    def disc(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color, fill=color, w=r)

    def line(self, a, b, color, w=1.5):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n * w / 2, dx / n * w / 2
        self.poly([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny),
                   (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)], color)
        if w >= 1.2:
            self.disc(a[0], a[1], w / 2, color)
            self.disc(b[0], b[1], w / 2, color)

    def dline(self, a, b, color, w=1.5, dash=2.2, gap=1.8):
        length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        t = 0.0
        while t < length:
            t2 = min(length, t + dash)
            self.line((a[0] + ux * t, a[1] + uy * t),
                      (a[0] + ux * t2, a[1] + uy * t2), color, w)
            t += dash + gap

    def rect(self, x1, y1, x2, y2, color, fill=None, w=1.5):
        if fill:
            self.poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], fill)
        h = w / 2
        self.poly([(x1 - h, y1 - h), (x2 + h, y1 - h), (x2 + h, y1 + h), (x1 - h, y1 + h)], color)
        self.poly([(x1 - h, y2 - h), (x2 + h, y2 - h), (x2 + h, y2 + h), (x1 - h, y2 + h)], color)
        self.poly([(x1 - h, y1 - h), (x1 + h, y1 - h), (x1 + h, y2 + h), (x1 - h, y2 + h)], color)
        self.poly([(x2 - h, y1 - h), (x2 + h, y1 - h), (x2 + h, y2 + h), (x2 - h, y2 + h)], color)

    def rrect(self, x1, y1, x2, y2, rad, color, fill=None, w=1.5):
        """Rounded rectangle (corners cut in small steps)."""
        pts = []
        for cx, cy, a0 in ((x2 - rad, y1 + rad, -90), (x2 - rad, y2 - rad, 0),
                           (x1 + rad, y2 - rad, 90), (x1 + rad, y1 + rad, 180)):
            for i in range(0, 6):
                a = math.radians(a0 + i * 18)
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        if fill:
            self.poly(pts, fill)
        for i in range(len(pts)):
            self.line(pts[i], pts[(i + 1) % len(pts)], color, w)

    def outline(self, pts, color, w=1.5, closed=True):
        n = len(pts)
        for i in range(n if closed else n - 1):
            self.line(pts[i], pts[(i + 1) % n], color, w)

    # ---- output --------------------------------------------------------
    def to_photo(self, master, bg):
        S, N, px = self.SS, self.N, self.px
        bgr, bgg, bgb = hex2rgb(bg)
        img = tk.PhotoImage(master=master, width=px, height=px)
        rows, clear = [], []
        for j in range(px):
            row = []
            for i in range(px):
                cnt = r = g = b = 0
                for dy in range(S):
                    base = (j * S + dy) * N + i * S
                    for dx in range(S):
                        c = self.buf[base + dx]
                        if c is not None:
                            cnt += 1
                            r += c[0]
                            g += c[1]
                            b += c[2]
                if cnt == 0:
                    row.append(bg)
                    clear.append((i, j))
                else:
                    a = cnt / (S * S)
                    r, g, b = r / cnt, g / cnt, b / cnt
                    row.append("#%02x%02x%02x" % (
                        int(bgr * (1 - a) + r * a),
                        int(bgg * (1 - a) + g * a),
                        int(bgb * (1 - a) + b * a)))
            rows.append("{" + " ".join(row) + "}")
        img.put(" ".join(rows))
        for i, j in clear:
            img.transparency_set(i, j, True)
        return img


# ------------------------------------------------------------------ heads
def _dirs(tip, frm):
    dx, dy = tip[0] - frm[0], tip[1] - frm[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    return ux, uy, -uy, ux


def _open(r, tip, frm, col, L=5.5, W=3.3):
    ux, uy, vx, vy = _dirs(tip, frm)
    a = (tip[0] - ux * L + vx * W, tip[1] - uy * L + vy * W)
    b = (tip[0] - ux * L - vx * W, tip[1] - uy * L - vy * W)
    r.line(a, tip, col)
    r.line(b, tip, col)


def _filled(r, tip, frm, col, L=6.0, W=3.4):
    ux, uy, vx, vy = _dirs(tip, frm)
    a = (tip[0] - ux * L + vx * W, tip[1] - uy * L + vy * W)
    b = (tip[0] - ux * L - vx * W, tip[1] - uy * L - vy * W)
    r.poly([tip, a, b], col)


def _tri(r, tip, frm, col, fill, L=7.0, W=4.2):
    ux, uy, vx, vy = _dirs(tip, frm)
    a = (tip[0] - ux * L + vx * W, tip[1] - uy * L + vy * W)
    b = (tip[0] - ux * L - vx * W, tip[1] - uy * L - vy * W)
    r.poly([tip, a, b], fill)
    r.outline([tip, a, b], col, 1.3)


def _diamond(r, tip, frm, col, fill, L=4.2, W=3.2):
    ux, uy, vx, vy = _dirs(tip, frm)
    m = (tip[0] - ux * L, tip[1] - uy * L)
    pts = [tip, (m[0] + vx * W, m[1] + vy * W),
           (tip[0] - ux * 2 * L, tip[1] - uy * 2 * L),
           (m[0] - vx * W, m[1] - vy * W)]
    r.poly(pts, fill)
    r.outline(pts, col, 1.3)


# ------------------------------------------------------- element icons
def ic_select(r, I):
    r.poly([(6, 3), (6, 19), (10, 15.2), (13, 21), (15.4, 19.8), (12.5, 14.2), (17.5, 14.2)], I["ink"])
    r.poly([(7.6, 6.4), (7.6, 15.2), (10, 12.9), (13.6, 12.9)], I["shape_bg"])


def ic_class(r, I):
    ink = I["ink"]
    r.poly([(4, 3), (20, 3), (20, 21), (4, 21)], I["shape_bg"])
    r.poly([(4, 3), (20, 3), (20, 8.5), (4, 8.5)], I["f_class"])
    r.rect(4, 3, 20, 21, ink)
    r.line((4, 8.5), (20, 8.5), ink, 1.2)
    r.line((4, 14.5), (20, 14.5), ink, 1.2)


def ic_interface(r, I):
    ink = I["ink"]
    r.line((12, 12.5), (12, 20.5), ink)
    r.line((6.5, 20.5), (17.5, 20.5), ink)
    r.ellipse(12, 8, 5, 5, ink, fill=I["f_interface"], w=1.5)


def ic_enum(r, I):
    ink = I["ink"]
    r.poly([(4, 3), (20, 3), (20, 21), (4, 21)], I["shape_bg"])
    r.poly([(4, 3), (20, 3), (20, 8.5), (4, 8.5)], I["f_enum"])
    r.rect(4, 3, 20, 21, ink)
    r.line((4, 8.5), (20, 8.5), ink, 1.2)
    for y in (12.5, 15.5, 18.5):
        r.line((7, y), (16, y), I["muted"], 1.2)


def ic_datatype(r, I):
    ink = I["ink"]
    r.poly([(4, 3), (20, 3), (20, 21), (4, 21)], I["shape_bg"])
    r.poly([(4, 3), (20, 3), (20, 8.5), (4, 8.5)], I["f_datatype"])
    r.rect(4, 3, 20, 21, ink)
    r.line((4, 8.5), (20, 8.5), ink, 1.2)
    r.line((7, 13), (15, 13), I["muted"], 1.2)


def ic_actor(r, I):
    ink = I["ink"]
    r.ellipse(12, 6, 3.2, 3.2, ink, fill=I["f_actor"])
    r.line((12, 9.2), (12, 15.5), ink)
    r.line((6, 11.8), (18, 11.8), ink)
    r.line((12, 15.5), (7, 21.5), ink)
    r.line((12, 15.5), (17, 21.5), ink)


def ic_usecase(r, I):
    r.ellipse(12, 12, 9.5, 6.3, I["ink"], fill=I["f_usecase"])


def ic_boundary(r, I):
    r.rect(3.5, 3.5, 20.5, 20.5, I["ink"], fill=I["f_boundary"])
    r.line((8, 7), (16, 7), I["ink"], 1.8)


def ic_lifeline(r, I):
    r.rect(5.5, 3, 18.5, 9, I["ink"], fill=I["f_lifeline"])
    r.dline((12, 9), (12, 22), I["ink"], 1.3)


def ic_activation(r, I):
    r.rect(9, 3.5, 15, 20.5, I["ink"], fill=I["f_activation"])


def ic_fragment(r, I):
    ink = I["ink"]
    r.rect(3, 4, 21, 20, ink)
    r.poly([(3, 4), (12, 4), (12, 8.5), (10, 10.5), (3, 10.5)], I["f_fragment"])
    r.outline([(3, 4), (12, 4), (12, 8.5), (10, 10.5), (3, 10.5)], ink, 1.2)
    r.dline((3, 15), (21, 15), ink, 1.1)


def ic_initial(r, I):
    r.disc(12, 12, 6, I["ink"])


def ic_final(r, I):
    r.ellipse(12, 12, 8, 8, I["ink"], fill=I["shape_bg"])
    r.disc(12, 12, 4.4, I["ink"])


def ic_flowfinal(r, I):
    r.ellipse(12, 12, 8, 8, I["ink"], fill=I["shape_bg"])
    r.line((8, 8), (16, 16), I["ink"])
    r.line((16, 8), (8, 16), I["ink"])


def ic_action(r, I):
    r.rrect(3, 6, 21, 18, 4, I["ink"], fill=I["f_action"])


def ic_decision(r, I):
    pts = [(12, 3), (21, 12), (12, 21), (3, 12)]
    r.poly(pts, I["f_decision"])
    r.outline(pts, I["ink"])


def ic_fork(r, I):
    r.poly([(3, 9.5), (21, 9.5), (21, 14.5), (3, 14.5)], I["ink"])


def ic_state(r, I):
    r.rrect(3, 5, 21, 19, 4.5, I["ink"], fill=I["f_state"])
    r.line((3.5, 10.5), (20.5, 10.5), I["ink"], 1.1)


def ic_note(r, I):
    pts = [(4.5, 3), (15, 3), (20, 8), (20, 21), (4.5, 21)]
    r.poly(pts, I["f_note"])
    r.outline(pts, I["ink"], 1.3)
    r.outline([(15, 3), (15, 8), (20, 8)], I["ink"], 1.1, closed=False)


# ---------------------------------------------------------- link icons
def _link(r, I, dash=False, src=None, dst=None):
    ink = I["ink"]
    a, b = (2.5, 12), (21.5, 12)
    la = 2.5 + (8.4 if src in ("diamond", "fdiamond") else 0)
    lb = 21.5 - (6.5 if dst in ("tri",) else 0)
    if dash:
        r.dline((la, 12), (lb, 12), ink, 1.4, 2.2, 1.7)
    else:
        r.line((la, 12), (lb, 12), ink, 1.4)
    if src == "diamond":
        _diamond(r, a, b, ink, I["shape_bg"])
    elif src == "fdiamond":
        _diamond(r, a, b, ink, ink)
    if dst == "open":
        _open(r, b, a, ink)
    elif dst == "filled":
        _filled(r, b, a, ink)
    elif dst == "tri":
        _tri(r, b, a, ink, I["shape_bg"])


def ic_association(r, I): _link(r, I)
def ic_aggregation(r, I): _link(r, I, src="diamond")
def ic_composition(r, I): _link(r, I, src="fdiamond")
def ic_generalization(r, I): _link(r, I, dst="tri")
def ic_realization(r, I): _link(r, I, dash=True, dst="tri")
def ic_dependency(r, I): _link(r, I, dash=True, dst="open")
def ic_sync(r, I): _link(r, I, dst="filled")
def ic_async(r, I): _link(r, I, dst="open")
def ic_flow(r, I): _link(r, I, dst="open")
def ic_notelink(r, I): _link(r, I, dash=True)


def ic_create(r, I): _link(r, I, dash=False, dst="open")


def ic_destroy(r, I):
    _link(r, I, dst="open")
    r.line((18.5, 9), (22.5, 15), I["ink"], 1.2)
    r.line((22.5, 9), (18.5, 15), I["ink"], 1.2)


def ic_objectflow(r, I):
    _link(r, I, dst="open")
    r.rect(10, 9.5, 14, 13.5, I["ink"], fill=I["f_object"], w=1.1)


def ic_exception(r, I):
    ink = I["ink"]
    r.line((2.5, 17), (8, 17), ink, 1.4)
    r.line((8, 17), (12.5, 11), ink, 1.4)
    r.line((12.5, 11), (9.5, 11), ink, 1.4)
    r.line((9.5, 11), (14, 5.5), ink, 1.4)
    _open(r, (21.5, 5.5), (14, 5.5), ink)
    r.line((14, 5.5), (20, 5.5), ink, 1.4)


def ic_include(r, I):
    _link(r, I, dash=True, dst="open")
    r.line((9, 7), (11, 5.5), I["muted"], 1.2)
    r.line((9, 7), (11, 8.5), I["muted"], 1.2)


def ic_extend(r, I):
    _link(r, I, dash=True, dst="open")
    r.line((15, 7), (13, 5.5), I["muted"], 1.2)
    r.line((15, 7), (13, 8.5), I["muted"], 1.2)


def ic_return(r, I): _link(r, I, dash=True, dst="open")


def ic_transition(r, I):
    ink = I["ink"]
    r.line((2.5, 17), (8, 17), ink, 1.4)
    r.outline([(8, 17), (14, 17), (17, 14), (17, 8)], ink, 1.4, closed=False)
    r.line((17, 8), (17, 7), ink, 1.4)
    _filled(r, (17, 4.5), (17, 12), ink)
    r.disc(3.2, 17, 2.2, ink)


def ic_callactivity(r, I):
    ink = I["ink"]
    r.rrect(3, 5, 21, 19, 4, ink, fill=I["f_action"])
    r.line((17, 11), (17, 17), ink, 1.2)
    r.line((14.5, 13), (19.5, 13), ink, 1.2)
    r.line((14.5, 13), (14.5, 17), ink, 1.2)
    r.line((19.5, 13), (19.5, 17), ink, 1.2)


def ic_acceptevent(r, I):
    pts = [(3, 5), (21, 5), (21, 19), (3, 19), (8, 12)]
    r.poly(pts, I["f_action"])
    r.outline(pts, I["ink"])


def ic_sendsignal(r, I):
    pts = [(3, 5), (16, 5), (21, 12), (16, 19), (3, 19)]
    r.poly(pts, I["f_action"])
    r.outline(pts, I["ink"])


def ic_timeevent(r, I):
    ink = I["ink"]
    pts = [(3, 5), (21, 5), (21, 19), (3, 19), (8, 12)]
    r.poly(pts, I["f_action"])
    r.outline(pts, ink)
    for tri in ([(11, 8), (17, 8), (14, 12)], [(11, 16), (17, 16), (14, 12)]):
        r.poly(tri, I["shape_bg"])
        r.outline(tri, ink, 1.1)


def ic_object(r, I):
    r.rect(3.5, 6, 20.5, 18, I["ink"], fill=I["f_object"])


def ic_pin(r, I):
    r.rect(8, 8, 16, 16, I["ink"], fill=I["f_object"], w=1.6)


def ic_partition(r, I):
    ink = I["ink"]
    r.rect(3.5, 3.5, 20.5, 20.5, ink, fill=I["f_partition"])
    r.line((12, 3.5), (12, 20.5), ink, 1.2)
    r.line((3.5, 8), (20.5, 8), ink, 1.2)


def ic_region(r, I):
    pts = [(7, 5), (17, 5), (20.5, 8.5), (20.5, 15.5), (17, 19), (7, 19), (3.5, 15.5), (3.5, 8.5)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        r.dline(a, b, I["ink"], 1.3)


def ic_stateregion(r, I):
    ink = I["ink"]
    r.rrect(3, 3.5, 21, 20.5, 4.5, ink, fill=I["f_state"])
    r.dline((3.5, 12), (20.5, 12), ink, 1.3)


def ic_composite(r, I):
    ink = I["ink"]
    r.rrect(3, 3.5, 21, 20.5, 4.5, ink, fill=I["f_composite"])
    r.line((3.5, 9), (20.5, 9), ink, 1.1)
    r.rrect(7, 12, 17, 18, 2.5, ink, fill=I["f_state"], w=1.2)


def ic_submachine(r, I):
    ink = I["ink"]
    r.rrect(3, 5, 21, 19, 4.5, ink, fill=I["f_state"])
    r.ellipse(14, 15, 2.6, 2.1, ink, w=1.1)
    r.ellipse(18, 15, 2.6, 2.1, ink, w=1.1)


def ic_history(r, I):
    ink = I["ink"]
    r.ellipse(12, 12, 8, 8, ink, fill=I["shape_bg"])
    r.line((9.6, 8.5), (9.6, 15.5), ink, 1.5)
    r.line((14.4, 8.5), (14.4, 15.5), ink, 1.5)
    r.line((9.6, 12), (14.4, 12), ink, 1.5)


def ic_deephistory(r, I):
    ink = I["ink"]
    r.ellipse(12, 12, 8, 8, ink, fill=I["shape_bg"])
    r.line((8.6, 8.5), (8.6, 15.5), ink, 1.4)
    r.line((13, 8.5), (13, 15.5), ink, 1.4)
    r.line((8.6, 12), (13, 12), ink, 1.4)
    r.line((15.5, 9.5), (18.5, 12.5), ink, 1.1)
    r.line((18.5, 9.5), (15.5, 12.5), ink, 1.1)


def ic_entrypoint(r, I):
    r.ellipse(12, 12, 5.5, 5.5, I["ink"], fill=I["shape_bg"], w=1.6)


def ic_exitpoint(r, I):
    ink = I["ink"]
    r.ellipse(12, 12, 5.5, 5.5, ink, fill=I["shape_bg"], w=1.6)
    r.line((9.5, 9.5), (14.5, 14.5), ink, 1.3)
    r.line((14.5, 9.5), (9.5, 14.5), ink, 1.3)


def ic_terminate(r, I):
    r.line((6, 6), (18, 18), I["ink"], 2.2)
    r.line((18, 6), (6, 18), I["ink"], 2.2)


def ic_constraint(r, I):
    ink = I["ink"]
    pts = [(4.5, 3), (15, 3), (20, 8), (20, 21), (4.5, 21)]
    r.poly(pts, I["f_note"])
    r.outline(pts, ink, 1.3)
    r.line((9.5, 9), (8.2, 10), ink, 1.2)
    r.line((8.2, 10), (8.2, 13.5), ink, 1.2)
    r.line((8.2, 13.5), (7.2, 14.5), ink, 1.2)
    r.line((7.2, 14.5), (8.2, 15.5), ink, 1.2)
    r.line((8.2, 15.5), (8.2, 18.5), ink, 1.2)
    r.line((8.2, 18.5), (9.5, 19.5), ink, 1.2)


# --------------------------------------------------------- toolbar icons
def ic_new(r, I):
    pts = [(5.5, 3), (14, 3), (19, 8), (19, 21), (5.5, 21)]
    r.outline(pts, I["ink"], 1.5)
    r.outline([(14, 3), (14, 8), (19, 8)], I["ink"], 1.3, closed=False)


def ic_open(r, I):
    ink = I["ink"]
    r.outline([(3, 7), (9, 7), (11, 9), (20, 9), (20, 19), (3, 19)], ink, 1.5)
    r.outline([(3, 19), (6, 12), (23, 12), (20, 19)], ink, 1.5, closed=False)


def ic_save(r, I):
    ink = I["ink"]
    r.outline([(4, 4), (17, 4), (20, 7), (20, 20), (4, 20)], ink, 1.5)
    r.rect(8, 4, 15, 9, ink, w=1.3)
    r.rect(7, 13, 17, 20, ink, w=1.3)


def ic_undo(r, I):
    ink = I["ink"]
    r.outline([(8, 9), (15, 9), (19, 12.5), (19, 15), (15, 18.5), (9, 18.5)], ink, 1.6, closed=False)
    _filled(r, (4.5, 9), (11, 9), ink, 5.5, 4)


def ic_redo(r, I):
    ink = I["ink"]
    r.outline([(16, 9), (9, 9), (5, 12.5), (5, 15), (9, 18.5), (15, 18.5)], ink, 1.6, closed=False)
    _filled(r, (19.5, 9), (13, 9), ink, 5.5, 4)


def ic_copy(r, I):
    ink = I["ink"]
    r.rect(8.5, 8.5, 19.5, 20.5, ink, w=1.5)
    r.outline([(15.5, 6), (15.5, 3.5), (4.5, 3.5), (4.5, 15.5), (8, 15.5)], ink, 1.5, closed=False)


def ic_cut(r, I):
    ink = I["ink"]
    r.line((8, 3), (15, 15), ink, 1.5)
    r.line((16, 3), (9, 15), ink, 1.5)
    r.ellipse(7.5, 18, 2.8, 2.8, ink, w=1.4)
    r.ellipse(16.5, 18, 2.8, 2.8, ink, w=1.4)


def ic_paste(r, I):
    ink = I["ink"]
    r.rect(5, 5.5, 19, 20.5, ink, w=1.5)
    r.rect(8.5, 3, 15.5, 7.5, ink, fill=I["panel"], w=1.4)
    r.line((8, 12), (16, 12), I["muted"], 1.3)
    r.line((8, 16), (14, 16), I["muted"], 1.3)


def ic_delete(r, I):
    ink = I["ink"]
    r.line((4.5, 6.5), (19.5, 6.5), ink, 1.6)
    r.outline([(9, 6.5), (9, 4), (15, 4), (15, 6.5)], ink, 1.4, closed=False)
    r.outline([(6.5, 6.5), (7.5, 20.5), (16.5, 20.5), (17.5, 6.5)], ink, 1.5, closed=False)
    r.line((10.5, 10), (10.7, 17), ink, 1.3)
    r.line((13.5, 10), (13.3, 17), ink, 1.3)


def _mag(r, I):
    r.ellipse(10.5, 10.5, 6.2, 6.2, I["ink"], w=1.6)
    r.line((15.2, 15.2), (20.5, 20.5), I["ink"], 2)


def ic_zoom_in(r, I):
    _mag(r, I)
    r.line((7.8, 10.5), (13.2, 10.5), I["ink"], 1.5)
    r.line((10.5, 7.8), (10.5, 13.2), I["ink"], 1.5)


def ic_zoom_out(r, I):
    _mag(r, I)
    r.line((7.8, 10.5), (13.2, 10.5), I["ink"], 1.5)


def ic_zoom_fit(r, I):
    ink = I["ink"]
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx, cy = 12 - sx * 8, 12 - sy * 8
        r.outline([(cx + sx * 5, cy), (cx, cy), (cx, cy + sy * 5)], ink, 1.8, closed=False)
    r.rect(9, 9, 15, 15, ink, w=1.4)


def ic_grid(r, I):
    ink = I["ink"]
    for v in (6, 12, 18):
        r.line((v, 4), (v, 20), ink, 1.2)
        r.line((4, v), (20, v), ink, 1.2)


def ic_fit(r, I):
    ink = I["ink"]
    r.rect(3.5, 5.5, 20.5, 18.5, ink, w=1.4)
    r.line((7, 10), (17, 10), ink, 1.5)
    r.line((7, 14), (14, 14), ink, 1.5)


def ic_snap(r, I):
    ink = I["ink"]
    r.ellipse(12, 12, 6.5, 6.5, ink, w=1.5)
    r.line((12, 2.5), (12, 8), ink, 1.5)
    r.line((12, 16), (12, 21.5), ink, 1.5)
    r.line((2.5, 12), (8, 12), ink, 1.5)
    r.line((16, 12), (21.5, 12), ink, 1.5)


def ic_theme(r, I):
    ink = I["ink"]
    r.ellipse(12, 12, 8, 8, ink, w=1.6)
    pts = [(12, 4)]
    for i in range(1, 12):
        a = -math.pi / 2 + math.pi * i / 11
        pts.append((12 + 8 * math.cos(a), 12 + 8 * math.sin(a)))
    pts.append((12, 20))
    r.poly(pts, ink)


def ic_export(r, I):
    ink = I["ink"]
    r.line((12, 3.5), (12, 14.5), ink, 1.6)
    _filled(r, (12, 17), (12, 10), ink, 6, 4.2)
    r.outline([(4.5, 14), (4.5, 20.5), (19.5, 20.5), (19.5, 14)], ink, 1.5, closed=False)


def ic_plus(r, I):
    r.line((12, 5), (12, 19), I["ink"], 2)
    r.line((5, 12), (19, 12), I["ink"], 2)


def ic_minus(r, I):
    r.line((5, 12), (19, 12), I["ink"], 2)


def ic_up(r, I):
    r.outline([(5.5, 15), (12, 8), (18.5, 15)], I["ink"], 2, closed=False)


def ic_down(r, I):
    r.outline([(5.5, 9), (12, 16), (18.5, 9)], I["ink"], 2, closed=False)


def ic_chev_d(r, I):
    r.outline([(6, 9), (12, 15), (18, 9)], I["ink"], 2.2, closed=False)


def ic_chev_r(r, I):
    r.outline([(9, 6), (15, 12), (9, 18)], I["ink"], 2.2, closed=False)


def ic_close(r, I):
    r.line((7, 7), (17, 17), I["ink"], 2)
    r.line((17, 7), (7, 17), I["ink"], 2)


def ic_search(r, I):
    _mag(r, I)


def ic_project(r, I):
    ink = I["ink"]
    pts = [(12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5)]
    r.poly(pts, I["f_class"])
    r.outline(pts, ink, 1.4)
    r.outline([(4, 7.5), (12, 12), (20, 7.5)], ink, 1.2, closed=False)
    r.line((12, 12), (12, 21), ink, 1.2)


def ic_folder(r, I):
    pts = [(3, 6), (9.5, 6), (11.5, 8.5), (21, 8.5), (21, 19), (3, 19)]
    r.poly(pts, I["f_enum"])
    r.outline(pts, I["ink"], 1.3)


def ic_type(r, I):
    ink = I["ink"]
    r.rrect(3.5, 3.5, 20.5, 20.5, 3.5, ink, fill=I["f_datatype"], w=1.3)
    r.line((8, 8), (16, 8), ink, 1.8)
    r.line((12, 8), (12, 17), ink, 1.8)


def ic_swap(r, I):
    ink = I["ink"]
    r.line((5, 8), (19, 8), ink, 1.6)
    _open(r, (20, 8), (13, 8), ink)
    r.line((5, 16), (19, 16), ink, 1.6)
    _open(r, (4, 16), (11, 16), ink)


ICONS = {n[3:]: f for n, f in list(globals().items()) if n.startswith("ic_")}
for _d, _s in (("d_class", "class"), ("d_usecase", "usecase"), ("d_sequence", "lifeline"),
               ("d_activity", "action"), ("d_state", "state")):
    ICONS[_d] = ICONS[_s]

_cache = {}


def get(master, name, size=24, ink=None, bg=None):
    """Cached PhotoImage of an icon (re-created when the theme changes)."""
    c = theme.C
    ink = ink or c["line"]
    bg = bg or c["panel"]
    size = theme.px(size)                 # drawn at the real size of this display
    key = (name, size, ink, bg, c["name"])
    if key not in _cache:
        info = dict(c)
        info["ink"] = ink
        r = Raster(size)
        ICONS[name](r, info)
        _cache[key] = r.to_photo(master, bg)
    return _cache[key]
