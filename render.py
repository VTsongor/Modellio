"""Drawing of diagrams.

The drawing code only talks to a "painter" (line / rect / oval / poly /
text ...).  TkPainter draws on a canvas with zoom, SvgPainter writes an SVG
file, so the exported picture looks like the screen.
"""
import math
from xml.sax.saxutils import escape

import model
import theme
from model import (CLASS_LIKE, LINK_KINDS, NOTE_KINDS, SHAPE_KINDS, class_layout,
                   link_heads, link_text, state_lines)

NORMAL = 13
SMALL = 11.5


# ---------------------------------------------------------------- painters
class TkPainter:
    def __init__(self, canvas, zoom=1.0, tag="dg"):
        self.c = canvas
        self.z = zoom
        self.tag = tag

    def _xy(self, pts):
        out = []
        for x, y in pts:
            out += [x * self.z, y * self.z]
        return out

    def _w(self, w):
        return max(1.0, w * self.z)

    def _dash(self, dash):
        if not dash:
            return None
        return (max(2, int(6 * self.z)), max(2, int(4 * self.z)))

    def line(self, pts, color, width=1.0, dash=False):
        self.c.create_line(*self._xy(pts), fill=color, width=self._w(width),
                           dash=self._dash(dash), tags=self.tag,
                           capstyle="round", joinstyle="round")

    def rect(self, x1, y1, x2, y2, fill="", outline="", width=1.0, dash=False):
        z = self.z
        self.c.create_rectangle(x1 * z, y1 * z, x2 * z, y2 * z, fill=fill,
                                outline=outline, width=self._w(width),
                                dash=self._dash(dash), tags=self.tag)

    def oval(self, x1, y1, x2, y2, fill="", outline="", width=1.0):
        z = self.z
        self.c.create_oval(x1 * z, y1 * z, x2 * z, y2 * z, fill=fill,
                           outline=outline, width=self._w(width), tags=self.tag)

    def poly(self, pts, fill="", outline="", width=1.0):
        self.c.create_polygon(*self._xy(pts), fill=fill, outline=outline,
                              width=self._w(width), tags=self.tag)

    def rrect(self, x1, y1, x2, y2, r, fill="", outline="", width=1.0, dash=False):
        pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1,
               x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
               x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
        z = self.z
        self.c.create_polygon([v * z for v in pts], smooth=True, fill=fill,
                              outline=outline, width=self._w(width), dash=self._dash(dash),
                              tags=self.tag)

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center", angle=0):
        if size * self.z < 4:        # smaller than a few pixels: nothing to see anyway
            return
        kw = {}
        if width:
            kw["width"] = width * self.z
        if angle:
            kw["angle"] = angle
        self.c.create_text(x * self.z, y * self.z, text=s, font=theme.font(size * self.z, style, raw=True),
                           fill=color, anchor=anchor, justify=justify,
                           tags=self.tag, **kw)


class SvgPainter:
    """Collects SVG elements with the same API as TkPainter."""

    def __init__(self):
        self.items = []
        self.z = 1.0

    @staticmethod
    def _pts(pts):
        return " ".join("%.1f,%.1f" % (x, y) for x, y in pts)

    @staticmethod
    def _paint(fill, outline, width=1.0, dash=False):
        s = 'fill="%s" ' % (fill or "none")
        if outline:
            s += 'stroke="%s" stroke-width="%.1f" ' % (outline, width)
            if dash:
                s += 'stroke-dasharray="6 4" '
        return s

    def line(self, pts, color, width=1.0, dash=False):
        self.items.append('<polyline points="%s" %s stroke-linejoin="round"/>' % (
            self._pts(pts), self._paint("", color, width, dash)))

    def rect(self, x1, y1, x2, y2, fill="", outline="", width=1.0, dash=False):
        self.items.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" %s/>' % (
            x1, y1, x2 - x1, y2 - y1, self._paint(fill, outline, width, dash)))

    def oval(self, x1, y1, x2, y2, fill="", outline="", width=1.0):
        self.items.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" %s/>' % (
            (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2, (y2 - y1) / 2,
            self._paint(fill, outline, width)))

    def poly(self, pts, fill="", outline="", width=1.0):
        self.items.append('<polygon points="%s" %s/>' % (
            self._pts(pts), self._paint(fill, outline, width)))

    def rrect(self, x1, y1, x2, y2, r, fill="", outline="", width=1.0, dash=False):
        self.items.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" %s/>' % (
            x1, y1, x2 - x1, y2 - y1, r, self._paint(fill, outline, width, dash)))

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center", angle=0):
        lines = []
        for part in s.split("\n"):
            if width:
                chars = max(4, int(width / (size * 0.55)))
                words, cur = part.split(" "), ""
                for w in words:
                    if cur and len(cur) + 1 + len(w) > chars:
                        lines.append(cur)
                        cur = w
                    else:
                        cur = (cur + " " + w).strip()
                lines.append(cur)
            else:
                lines.append(part)
        lh = size * 1.25
        ax = anchor[-1] if anchor != "center" and anchor[-1] in "we" else ""
        ay = anchor[0] if anchor != "center" and anchor[0] in "ns" else ""
        anc = {"w": "start", "e": "end"}.get(ax, "middle")
        top = ay == "n"
        if top:
            y0 = y + size * 0.22      # SVG "hanging" sits higher than Tk's top anchor
        elif ay == "s":
            y0 = y - (len(lines) - 1) * lh
        else:
            y0 = y - (len(lines) - 1) * lh / 2
        attrs = 'font-family="Helvetica, Arial, sans-serif" font-size="%.1f" fill="%s" text-anchor="%s" ' % (
            size, color, anc)
        if "bold" in style:
            attrs += 'font-weight="bold" '
        if "italic" in style:
            attrs += 'font-style="italic" '
        if "underline" in style:
            attrs += 'text-decoration="underline" '
        base = "hanging" if top else ("text-after-edge" if ay == "s" else "central")
        if angle:
            attrs += 'transform="rotate(%d %.1f %.1f)" ' % (-angle, x, y)
        for i, ln in enumerate(lines):
            self.items.append('<text x="%.1f" y="%.1f" %s dominant-baseline="%s">%s</text>' % (
                x, y0 + i * lh, attrs, base, escape(ln)))


class ClipPainter:
    """Draws an element that was made smaller than its text (see Shape.manual).

    Nothing is drawn outside the element: lines and filled areas are cut at its edge, a row of
    text that does not fully fit is left out, and a line that is too wide is shortened and ends
    with an ellipsis. It is done here, with plain characters, because a Tk canvas cannot clip, and
    it makes the editor, the PNG and the SVG show exactly the same thing."""

    PAD = 5

    def __init__(self, inner, x1, y1, x2, y2):
        self.inner = inner
        self.box = (x1, y1, x2, y2)

    def __getattr__(self, name):             # oval, poly, rrect ... are drawn as they are
        return getattr(self.inner, name)

    def line(self, pts, color, width=1.0, dash=False):
        for a, b in zip(pts, pts[1:]):
            seg = self._clip_segment(a, b)
            if seg:
                self.inner.line(list(seg), color, width, dash)

    def rect(self, x1, y1, x2, y2, fill="", outline="", width=1.0, dash=False):
        bx1, by1, bx2, by2 = self.box
        x1, y1, x2, y2 = max(x1, bx1), max(y1, by1), min(x2, bx2), min(y2, by2)
        if x2 > x1 and y2 > y1:
            self.inner.rect(x1, y1, x2, y2, fill=fill, outline=outline, width=width, dash=dash)

    def _clip_segment(self, a, b):
        bx1, by1, bx2, by2 = self.box
        (x1, y1), (x2, y2) = a, b
        t0, t1 = 0.0, 1.0
        for p, q in ((-(x2 - x1), x1 - bx1), (x2 - x1, bx2 - x1),
                     (-(y2 - y1), y1 - by1), (y2 - y1, by2 - y1)):
            if p == 0:
                if q < 0:
                    return None
            else:
                t = q / p
                if p < 0:
                    t0 = max(t0, t)
                else:
                    t1 = min(t1, t)
        if t0 >= t1:
            return None
        return ((x1 + t0 * (x2 - x1), y1 + t0 * (y2 - y1)),
                (x1 + t1 * (x2 - x1), y1 + t1 * (y2 - y1)))

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center", angle=0):
        if width or angle or "\n" in s or not s:        # wrapped / turned text is left alone
            return self.inner.text(x, y, s, size=size, style=style, color=color, anchor=anchor,
                            width=width, justify=justify, angle=angle)
        bx1, by1, bx2, by2 = self.box
        lh = size * 1.25
        if anchor.startswith("n"):
            top = y
        elif anchor.startswith("s"):
            top = y - lh
        else:
            top = y - lh / 2
        if top < by1 - 1 or top + lh > by2 + 1:            # the row is not inside: leave it out
            return
        if anchor in ("center", "n", "s"):
            room = 2 * (min(x - bx1, bx2 - x) - self.PAD)
        elif "w" in anchor:
            room = bx2 - x - self.PAD
        else:
            room = x - bx1 - self.PAD
        s = shorten(s, room, "bold" in style, size)
        if s:
            self.inner.text(x, y, s, size=size, style=style, color=color, anchor=anchor,
                            width=width, justify=justify, angle=angle)


def shorten(text, room, bold=False, size=NORMAL):
    """text cut so that it is at most room wide, with an ellipsis where it was cut ('' if even
    that does not fit)."""
    k = size / NORMAL

    def wide(t):
        return model.MEASURE(t, bold) * k

    if wide(text) <= room:
        return text
    lo, hi = 0, len(text)
    while lo < hi:                       # the longest start of the text that still fits with "..."
        mid = (lo + hi + 1) // 2
        if wide(text[:mid].rstrip() + "\u2026") <= room:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "\u2026" if lo else ("\u2026" if wide("\u2026") <= room else "")


# ----------------------------------------------------------------- shapes
def draw_diagram(p, d, C, selected_links=()):
    d.refresh()                          # pins stay on their element, states know their content
    for s in d.ordered_shapes():
        draw_shape(p, s, C, d)
    for l in d.links:
        draw_link(p, d, l, C, l.id in selected_links)


def _shadow_rect(p, x, y, w, h, C):
    p.rect(x + 3, y + 3, x + w + 3, y + h + 3, fill=C["shadow"])


def draw_shape(p, s, C, d=None):
    k = s.kind
    x, y, w, h = s.x, s.y, s.w, s.h
    if s.manual and not model.FIT_ALL and s.cuts_text():
        p = ClipPainter(p, x, y, x + w, y + h)
    cx, cy = x + w / 2, y + h / 2
    line = s.line or C["line"]
    ink = C["text"]

    if k in CLASS_LIKE:
        head_h, stereo, secs = class_layout(s)
        head_fill = s.fill or C["f_" + k]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        _shadow_rect(getattr(p, "inner", p), x, y, w, h, C)
        p.rect(x, y, x + w, y + h, fill=C["shape_bg"])
        p.rect(x, y, x + w, y + head_h, fill=head_fill)
        if stereo:
            p.text(cx, y + 5 + SMALL / 2 + 2, "«%s»" % stereo, size=SMALL,
                   style="italic", color=tc)
        p.text(cx, y + head_h - 14, s.name, style="bold italic" if s.abstract else "bold",
               color=tc)
        yy = y + head_h
        p.line([(x, yy), (x + w, yy)], line, 1)
        for sec in secs:
            for i, (txt, style) in enumerate(sec["rows"]):
                p.text(x + 9, yy + 7 + i * _lh(), txt, style=style, color=ink, anchor="nw")
            yy += sec["h"]
            if sec is not secs[-1]:
                p.line([(x, yy), (x + w, yy)], line, 1)
        p.rect(x, y, x + w, y + h, outline=line, width=1.3)

    elif k == "actor":
        fill = s.fill or C["f_actor"]
        p.oval(cx - 11, y + 2, cx + 11, y + 24, fill=fill, outline=line, width=1.6)
        for pts in ([(cx, y + 24), (cx, y + 54)], [(cx - 20, y + 34), (cx + 20, y + 34)],
                    [(cx, y + 54), (cx - 16, y + 76)], [(cx, y + 54), (cx + 16, y + 76)]):
            p.line(pts, line, 1.6)
        if s.stereo.strip():
            p.text(cx, y + h - 27, "«%s»" % s.stereo.strip(), size=SMALL, style="italic", color=ink)
        p.text(cx, y + h - 11, s.name, color=ink)

    elif k == "usecase":
        fill = s.fill or C["f_usecase"]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        p.oval(x + 3, y + 3, x + w + 3, y + h + 3, fill=C["shadow"])
        p.oval(x, y, x + w, y + h, fill=fill, outline=line, width=1.3)
        if s.ext_points:                     # name, a chord, then the extension points
            lh = _lh()
            total = lh * (len(s.ext_points) + 2) + 6
            top = cy - total / 2
            p.text(cx, top + lh / 2, s.name, style="bold", color=tc)
            ys = top + lh + 3
            half = w / 2 * math.sqrt(max(0.0, 1 - ((ys - cy) / (h / 2)) ** 2))
            p.line([(cx - half, ys), (cx + half, ys)], line, 1)
            p.text(cx, ys + lh / 2 + 2, "extension points", size=SMALL, style="italic", color=tc)
            for i, e in enumerate(s.ext_points):
                p.text(cx, ys + lh * (i + 1.5) + 2, e["name"], size=SMALL, color=tc)
        else:
            p.text(cx, cy, s.name, color=tc, width=w - 28)

    elif k == "boundary":
        p.rect(x, y, x + w, y + h, fill=s.fill or C["f_boundary"], outline=line, width=1.3)
        p.text(cx, y + 14, s.name, style="bold", color=ink)

    elif k == "lifeline":
        head = min(36, h)
        fill = s.fill or C["f_lifeline"]
        _shadow_rect(p, x, y, w, head, C)
        p.rect(x, y, x + w, y + head, fill=fill, outline=line, width=1.3)
        p.text(cx, y + head / 2, s.display_name(), style="bold",
               color=theme.text_on(s.fill, ink) if s.fill else ink)
        end = d.destroy_y(s) if d is not None else None
        p.line([(cx, y + head), (cx, end if end is not None else y + h)], line, 1.1, dash=True)
        if end is not None:                  # destruction occurrence
            p.line([(cx - 9, end - 9), (cx + 9, end + 9)], line, 2.2)
            p.line([(cx - 9, end + 9), (cx + 9, end - 9)], line, 2.2)

    elif k == "activation":
        p.rect(x, y, x + w, y + h, fill=s.fill or C["f_activation"], outline=line, width=1.3)

    elif k == "fragment":
        p.rect(x, y, x + w, y + h, outline=line, width=1.3)
        tag = max(56, 9 * len(s.name) + 22)
        p.poly([(x, y), (x + tag, y), (x + tag, y + 12), (x + tag - 9, y + 21), (x, y + 21)],
               fill=s.fill or C["f_fragment"], outline=line, width=1.2)
        p.text(x + tag / 2 - 3, y + 10, s.name, style="bold", size=12, color=C["text"] if not s.fill else theme.text_on(s.fill, ink))
        splits = model.operand_splits(s)
        for i, op in enumerate(s.operands):
            g = op.get("guard", "")
            if i == 0:
                if g:
                    p.text(x + tag + 8, y + 10, "[%s]" % g, anchor="w", color=ink)
            else:
                yy = y + splits[i - 1]
                p.line([(x, yy), (x + w, yy)], line, 1.1, dash=True)
                if g:
                    p.text(x + 8, yy + 12, "[%s]" % g, anchor="w", color=ink)

    elif k == "initial":
        p.oval(x, y, x + w, y + h, fill=line, outline=line)

    elif k == "final":
        p.oval(x, y, x + w, y + h, fill=C["shape_bg"], outline=line, width=1.5)
        m = w * 0.24
        p.oval(x + m, y + m, x + w - m, y + h - m, fill=line, outline=line)

    elif k == "flowfinal":
        p.oval(x, y, x + w, y + h, fill=C["shape_bg"], outline=line, width=1.5)
        m = w * 0.2
        p.line([(x + m, y + m), (x + w - m, y + h - m)], line, 1.5)
        p.line([(x + w - m, y + m), (x + m, y + h - m)], line, 1.5)

    elif k == "action":
        fill = s.fill or C["f_action"]
        p.rrect(x + 3, y + 3, x + w + 3, y + h + 3, 14, fill=C["shadow"])
        p.rrect(x, y, x + w, y + h, 14, fill=fill, outline=line, width=1.3)
        p.text(cx, cy, s.name, color=theme.text_on(s.fill, ink) if s.fill else ink, width=w - 18)

    elif k == "decision":
        p.poly([(cx, y), (x + w, cy), (cx, y + h), (x, cy)], fill=s.fill or C["f_decision"],
               outline=line, width=1.3)

    elif k == "fork":
        p.rect(x, y, x + w, y + h, fill=line, outline=line)

    elif k == "state" and not s.compound():
        fill = s.fill or C["f_state"]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        p.rrect(x + 3, y + 3, x + w + 3, y + h + 3, 14, fill=C["shadow"])
        p.rrect(x, y, x + w, y + h, 14, fill=fill, outline=line, width=1.3)
        lines = state_lines(s)
        if lines:
            p.text(cx, y + 16, s.name, style="bold", color=tc)
            p.line([(x + 1, y + 31), (x + w - 1, y + 31)], line, 1)
            for i, t in enumerate(lines):
                p.text(x + 12, y + 38 + i * _lh(), t, anchor="nw", color=tc)
        else:
            p.text(cx, cy, s.name, style="bold", color=tc, width=w - 18)

    elif k == "callactivity":
        fill = s.fill or C["f_action"]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        p.rrect(x + 3, y + 3, x + w + 3, y + h + 3, 14, fill=C["shadow"])
        p.rrect(x, y, x + w, y + h, 14, fill=fill, outline=line, width=1.3)
        p.text(cx, cy - 2, s.name, color=tc, width=w - 40)
        rx, ry = x + w - 17, y + h - 17                       # the "rake" symbol
        p.line([(rx, ry), (rx, ry + 10)], line, 1.3)
        p.line([(rx - 5, ry + 4), (rx + 5, ry + 4)], line, 1.3)
        p.line([(rx - 5, ry + 4), (rx - 5, ry + 10)], line, 1.3)
        p.line([(rx + 5, ry + 4), (rx + 5, ry + 10)], line, 1.3)

    elif k in ("acceptevent", "timeevent", "sendsignal"):
        fill = s.fill or theme.fill_of(k, C)
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        n = min(16, w / 4)
        if k == "sendsignal":
            pts = [(x, y), (x + w - n, y), (x + w, cy), (x + w - n, y + h), (x, y + h)]
        else:                                # accept: notch on the left side
            pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x + n, cy)]
        p.poly([(a + 3, b + 3) for a, b in pts], fill=C["shadow"])
        p.poly(pts, fill=fill, outline=line, width=1.3)
        if k == "timeevent":                 # hourglass
            hx = x + n + 14
            for tri in ([(hx - 7, cy - 9), (hx + 7, cy - 9), (hx, cy)],
                        [(hx - 7, cy + 9), (hx + 7, cy + 9), (hx, cy)]):
                p.poly(tri, fill=C["shape_bg"], outline=line, width=1.2)
            p.text(cx + 14, cy, s.name, color=tc, width=w - n - 44)
        else:
            shift = n / 2 if k == "acceptevent" else -n / 4
            p.text(cx + shift, cy, s.name, color=tc, width=w - n - 14)

    elif k == "object":
        fill = s.fill or C["f_object"]
        p.rect(x + 3, y + 3, x + w + 3, y + h + 3, fill=C["shadow"])
        p.rect(x, y, x + w, y + h, fill=fill, outline=line, width=1.3)
        p.text(cx, cy, s.display_name(), color=theme.text_on(s.fill, ink) if s.fill else ink,
               width=w - 12)

    elif k in ("pin", "entrypoint", "exitpoint"):
        side = s.side if s.host is not None else _border_label_side(s, d)
        if k == "pin":
            p.rect(x, y, x + w, y + h, fill=s.fill or C["f_object"], outline=line, width=1.3)
            # the arrow: into the action for an input pin, out of it for an output pin
            ux, uy = {"left": (1, 0), "right": (-1, 0), "top": (0, 1), "bottom": (0, -1)}.get(side, (1, 0))
            if s.dir == "out":
                ux, uy = -ux, -uy
            vx, vy = -uy, ux
            tip = (cx + ux * 5, cy + uy * 5)
            base = (cx - ux * 3, cy - uy * 3)
            p.poly([tip, (base[0] + vx * 3.5, base[1] + vy * 3.5),
                    (base[0] - vx * 3.5, base[1] - vy * 3.5)], fill=line, outline=line, width=1)
        else:
            p.oval(x, y, x + w, y + h, fill=s.fill or C["shape_bg"], outline=line, width=1.5)
            if k == "exitpoint":
                m = w * 0.25
                p.line([(x + m, y + m), (x + w - m, y + h - m)], line, 1.4)
                p.line([(x + w - m, y + m), (x + m, y + h - m)], line, 1.4)
        if s.name:                              # the name stays outside the element it sits on
            if side == "right":
                p.text(x + w + 5, cy, s.name, size=SMALL, color=ink, anchor="w")
            elif side == "top":
                p.text(cx, y - 4, s.name, size=SMALL, color=ink, anchor="s")
            elif side == "bottom":
                p.text(cx, y + h + 4, s.name, size=SMALL, color=ink, anchor="n")
            else:
                p.text(x - 5, cy, s.name, size=SMALL, color=ink, anchor="e")

    elif k == "partition":
        body = s.fill or C["f_partition"]
        head = theme.shade(body, 0.93) if body.startswith("#") else body
        side, size = s.title_band()
        p.rect(x, y, x + w, y + h, fill=body, outline=line, width=1.3)
        if side == "left":
            p.rect(x, y, x + size, y + h, fill=head, outline=line, width=1.3)
            p.text(x + size / 2, cy, s.name, style="bold", color=ink, angle=90)
        else:
            p.rect(x, y, x + w, y + size, fill=head, outline=line, width=1.3)
            p.text(cx, y + size / 2, s.name, style="bold", color=ink)

    elif k == "region":
        p.rrect(x, y, x + w, y + h, 16, fill="", outline=line, width=1.3, dash=True)
        if s.name:
            p.text(x + 12, y + 11, s.name, size=SMALL, style="italic", color=ink, anchor="w")

    elif k in ("composite", "state"):                 # (a state with regions / content looks the same)
        fill = s.fill or C["f_composite" if k == "composite" else "f_state"]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        lines = state_lines(s)
        head = s.state_head()
        r = 16 if k == "composite" else 14
        p.rrect(x + 3, y + 3, x + w + 3, y + h + 3, r, fill=C["shadow"])
        p.rrect(x, y, x + w, y + h, r, fill=fill, outline=line, width=1.3)
        p.text(cx, y + 17, s.name, style="bold", color=tc, width=w - 18)
        for i, t in enumerate(lines):
            p.text(cx, y + 36 + i * _lh(), t, size=SMALL, color=tc)
        p.line([(x + 1, y + head), (x + w - 1, y + head)], line, 1)
        for off in s.region_cuts():             # the regions of the state (they work side by side)
            yy = y + head + off
            p.line([(x + 1, yy), (x + w - 1, yy)], line, 1.1, dash=True)

    elif k == "submachine":
        fill = s.fill or C["f_state"]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        p.rrect(x + 3, y + 3, x + w + 3, y + h + 3, 14, fill=C["shadow"])
        p.rrect(x, y, x + w, y + h, 14, fill=fill, outline=line, width=1.3)
        p.text(cx, cy - 4, s.display_name(), style="bold", color=tc, width=w - 24)
        ix, iy = x + w - 34, y + h - 19                       # linked circles: "refers to"
        p.oval(ix, iy, ix + 11, iy + 9, outline=line, width=1.2)
        p.oval(ix + 8, iy, ix + 19, iy + 9, outline=line, width=1.2)
        p.line([(ix + 5, iy + 4.5), (ix + 14, iy + 4.5)], line, 1.2)

    elif k in ("history", "deephistory"):
        p.oval(x, y, x + w, y + h, fill=s.fill or C["shape_bg"], outline=line, width=1.5)
        p.text(cx, cy, "H*" if k == "deephistory" else "H", size=12, style="bold", color=ink)

    elif k == "terminate":
        m = w * 0.1
        p.line([(x + m, y + m), (x + w - m, y + h - m)], line, 2.4)
        p.line([(x + w - m, y + m), (x + m, y + h - m)], line, 2.4)

    elif k in NOTE_KINDS:
        fill = s.fill or C["f_note"]
        fold = 14
        p.poly([(x + 3, y + 3), (x + w + 3, y + 3), (x + w + 3, y + h + 3), (x + 3, y + h + 3)],
               fill=C["shadow"])
        p.poly([(x, y), (x + w - fold, y), (x + w, y + fold), (x + w, y + h), (x, y + h)],
               fill=fill, outline=line, width=1.2)
        p.poly([(x + w - fold, y), (x + w - fold, y + fold), (x + w, y + fold)],
               fill=theme.shade(fill, 0.9) if fill.startswith("#") else fill, outline=line, width=1)
        text = ("{%s}" % s.doc) if k == "constraint" else s.doc
        p.text(x + 9, y + 9, text, color=theme.text_on(s.fill, ink) if s.fill else ink,
               anchor="nw", width=w - 22, justify="left")


def _lh():
    import model
    return model.LINE_H


def _border_label_side(s, d):
    """'left' or 'right': the side of a pin / entry point whose label stays off the
    shape it sits on."""
    if d is None:
        return "right"
    best = None
    for o in d.shapes:
        if o is s or o.kind in model.BORDER_KINDS:
            continue
        if o.x - 8 <= s.cx <= o.x + o.w + 8 and o.y - 8 <= s.cy <= o.y + o.h + 8:
            if best is None or o.w * o.h < best.w * best.h:
                best = o
    if best is None:
        return "right"
    return "left" if s.cx < best.cx else "right"


# ------------------------------------------------------------------ links
def _head(p, kind, tip, frm, color, C):
    if kind == "none":
        return
    dx, dy = tip[0] - frm[0], tip[1] - frm[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    vx, vy = -uy, ux

    def pt(back, side):
        return (tip[0] - ux * back + vx * side, tip[1] - uy * back + vy * side)

    if kind == "open":
        p.line([pt(12, 6), tip, pt(12, -6)], color, 1.3)
    elif kind == "filled":
        p.poly([tip, pt(13, 6), pt(13, -6)], fill=color, outline=color)
    elif kind == "tri":
        p.poly([tip, pt(15, 8), pt(15, -8)], fill=C["shape_bg"], outline=color, width=1.3)
    else:
        fill = C["shape_bg"] if kind == "diamond" else color
        p.poly([tip, pt(10, 5.5), pt(20, 0), pt(10, -5.5)], fill=fill, outline=color, width=1.3)


def near(p, toward, dist=20, side=12):
    dx, dy = toward[0] - p[0], toward[1] - p[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    return (p[0] + ux * dist - uy * side, p[1] + uy * dist + ux * side)


def label_anchor(pts):
    i = (len(pts) - 1) // 2
    return ((pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2)


def _qualifier_box(p, a, b, text, C, color):
    """Draw a qualifier box at the end 'a' of the line a->b (next to the class) and
    return the point where the line itself starts now."""
    bw, bh = max(34, model.MEASURE(text) + 14), 20
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) >= abs(dy):
        sx = 1 if dx >= 0 else -1
        x1, x2 = sorted((a[0], a[0] + sx * bw))
        y1, y2 = a[1] - bh / 2, a[1] + bh / 2
        far = (a[0] + sx * bw, a[1])
    else:
        sy = 1 if dy >= 0 else -1
        x1, x2 = a[0] - bw / 2, a[0] + bw / 2
        y1, y2 = sorted((a[1], a[1] + sy * bh))
        far = (a[0], a[1] + sy * bh)
    p.rect(x1, y1, x2, y2, fill=C["shape_bg"], outline=color, width=1.2)
    p.text((x1 + x2) / 2, (y1 + y2) / 2, text, size=SMALL, color=C["text"])
    return far


def _bolt(pts):
    """The polyline with a lightning-bolt zigzag in the middle of its middle segment."""
    i = (len(pts) - 1) // 2
    a, b = pts[i], pts[i + 1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    if n < 36:
        return pts
    ux, uy = dx / n, dy / n
    vx, vy = -uy, ux
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    zig = [(mx - ux * 11, my - uy * 11),
           (mx - ux * 2 + vx * 8, my - uy * 2 + vy * 8),
           (mx + ux * 2 - vx * 8, my + uy * 2 - vy * 8),
           (mx + ux * 11, my + uy * 11)]
    return pts[:i + 1] + zig + pts[i + 1:]


def _role_text(vis, role):
    return ("%s %s" % (vis, role)) if (role and vis) else role


def draw_link(p, d, link, C, selected=False):
    pts = list(d.link_points(link))
    info = LINK_KINDS[link.kind]
    base = link.line or C["line"]
    color = C["accent"] if selected else base
    label_pts = list(pts)
    # qualifier boxes sit between the class and the line
    if link.src_qual:
        pts[0] = _qualifier_box(p, pts[0], pts[1], link.src_qual, C, color)
    if link.dst_qual:
        pts[-1] = _qualifier_box(p, pts[-1], pts[-2], link.dst_qual, C, color)
    drawn = _bolt(pts) if link.kind == "exception" else pts
    p.line(drawn, color, 2.2 if selected else 1.3, dash=info["dash"])
    src_head, dst_head = link_heads(link)
    _head(p, dst_head, pts[-1], pts[-2], color, C)
    _head(p, src_head, pts[0], pts[1], color, C)
    text = link_text(link)
    if text:
        x, y, anc = label_spot(label_pts, d.link_side(link))
        p.text(x, y, text, color=C["accent"] if selected else C["text"], anchor=anc)
    for txt, a, b, side in ((link.src_label, pts[0], pts[1], 1),
                            (link.dst_label, pts[-1], pts[-2], 1),
                            (_role_text(link.src_vis, link.src_role), pts[0], pts[1], -1),
                            (_role_text(link.dst_vis, link.dst_role), pts[-1], pts[-2], -1)):
        if txt:
            x, y, anc = end_label_spot(a, b, side)
            p.text(x, y, txt, size=SMALL, color=C["text"] if side > 0 else C["muted"], anchor=anc)


def anchor_for(nx, ny):
    """Text anchor that keeps a label on the side of a point the normal (nx, ny) points to."""
    v = ("n" if ny > 0 else "s") if abs(ny) > 0.38 else ""
    h = ("w" if nx > 0 else "e") if abs(nx) > 0.38 else ""
    return (v + h) or "s"


def label_spot(pts, normal=None, gap=6):
    """Position + anchor for the main label: beside the middle segment of the link."""
    i = (len(pts) - 1) // 2
    a, b = pts[i], pts[i + 1]
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    if normal is None:
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = dy / n, -dx / n
        if ny > 0.001 or (abs(ny) <= 0.001 and nx < 0):   # prefer above, or to the right
            nx, ny = -nx, -ny
        normal = (nx, ny)
    return mx + normal[0] * gap, my + normal[1] * gap, anchor_for(*normal)


def end_label_spot(a, b, side, dist=24, gap=5):
    """Where to put a multiplicity (side=1) or role (side=-1) text at the end 'a'
    of a line a->b, plus the text anchor that keeps it clear of the line."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    ux, uy = dx / n, dy / n
    sx, sy = -uy * side, ux * side
    return a[0] + ux * dist + sx * gap, a[1] + uy * dist + sy * gap, anchor_for(sx, sy)


# --------------------------------------------------------------- overlays
def draw_overlay(canvas, z, diagram, selection, C, extra=None):
    """Selection frames, handles and temporary guides (Tk only)."""
    from model import Shape
    c = canvas
    acc = C["accent"]

    def px(v):
        return v * z

    k3, k4 = theme.px(3), theme.px(4)

    for s in selection:
        if isinstance(s, Shape):
            c.create_rectangle(px(s.x) - k3, px(s.y) - k3, px(s.x + s.w) + k3, px(s.y + s.h) + k3,
                               outline=acc, dash=(4, 3), tags="ov")
    if len(selection) == 1 and isinstance(selection[0], Shape):
        for name, (hx, hy) in selection[0].handles().items():
            c.create_rectangle(px(hx) - k4, px(hy) - k4, px(hx) + k4, px(hy) + k4,
                               fill=C["panel"], outline=acc, width=1.5, tags="ov")
    if len(selection) == 1 and isinstance(selection[0], Shape) and selection[0].kind == "fragment":
        fr = selection[0]
        for off in model.operand_splits(fr):       # handles to drag the operand dividers
            hx, hy = fr.x + fr.w - 14, fr.y + off
            c.create_rectangle(px(hx) - k4, px(hy) - k4, px(hx) + k4, px(hy) + k4,
                               fill=acc, outline=C["panel"], tags="ov")
    if (len(selection) == 1 and isinstance(selection[0], Shape)
            and selection[0].kind in ("state", "composite") and selection[0].compound()):
        st = selection[0]
        for off in st.region_cuts():               # handles to drag the region dividers
            hx, hy = st.x + st.w - 14, st.y + st.state_head() + off
            c.create_rectangle(px(hx) - k4, px(hy) - k4, px(hx) + k4, px(hy) + k4,
                               fill=acc, outline=C["panel"], tags="ov")
    if len(selection) == 1 and not isinstance(selection[0], Shape):
        l = selection[0]
        if diagram.dtype != "sequence" and l.src != l.dst:
            pts = diagram.link_points(l)
            for ex, ey in (pts[0], pts[-1]):             # the ends: drag them along the border
                c.create_oval(px(ex) - k4 - 1, px(ey) - k4 - 1, px(ex) + k4 + 1, px(ey) + k4 + 1,
                              fill=C["ok"], outline=C["panel"], width=1.5, tags="ov")
            for i, b in enumerate(l.bends):
                c.create_rectangle(px(b[0]) - k4, px(b[1]) - k4, px(b[0]) + k4, px(b[1]) + k4,
                                   fill=acc, outline=C["panel"], tags="ov")
            for a, b in zip(pts, pts[1:]):
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                c.create_oval(px(mx) - k4, px(my) - k4, px(mx) + k4, px(my) + k4,
                              fill=C["panel"], outline=acc, tags="ov")
    if extra:
        extra(c, z)


def bend_handles(diagram, link):
    """(index, x, y) of real bend points and of 'add bend' dots (index is the
    insert position, flagged by a negative marker)."""
    pts = diagram.link_points(link)
    real = [(i, b[0], b[1]) for i, b in enumerate(link.bends)]
    mids = []
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        mids.append((i, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    return real, mids


# ------------------------------------------------------------- SVG export
def export_svg(path, diagram, C):
    x1, y1, x2, y2 = diagram.bounds()
    pad = 40
    x1, y1, x2, y2 = x1 - pad, y1 - pad, x2 + pad, y2 + pad
    p = SvgPainter()
    draw_diagram(p, diagram, C)
    body = "\n".join(p.items)
    svg = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="%.0f %.0f %.0f %.0f">\n<rect x="%.0f" y="%.0f" width="%.0f" height="%.0f" fill="%s"/>\n%s\n</svg>\n'
           % (x2 - x1, y2 - y1, x1, y1, x2 - x1, y2 - y1, x1, y1, x2 - x1, y2 - y1,
              C["canvas"], body))
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
