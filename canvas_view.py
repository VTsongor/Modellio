"""The diagram canvas: drawing, mouse and keyboard handling."""
import copy
import math
import sys
import tkinter as tk
from tkinter import ttk

import model
import theme
from model import (CLASS_LIKE, LINK_KINDS, NOTE_KINDS, SHAPE_KINDS, Link, Shape,
                   can_link, class_layout, dist_to_segment)
from render import TkPainter, draw_diagram, draw_overlay, label_anchor

GRID = 20          # distance of the grid lines
SNAP = 10          # snapping step
MIN_ZOOM, MAX_ZOOM = 0.15, 3.0


# Tk reports the Alt key in a different modifier bit on each platform.
ALT_MASK = 0x20000 if sys.platform == "win32" else (0x10 if sys.platform == "darwin" else 0x8)


class CanvasView(tk.Frame):
    def __init__(self, parent, app):
        c = theme.C
        super().__init__(parent, bg=c["canvas"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"])
        self.app = app
        self.diagram = None
        self.selection = []
        self.member = None          # (shape, "attrs" | "ops" | "literals", index): a row selected inside a class
        self.tool = "select"
        self.sticky = False
        self.show_grid = True
        self.snap_on = True
        self.guides_on = True
        self.drag = None
        self.pending = None
        self.guides = []
        self.hover = None
        self.drop = None          # where a shape being placed / dragged would go (highlighted)
        self._drop_msg = None
        self.inline = None
        self._region = None
        self._drag_id = 0
        self._cursor = ""

        self.canvas = tk.Canvas(self, bg=c["canvas"], highlightthickness=0, bd=0)
        self.xbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.ybar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=self.xbar.set, yscrollcommand=self.ybar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.ybar.grid(row=0, column=1, sticky="ns")
        self.xbar.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        cv = self.canvas
        cv.bind("<Button-1>", self.on_press)
        cv.bind("<B1-Motion>", self.on_drag)
        cv.bind("<ButtonRelease-1>", self.on_release)
        cv.bind("<Motion>", self.on_motion)
        cv.bind("<Leave>", self.on_leave)
        cv.bind("<Double-Button-1>", self.on_double)
        cv.bind("<Button-3>", self.on_context)
        if sys.platform == "darwin":
            cv.bind("<Button-2>", self.on_context)
        else:
            cv.bind("<ButtonPress-2>", lambda e: cv.scan_mark(e.x, e.y))
            cv.bind("<B2-Motion>", lambda e: cv.scan_dragto(e.x, e.y, gain=1))
        cv.bind("<MouseWheel>", self.on_wheel)
        cv.bind("<Button-4>", self.on_wheel)
        cv.bind("<Button-5>", self.on_wheel)
        cv.bind("<Delete>", lambda e: self.delete_selected())
        cv.bind("<BackSpace>", lambda e: self.delete_selected())
        cv.bind("<Escape>", lambda e: self.escape())
        cv.bind("<F2>", lambda e: self.rename_selected())
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            cv.bind("<%s>" % key, lambda e, dx=dx, dy=dy: self.nudge(dx, dy, False))
            cv.bind("<Shift-%s>" % key, lambda e, dx=dx, dy=dy: self.nudge(dx, dy, True))
        self.menu = tk.Menu(self, tearoff=0)

    # ------------------------------------------------------------ basics
    @property
    def zoom(self):
        """The zoom the user sees: 1.0 = 100 %."""
        return self.diagram.zoom if self.diagram else 1.0

    @property
    def scale(self):
        """Screen pixels per diagram unit: the zoom times the display scaling."""
        return self.zoom * theme.SCALE

    def pos(self, ev):
        z = self.scale
        return self.canvas.canvasx(ev.x) / z, self.canvas.canvasy(ev.y) / z

    def snap(self, v):
        return round(v / SNAP) * SNAP if self.snap_on else v

    def set_diagram(self, d):
        self.end_inline(True)
        self.diagram = d
        self.selection = []
        self.pending = None
        self.drag = None
        self._region = None
        self.redraw(full=True)
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def set_tool(self, tool, sticky=False):
        self.tool = tool
        self.sticky = sticky and tool != "select"
        self.pending = None
        self.drag = None
        self.guides = []
        self.hover = None
        self.drop = None
        self._drop_msg = None
        self._set_cursor("crosshair" if tool != "select" else "")
        self.draw_ov()

    def _set_cursor(self, cur):
        if cur != self._cursor:
            self._cursor = cur
            try:
                self.canvas.config(cursor=cur)
            except tk.TclError:
                self.canvas.config(cursor="")

    def escape(self):
        self.end_inline(False)
        if self.tool != "select" or self.pending:
            self.app.set_tool("select")
        else:
            self.select([])

    # ----------------------------------------------------------- drawing
    def redraw(self, full=False):
        d = self.diagram
        if d is None:
            return
        c = self.canvas
        d.refresh()                        # pins stay on their element; states know their content
        for s in d.shapes:
            s.fit()
        d.align_boxes()                    # the boxes stay on their lifelines
        self.update_region(force=full)
        c.delete("dg")
        p = TkPainter(c, self.scale, "dg")
        ids = {s.id for s in self.selection if isinstance(s, Link)}
        draw_diagram(p, d, theme.C, ids)
        c.tag_lower("dg")
        c.tag_lower("grid")
        self.draw_ov()

    def draw_ov(self):
        if self.diagram is None:
            return
        c = self.canvas
        c.delete("ov")
        draw_overlay(c, self.scale, self.diagram, self.selection, theme.C, self._extra)
        c.tag_raise("ov")

    def _draw_drop(self, c, z):
        """The element a shape would go into: outlined, with the part it goes in (the region of
        a state) tinted; the dashed line of a new region; the spot of a pin on its border."""
        C = theme.C
        dp = self.drop
        h = dp["holder"]
        k = theme.px(3)
        if dp.get("rect"):
            x0, y0, x1, y1 = dp["rect"]
            c.create_rectangle(x0 * z, y0 * z, x1 * z, y1 * z, outline="", fill=C["accent_soft"],
                               stipple="gray25", tags="ov")
        c.create_rectangle(h.x * z - k, h.y * z - k, (h.x + h.w) * z + k, (h.y + h.h) * z + k,
                           outline=C["accent"], width=3, tags="ov")
        if dp.get("line") is not None:
            c.create_line(h.x * z, dp["line"] * z, (h.x + h.w) * z, dp["line"] * z,
                          fill=C["accent"], width=2, dash=(6, 3), tags="ov")
        if dp.get("mark"):
            mx, my = dp["mark"]
            r = theme.px(8)
            c.create_rectangle(mx * z - r, my * z - r, mx * z + r, my * z + r,
                               outline=C["accent"], width=2, tags="ov")

    def _extra(self, c, z):
        C = theme.C
        d = self.drag
        if d and d["type"] == "band":
            c.create_rectangle(d["x0"] * z, d["y0"] * z, d["x1"] * z, d["y1"] * z,
                               outline=C["accent"], fill=C["accent_soft"], stipple="gray25",
                               tags="ov")
            c.create_rectangle(d["x0"] * z, d["y0"] * z, d["x1"] * z, d["y1"] * z,
                               outline=C["accent"], tags="ov")
        if d and d["type"] == "place" and d["moved"]:
            c.create_rectangle(d["x0"] * z, d["y0"] * z, d["x1"] * z, d["y1"] * z,
                               outline=C["accent"], dash=(4, 3), width=1.5, tags="ov")
        for g in self.guides:
            if g[0] == "x":
                c.create_line(g[1] * z, g[2] * z, g[1] * z, g[3] * z, fill=C["guide"], tags="ov")
            else:
                c.create_line(g[2] * z, g[1] * z, g[3] * z, g[1] * z, fill=C["guide"], tags="ov")
        if self.member is not None:
            s, key, index = self.member
            for k2, i2, top, bottom in model.member_rows(s):
                if (k2, i2) == (key, index):
                    box = (s.x * z + 2, (s.y + top) * z, (s.x + s.w) * z - 2, (s.y + bottom) * z)
                    c.create_rectangle(*box, outline=C["accent"], fill=C["accent_soft"],
                                       stipple="gray25", tags="ov")
                    c.create_rectangle(*box, outline=C["accent"], width=1.5, tags="ov")
        if self.drop is not None:
            self._draw_drop(c, z)
        if self.pending:
            self._draw_pending(c, z)
        if self.hover is not None:
            s, ok = self.hover
            col = C["ok"] if ok else C["danger"]
            k = theme.px(4)
            c.create_rectangle(s.x * z - k, s.y * z - k, (s.x + s.w) * z + k, (s.y + s.h) * z + k,
                               outline=col, width=2, tags="ov")

    def _draw_pending(self, c, z):
        pend = self.pending
        src = pend["src"]
        mx, my = pend["mx"], pend["my"]
        if self.diagram.dtype == "sequence":
            a = (src.cx, my)
            b = (mx, my)
        else:
            a = src.edge_point(mx, my)
            b = (mx, my)
        c.create_line(a[0] * z, a[1] * z, b[0] * z, b[1] * z, fill=theme.C["accent"], width=2,
                      dash=(5, 3), arrow="last", tags="ov")

    def update_region(self, force=False):
        d = self.diagram
        x1, y1, x2, y2 = d.bounds()
        lw = max(2600, x2 + 700)
        lh = max(1800, y2 + 700)
        z = self.scale
        region = (0, 0, int(lw * z), int(lh * z), z, self.show_grid, theme.C["name"])
        if region != self._region or force:
            self._region = region
            self.canvas.configure(scrollregion=region[:4])
            self.draw_grid(lw, lh)

    def draw_grid(self, lw, lh):
        c = self.canvas
        c.delete("grid")
        if self.show_grid:
            z = self.scale
            C = theme.C
            step = GRID
            major = GRID * 5
            skip_minor = self.zoom < 0.5
            for x in range(0, int(lw) + 1, step):
                is_major = x % major == 0
                if skip_minor and not is_major:
                    continue
                c.create_line(x * z, 0, x * z, lh * z, fill=C["grid_major"] if is_major else C["grid"],
                              tags="grid")
            for y in range(0, int(lh) + 1, step):
                is_major = y % major == 0
                if skip_minor and not is_major:
                    continue
                c.create_line(0, y * z, lw * z, y * z, fill=C["grid_major"] if is_major else C["grid"],
                              tags="grid")
        c.tag_lower("grid")

    def toggle_grid(self):
        self.show_grid = not self.show_grid
        self.redraw(full=True)

    # -------------------------------------------------------------- zoom
    def set_zoom(self, z, at=None):
        z = max(MIN_ZOOM, min(MAX_ZOOM, z))
        if abs(z - self.zoom) < 1e-6:
            return
        old = self.scale
        cv = self.canvas
        vw, vh = cv.winfo_width(), cv.winfo_height()
        ax, ay = at if at else (vw / 2, vh / 2)
        lx, ly = cv.canvasx(ax) / old, cv.canvasy(ay) / old
        self.diagram.zoom = z
        new = self.scale
        self.redraw(full=True)
        region = cv.cget("scrollregion").split()
        rw, rh = float(region[2]), float(region[3])
        cv.xview_moveto(max(0, (lx * new - ax) / rw))
        cv.yview_moveto(max(0, (ly * new - ay) / rh))
        self.app.zoom_changed(z)

    def zoom_fit(self):
        d = self.diagram
        if not d.shapes:
            self.set_zoom(1.0)
            return
        x1, y1, x2, y2 = d.bounds()
        cv = self.canvas
        vw, vh = max(200, cv.winfo_width()), max(200, cv.winfo_height())
        m = theme.px(80)
        fit = min((vw - m) / max(1, x2 - x1), (vh - m) / max(1, y2 - y1)) / theme.SCALE
        self.set_zoom(max(MIN_ZOOM, min(1.5, fit)))
        region = cv.cget("scrollregion").split()
        rw, rh = float(region[2]), float(region[3])
        z = self.scale
        cv.xview_moveto(max(0, (x1 * z - theme.px(40)) / rw))
        cv.yview_moveto(max(0, (y1 * z - theme.px(40)) / rh))

    def on_wheel(self, e):
        if getattr(e, "num", 0) == 4:
            d = 1
        elif getattr(e, "num", 0) == 5:
            d = -1
        else:
            d = 1 if e.delta > 0 else -1
        if e.state & 0x4:                       # Ctrl: zoom
            self.set_zoom(self.zoom * (1.1 ** d), at=(e.x, e.y))
        elif e.state & 0x1:                     # Shift: sideways
            self.canvas.xview_scroll(-d * 3, "units")
        else:
            self.canvas.yview_scroll(-d * 3, "units")

    # --------------------------------------------------------- selection
    def select(self, objs, member=None):
        self.selection = list(objs)
        self.member = member
        self.draw_ov()
        self.redraw()
        self.app.selection_changed()

    def select_member(self, shape, key, index):
        """Select one attribute / operation / literal of a class on its own: the row is
        marked in the diagram and the Properties panel shows just that row."""
        self.select([shape], (shape, key, index))
        self.app.props.focus_member(key, index)

    def set_member(self, shape, key, index):
        """The row selected in the Properties list changed: mark it in the diagram too."""
        if index is None or shape not in self.selection:
            self.member = None
        else:
            self.member = (shape, key, index)
        self.draw_ov()

    def select_all(self):
        self.select(list(self.diagram.shapes) + list(self.diagram.links))

    def shapes_selected(self):
        return [s for s in self.selection if isinstance(s, Shape)]

    # ------------------------------------------------------------- mouse
    def _handle_at(self, x, y):
        if len(self.selection) != 1 or not isinstance(self.selection[0], Shape):
            return None
        s, z = self.selection[0], self.scale
        r = theme.px(7) / z
        for name, (hx, hy) in s.handles().items():
            if abs(x - hx) <= r and abs(y - hy) <= r:
                return name
        return None

    def _split_handle_at(self, x, y):
        """Index of the operand whose divider handle is under (x, y), or None."""
        if len(self.selection) != 1 or not isinstance(self.selection[0], Shape):
            return None
        s = self.selection[0]
        if s.kind == "fragment":
            offsets = model.operand_splits(s)
        elif s.kind in ("state", "composite") and s.compound() and s.regions > 1:
            offsets = [s.state_head() + c for c in s.region_cuts()]
        else:
            return None
        r = theme.px(7) / self.scale
        for i, off in enumerate(offsets):
            if abs(x - (s.x + s.w - 14)) <= r and abs(y - (s.y + off)) <= r:
                return i + 1
        return None

    def _link_handle_at(self, x, y):
        if len(self.selection) != 1 or not isinstance(self.selection[0], Link):
            return None
        l = self.selection[0]
        if self.diagram.dtype == "sequence" or l.src == l.dst:
            return None
        r = theme.px(7) / self.scale
        pts = self.diagram.link_points(l)
        for end, (ex, ey) in ((0, pts[0]), (1, pts[-1])):          # the two ends of the line
            if abs(x - ex) <= r and abs(y - ey) <= r:
                return ("end", end)
        for i, b in enumerate(l.bends):
            if abs(x - b[0]) <= r and abs(y - b[1]) <= r:
                return ("bend", i)
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            if abs(x - mx) <= r and abs(y - my) <= r:
                return ("add", i)
        return None

    def on_press(self, ev):
        self.canvas.focus_set()
        self.end_inline(True)
        x, y = self.pos(ev)
        shift = bool(ev.state & 0x1)
        d = self.diagram
        tool = self.tool
        if tool.startswith("s:"):
            self.drag = {"type": "place", "kind": tool[2:], "x0": x, "y0": y, "x1": x, "y1": y,
                         "moved": False}
            return
        if tool.startswith("l:"):
            self._link_press(tool[2:], x, y)
            return

        lh = self._link_handle_at(x, y)
        if lh:
            link = self.selection[0]
            self._drag_id += 1
            if lh[0] == "end":                     # slide this end of the line along its shape
                self.app.touch(("anchor", self._drag_id))
                self.drag = {"type": "anchor", "link": link, "end": lh[1], "moved": True}
                self.redraw()
                return
            self.app.touch(("bend", self._drag_id))
            if lh[0] == "add":
                link.bends.insert(lh[1], [self.snap(x), self.snap(y)])
                lh = ("bend", lh[1])
            self.drag = {"type": "bend", "link": link, "i": lh[1], "moved": True}
            self.redraw()
            return
        sp = self._split_handle_at(x, y)
        if sp and self.selection[0].kind in ("state", "composite"):      # a region divider
            s = self.selection[0]
            self._drag_id += 1
            self.app.touch(("rsplit", self._drag_id))
            s.cuts = s.region_cuts()                           # fix the current positions
            self.drag = {"type": "rsplit", "shape": s, "i": sp, "moved": True}
            return
        if sp:
            s = self.selection[0]
            self._drag_id += 1
            self.app.touch(("split", self._drag_id))
            if any("at" not in op for op in s.operands[1:]):   # fix the current positions
                for i, off in enumerate(model.operand_splits(s)):
                    s.operands[i + 1]["at"] = off / s.h
            self.drag = {"type": "split", "shape": s, "i": sp, "moved": True}
            return
        hn = self._handle_at(x, y)
        if hn:
            s = self.selection[0]
            self.drag = {"type": "resize", "shape": s, "h": hn, "moved": False,
                         "orig": (s.x, s.y, s.w, s.h), "x0": x, "y0": y}
            return
        s = d.shape_at(x, y)
        if s is not None:
            if shift:
                if s in self.selection:
                    self.selection.remove(s)
                else:
                    self.selection.append(s)
                self.select(self.selection)
                self.drag = None
                return
            if s not in self.selection:
                self.select([s])
            if (s.kind in model.BORDER_KINDS and s.host is not None and len(self.selection) == 1
                    and d.get(s.host) is not None):          # a pin slides along its element
                self.drag = {"type": "slide", "shape": s, "moved": False, "x0": x, "y0": y}
                return
            self._start_move(s, x, y)
            self.drag["member"] = model.member_at(s, x, y)      # a row of a class, if on one
            return
        l = d.link_at(x, y)
        if l is not None:
            if shift:
                if l in self.selection:
                    self.selection.remove(l)
                else:
                    self.selection.append(l)
                self.select(self.selection)
            else:
                self.select([l])
            if d.dtype == "sequence" and l.kind != "create":   # a create message follows its lifeline
                self.drag = {"type": "message", "link": l, "moved": False, "x0": x, "y0": y}
            return
        if not shift:
            self.select([])
        self.drag = {"type": "band", "x0": x, "y0": y, "x1": x, "y1": y, "shift": shift,
                     "base": list(self.selection)}

    def _followers(self, s):
        """The shapes that go along when s is moved: what lies inside a container (or a state with
        something in it), and the pins / entry / exit points sitting on s."""
        d = self.diagram
        if SHAPE_KINDS[s.kind].get("container") or s.nested:
            return d.children_of(s)
        return d.attached(s)

    def _start_move(self, pressed, x, y):
        d = self.diagram
        moving = []
        for s in self.shapes_selected():
            moving.append(s)
            for ch in self._followers(s):         # what is inside, pins, entry / exit points
                if ch not in moving:
                    moving.append(ch)
        ids = {s.id for s in moving}
        bends = [(l, [list(b) for b in l.bends]) for l in d.links
                 if l.bends and l.src in ids and l.dst in ids]
        par = d.parent_of(pressed) if pressed.kind not in model.BORDER_KINDS else None
        origin = None if par is None else (par.id, d.region_index(par, pressed.cy))
        self.drag = {"type": "move", "x0": x, "y0": y, "moved": False, "pressed": pressed,
                     "shapes": [(s, s.x, s.y) for s in moving], "bends": bends,
                     "ids": ids, "origin": origin}

    def on_drag(self, ev):
        dr = self.drag
        if not dr:
            if self.pending:
                self.on_motion(ev)
            return
        x, y = self.pos(ev)
        t = dr["type"]
        z = self.scale
        p3, p6 = theme.px(3), theme.px(6)
        if t == "place":
            if not dr["moved"] and math.hypot(x - dr["x0"], y - dr["y0"]) * z < p6:
                return
            dr["moved"] = True
            dr["x1"], dr["y1"] = self.snap(x), self.snap(y)
            self.draw_ov()
        elif t == "band":
            dr["x1"], dr["y1"] = x, y
            self.draw_ov()
        elif t == "move":
            if not dr["moved"]:
                if math.hypot(x - dr["x0"], y - dr["y0"]) * z < p3:
                    return
                dr["moved"] = True
                self._drag_id += 1
                self.app.touch(("drag", self._drag_id))
            self._do_move(dr, x, y, ev)
        elif t == "resize":
            if not dr["moved"]:
                if math.hypot(x - dr["x0"], y - dr["y0"]) * z < p3:
                    return
                dr["moved"] = True
                self._drag_id += 1
                self.app.touch(("resize", self._drag_id))
            self._do_resize(dr, x, y)
        elif t == "message":
            if not dr["moved"]:
                if abs(y - dr["y0"]) * z < p3:
                    return
                dr["moved"] = True
                self._drag_id += 1
                self.app.touch(("msg", self._drag_id))
            dr["link"].y = max(0, self.snap(y))
            self.diagram.cover_message(dr["link"])        # the boxes reach the message
            self.redraw()
        elif t == "bend":
            dr["link"].bends[dr["i"]] = [self.snap(x), self.snap(y)]
            self.redraw()
        elif t == "anchor":
            l = dr["link"]
            if dr["end"] == 0:
                l.src_anchor = self.diagram.get(l.src).to_anchor(x, y)
            else:
                l.dst_anchor = self.diagram.get(l.dst).to_anchor(x, y)
            self.redraw()
        elif t == "slide":
            if not dr["moved"]:
                if math.hypot(x - dr["x0"], y - dr["y0"]) * z < p3:
                    return
                dr["moved"] = True
                self._drag_id += 1
                self.app.touch(("slide", self._drag_id))
            sh = dr["shape"]
            host = self.diagram.host_near(sh.kind, x, y, margin=24) or self.diagram.get(sh.host)
            self.diagram.bind_border(sh, host, x, y)
            self.redraw()
        elif t == "rsplit":
            s, i = dr["shape"], dr["i"]
            cuts, head = s.cuts, s.state_head()
            lo = (cuts[i - 2] if i >= 2 else 0) + model.REGION_MIN
            hi = (cuts[i] if i < len(cuts) else s.h - head) - model.REGION_MIN
            cuts[i - 1] = min(max(self.snap(y) - s.y - head, lo), max(lo, hi))
            self.redraw()
        elif t == "split":
            s, i = dr["shape"], dr["i"]
            ops = s.operands
            gap = min(0.4, 24.0 / max(1.0, s.h))
            lo = (ops[i - 1].get("at", 0) if i > 1 else 0) + gap
            hi = (ops[i + 1].get("at", 1) if i + 1 < len(ops) else 1) - gap
            ops[i]["at"] = min(max((self.snap(y) - s.y) / s.h, lo), max(lo, hi))
            self.redraw()
        elif t == "link":
            if self.pending:
                self.pending["mx"], self.pending["my"] = x, y
                if math.hypot(x - dr["x0"], y - dr["y0"]) * z > p6:
                    dr["moved"] = True
                self._update_hover(x, y)
                self.draw_ov()

    def _do_move(self, dr, x, y, ev):
        dx, dy = x - dr["x0"], y - dr["y0"]
        pressed = dr["pressed"]
        ox, oy = [(sx, sy) for s, sx, sy in dr["shapes"] if s is pressed][0]
        nx, ny = self.snap(ox + dx), self.snap(oy + dy)
        ddx, ddy = nx - ox, ny - oy
        self.guides = []
        if self.guides_on and not (ev.state & ALT_MASK):
            ddx, ddy = self._apply_guides(dr, ddx, ddy)
        lo_x = min(sx for _, sx, _ in dr["shapes"])
        lo_y = min(sy for _, _, sy in dr["shapes"])
        ddx, ddy = max(ddx, -lo_x), max(ddy, -lo_y)
        for s, sx, sy in dr["shapes"]:
            s.x, s.y = sx + ddx, sy + ddy
        for l, orig in dr["bends"]:
            l.bends = [[b[0] + ddx, b[1] + ddy] for b in orig]
        if len(self.selection) == 1 and pressed.kind not in model.BORDER_KINDS:
            info = self._drop_target(pressed.kind, pressed.cx, pressed.cy, dr["ids"])
            if info is not None and info["mode"] == "free":
                info = None                                  # (nothing to say about moving it around)
            elif info is not None and dr["origin"] == (info["holder"].id, info["region"]):
                info = None                                  # (it stays in the one it is in)
            self._set_drop(info, " Let go to drop it there.")
        self.redraw()

    def _drop_moved(self, dr):
        """A shape was dragged and let go: if its centre is over a state / partition ... it goes
        inside it (moved inside, the holder grows only if it must); the things it carries move
        along with it."""
        d = self.diagram
        s = dr["pressed"]
        if len(self.selection) != 1 or s.kind in model.BORDER_KINDS or s not in d.shapes:
            return
        holder = d.holder_at(s.kind, s.cx, s.cy, dr["ids"])
        if holder is None:
            return
        rel = [(ch, ch.x - s.x, ch.y - s.y) for ch, _x, _y in dr["shapes"] if ch is not s]
        d.make_room(holder, s)
        for ch, rx, ry in rel:                    # (what it carries keeps its place on it)
            ch.x, ch.y = s.x + rx, s.y + ry

    def _apply_guides(self, dr, ddx, ddy):
        """Snap the moved group to the edges / centres of other shapes."""
        shapes = dr["shapes"]
        x1 = min(sx for _, sx, _ in shapes) + ddx
        y1 = min(sy for _, _, sy in shapes) + ddy
        x2 = max(sx + s.w for s, sx, _ in shapes) + ddx
        y2 = max(sy + s.h for s, _, sy in shapes) + ddy
        mine_x = [x1, (x1 + x2) / 2, x2]
        mine_y = [y1, (y1 + y2) / 2, y2]
        thr = theme.px(6) / self.scale
        best_x = best_y = None
        for o in self.diagram.shapes:
            if o.id in dr["ids"]:
                continue
            for tx in (o.x, o.x + o.w / 2, o.x + o.w):
                for mx in mine_x:
                    if abs(tx - mx) <= thr and (best_x is None or abs(tx - mx) < abs(best_x[0])):
                        best_x = (tx - mx, tx, o)
            for ty in (o.y, o.y + o.h / 2, o.y + o.h):
                for my in mine_y:
                    if abs(ty - my) <= thr and (best_y is None or abs(ty - my) < abs(best_y[0])):
                        best_y = (ty - my, ty, o)
        if best_x:
            ddx += best_x[0]
            o = best_x[2]
            self.guides.append(("x", best_x[1], min(y1 + (best_y[0] if best_y else 0), o.y) - 10,
                                max(y2 + (best_y[0] if best_y else 0), o.y + o.h) + 10))
        if best_y:
            ddy += best_y[0]
            o = best_y[2]
            self.guides.append(("y", best_y[1], min(x1 + (best_x[0] if best_x else 0), o.x) - 10,
                                max(x2 + (best_x[0] if best_x else 0), o.x + o.w) + 10))
        return ddx, ddy

    def _do_resize(self, dr, x, y):
        s, h = dr["shape"], dr["h"]
        x0, y0, w0, h0 = dr["orig"]
        right, bottom = x0 + w0, y0 + h0
        small = 4 if s.kind in ("fork", "activation") else 24
        mx, my = self.snap(x), self.snap(y)
        nx, ny, nw, nh = x0, y0, w0, h0
        if "e" in h:
            nw = max(small, mx - x0)
        if "w" in h:
            nx = min(mx, right - small)
            nw = right - nx
        if "s" in h:
            nh = max(small, my - y0)
        if "n" in h:
            ny = min(my, bottom - small)
            nh = bottom - ny
        s.x, s.y, s.w, s.h = max(0, nx), max(0, ny), nw, nh
        s.sized_by_hand()                  # smaller than its text? then keep it that way
        self.redraw()
        self.app.geometry_changed(s)

    def on_release(self, ev):
        dr = self.drag
        self.drag = None
        x, y = self.pos(ev)
        self.guides = []
        if not dr:
            return
        t = dr["type"]
        if t == "place":
            self._finish_place(dr)
        elif t == "band":
            self._finish_band(dr)
        elif t == "link":
            if dr.get("moved"):
                self._finish_link(self.diagram.shape_at(x, y), x, y)
            self.redraw()
        elif t in ("move", "resize", "message", "bend", "split", "anchor", "slide", "rsplit"):
            if t == "move" and dr.get("moved"):
                self._drop_moved(dr)
            self.drop = None
            self._drop_msg = None
            if t == "move" and dr.get("moved"):          # a loose pin of an old file: find its element
                for sh, _x, _y in dr["shapes"]:
                    if sh.kind in model.BORDER_KINDS and sh.host is None:
                        host = self.diagram.host_near(sh.kind, sh.cx, sh.cy)
                        if host is not None:
                            self.diagram.bind_border(sh, host, sh.cx, sh.cy)
            if t == "move" and not dr.get("moved") and not (ev.state & 0x1):
                shape, row = dr["pressed"], dr.get("member")
                if row is not None and shape in self.diagram.shapes:
                    self.select_member(shape, row[0], row[1])       # just that row
                    return
                if self.member is not None and self.member[0] is shape:
                    self.select([shape])                            # the header: the whole element
                    return
            self.redraw()
            if dr.get("moved"):
                self.app.edit_finished()

    # ------------------------------------------------------- new shapes
    def _finish_place(self, dr):
        self.drop = None
        self._drop_msg = None
        kind = dr["kind"]
        info = SHAPE_KINDS[kind]
        d = self.diagram
        if info.get("tool"):                   # the Region tool: divide the state that was clicked
            st = d.state_at(dr["x0"], dr["y0"])
            if st is None:
                self.app.set_status("Click on a state to put a region in it.")
                self.draw_ov()
                return
            self.app.touch()
            if not d.add_region(st, dr["y0"]):
                self.app.set_status("There is no room for another region at that line - "
                                    "click somewhere else, or make the state taller.")
                return
            st.fit()
            self.select([st])
            self.app.structure_changed()
            self.app.set_status("Region added to %s (it has %d now). Drag the small squares on its "
                                "right edge to move the dividers." % (st.name or "the state", st.regions))
            if not self.sticky:
                self.app.set_tool("select")
            return
        host = None
        if kind in model.BORDER_HOSTS:         # a pin / entry / exit point sits ON an element
            host = d.host_near(kind, dr["x0"], dr["y0"])
            if host is None:
                self.app.set_status(self.BORDER_HINT[kind])
                self.draw_ov()
                return
        holder = None
        if host is None and not dr["moved"] and kind not in ("activation",):
            holder = d.holder_at(kind, dr["x0"], dr["y0"])   # a click inside a state, partition ...
        life = None
        if kind == "activation":               # a box always sits on a lifeline
            life = next((l for l in d.shapes if l.kind == "lifeline"
                         and l.x <= dr["x0"] <= l.x + l.w), None)
            if life is None:
                self.app.set_status("Place the activation box on a lifeline.")
                self.draw_ov()
                return
        self.app.touch()
        if host is not None:
            shape = d.add_border(kind, host, dr["x0"], dr["y0"])
        elif life is not None:
            if dr["moved"]:
                top, bottom = sorted((self.snap(dr["y0"]), self.snap(dr["y1"])))
            else:
                top = self.snap(dr["y0"] - info["h"] / 2)
                bottom = top + info["h"]
            shape = d.add_box(life, top, bottom)
        elif dr["moved"] and not info.get("fixed"):
            x1, x2 = sorted((dr["x0"], dr["x1"]))
            y1, y2 = sorted((dr["y0"], dr["y1"]))
            x1, x2, y1, y2 = (self.snap(v) for v in (x1, x2, y1, y2))
            shape = d.add_shape(kind, x1, y1, max(20, x2 - x1), max(8, y2 - y1))
        else:
            w, h = info["w"], info["h"]
            shape = d.add_shape(kind, self.snap(dr["x0"] - w / 2), self.snap(dr["y0"] - h / 2))
        if holder is not None:                 # it goes inside: fully, and the holder grows if needed
            d.make_room(holder, shape)
        self.select([shape])
        self.app.structure_changed()
        if not self.sticky:
            self.app.set_tool("select")
        if info.get("named"):
            self.after(30, lambda: self.begin_rename(shape))

    def _finish_band(self, dr):
        x1, x2 = sorted((dr["x0"], dr["x1"]))
        y1, y2 = sorted((dr["y0"], dr["y1"]))
        d = self.diagram
        if (x2 - x1) * self.scale < theme.px(4) and (y2 - y1) * self.scale < theme.px(4):
            self.draw_ov()
            return
        chosen = list(dr["base"]) if dr["shift"] else []
        for s in d.shapes:
            inside = s.x >= x1 and s.y >= y1 and s.x + s.w <= x2 and s.y + s.h <= y2
            touch = not (s.x + s.w < x1 or s.x > x2 or s.y + s.h < y1 or s.y > y2)
            container = SHAPE_KINDS[s.kind].get("container")
            if (inside if container else touch) and s not in chosen:
                chosen.append(s)
        ids = {s.id for s in chosen if isinstance(s, Shape)}
        for l in d.links:
            if l.src in ids and l.dst in ids and l not in chosen:
                chosen.append(l)
        self.select(chosen)

    # ------------------------------------------------------------- links
    def _link_press(self, kind, x, y):
        s = self.diagram.shape_at(x, y)
        if self.pending is not None:
            self._finish_link(s, x, y)
            return
        if s is None:
            self.app.set_status("Click an element to start the %s." % LINK_KINDS[kind]["title"].lower())
            return
        self.pending = {"src": s, "kind": kind, "mx": x, "my": y}
        self.drag = {"type": "link", "x0": x, "y0": y, "moved": False}
        self.app.set_status("Release on the target element, or click it. Esc cancels.")
        self.draw_ov()

    def _update_hover(self, x, y):
        s = self.diagram.shape_at(x, y)
        if s is None:
            self.hover = None
            return
        ok = can_link(self.diagram.dtype, self.pending["kind"], self.pending["src"], s)
        self.hover = (s, ok)

    def _finish_link(self, target, x, y):
        pend = self.pending
        self.pending = None
        self.hover = None
        if pend is None:
            return
        kind, src = pend["kind"], pend["src"]
        d = self.diagram
        if target is None:
            self.app.set_status("No element there - link cancelled.")
            self.draw_ov()
            return
        if not can_link(d.dtype, kind, src, target):
            self.app.set_status("A %s cannot connect these two elements." % LINK_KINDS[kind]["title"].lower())
            self.draw_ov()
            return
        self.app.touch()
        if d.dtype == "sequence":
            link = d.add_message(kind, src, target, self.snap(y))   # boxes and the return message
        else:
            link = d.add_link(kind, src, target, y=self.snap(y))
            d.freeze_link(link)             # the ends stay where they are when elements move
        self.select([link])
        self.app.structure_changed()
        if not self.sticky:
            self.app.set_tool("select")
        else:
            self.app.set_status("Link created. Pick the next source element.")
        if self._message_ops(link):            # a call to a class with operations: pick one
            self.after(30, lambda: link in self.diagram.links and self.begin_rename(link))

    def on_leave(self, _ev):
        self.app.set_cursor_pos(None)
        if (self.drop is not None or self._drop_msg) and not self.drag:   # nothing to highlight now
            self._set_drop(None, "")

    # ---- where a new / dragged shape would go: shown by a highlight ----------------------------
    def _drop_target(self, kind, x, y, exclude=()):
        """What a shape of this kind at (x, y) would go into, or None when it stays free / has
        no such thing: {mode, holder, region, rect, line, mark, msg}."""
        d = self.diagram
        info = SHAPE_KINDS[kind]
        title = info["title"]
        if info.get("tool"):                               # the Region tool
            st = d.state_at(x, y)
            if st is None:
                return {"mode": "none", "msg": "Region: click on a state to divide it."}
            off = d.region_line(st, y)
            return {"mode": "region", "holder": st, "region": None, "rect": None,
                    "line": st.y + st.state_head() + off,
                    "msg": "Region: a dashed line goes into %s here - click to add it." % (st.name or "the state")}
        if kind in model.BORDER_HOSTS:                     # pins, entry / exit points
            host = d.host_near(kind, x, y)
            if host is None:
                return {"mode": "none", "msg": self.BORDER_HINT[kind]}
            side, pos = d.border_spot(host, x, y)
            return {"mode": "border", "holder": host, "region": None, "rect": None,
                    "mark": d.border_center(host, side, pos, 14),
                    "msg": "%s: sits on the %s border of %s - click to place it." % (
                        title, side, host.name or SHAPE_KINDS[host.kind]["title"])}
        if not any(kind in ks for ks in model.HOLDERS.values()):
            return None                                    # (this kind never goes inside anything)
        holder = d.holder_at(kind, x, y, exclude)
        if holder is None:
            return {"mode": "free", "msg": "%s: free (not inside anything). Put the pointer on a "
                    "state / partition to place it inside." % title}
        r = d.region_index(holder, y)
        name = holder.name or SHAPE_KINDS[holder.kind]["title"]
        return {"mode": "inside", "holder": holder, "region": r, "rect": d.body_rect(holder, r),
                "msg": "%s: goes inside %s%s." % (title, name, "" if r is None else ", region %d" % (r + 1))}

    def _set_drop(self, info, verb):
        """Remember the highlight (and say it in the status bar when it changes)."""
        self.drop = info if info and info["mode"] != "free" and info["mode"] != "none" else None
        msg = None if info is None else info["msg"] + (verb if info["mode"] in ("inside", "free") else "")
        if msg != self._drop_msg:
            self._drop_msg = msg
            self.app.set_status(msg or self.app.tool_hint(self.tool, self.sticky))
        self.draw_ov()

    def on_motion(self, ev):
        x, y = self.pos(ev)
        self.app.set_cursor_pos((x, y))
        if self.tool.startswith("s:") and not self.pending:       # a shape is about to be placed
            self._set_drop(self._drop_target(self.tool[2:], x, y), " Click to place it.")
            return
        if self.pending:
            self.pending["mx"], self.pending["my"] = x, y
            self._update_hover(x, y)
            self.draw_ov()
            return
        if self.tool != "select":
            return
        cur = ""
        hn = self._handle_at(x, y)
        if self._split_handle_at(x, y):
            cur = "sb_v_double_arrow"
        elif hn:
            cur = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
                   "e": "sb_h_double_arrow", "w": "sb_h_double_arrow"}.get(hn, "sizing")
        elif self._link_handle_at(x, y):
            cur = "dotbox"
        else:
            s = self.diagram.shape_at(x, y)
            if s is not None and s in self.selection:
                cur = "fleur"
            elif s is not None or self.diagram.link_at(x, y):
                cur = "hand2"
        self._set_cursor(cur)

    def on_double(self, ev):
        # Tk delivers a quick second click at the same spot ONLY as <Double-Button-1>,
        # so with a drawing tool active it must still count as an ordinary press.
        if self.tool != "select":
            self.on_press(ev)
            return
        x, y = self.pos(ev)
        lh = self._link_handle_at(x, y)
        if lh and lh[0] == "end":
            return
        if lh and lh[0] == "bend":
            self.app.touch()
            del self.selection[0].bends[lh[1]]
            self.redraw()
            return
        s = self.diagram.shape_at(x, y)
        if s is not None:
            self.select([s])
            self.begin_rename(s)
            return
        l = self.diagram.link_at(x, y)
        if l is not None:
            self.select([l])
            self.begin_rename(l)

    # ----------------------------------------------------------- renaming
    def _name_spot(self, s):
        x, y, w, h = s.x, s.y, s.w, s.h
        k = s.kind
        if k in CLASS_LIKE:
            head, stereo, _ = class_layout(s)
            return (x + w / 2, y + head - 14, max(90, w - 16))
        if k == "actor":
            return (x + w / 2, y + h - 11, max(90, w))
        if k == "lifeline":
            return (x + w / 2, y + min(36, h) / 2, max(90, w - 10))
        if k == "boundary":
            return (x + w / 2, y + 14, max(110, w / 2))
        if k == "fragment":
            return (x + 30, y + 10, 70)
        if k == "state" and any((s.entry, s.doact, s.exit)):
            return (x + w / 2, y + 16, max(90, w - 16))
        if k == "composite":
            return (x + w / 2, y + 16, max(110, w / 2))
        if k == "partition":
            if w > h:
                return (x + 90, y + 14, 130)
            return (x + w / 2, y + 14, max(110, w / 2))
        if k == "region":
            return (x + 70, y + 11, 120)
        if k in ("pin", "entrypoint", "exitpoint"):
            return (x + w / 2, (y + h + 14) if s.side == "bottom" and s.host is not None else y - 14, 120)
        return (x + w / 2, y + h / 2, max(90, w - 16))

    def begin_rename(self, obj):
        self.end_inline(True)
        if self.diagram is None:
            return
        C = theme.C
        z = self.scale
        if isinstance(obj, Shape):
            if obj.kind in NOTE_KINDS:
                self.app.focus_properties()
                return
            if not SHAPE_KINDS[obj.kind].get("named"):
                return
            cx, cy, w = self._name_spot(obj)
            attr = "name"
        else:
            if obj.kind in ("include", "extend"):
                return
            pts = self.diagram.link_points(obj)
            cx, cy = label_anchor(pts)
            cy -= 11
            w = 130
            attr = "label"
        value = getattr(obj, attr)
        var = tk.StringVar(value=value)
        e = tk.Entry(self.canvas, textvariable=var, justify="center", bd=0, relief="flat",
                     bg=C["entry"], fg=C["text"], insertbackground=C["text"],
                     highlightthickness=2, highlightbackground=C["accent"],
                     highlightcolor=C["accent"], font=theme.font(13 * z, "bold", raw=True))
        win = self.canvas.create_window(cx * z, cy * z, window=e, width=w * z, tags="inline")
        self.inline = {"entry": e, "win": win, "obj": obj, "attr": attr, "var": var, "extra": None}
        e.focus_force()
        e.select_range(0, "end")
        e.icursor("end")
        e.bind("<Return>", lambda ev: self.end_inline(True))
        e.bind("<Escape>", lambda ev: (self.end_inline(False), "break")[1])
        e.bind("<FocusOut>", lambda ev: self.end_inline(True))
        ops = [] if isinstance(obj, Shape) else self._message_ops(obj)
        if ops:                                            # a call: the receiver's operations
            self._op_list(e, var, obj, ops, cx, cy + e.winfo_reqheight() / (2 * z), z)

    def _message_ops(self, link):
        """The operations a call (message) can name: those of the class of the lifeline that
        receives it; [] for anything else."""
        d = self.diagram
        if d.dtype != "sequence" or link.kind not in ("sync", "async", "create"):
            return []
        host = d.host_of(d.get(link.dst))
        return self.app.project.operations_for(host)[0] if host is not None else []

    def _op_list(self, entry, var, link, ops, cx, cy, z):
        """A list of operations under the name box of a message: it narrows down as a name is
        typed, a click (or the arrow keys and Enter) picks one, and any other name can still be typed."""
        C = theme.C
        frame = tk.Frame(self.canvas, bg=C["accent"], bd=0, highlightthickness=0)
        lb = tk.Listbox(frame, activestyle="none", exportselection=False, takefocus=0, bd=0,
                        highlightthickness=0, relief="flat", bg=C["entry"], fg=C["text"],
                        selectbackground=C["accent"], selectforeground=C["accent_fg"],
                        font=theme.font(12 * z, raw=True))
        sb = ttk.Scrollbar(frame, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        win = self.canvas.create_window(cx * z, cy * z, window=frame, anchor="n",
                                        width=300 * z, tags="inline")
        self.inline["extra"] = frame
        st = {"shown": list(ops), "hover": None, "sb": False, "typed": False}

        def refill(*_):
            t = var.get().strip().lower() if st["typed"] else ""      # (all of them to start with)
            st["shown"] = [o for o in ops if not t or t in o["name"].lower()]
            lb.delete(0, "end")
            for o in st["shown"]:
                lb.insert("end", model.op_text(o))
            lb.configure(height=max(1, min(len(st["shown"]), 7)))
            st["hover"] = None
            more = len(st["shown"]) > 7
            if more and not st["sb"]:
                sb.pack(side="right", fill="y")
            elif not more and st["sb"]:
                sb.pack_forget()
            st["sb"] = more
            self.canvas.itemconfigure(win, state="normal" if st["shown"] else "hidden")

        def pick(i):
            if 0 <= i < len(st["shown"]):
                self.app.pick_method(link, st["shown"][i])
                self.end_inline(False)
                self.app.edit_finished()
                self.select(self.selection)               # the Properties panel shows the new name

        def move(step):
            cur = lb.curselection()
            i = (cur[0] + step) if cur else (0 if step > 0 else len(st["shown"]) - 1)
            if st["shown"]:
                i = max(0, min(len(st["shown"]) - 1, i))
                lb.selection_clear(0, "end")
                lb.selection_set(i)
                lb.see(i)
            return "break"

        def enter(_e):
            cur = lb.curselection()
            if cur:
                pick(cur[0])
            else:
                self.end_inline(True)
            return "break"

        def hover(e):                                       # only colours the row, selects nothing
            i = lb.nearest(e.y)
            if st["hover"] is not None and st["hover"] < lb.size():
                lb.itemconfigure(st["hover"], background=C["entry"])
            if 0 <= i < lb.size():
                lb.itemconfigure(i, background=C["hover"])
                st["hover"] = i

        lb.bind("<Button-1>", lambda e: (pick(lb.nearest(e.y)), "break")[1])    # (no focus change)
        lb.bind("<Motion>", hover)
        entry.bind("<Down>", lambda e: move(1))
        entry.bind("<Up>", lambda e: move(-1))
        entry.bind("<Return>", enter)
        var.trace_add("write", lambda *_: (st.update(typed=True), refill()))
        refill()

    def end_inline(self, commit):
        inl = self.inline
        if not inl:
            return
        self.inline = None
        try:
            value = inl["var"].get()
        except tk.TclError:
            value = None
        self.canvas.delete("inline")
        for w in (inl["entry"], inl.get("extra")):
            try:
                if w is not None:
                    w.destroy()
            except tk.TclError:
                pass
        if commit and value is not None and value != getattr(inl["obj"], inl["attr"]):
            self.app.set_attr(inl["obj"], inl["attr"], value)
            self.app.edit_finished()
        self.canvas.focus_set()

    def rename_selected(self):
        if len(self.selection) == 1:
            self.begin_rename(self.selection[0])

    # ------------------------------------------------------------ editing
    def delete_selected(self):
        if not self.selection or self.inline:
            return
        if self.member is not None and len(self.selection) == 1 and self.member[0] is self.selection[0]:
            _, key, index = self.member               # a row is selected: delete only that row
            if self.app.props.remove_member(key, index):
                self.redraw()
                return
        self.app.touch()
        d = self.diagram
        for o in list(self.selection):
            if isinstance(o, Shape):
                if o in d.shapes:
                    d.remove_shape(o)
            elif o in d.links:
                d.remove_link(o)
        self.selection = []
        self.redraw()
        self.app.selection_changed()
        self.app.structure_changed()

    def nudge(self, dx, dy, big):
        shapes = self.shapes_selected()
        if not shapes or self.inline:
            return
        step = 10 if big else 1
        self.app.touch("nudge")
        for s in shapes:
            host = self.diagram.get(s.host) if s.kind in model.BORDER_KINDS else None
            if host is not None:               # a pin slides along its element
                if s.side in ("left", "right"):
                    s.pos += dy * step / max(1.0, host.h)
                else:
                    s.pos += dx * step / max(1.0, host.w)
                s.pos = min(max(s.pos, 0.0), 1.0)
                continue
            s.x = max(0, s.x + dx * step)
            s.y = max(0, s.y + dy * step)
        self.redraw()
        self.app.geometry_changed(shapes[0])

    def copy(self):
        shapes = self.shapes_selected()
        ids = {s.id for s in shapes}
        shapes = [s for s in shapes                      # (a pin without its element makes no sense)
                  if not (s.kind in model.BORDER_KINDS and s.host is not None and s.host not in ids)]
        shapes += [b for sh in list(shapes) for b in self.diagram.attached(sh) if b not in shapes]
        if not shapes:
            return False
        ids = {s.id for s in shapes}
        links = [l for l in self.diagram.links if l.src in ids and l.dst in ids]
        self.app.clipboard = {"shapes": [s.to_dict() for s in shapes],
                              "links": [l.to_dict() for l in links],
                              "dtype": self.diagram.dtype, "n": 0}
        return True

    def cut(self):
        if self.copy():
            self.delete_selected()

    def paste(self):
        clip = self.app.clipboard
        if not clip:
            return
        d = self.diagram
        allowed = model.DIAGRAM_TYPES[d.dtype]["shapes"] + model.COMMON_SHAPES
        if any(sd["kind"] not in allowed for sd in clip["shapes"]):
            self.app.set_status("These elements do not belong in a %s." % model.DIAGRAM_TYPES[d.dtype]["title"].lower())
            return
        self.app.touch()
        clip["n"] += 1
        off = 30 * clip["n"]
        idmap, new = {}, []
        for sd in clip["shapes"]:
            nd = copy.deepcopy(sd)
            nd["id"] = d.next_id
            d.next_id += 1
            idmap[sd["id"]] = nd["id"]
            nd["x"], nd["y"] = sd["x"] + off, sd["y"] + off
            s = Shape.from_dict(nd)
            d.shapes.append(s)
            new.append(s)
        for s in new:
            if s.kind == "activation" or s.kind in model.BORDER_KINDS:
                s.host = idmap.get(s.host)           # its lifeline / element is the pasted copy
        lmap = {}
        for ld in clip["links"]:
            nd = copy.deepcopy(ld)
            nd["id"] = d.next_id
            lmap[ld["id"]] = nd["id"]
            d.next_id += 1
            nd["src"], nd["dst"] = idmap[ld["src"]], idmap[ld["dst"]]
            nd["bends"] = [[b[0] + off, b[1] + off] for b in ld["bends"]]
            nd["y"] = ld["y"] + off
            l = Link.from_dict(nd)
            d.links.append(l)
            new.append(l)
        for l in new:
            if isinstance(l, Link) and l.reply:
                l.reply = lmap.get(l.reply)          # a call keeps its own return message
        self.select(new)
        self.app.structure_changed()

    def duplicate(self):
        if self.copy():
            self.paste()

    def z_order(self, front):
        shapes = self.shapes_selected()
        if not shapes:
            return
        self.app.touch()
        d = self.diagram
        for s in shapes:
            d.shapes.remove(s)
        d.shapes = (d.shapes + shapes) if front else (shapes + d.shapes)
        self.redraw()

    BORDER_HINT = {"pin": "Place the pin on an action: click on the action (or on its border).",
                   "entrypoint": "Place the entry point on a state: click on the state (or on its border).",
                   "exitpoint": "Place the exit point on a state: click on the state (or on its border)."}
    ALIGN_HINT = "Align needs two or more elements selected (links do not count) - Shift+click them, or drag a box around them."
    SPACE_HINT = "Spacing needs three or more elements selected."

    def align(self, mode):
        """Align the selected elements, or space them evenly. Returns True if anything was done.
        A container takes its contents along, and pins / entry / exit points stay on their
        element, exactly as when dragging."""
        shapes = [s for s in self.shapes_selected()      # (pins stay on their element)
                  if not (s.kind in model.BORDER_KINDS and s.host is not None)]
        if len(shapes) < 2:
            self.app.set_status(self.ALIGN_HINT)
            return False
        if mode in ("hdist", "vdist") and len(shapes) < 3:
            self.app.set_status(self.SPACE_HINT)
            return False
        target = {}
        if mode == "left":
            v = min(s.x for s in shapes)
            target = {s: (v, s.y) for s in shapes}
        elif mode == "right":
            v = max(s.x + s.w for s in shapes)
            target = {s: (v - s.w, s.y) for s in shapes}
        elif mode == "hcenter":
            v = (min(s.x for s in shapes) + max(s.x + s.w for s in shapes)) / 2
            target = {s: (v - s.w / 2, s.y) for s in shapes}
        elif mode == "top":
            v = min(s.y for s in shapes)
            target = {s: (s.x, v) for s in shapes}
        elif mode == "bottom":
            v = max(s.y + s.h for s in shapes)
            target = {s: (s.x, v - s.h) for s in shapes}
        elif mode == "vcenter":
            v = (min(s.y for s in shapes) + max(s.y + s.h for s in shapes)) / 2
            target = {s: (s.x, v - s.h / 2) for s in shapes}
        elif mode in ("hdist", "vdist"):
            horiz = mode == "hdist"
            order = sorted(shapes, key=lambda s: s.x if horiz else s.y)
            first, last = order[0], order[-1]
            total = (last.x + last.w - first.x) if horiz else (last.y + last.h - first.y)
            sizes = sum((s.w if horiz else s.h) for s in order)
            gap = (total - sizes) / (len(order) - 1)
            pos = first.x if horiz else first.y
            for s in order:
                target[s] = (pos, s.y) if horiz else (s.x, pos)
                pos += (s.w if horiz else s.h) + gap
        d = self.diagram
        picked = set(shapes)
        groups = []                       # (leader, [leader + followers], dx, dy)
        for s in shapes:
            group = [s]
            group += [k for k in self._followers(s) if k not in picked and k not in group]
            dx, dy = target[s][0] - s.x, target[s][1] - s.y
            dx = max(dx, -min(m.x for m in group))          # never off the left / top edge
            dy = max(dy, -min(m.y for m in group))
            groups.append((group, dx, dy))
        if all(abs(dx) < 1e-6 and abs(dy) < 1e-6 for _, dx, dy in groups):
            self.app.set_status("Already aligned.")
            return False
        self.app.touch()
        for group, dx, dy in groups:
            ids = {m.id for m in group}
            for m in group:
                m.x += dx
                m.y += dy
            for l in d.links:
                if l.bends and l.src in ids and l.dst in ids:
                    l.bends = [[bx + dx, by + dy] for bx, by in l.bends]
        self.redraw()
        self.app.edit_finished()
        return True

    # -------------------------------------------------------- context menu
    def on_context(self, ev):
        x, y = self.pos(ev)
        self.canvas.focus_set()
        s = self.diagram.shape_at(x, y)
        l = None if s else self.diagram.link_at(x, y)
        obj = s or l
        if obj is not None and obj not in self.selection:
            self.select([obj])
        m = self.menu
        m.delete(0, "end")
        has_sel = bool(self.selection)
        if has_sel:
            m.add_command(label="Rename", accelerator="F2", command=self.rename_selected)
            m.add_separator()
            m.add_command(label="Cut", accelerator="Ctrl+X", command=self.cut)
            m.add_command(label="Copy", accelerator="Ctrl+C", command=self.copy)
        if self.app.clipboard:
            m.add_command(label="Paste", accelerator="Ctrl+V", command=self.paste)
        if has_sel:
            m.add_command(label="Duplicate", accelerator="Ctrl+D", command=self.duplicate)
            m.add_command(label="Delete", accelerator="Del", command=self.delete_selected)
            if self.shapes_selected():
                m.add_separator()
                m.add_command(label="Bring to front", command=lambda: self.z_order(True))
                m.add_command(label="Send to back", command=lambda: self.z_order(False))
            if len(self.selection) == 1 and isinstance(self.selection[0], Link) and self.selection[0].bends:
                m.add_command(label="Straighten line", command=lambda: self.app.clear_bends(self.selection[0]))
            m.add_separator()
        m.add_command(label="Select all", accelerator="Ctrl+A", command=self.select_all)
        m.add_command(label="Fit to window", command=self.zoom_fit)
        m.tk_popup(ev.x_root, ev.y_root)
