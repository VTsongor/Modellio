"""Drawing of diagrams.

The drawing code only talks to a "painter" (line / rect / oval / poly /
text ...).  TkPainter draws on a canvas with zoom, SvgPainter writes an SVG
file, so the exported picture looks like the screen.
"""
import math
from xml.sax.saxutils import escape

import model
import theme
from model import (CLASS_LIKE, LINK_KINDS, SHAPE_KINDS, class_layout,
                   link_heads, link_text, state_lines)

NORMAL = 13
SMALL = 11.5
# When the normal text size would be drawn smaller than this many pixels it is unreadable
# mush, so the canvas draws all text as thin bars ("greeking", like map and design tools do when zoomed out).
MIN_TEXT_PX = 7.5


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

    def rrect(self, x1, y1, x2, y2, r, fill="", outline="", width=1.0):
        pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1,
               x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
               x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
        z = self.z
        self.c.create_polygon([v * z for v in pts], smooth=True, fill=fill,
                              outline=outline, width=self._w(width), tags=self.tag)

    def _greek(self, x, y, s, size, style, color, anchor, width, justify):
        """Draw text too small to read as crisp vector bars of the same extent."""
        z, bold = self.z, "bold" in style
        k = size / NORMAL                        # model.MEASURE measures the NORMAL size
        lines = []
        for part in s.split("\n"):
            if not width:
                lines.append(part)
                continue
            cur = ""
            for w in part.split(" "):
                trial = (cur + " " + w).strip()
                if cur and model.MEASURE(trial, bold) * k > width:
                    lines.append(cur)
                    cur = w
                else:
                    cur = trial
            lines.append(cur)
        widths = [model.MEASURE(l, bold) * k for l in lines]
        if not widths or max(widths) * z < 3:
            return
        lh = size * 1.25
        bw, bh = max(widths), lh * len(lines)
        ax = anchor[-1] if anchor != "center" and anchor[-1] in "we" else ""
        ay = anchor[0] if anchor != "center" and anchor[0] in "ns" else ""
        left = x if ax == "w" else (x - bw if ax == "e" else x - bw / 2)
        top = y if ay == "n" else (y - bh if ay == "s" else y - bh / 2)
        col = theme.mix(color, theme.C["canvas"], 0.5)
        thick = max(1.0, round(size * z * 0.38))
        for i, (line, lw) in enumerate(zip(lines, widths)):
            if not line.strip():
                continue
            x0 = left if justify == "left" else left + (bw - lw) / 2
            yy = (top + (i + 0.5) * lh) * z
            self.c.create_line(x0 * z, yy, (x0 + lw) * z, yy, fill=col, width=thick,
                               capstyle="round", tags=self.tag)

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center"):
        if NORMAL * self.z < MIN_TEXT_PX:    # one decision per zoom level: all text or none
            self._greek(x, y, s, size, style, color, anchor, width, justify)
            return
        kw = {}
        if width:
            kw["width"] = width * self.z
        self.c.create_text(x * self.z, y * self.z, text=s, font=theme.font(size * self.z, style),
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

    def rrect(self, x1, y1, x2, y2, r, fill="", outline="", width=1.0):
        self.items.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" %s/>' % (
            x1, y1, x2 - x1, y2 - y1, r, self._paint(fill, outline, width)))

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center"):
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
        for i, ln in enumerate(lines):
            self.items.append('<text x="%.1f" y="%.1f" %s dominant-baseline="%s">%s</text>' % (
                x, y0 + i * lh, attrs, base, escape(ln)))


# ----------------------------------------------------------------- shapes
def draw_diagram(p, d, C, selected_links=()):
    for s in d.ordered_shapes():
        draw_shape(p, s, C)
    for l in d.links:
        draw_link(p, d, l, C, l.id in selected_links)


def _shadow_rect(p, x, y, w, h, C):
    p.rect(x + 3, y + 3, x + w + 3, y + h + 3, fill=C["shadow"])


def draw_shape(p, s, C):
    k = s.kind
    x, y, w, h = s.x, s.y, s.w, s.h
    cx, cy = x + w / 2, y + h / 2
    line = s.line or C["line"]
    ink = C["text"]

    if k in CLASS_LIKE:
        head_h, stereo, secs = class_layout(s)
        head_fill = s.fill or C["f_" + k]
        tc = theme.text_on(s.fill, ink) if s.fill else ink
        _shadow_rect(p, x, y, w, h, C)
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
        p.text(cx, y + h - 11, s.name, color=ink)

    elif k == "usecase":
        fill = s.fill or C["f_usecase"]
        p.oval(x + 3, y + 3, x + w + 3, y + h + 3, fill=C["shadow"])
        p.oval(x, y, x + w, y + h, fill=fill, outline=line, width=1.3)
        p.text(cx, cy, s.name, color=theme.text_on(s.fill, ink) if s.fill else ink,
               width=w - 28)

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
        p.line([(cx, y + head), (cx, y + h)], line, 1.1, dash=True)

    elif k == "activation":
        p.rect(x, y, x + w, y + h, fill=s.fill or C["f_activation"], outline=line, width=1.3)

    elif k == "fragment":
        p.rect(x, y, x + w, y + h, outline=line, width=1.3)
        tag = max(56, 9 * len(s.name) + 22)
        p.poly([(x, y), (x + tag, y), (x + tag, y + 12), (x + tag - 9, y + 21), (x, y + 21)],
               fill=s.fill or C["f_fragment"], outline=line, width=1.2)
        p.text(x + tag / 2 - 3, y + 10, s.name, style="bold", size=12, color=C["text"] if not s.fill else theme.text_on(s.fill, ink))
        n = max(1, len(s.operands))
        for i, op in enumerate(s.operands):
            g = op.get("guard", "")
            if i == 0:
                if g:
                    p.text(x + tag + 8, y + 10, "[%s]" % g, anchor="w", color=ink)
            else:
                yy = y + h * i / n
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

    elif k == "state":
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

    elif k == "note":
        fill = s.fill or C["f_note"]
        fold = 14
        p.poly([(x + 3, y + 3), (x + w + 3, y + 3), (x + w + 3, y + h + 3), (x + 3, y + h + 3)],
               fill=C["shadow"])
        p.poly([(x, y), (x + w - fold, y), (x + w, y + fold), (x + w, y + h), (x, y + h)],
               fill=fill, outline=line, width=1.2)
        p.poly([(x + w - fold, y), (x + w - fold, y + fold), (x + w, y + fold)],
               fill=theme.shade(fill, 0.9) if fill.startswith("#") else fill, outline=line, width=1)
        p.text(x + 9, y + 9, s.doc, color=theme.text_on(s.fill, ink) if s.fill else ink,
               anchor="nw", width=w - 22, justify="left")


def _lh():
    import model
    return model.LINE_H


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


def draw_link(p, d, link, C, selected=False):
    pts = d.link_points(link)
    info = LINK_KINDS[link.kind]
    base = link.line or C["line"]
    color = C["accent"] if selected else base
    p.line(pts, color, 2.2 if selected else 1.3, dash=info["dash"])
    src_head, dst_head = link_heads(link)
    _head(p, dst_head, pts[-1], pts[-2], color, C)
    _head(p, src_head, pts[0], pts[1], color, C)
    text = link_text(link)
    if text:
        x, y, anc = label_spot(pts, d.link_side(link))
        p.text(x, y, text, color=C["accent"] if selected else C["text"], anchor=anc)
    for txt, a, b, side in ((link.src_label, pts[0], pts[1], 1),
                            (link.dst_label, pts[-1], pts[-2], 1),
                            (link.src_role, pts[0], pts[1], -1),
                            (link.dst_role, pts[-1], pts[-2], -1)):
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

    for s in selection:
        if isinstance(s, Shape):
            c.create_rectangle(px(s.x) - 3, px(s.y) - 3, px(s.x + s.w) + 3, px(s.y + s.h) + 3,
                               outline=acc, dash=(4, 3), tags="ov")
    if len(selection) == 1 and isinstance(selection[0], Shape):
        for name, (hx, hy) in selection[0].handles().items():
            c.create_rectangle(px(hx) - 4, px(hy) - 4, px(hx) + 4, px(hy) + 4,
                               fill=C["panel"], outline=acc, width=1.5, tags="ov")
    if len(selection) == 1 and not isinstance(selection[0], Shape):
        l = selection[0]
        if diagram.dtype != "sequence" and l.src != l.dst:
            pts = diagram.link_points(l)
            for i, b in enumerate(l.bends):
                c.create_rectangle(px(b[0]) - 4, px(b[1]) - 4, px(b[0]) + 4, px(b[1]) + 4,
                                   fill=acc, outline=C["panel"], tags="ov")
            for a, b in zip(pts, pts[1:]):
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                c.create_oval(px(mx) - 4, px(my) - 4, px(mx) + 4, px(my) + 4,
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
