"""PNG export of a diagram - no third-party package, no screen capture.

How it works
  * PngPainter has the same drawing calls as TkPainter / SvgPainter (line, rect, oval,
    poly, rrect, text), so render.draw_diagram() draws into it unchanged.
  * A small rasteriser (exact-area anti-aliasing) turns the shapes into pixels.
  * Text is drawn from the system TrueType font (Segoe UI on Windows): TTFont reads the
    glyph outlines, so accents (a-acute, o-double-acute ...) and «guillemets» work.
  * Everything is drawn twice.  The first pass only measures - every shape, line and every
    piece of text - and the image is cut exactly to that, so nothing is ever cropped.
  * Before drawing, an element that is too small for its own text is enlarged
    (Shape.fit(), the same routine the editor uses); nothing is ever made smaller.
    The exception is an element the user cut short by hand while "Fit elements to their
    text" is off: that one is drawn as it is on screen, with the text that does not fit
    left out (render.ClipPainter).
"""
import bisect
import contextlib
import math
import os
import struct
import subprocess
import zlib

import model
import render

NORMAL = render.NORMAL


class FontError(Exception):
    pass


# ======================================================================= TrueType
def _u16(d, o):
    return struct.unpack_from(">H", d, o)[0]


def _i16(d, o):
    return struct.unpack_from(">h", d, o)[0]


def _u32(d, o):
    return struct.unpack_from(">I", d, o)[0]


class TTFont:
    """Reads what is needed to draw text from a .ttf file: character -> glyph, advance
    widths and glyph outlines (simple and composite glyphs, quadratic curves)."""

    CURVE_STEPS = 6

    def __init__(self, path):
        with open(path, "rb") as f:
            d = self.d = f.read()
        if d[:4] not in (b"\x00\x01\x00\x00", b"true"):
            raise FontError("not a TrueType font: %s" % path)
        self.path = path
        self.tables = {}
        for i in range(_u16(d, 4)):
            o = 12 + 16 * i
            self.tables[d[o:o + 4].decode("latin1")] = (_u32(d, o + 8), _u32(d, o + 12))
        for need in ("head", "hhea", "hmtx", "maxp", "cmap", "loca", "glyf"):
            if need not in self.tables:
                raise FontError("%s has no '%s' table" % (path, need))
        head = self.tables["head"][0]
        self.upem = _u16(d, head + 18)
        self.loca_long = _i16(d, head + 50) == 1
        hhea = self.tables["hhea"][0]
        self.ascent = _i16(d, hhea + 4) / self.upem
        self.descent = -_i16(d, hhea + 6) / self.upem
        self.n_hm = _u16(d, hhea + 34)
        self.n_glyphs = _u16(d, self.tables["maxp"][0] + 4)
        self._cmap = self._read_cmap()
        self._cp = {}
        self._outline = {}
        if not self.gid(ord("A")):
            raise FontError("%s has no Latin letters" % path)

    # -- character map
    def _read_cmap(self):
        d = self.d
        base = self.tables["cmap"][0]
        subs = []
        for i in range(_u16(d, base + 2)):
            pid, eid, off = _u16(d, base + 4 + 8 * i), _u16(d, base + 6 + 8 * i), _u32(d, base + 8 + 8 * i)
            fmt = _u16(d, base + off)
            if fmt in (4, 12) and (pid, eid) in ((3, 10), (3, 1), (0, 3), (0, 4), (0, 6), (0, 0), (0, 1), (0, 2)):
                rank = 0 if (pid, eid, fmt) in ((3, 10, 12), (0, 4, 12), (0, 6, 12)) else 1
                subs.append((rank, base + off, fmt))
        if not subs:
            raise FontError("%s has no usable character map" % self.path)
        subs.sort()
        _, o, fmt = subs[0]
        if fmt == 12:
            n = _u32(d, o + 12)
            groups = [struct.unpack_from(">III", d, o + 16 + 12 * i) for i in range(n)]
            return ("12", [g[1] for g in groups], groups)
        seg = _u16(d, o + 6) // 2
        ends = list(struct.unpack_from(">%dH" % seg, d, o + 14))
        p = o + 16 + 2 * seg
        starts = list(struct.unpack_from(">%dH" % seg, d, p))
        deltas = list(struct.unpack_from(">%dH" % seg, d, p + 2 * seg))
        ro_pos = p + 4 * seg
        ranges = list(struct.unpack_from(">%dH" % seg, d, ro_pos))
        return ("4", ends, (starts, deltas, ranges, ro_pos))

    def gid(self, cp):
        g = self._cp.get(cp)
        if g is not None:
            return g
        kind, ends, extra = self._cmap
        g = 0
        if kind == "12":
            i = bisect.bisect_left(ends, cp)
            if i < len(ends) and extra[i][0] <= cp:
                g = extra[i][2] + cp - extra[i][0]
        elif cp <= 0xFFFF:
            starts, deltas, ranges, ro_pos = extra
            i = bisect.bisect_left(ends, cp)
            if i < len(ends) and starts[i] <= cp:
                if ranges[i] == 0:
                    g = (cp + deltas[i]) & 0xFFFF
                else:
                    g = _u16(self.d, ro_pos + 2 * i + ranges[i] + 2 * (cp - starts[i]))
                    if g:
                        g = (g + deltas[i]) & 0xFFFF
        self._cp[cp] = g
        return g

    def advance(self, g):
        hm = self.tables["hmtx"][0]
        return _u16(self.d, hm + 4 * min(g, self.n_hm - 1)) / self.upem

    # -- outlines
    def _raw(self, g, depth=0):
        """Contours of glyph g as lists of (x, y, on_curve) in font units."""
        d = self.d
        loca, glyf = self.tables["loca"][0], self.tables["glyf"][0]
        if g >= self.n_glyphs:
            return []
        if self.loca_long:
            a, b = _u32(d, loca + 4 * g), _u32(d, loca + 4 * g + 4)
        else:
            a, b = 2 * _u16(d, loca + 2 * g), 2 * _u16(d, loca + 2 * g + 2)
        if a == b:
            return []
        p = glyf + a
        nc = _i16(d, p)
        p += 10
        if nc >= 0:
            ends = [_u16(d, p + 2 * i) for i in range(nc)]
            p += 2 * nc
            p += 2 + _u16(d, p)
            npts = ends[-1] + 1 if nc else 0
            flags = []
            while len(flags) < npts:
                f = d[p]
                p += 1
                flags.append(f)
                if f & 8:
                    flags.extend([f] * d[p])
                    p += 1
            xs, v = [], 0
            for f in flags:
                if f & 2:
                    v += d[p] if f & 16 else -d[p]
                    p += 1
                elif not f & 16:
                    v += _i16(d, p)
                    p += 2
                xs.append(v)
            ys, v = [], 0
            for f in flags:
                if f & 4:
                    v += d[p] if f & 32 else -d[p]
                    p += 1
                elif not f & 32:
                    v += _i16(d, p)
                    p += 2
                ys.append(v)
            out, s = [], 0
            for e in ends:
                out.append([(xs[i], ys[i], flags[i] & 1) for i in range(s, e + 1)])
                s = e + 1
            return out
        if depth > 4:
            return []
        out = []
        while True:
            fl, gi = _u16(d, p), _u16(d, p + 2)
            p += 4
            if fl & 1:
                a1, a2 = _i16(d, p), _i16(d, p + 2)
                p += 4
            else:
                a1, a2 = struct.unpack_from(">bb", d, p)
                p += 2
            dx, dy = (a1, a2) if fl & 2 else (0, 0)
            ta, tb, tc, td = 1.0, 0.0, 0.0, 1.0
            if fl & 8:
                ta = td = _i16(d, p) / 16384
                p += 2
            elif fl & 0x40:
                ta, td = _i16(d, p) / 16384, _i16(d, p + 2) / 16384
                p += 4
            elif fl & 0x80:
                ta, tb, tc, td = [_i16(d, p + 2 * i) / 16384 for i in range(4)]
                p += 8
            for c in self._raw(gi, depth + 1):
                out.append([(ta * x + tc * y + dx, tb * x + td * y + dy, on) for x, y, on in c])
            if not fl & 0x20:
                return out

    def outline(self, g):
        """Flattened contours (lists of (x, y) in font units) of glyph g."""
        o = self._outline.get(g)
        if o is None:
            o = self._outline[g] = [c for c in (self._flatten(c) for c in self._raw(g)) if len(c) >= 3]
        return o

    def _flatten(self, pts):
        n = len(pts)
        if n < 2:
            return []
        if pts[0][2]:
            start, seq = pts[0], pts[1:]
        elif pts[-1][2]:
            start, seq = pts[-1], pts[:-1]
        else:
            start, seq = ((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2, 1), pts
        out = [(start[0], start[1])]
        cur, ctrl = start, None
        steps = self.CURVE_STEPS
        for pt in list(seq) + [start]:
            if pt[2]:
                if ctrl is not None:
                    self._quad(out, cur, ctrl, pt, steps)
                    ctrl = None
                else:
                    out.append((pt[0], pt[1]))
                cur = pt
            elif ctrl is None:
                ctrl = pt
            else:
                mid = ((ctrl[0] + pt[0]) / 2, (ctrl[1] + pt[1]) / 2, 1)
                self._quad(out, cur, ctrl, mid, steps)
                cur, ctrl = mid, pt
        return out

    @staticmethod
    def _quad(out, p0, p1, p2, n):
        for i in range(1, n + 1):
            t = i / n
            u = 1 - t
            out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))


# ------------------------------------------------------------- finding fonts
_WIN_FILES = {          # family -> regular, bold, italic, bold italic
    "segoe ui": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "helvetica": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
}
_FALLBACK_FAMILIES = ("segoe ui", "arial", "tahoma", "calibri", "verdana")
_LINUX_DIRS = ("/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
               os.path.expanduser("~/.local/share/fonts"), "/Library/Fonts", "/System/Library/Fonts")
_LINUX_FILES = (        # regular, bold, italic, bold italic
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Italic.ttf", "NotoSans-BoldItalic.ttf"),
    ("FreeSans.ttf", "FreeSansBold.ttf", "FreeSansOblique.ttf", "FreeSansBoldOblique.ttf"),
    ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf"),
)
STYLES = ("", "bold", "italic", "bold italic")


def font_dirs():
    dirs = []
    win = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if win or os.name == "nt":
        dirs.append(os.path.join(win or r"C:\Windows", "Fonts"))
        if os.environ.get("LOCALAPPDATA"):
            dirs.append(os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts"))
    dirs.extend(_LINUX_DIRS)
    return dirs


_index_cache = {}


def _font_index(dirs):
    """{lower-case file name: path} of every .ttf in the font folders (built once)."""
    key = tuple(dirs)
    idx = _index_cache.get(key)
    if idx is None:
        idx = {}
        for base in dirs:
            if os.path.isdir(base):
                for root, _, files in os.walk(base):
                    for f in files:
                        if f.lower().endswith(".ttf"):
                            idx.setdefault(f.lower(), os.path.join(root, f))
        _index_cache[key] = idx
    return idx


def candidates(family, style_index, dirs=None):
    """Paths that might hold `family` in the style STYLES[style_index], best first."""
    dirs = dirs if dirs is not None else font_dirs()
    out = []
    fam = (family or "").lower()
    names = []
    if fam in _WIN_FILES:
        names.append(_WIN_FILES[fam][style_index])
    for f in _FALLBACK_FAMILIES:
        names.append(_WIN_FILES[f][style_index])
    for files in _LINUX_FILES:
        names.append(files[style_index])
    if family:
        # fontconfig knows the real file of a family on Linux / macOS
        try:
            pat = family + {0: "", 1: ":bold", 2: ":italic", 3: ":bold:italic"}[style_index]
            r = subprocess.run(["fc-match", "-f", "%{file}", pat], capture_output=True,
                               text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip().lower().endswith(".ttf"):
                out.append(r.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
    # the family's own file names first, then the generic fall-backs
    idx = _font_index(dirs)
    for name in names:
        p = idx.get(name.lower())
        if p and p not in out:
            out.append(p)
    return out


_font_cache = {}


def load_font(path):
    f = _font_cache.get(path)
    if f is None:
        f = _font_cache[path] = TTFont(path)
    return f


class FontSet:
    """The four styles of one family (missing ones fall back to the regular face)."""

    def __init__(self, family=None, dirs=None):
        self.fonts = {}
        errors = []
        for i, st in enumerate(STYLES):
            for path in candidates(family, i, dirs):
                try:
                    self.fonts[st] = load_font(path)
                    break
                except (OSError, FontError, struct.error, IndexError) as err:
                    errors.append("%s: %s" % (path, err))
        if "" not in self.fonts:
            raise FontError("no usable TrueType font found" + ("\n" + "\n".join(errors[:3]) if errors else ""))
        self.regular = self.fonts[""]

    def get(self, style):
        key = ("bold " if "bold" in style else "").strip()
        key = (key + (" italic" if "italic" in style else "")).strip()
        return self.fonts.get(key) or self.fonts.get("bold" if "bold" in style else "") or self.regular

    def width(self, font, s, size):
        k = size
        total = 0.0
        for ch in s:
            g = font.gid(ord(ch))
            if not g and font is not self.regular:
                g = self.regular.gid(ord(ch))
                total += self.regular.advance(g) * k if g else 0.5 * k
            else:
                total += font.advance(g) * k if g else 0.5 * k
        return total

    def wrap(self, font, text, size, width):
        lines = []
        for part in text.split("\n"):
            if not width:
                lines.append(part)
                continue
            cur = ""
            for word in part.split(" "):
                trial = (cur + " " + word) if cur else word
                if self.width(font, trial, size) <= width or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
                while self.width(font, cur, size) > width and len(cur) > 1:     # a single huge word
                    n = len(cur)
                    while n > 1 and self.width(font, cur[:n], size) > width:
                        n -= 1
                    lines.append(cur[:n])
                    cur = cur[n:]
            lines.append(cur)
        return lines


# ======================================================================= rasteriser
def parse_color(c):
    if not c:
        return None
    if c[0] == "#":
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return {"white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0)}.get(c.lower(), (0, 0, 0))


class Raster:
    """RGB image with exact-area anti-aliased polygon filling (non-zero winding)."""

    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.buf = bytearray(bytes(bg) * (w * h))

    def fill(self, polys, rgb, normalize=True):
        W = self.w
        rows = {}
        for pts in polys:
            n = len(pts)
            if n < 3:
                continue
            if normalize:       # all outlines the same way round, so overlaps add up
                area = 0.0
                for i in range(n):
                    x0, y0 = pts[i]
                    x1, y1 = pts[(i + 1) % n]
                    area += x0 * y1 - x1 * y0
                if area < 0:
                    pts = pts[::-1]
            for i in range(n):
                self._edge(rows, pts[i], pts[(i + 1) % n])
        buf = self.buf
        col = bytes(rgb)
        for y, row in rows.items():
            base = y * W * 3
            keys = sorted(row)
            acc = 0.0
            last = len(keys) - 1
            for idx, k in enumerate(keys):
                if k >= W:
                    break
                acc += row[k]
                cov = abs(acc)
                if cov > 1.0:
                    cov = 1.0
                if cov < 0.004:
                    continue
                self._px(base + 3 * k, rgb, cov)
                nxt = keys[idx + 1] if idx < last else W
                if nxt > W:
                    nxt = W
                n = nxt - k - 1
                if n > 0:
                    if cov > 0.996:
                        buf[base + 3 * (k + 1):base + 3 * nxt] = col * n
                    else:
                        for i in range(k + 1, nxt):
                            self._px(base + 3 * i, rgb, cov)

    def _px(self, i, rgb, cov):
        b = self.buf
        if cov >= 0.996:
            b[i], b[i + 1], b[i + 2] = rgb
        else:
            b[i] = int(b[i] + (rgb[0] - b[i]) * cov + 0.5)
            b[i + 1] = int(b[i + 1] + (rgb[1] - b[i + 1]) * cov + 0.5)
            b[i + 2] = int(b[i + 2] + (rgb[2] - b[i + 2]) * cov + 0.5)

    def _edge(self, rows, p0, p1):
        x0, y0 = p0
        x1, y1 = p1
        if y0 == y1:
            return
        if y0 < y1:
            d = 1.0
        else:
            d = -1.0
            x0, y0, x1, y1 = x1, y1, x0, y0
        if y1 <= 0 or y0 >= self.h:
            return
        dxdy = (x1 - x0) / (y1 - y0)
        x = x0
        if y0 < 0:
            x -= y0 * dxdy
            y0 = 0.0
        W = float(self.w)
        floor, ceil = math.floor, math.ceil
        for y in range(int(y0), min(self.h, int(ceil(y1)))):
            dy = min(y + 1.0, y1) - max(float(y), y0)
            xn = x + dxdy * dy
            dd = d * dy
            xa, xb = (x, xn) if x < xn else (xn, x)
            xa = min(max(xa, 0.0), W)
            xb = min(max(xb, 0.0), W)
            row = rows.get(y)
            if row is None:
                row = rows[y] = {}
            xaf = floor(xa)
            xai = int(xaf)
            xbc = ceil(xb)
            xbi = int(xbc)
            if xbi <= xai + 1:
                xmf = 0.5 * (xa + xb) - xaf
                row[xai] = row.get(xai, 0.0) + dd - dd * xmf
                row[xai + 1] = row.get(xai + 1, 0.0) + dd * xmf
            else:
                s = 1.0 / (xb - xa)
                x0f = xa - xaf
                a0 = 0.5 * s * (1.0 - x0f) * (1.0 - x0f)
                x1f = xb - xbc + 1.0
                am = 0.5 * s * x1f * x1f
                row[xai] = row.get(xai, 0.0) + dd * a0
                if xbi == xai + 2:
                    row[xai + 1] = row.get(xai + 1, 0.0) + dd * (1.0 - a0 - am)
                else:
                    a1 = s * (1.5 - x0f)
                    row[xai + 1] = row.get(xai + 1, 0.0) + dd * (a1 - a0)
                    for xi in range(xai + 2, xbi - 1):
                        row[xi] = row.get(xi, 0.0) + dd * s
                    a2 = a1 + (xbi - xai - 3) * s
                    row[xbi - 1] = row.get(xbi - 1, 0.0) + dd * (1.0 - a2 - am)
                row[xbi] = row.get(xbi, 0.0) + dd * am
            x = xn


# --------------------------------------------------------------- geometry helpers
def _circle(cx, cy, r, n=None):
    n = n or max(8, min(48, int(r * 3)))
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
            for i in range(n)]


def _stroke(pts, width, closed=False, caps=True):
    """Polygons that together cover a polyline of the given width."""
    hw = width / 2.0
    polys = []
    seg = list(zip(pts, pts[1:] + ([pts[0]] if closed else [])))
    for (x0, y0), (x1, y1) in seg:
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        nx, ny = -dy / L * hw, dx / L * hw
        polys.append([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])
    joints = pts if closed else (pts if caps else pts[1:-1])
    if hw >= 0.45:
        for x, y in joints:
            polys.append(_circle(x, y, hw))
    return polys


def _dashes(pts, on, off, closed=False):
    """Split a polyline into dash pieces."""
    if closed:
        pts = pts + [pts[0]]
    out, cur, draw, left = [], [pts[0]], True, on
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        pos = 0.0
        while L - pos > left:
            pos += left
            t = pos / L
            pt = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            if draw:
                cur.append(pt)
                out.append(cur)
                cur = []
            else:
                cur = [pt]
            draw = not draw
            left = on if draw else off
        left -= L - pos
        if draw:
            cur.append((x1, y1))
    if draw and len(cur) > 1:
        out.append(cur)
    return out


def _rrect_pts(x1, y1, x2, y2, r):
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    if r < 0.5:
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    n = max(4, int(r * 1.2))
    pts = []
    for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
        for i in range(n + 1):
            a = math.radians(a0 + 90.0 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


# ======================================================================= painter
class PngPainter:
    """Same calls as TkPainter / SvgPainter. With raster=None it only measures (bb)."""

    z = 1.0

    def __init__(self, fonts, scale=1.0, origin=(0.0, 0.0), raster=None):
        self.fonts = fonts
        self.S = scale
        self.ox, self.oy = origin
        self.r = raster
        self.bb = [math.inf, math.inf, -math.inf, -math.inf]

    # -- helpers
    def _grow(self, *pts):
        b = self.bb
        for x, y in pts:
            if x < b[0]:
                b[0] = x
            if y < b[1]:
                b[1] = y
            if x > b[2]:
                b[2] = x
            if y > b[3]:
                b[3] = y

    def _px(self, pts):
        S, ox, oy = self.S, self.ox, self.oy
        return [((x - ox) * S, (y - oy) * S) for x, y in pts]

    def _ink(self, pts, fill, outline, width, dash=False, closed=True):
        """Fill and/or outline a path given in logical coordinates."""
        hw = width / 2.0 if outline else 0.0
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self._grow((min(xs) - hw, min(ys) - hw), (max(xs) + hw, max(ys) + hw))
        if self.r is None:
            return
        px = self._px(pts)
        f, o = parse_color(fill), parse_color(outline)
        if f and closed:
            self.r.fill([px], f)
        if o:
            w = max(1.0, width * self.S)
            if dash:
                pieces = _dashes(px, 6 * self.S, 4 * self.S, closed)
                polys = [q for pc in pieces for q in _stroke(pc, w)]
            else:
                polys = _stroke(px, w, closed, caps=not closed)
            self.r.fill(polys, o)

    # -- the painter API
    def line(self, pts, color, width=1.0, dash=False):
        self._ink(list(pts), "", color, width, dash, closed=False)

    def rect(self, x1, y1, x2, y2, fill="", outline="", width=1.0, dash=False):
        self._ink([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], fill, outline, width, dash)

    def oval(self, x1, y1, x2, y2, fill="", outline="", width=1.0):
        rx, ry = (x2 - x1) / 2, (y2 - y1) / 2
        n = max(16, min(120, int((rx + ry) * self.S * 0.9)))
        pts = [((x1 + x2) / 2 + rx * math.cos(2 * math.pi * i / n),
                (y1 + y2) / 2 + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self._ink(pts, fill, outline, width)

    def poly(self, pts, fill="", outline="", width=1.0):
        self._ink(list(pts), fill, outline, width)

    def rrect(self, x1, y1, x2, y2, r, fill="", outline="", width=1.0, dash=False):
        self._ink(_rrect_pts(x1, y1, x2, y2, r), fill, outline, width, dash)

    def text(self, x, y, s, size=NORMAL, style="", color="#000", anchor="center",
             width=None, justify="center", angle=0):
        if not s:
            return
        fs = self.fonts
        font = fs.get(style)
        lines = fs.wrap(font, s, size, width)
        asc, ls = font.ascent * size, (font.ascent + font.descent) * size
        widths = [fs.width(font, ln, size) for ln in lines]
        bw, bh = max(widths), ls * len(lines)
        if anchor == "center":
            left, top = -bw / 2, -bh / 2
        else:
            left = 0.0 if "w" in anchor else (-bw if "e" in anchor else -bw / 2)
            top = 0.0 if "n" in anchor else (-bh if "s" in anchor else -bh / 2)
        th = math.radians(angle)
        cs, sn = math.cos(th), math.sin(th)

        def place(lx, ly):         # local (right, down) from the anchor -> logical position
            return (x + lx * cs + ly * sn, y - lx * sn + ly * cs)

        self._grow(place(left, top), place(left + bw, top), place(left, top + bh), place(left + bw, top + bh))
        if self.r is None:
            return
        rgb = parse_color(color)
        polys = []
        for i, ln in enumerate(lines):
            if justify == "left":
                pen = left
            elif justify == "right":
                pen = left + bw - widths[i]
            else:
                pen = left + (bw - widths[i]) / 2
            base = top + i * ls + asc
            start = pen
            for ch in ln:
                g = font.gid(ord(ch))
                f2 = font
                if not g and font is not fs.regular:
                    f2 = fs.regular
                    g = f2.gid(ord(ch))
                if not g:
                    pen += 0.5 * size
                    continue
                k2 = size / f2.upem
                for c in f2.outline(g):
                    polys.append(self._px([place(pen + u * k2, base - v * k2) for u, v in c]))
                pen += f2.advance(g) * size
            if "underline" in style and ln:
                t = max(0.6, size / 13)
                yy = base + size * 0.12
                polys.append(self._px([place(start, yy), place(pen, yy), place(pen, yy + t), place(start, yy + t)]))
        self.r.fill(polys, rgb, normalize=False)


# ======================================================================= export
@contextlib.contextmanager
def png_measure(fonts):
    """While active, every text measurement (fitting, shortening) uses the font the PNG is
    drawn in instead of the editor's font, so none of them can disagree with the picture."""
    reg, bold = fonts.get(""), fonts.get("bold")

    def measure(text, is_bold=False):
        f = bold if is_bold else reg
        return max(fonts.width(f, ln, NORMAL) for ln in (text.split("\n") or [""]))

    old, model.MEASURE = model.MEASURE, measure
    try:
        yield
    finally:
        model.MEASURE = old


def fit_text(d, fonts):
    """Enlarge every element that is too small for its own text (never shrinks), except the
    ones the user cut short on purpose while 'fit elements to their text' is off.
    Returns how many elements were enlarged."""
    n = 0
    with png_measure(fonts):
        for s in d.shapes:
            w, h = s.w, s.h
            s.fit()
            s.w, s.h = max(w, s.w), max(h, s.h)
            if (s.w, s.h) != (w, h):
                n += 1
    return n


def write_png(path, w, h, rgb, dpi=96):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    stride = w * 3
    raw = b"".join(b"\x00" + bytes(rgb[y * stride:(y + 1) * stride]) for y in range(h))
    ppm = int(dpi / 0.0254 + 0.5)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"pHYs", struct.pack(">IIB", ppm, ppm, 1)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


def export_png(path, diagram, C, scale=2.0, family=None, margin=24, max_pixels=16_000_000, fonts=None):
    """Write the diagram as PNG. Returns {"width", "height", "scale", "enlarged"}.
    The image is cut to the measured extent of everything drawn (text included)."""
    d = model.Diagram.from_dict(diagram.to_dict())
    fonts = fonts or FontSet(family)
    with png_measure(fonts):
        enlarged = fit_text(d, fonts)
        probe = PngPainter(fonts)
        render.draw_diagram(probe, d, C)
        if probe.bb[0] == math.inf:
            probe.bb = [0, 0, 240, 120]
        x1, y1, x2, y2 = probe.bb
        x1, y1, x2, y2 = x1 - margin, y1 - margin, x2 + margin, y2 + margin
        lw, lh = x2 - x1, y2 - y1
        scale = max(0.5, min(scale, math.sqrt(max_pixels / (lw * lh))))
        W, H = int(math.ceil(lw * scale)), int(math.ceil(lh * scale))
        bg = parse_color(C["canvas"])
        raster = Raster(W, H, bg)
        p = PngPainter(fonts, scale, (x1, y1), raster)
        render.draw_diagram(p, d, C)
    write_png(path, W, H, raster.buf, dpi=96 * scale)
    return {"width": W, "height": H, "scale": scale, "enlarged": enlarged}
