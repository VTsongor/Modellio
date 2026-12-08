"""UML Studio - a diagram editor for class, use case, sequence, activity and
state machine diagrams.

Run with:  python main.py      (Windows: python main.py or py main.py)
"""
import json
import os
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

import codegen
import icons
import importer
import model
import pngexport
import render
import theme
from canvas_view import CanvasView
from dialogs import new_project_dialog
from model import (COMMON_LINKS, COMMON_SHAPES, DIAGRAM_TYPES, LINK_KINDS, PRIMITIVES,
                   SHAPE_KINDS, Diagram, Project, shape_groups)
from panels import Explorer, Palette, TabBar
from props import PropertiesPanel
from widgets import IconButton, Tooltip

APP_NAME = "UML Studio"
HINT_SELECT = ("Click to select, drag to move, drag on empty space to select several. "
               "Double-click renames. Ctrl + wheel zooms.")


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        theme.init_fonts(root)              # also detects the display scaling (theme.SCALE)
        px = theme.px
        w = min(px(1440), root.winfo_screenwidth() - 80)
        h = min(px(880), root.winfo_screenheight() - 100)
        root.geometry("%dx%d+%d+%d" % (w, h, (root.winfo_screenwidth() - w) // 2, 30))
        root.minsize(min(px(980), w), min(px(600), h))
        theme.set_theme("dark")                # dark is the default, View > Switch theme toggles
        theme.apply_style(root)
        self._metrics()

        self.project = None                 # nothing is open until a project is created or opened
        self.current = None
        self.open_tabs = []
        self.path = None
        self.dirty = False
        self.clipboard = None
        self.section_state = {}
        self.undo_stack, self.redo_stack = [], []
        self._last_tag, self._last_touch = None, 0.0
        self._tree_job = None
        self.sizes = (px(250), px(310))
        self.btn = {}
        self.view = None
        self.status = tk.StringVar(value="")
        self.zoom_text = tk.StringVar(value="")
        self.pos_text = tk.StringVar(value="")
        self.sel_text = tk.StringVar(value="")
        self._mi = []                       # menu entries that only work while a project is open

        self.build_menu()
        self.build_ui()                     # ends with update_workspace(): empty, no project yet
        self.bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _metrics(self):
        # text is measured in diagram units (the 13 px font), independent of the display scale
        self._f = tkfont.Font(root=self.root, font=theme.font(render.NORMAL, raw=True))
        self._fb = tkfont.Font(root=self.root, font=theme.font(render.NORMAL, "bold", raw=True))
        model.LINE_H = self._f.metrics("linespace") + 3
        cache = {}

        def measure(text, bold=False):
            # Tk's font.measure is slow (~1 ms), and every redraw re-fits every shape
            key = (text, bold)
            w = cache.get(key)
            if w is None:
                if len(cache) > 20000:
                    cache.clear()
                w = cache[key] = (self._fb if bold else self._f).measure(text)
            return w

        model.MEASURE = measure

    # ------------------------------------------------------------ layout
    def build_ui(self):
        c = theme.C
        for w in self.root.winfo_children():
            if not isinstance(w, tk.Menu):
                w.destroy()
        self.btn = {}
        self.build_toolbar()
        self.build_statusbar()
        px = theme.px
        main = tk.PanedWindow(self.root, orient="horizontal", sashwidth=px(7), bd=0,
                              sashrelief="flat", bg=c["app"], opaqueresize=True)
        main.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self.main = main
        left = tk.PanedWindow(main, orient="vertical", sashwidth=px(7), bd=0, sashrelief="flat",
                              bg=c["app"], opaqueresize=True)
        self.left = left
        self.explorer = Explorer(left, self)
        self.palette = Palette(left, self)
        left.add(self.explorer, minsize=px(110), height=px(300), stretch="always")
        left.add(self.palette, minsize=px(110), stretch="always")
        center = tk.Frame(main, bg=c["panel"], highlightthickness=1,
                          highlightbackground=c["border"], highlightcolor=c["border"])
        self.tabbar = TabBar(center, self)
        self.tabbar.pack(fill="x")
        self.view = CanvasView(center, self)
        self.view.pack(fill="both", expand=True)
        self.view.show_grid = getattr(self, "_grid_on", True)
        self.view.snap_on = getattr(self, "_snap_on", True)
        # what the work area shows while no project is open: it covers the tab bar and the canvas
        self.empty = tk.Frame(center, bg=c["canvas"])
        tk.Label(self.empty, text="No project open", bg=c["canvas"], fg=c["muted"],
                 font=theme.font(16, "bold")).place(relx=0.5, rely=0.45, anchor="s")
        tk.Label(self.empty, text="File > New project (Ctrl+N)   or   File > Open... (Ctrl+O)",
                 bg=c["canvas"], fg=c["muted"]).place(relx=0.5, rely=0.45, anchor="n", y=8)
        self.props = PropertiesPanel(main, self)
        main.add(left, minsize=px(170), width=self.sizes[0], stretch="never")
        main.add(center, minsize=px(320), stretch="always")
        main.add(self.props, minsize=px(230), width=self.sizes[1], stretch="never")
        self.btn["grid"].set_active(self.view.show_grid)
        self.btn["snap"].set_active(self.view.snap_on)
        self.btn["fit"].set_active(self.project is not None and self.project.fit_text)
        if not self.v_expl.get():            # keep panels hidden through a theme switch
            main.forget(left)
        if not self.v_props.get():
            main.forget(self.props)
        self.update_workspace()

    def update_workspace(self):
        """Show the empty work area while no project is open; switch every menu entry and
        toolbar button that needs a project on or off to match."""
        if self.project is None:
            self.empty.place(x=0, y=0, relwidth=1, relheight=1)
            self.empty.lift()
        else:
            self.empty.place_forget()
        self.update_enabled()
        self.update_title()

    def update_enabled(self):
        on = self.project is not None
        for menu, i in self._mi:
            menu.entryconfig(i, state="normal" if on else "disabled")
        for k in ("save", "zoom_out", "zoom_in", "zoom_fit", "grid", "snap", "fit", "export"):
            if k in self.btn:
                self.btn[k].set_enabled(on)
        n = len(self.view.selection) if on and self.view else 0
        for k in ("cut", "copy", "delete"):
            if k in self.btn:
                self.btn[k].set_enabled(n > 0)
        if "paste" in self.btn:
            self.btn["paste"].set_enabled(on and bool(self.clipboard))
        self.update_buttons()

    def build_toolbar(self):
        c = theme.C
        bar = tk.Frame(self.root, bg=c["panel"])
        bar.pack(side="top", fill="x")
        tk.Frame(self.root, height=1, bg=c["border"]).pack(side="top", fill="x")
        inner = tk.Frame(bar, bg=c["panel"])
        inner.pack(side="left", padx=8, pady=3)

        def btn(icon, cmd, tip, key=None):
            b = IconButton(inner, icon, cmd, tip)
            b.pack(side="left", padx=1)
            if key:
                self.btn[key] = b
            return b

        def sep():
            tk.Frame(inner, width=1, bg=c["border"]).pack(side="left", fill="y", padx=8, pady=5)

        btn("new", self.new_project, "New project (Ctrl+N)")
        btn("open", self.open_project, "Open project (Ctrl+O)")
        btn("save", self.save, "Save (Ctrl+S)", "save")
        sep()
        btn("undo", self.undo, "Undo (Ctrl+Z)", "undo")
        btn("redo", self.redo, "Redo (Ctrl+Y)", "redo")
        sep()
        btn("cut", lambda: self.view.cut(), "Cut (Ctrl+X)", "cut")
        btn("copy", lambda: self.view.copy(), "Copy (Ctrl+C)", "copy")
        btn("paste", lambda: self.view.paste(), "Paste (Ctrl+V)", "paste")
        btn("delete", lambda: self.view.delete_selected(), "Delete (Del)", "delete")
        sep()
        btn("zoom_out", lambda: self.view.set_zoom(self.view.zoom / 1.2), "Zoom out (Ctrl+-)",
            "zoom_out")
        z = tk.Label(inner, textvariable=self.zoom_text, width=5, bg=c["panel"], fg=c["text"],
                     cursor="hand2")
        z.pack(side="left")
        z.bind("<Button-1>", lambda e: self.project is not None and self.view.set_zoom(1.0))
        Tooltip(z, "Reset zoom to 100% (Ctrl+0)")
        btn("zoom_in", lambda: self.view.set_zoom(self.view.zoom * 1.2), "Zoom in (Ctrl++)",
            "zoom_in")
        btn("zoom_fit", lambda: self.view.zoom_fit(), "Fit diagram to window (Ctrl+9)", "zoom_fit")
        sep()
        btn("grid", self.toggle_grid, "Show grid", "grid")
        btn("snap", self.toggle_snap, "Snap to grid", "snap")
        sep()
        btn("fit", self.toggle_fit, "Fit elements to their text. Off: an element can be made "
            "smaller than its text (the rest is cut off)", "fit")
        sep()
        btn("export", self.export_svg, "Export diagram as SVG", "export")
        t = IconButton(bar, "theme", self.toggle_theme, "Switch light / dark theme")
        t.pack(side="right", padx=10)

    def build_statusbar(self):
        c = theme.C
        bar = tk.Frame(self.root, bg=c["panel"])
        bar.pack(side="bottom", fill="x")
        tk.Frame(self.root, height=1, bg=c["border"]).pack(side="bottom", fill="x")
        tk.Label(bar, textvariable=self.status, bg=c["panel"], fg=c["muted"], anchor="w",
                 padx=12, pady=4).pack(side="left", fill="x", expand=True)
        for var, wd in ((self.sel_text, 22), (self.pos_text, 14), (self.zoom_text, 6)):
            tk.Label(bar, textvariable=var, bg=c["panel"], fg=c["muted"], width=wd,
                     anchor="e", padx=6).pack(side="right")

    # -------------------------------------------------------------- menus
    def build_menu(self):
        self._mi = []

        def add(target, kind="command", needs=True, **kw):
            """Add an entry to the menu 'target'. needs=True: it is greyed out while no
            project is open."""
            getattr(target, "add_" + kind)(**kw)
            if needs:
                self._mi.append((target, target.index("end")))

        m = tk.Menu(self.root)
        f = tk.Menu(m, tearoff=0)
        add(f, label="New project...", accelerator="Ctrl+N", command=self.new_project, needs=False)
        add(f, label="Open...", accelerator="Ctrl+O", command=self.open_project, needs=False)
        add(f, label="Save", accelerator="Ctrl+S", command=self.save)
        add(f, label="Save as...", accelerator="Ctrl+Shift+S", command=self.save_as)
        f.add_separator()
        add(f, label="Import C# code (class diagram)...", command=self.import_cs)
        f.add_separator()
        add(f, label="Export diagram as PNG...", command=self.export_png)
        add(f, label="Export diagram as SVG...", command=self.export_svg)
        add(f, label="Export C# code (class diagrams)...", command=self.export_cs)
        f.add_separator()
        add(f, label="Exit", command=self.on_close, needs=False)
        m.add_cascade(label="File", menu=f)

        e = tk.Menu(m, tearoff=0)
        e.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        e.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        e.add_separator()
        e.add_command(label="Cut", accelerator="Ctrl+X", command=lambda: self.view.cut())
        e.add_command(label="Copy", accelerator="Ctrl+C", command=lambda: self.view.copy())
        e.add_command(label="Paste", accelerator="Ctrl+V", command=lambda: self.view.paste())
        e.add_command(label="Duplicate", accelerator="Ctrl+D", command=lambda: self.view.duplicate())
        e.add_command(label="Delete", accelerator="Del", command=lambda: self.view.delete_selected())
        e.add_separator()
        e.add_command(label="Select all", accelerator="Ctrl+A", command=lambda: self.view.select_all())
        e.add_command(label="Rename", accelerator="F2", command=lambda: self.view.rename_selected())
        add(m, "cascade", label="Edit", menu=e)

        v = tk.Menu(m, tearoff=0)
        add(v, label="Zoom in", accelerator="Ctrl++", command=lambda: self.view.set_zoom(self.view.zoom * 1.2))
        add(v, label="Zoom out", accelerator="Ctrl+-", command=lambda: self.view.set_zoom(self.view.zoom / 1.2))
        add(v, label="Actual size", accelerator="Ctrl+0", command=lambda: self.view.set_zoom(1.0))
        add(v, label="Fit to window", accelerator="Ctrl+9", command=lambda: self.view.zoom_fit())
        v.add_separator()
        self.v_grid = tk.BooleanVar(value=True)
        self.v_snap = tk.BooleanVar(value=True)
        self.v_guides = tk.BooleanVar(value=True)
        add(v, "checkbutton", label="Show grid", variable=self.v_grid, command=self.toggle_grid_menu)
        add(v, "checkbutton", label="Snap to grid", variable=self.v_snap, command=self.toggle_snap_menu)
        add(v, "checkbutton", label="Smart alignment guides", variable=self.v_guides,
            command=lambda: setattr(self.view, "guides_on", self.v_guides.get()))
        self.v_fit = tk.BooleanVar(value=False)
        add(v, "checkbutton", label="Fit elements to their text", variable=self.v_fit,
            command=self.toggle_fit_menu)
        v.add_separator()
        self.v_expl = tk.BooleanVar(value=True)
        self.v_props = tk.BooleanVar(value=True)
        v.add_checkbutton(label="Model explorer and palette", variable=self.v_expl,
                          command=lambda: self.toggle_panel("left"))
        v.add_checkbutton(label="Properties panel", variable=self.v_props,
                          command=lambda: self.toggle_panel("props"))
        v.add_separator()
        v.add_command(label="Switch light / dark theme", command=self.toggle_theme)
        m.add_cascade(label="View", menu=v)

        self.insert_menu = tk.Menu(m, tearoff=0)
        add(m, "cascade", label="Insert", menu=self.insert_menu)

        d = tk.Menu(m, tearoff=0)
        for dtype, info in DIAGRAM_TYPES.items():
            d.add_command(label="New " + info["title"].lower(),
                          command=lambda t=dtype: self.new_diagram(t))
        d.add_separator()
        d.add_command(label="Rename diagram...", command=lambda: self.rename_diagram(self.current))
        d.add_command(label="Duplicate diagram", command=lambda: self.duplicate_diagram(self.current))
        d.add_command(label="Delete diagram", command=lambda: self.delete_diagram(self.current))
        d.add_separator()
        d.add_command(label="Data types...", command=self.edit_types)
        d.add_command(label="Rename project...", command=self.rename_project)
        add(m, "cascade", label="Diagram", menu=d)

        h = tk.Menu(m, tearoff=0)
        h.add_command(label="Keyboard shortcuts", command=self.show_shortcuts)
        h.add_command(label="About", command=lambda: messagebox.showinfo(
            APP_NAME, "%s\nClass, use case, sequence, activity and state machine diagrams." % APP_NAME))
        m.add_cascade(label="Help", menu=h)
        self.root.config(menu=m)

    def rebuild_insert_menu(self):
        m = self.insert_menu
        m.delete(0, "end")
        if self.current is None:
            return
        info = DIAGRAM_TYPES[self.current.dtype]
        groups = shape_groups(self.current.dtype)
        for title, kinds in groups:
            target = m
            if len(groups) > 1:               # long lists become drop-down groups
                target = tk.Menu(m, tearoff=0)
                m.add_cascade(label=title, menu=target)
            for k in kinds:
                target.add_command(label=SHAPE_KINDS[k]["title"],
                                   command=lambda t="s:" + k: self.set_tool(t))
        for k in COMMON_SHAPES:
            m.add_command(label=SHAPE_KINDS[k]["title"], command=lambda t="s:" + k: self.set_tool(t))
        m.add_separator()
        for k in info["links"] + COMMON_LINKS:
            m.add_command(label=LINK_KINDS[k]["title"], command=lambda t="l:" + k: self.set_tool(t))

    def bind_keys(self):
        r = self.root

        def guard(fn):
            def h(e):
                w = r.focus_get()
                if isinstance(w, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, ttk.Spinbox)):
                    return None
                if self.project is not None:
                    fn()
                return "break"
            return h

        def always(fn, needs_project=True):
            def h(e):
                if self.project is not None or not needs_project:
                    fn()
                return "break"
            return h

        for keys, fn in ((("<Control-z>", "<Control-Z>"), self.undo),
                         (("<Control-y>", "<Control-Y>", "<Control-Shift-Z>", "<Control-Shift-z>"), self.redo),
                         (("<Control-c>",), lambda: self.view.copy()),
                         (("<Control-x>",), lambda: self.view.cut()),
                         (("<Control-v>",), lambda: self.view.paste()),
                         (("<Control-d>",), lambda: self.view.duplicate()),
                         (("<Control-a>",), lambda: self.view.select_all())):
            for k in keys:
                r.bind(k, guard(fn))
        for keys in (("<Control-o>",), ("<Control-n>",)):          # work without a project
            fn = self.open_project if keys[0] == "<Control-o>" else self.new_project
            r.bind(keys[0], always(fn, needs_project=False))
        for keys, fn in ((("<Control-s>",), self.save), (("<Control-Shift-S>",), self.save_as),
                         (("<Control-0>",), lambda: self.view.set_zoom(1.0)),
                         (("<Control-9>",), lambda: self.view.zoom_fit()),
                         (("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"),
                          lambda: self.view.set_zoom(self.view.zoom * 1.2)),
                         (("<Control-minus>", "<Control-KP_Subtract>"),
                          lambda: self.view.set_zoom(self.view.zoom / 1.2))):
            for k in keys:
                r.bind(k, always(fn))

    def show_shortcuts(self):
        rows = [("Ctrl+N / O / S", "New / open / save project"), ("Ctrl+Z / Ctrl+Y", "Undo / redo"),
                ("Ctrl+C / X / V", "Copy / cut / paste"), ("Ctrl+D", "Duplicate"),
                ("Delete", "Delete selection"), ("Ctrl+A", "Select all"),
                ("F2 or double-click", "Rename"), ("Arrow keys", "Nudge (Shift = 10 px)"),
                ("Shift+click", "Add to selection"), ("Alt+drag", "Move without alignment guides"),
                ("Ctrl + mouse wheel", "Zoom"), ("Middle mouse drag", "Pan"),
                ("Esc", "Cancel tool / clear selection"), ("Ctrl+0 / Ctrl+9", "100% / fit to window")]
        top = tk.Toplevel(self.root)
        top.title("Keyboard shortcuts")
        top.configure(bg=theme.C["panel"], padx=20, pady=16)
        top.transient(self.root)
        for i, (k, v) in enumerate(rows):
            tk.Label(top, text=k, bg=theme.C["panel"], fg=theme.C["text"], font=theme.font(13, "bold"),
                     anchor="w").grid(row=i, column=0, sticky="w", padx=(0, 24), pady=2)
            tk.Label(top, text=v, bg=theme.C["panel"], fg=theme.C["muted"], anchor="w").grid(
                row=i, column=1, sticky="w", pady=2)

    # ------------------------------------------------------------ history
    def snapshot(self):
        p = self.project
        sel = [o.id for o in (self.view.selection if self.view else [])]
        cur = p.diagrams.index(self.current) if self.current in p.diagrams else 0
        tabs = [p.diagrams.index(d) for d in self.open_tabs if d in p.diagrams]
        return (json.dumps(p.to_dict()), cur, tabs, sel, [d.zoom for d in p.diagrams])

    def touch(self, tag=None):
        """Call BEFORE changing the model: remembers the state for undo."""
        now = time.monotonic()
        self.dirty = True
        if tag is not None and tag == self._last_tag and now - self._last_touch < 1.5:
            self._last_touch = now
            return
        self.undo_stack.append(self.snapshot())
        del self.undo_stack[:-80]
        self.redo_stack.clear()
        self._last_tag, self._last_touch = tag, now
        self.update_title()
        self.update_buttons()

    def restore(self, snap):
        data, cur, tabs, sel, zooms = snap
        self.view.end_inline(False)
        x0, y0 = self.view.canvas.xview()[0], self.view.canvas.yview()[0]
        self.project = Project.from_dict(json.loads(data))
        self.sync_fit()
        for d, z in zip(self.project.diagrams, zooms):
            d.zoom = z
        self.current = self.project.diagrams[min(cur, len(self.project.diagrams) - 1)]
        self.open_tabs = [self.project.diagrams[i] for i in tabs if i < len(self.project.diagrams)] or [self.current]
        if self.current not in self.open_tabs:
            self.open_tabs.append(self.current)
        self.view.set_diagram(self.current)
        self.view.canvas.xview_moveto(x0)
        self.view.canvas.yview_moveto(y0)
        ids = set(sel)
        d = self.current
        self.view.select([o for o in d.shapes + d.links if o.id in ids])
        self.tabbar.rebuild()
        self.explorer.refresh()
        self.rebuild_insert_menu()
        self.palette.rebuild(self.current.dtype)
        self.zoom_changed(self.view.zoom)
        self.dirty = True
        self.update_title()
        self.update_buttons()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self.snapshot())
        self._last_tag = None
        self.restore(self.undo_stack.pop())
        self.set_status("Undo")

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self.snapshot())
        self._last_tag = None
        self.restore(self.redo_stack.pop())
        self.set_status("Redo")

    def update_buttons(self):
        if "undo" in self.btn:
            self.btn["undo"].set_enabled(bool(self.undo_stack))
            self.btn["redo"].set_enabled(bool(self.redo_stack))

    # ------------------------------------------------------ callbacks (view)
    def set_status(self, text):
        self.status.set(text)

    def set_cursor_pos(self, pos):
        self.pos_text.set("" if pos is None else "x %d   y %d" % pos)

    def zoom_changed(self, z):
        self.zoom_text.set("" if self.project is None else "%d%%" % round(z * 100))

    def tool_hint(self, tool, sticky=False):
        """What the status line says while this tool is active."""
        stop = " (Esc to stop)" if sticky else ""
        if tool.startswith("s:") and SHAPE_KINDS[tool[2:]].get("tool"):
            return ("Region: click on a state - a dashed line is drawn there and the state "
                    "gets one more region.%s" % stop)
        if tool.startswith("s:"):
            return "%s: click on the canvas, or drag to draw it at the size you want.%s" % (
                SHAPE_KINDS[tool[2:]]["title"], stop)
        if tool.startswith("l:"):
            return "%s: click the source element, then the target (or drag between them)." % (
                LINK_KINDS[tool[2:]]["title"])
        return HINT_SELECT

    def set_tool(self, tool, sticky=False):
        self.view.set_tool(tool, sticky)
        self.palette.highlight(tool)
        self.set_status(self.tool_hint(tool, sticky))
        self.view.canvas.focus_set()

    def selection_changed(self):
        sel = self.view.selection
        self.props.show()
        self.explorer.sync()
        n = len(sel)
        self.sel_text.set("" if n == 0 else "%d selected" % n)
        for k in ("cut", "copy", "delete"):
            if k in self.btn:
                self.btn[k].set_enabled(n > 0)
        if "paste" in self.btn:
            self.btn["paste"].set_enabled(bool(self.clipboard))

    def structure_changed(self):
        self.update_title()
        self.update_buttons()
        self.schedule_tree()
        if "paste" in self.btn:
            self.btn["paste"].set_enabled(bool(self.clipboard))

    def content_changed(self):
        self.view.redraw()
        self.update_title()
        self.schedule_tree()

    def edit_finished(self):
        self.update_title()
        self.schedule_tree()

    def schedule_tree(self):
        if self._tree_job:
            self.root.after_cancel(self._tree_job)
        self._tree_job = self.root.after(250, self._refresh_tree)

    def _refresh_tree(self):
        self._tree_job = None
        self.explorer.refresh()

    def geometry_changed(self, s):
        sp = getattr(self.props, "spins", None)
        if sp and sp[0] is s:
            for k, v in sp[1].items():
                v.set(str(int(round(getattr(s, k)))))

    def focus_properties(self):
        def find(w):
            for ch in w.winfo_children():
                if isinstance(ch, tk.Text):
                    return ch
                r = find(ch)
                if r:
                    return r
        t = find(self.props.scroll.inner)
        if t:
            t.focus_set()

    # --------------------------------------------------------- editing API
    def set_attr(self, obj, attr, value):
        if getattr(obj, attr) == value:
            return
        self.touch(("attr", id(obj), attr))
        setattr(obj, attr, value)
        self.content_changed()

    def pick_method(self, link, op):
        """An operation chosen for a message: its name becomes the label and its parameter names
        the arguments (one undo step)."""
        args = ", ".join(p["name"] for p in op["params"])
        if link.label != op["name"] or link.args != args:
            self.touch(("method", id(link)))
            link.label, link.args = op["name"], args
            self.content_changed()

    def set_attr_many(self, objs, attr, value):
        self.touch(("many", attr, tuple(id(o) for o in objs)))
        for o in objs:
            setattr(o, attr, value)
        self.content_changed()

    def composite_names(self):
        """Names a submachine state can refer to: composite states and state machines."""
        names = []
        for d in self.project.diagrams:
            if d.dtype == "state" and d.name not in names:
                names.append(d.name)
            for s in d.shapes:
                if s.kind == "composite" and s.name and s.name not in names:
                    names.append(s.name)
        return names

    def set_regions(self, s, value):
        """Give a state n regions. A new region is added below the others (the state grows by
        one region's height, so what is already inside stays where it is); with fewer regions
        the last ones are merged into the one above."""
        try:
            n = max(1, min(model.MAX_REGIONS, int(value)))
        except (TypeError, ValueError):
            return
        if n == s.regions:
            return
        self.touch(("regions", id(s)))
        cuts = s.region_cuts()
        if n > s.regions:
            body = s.h - s.state_head()
            if s.regions == 1 and body < model.REGION_H:     # the first region gets a usable height
                s.h += model.REGION_H - body
                body = model.REGION_H
            extra = n - s.regions
            cuts += [body + k * model.REGION_H for k in range(extra)]
            s.h += extra * model.REGION_H
        else:
            cuts = cuts[:n - 1]
        s.regions = n
        s.cuts = cuts if n > 1 else []
        s.fit()
        self.content_changed()
        self.view.select([s])

    def row_added(self, s):
        """A row was added to a list of element s: make sure it can be seen."""
        s.show_new_row()
        s.fit()

    def add_accessors(self, s, idx):
        """Create the public getX() / setX(value) operations of an attribute - both of them.
        A read-only attribute gets the setter too, but the user is warned."""
        if idx is None or idx >= len(s.attrs):
            self.set_status("Select an attribute in the list first.")
            return
        a = s.attrs[idx]
        if not a["name"]:
            self.set_status("Give the attribute a name first.")
            return
        get_name, set_name = model.accessor_names(a)
        have = {o["name"] for o in s.ops}
        new = []
        if get_name not in have:
            new.append(model.make_getter(a))
        if set_name not in have:
            new.append(model.make_setter(a))
        if not new:
            self.set_status("%s / %s already exist." % (get_name, set_name))
            return
        self.touch()
        s.ops.extend(new)
        s.show_new_row()
        s.fit()
        self.content_changed()
        self.props.show()
        self.set_status("Added %s." % " and ".join(o["name"] for o in new))
        warning = model.setter_warning(s, a)
        if warning:
            self.set_status(warning)
            messagebox.showwarning("Attribute and setter", warning)

    def attr_changed(self, s, a, key, old, new):
        """An attribute was edited in the Properties panel: keep its getter / setter in step."""
        if key == "type":
            names = model.retype_accessors(s, a, old, new)
            if names:
                s.fit()
                self.props.refresh_ops()
                self.set_status("%s now use%s the type '%s'." % (
                    " and ".join(names), "s" if len(names) == 1 else "", new or "(none)"))
        elif key == "readonly" and new:
            text = model.setter_warning(s, a)
            if text:
                self.set_status(text)
                messagebox.showwarning("Attribute and setter", text)

    def set_geometry(self, s, key, text):
        try:
            v = max(0 if key in "xy" else 4, int(float(text)))
        except ValueError:
            return
        if getattr(s, key) == v:
            return
        self.touch(("geo", id(s), key))
        setattr(s, key, v)
        if key in ("w", "h"):
            s.sized_by_hand()
        s.fit()
        self.view.redraw()
        self.geometry_changed(s)

    def set_orientation(self, s, value):
        horizontal = value == "Horizontal"
        if (s.w >= s.h) == horizontal:
            return
        self.touch()
        s.w, s.h = s.h, s.w
        self.view.redraw()
        self.props.show()

    def reverse_link(self, l):
        self.touch()
        l.src, l.dst = l.dst, l.src
        l.src_label, l.dst_label = l.dst_label, l.src_label
        l.src_role, l.dst_role = l.dst_role, l.src_role
        l.bends = l.bends[::-1]
        l.src_anchor, l.dst_anchor = l.dst_anchor, l.src_anchor
        if l.nav == "target":
            l.nav = "source"
        elif l.nav == "source":
            l.nav = "target"
        self.view.redraw()
        self.props.show()

    def clear_bends(self, l):
        self.touch()
        l.bends = []
        self.view.redraw()
        self.props.show()

    # ----------------------------------------------------------- diagrams
    def open_diagram(self, d):
        if d not in self.open_tabs:
            self.open_tabs.append(d)
        changed = d is not self.current or self.view.diagram is not d
        self.current = d
        if changed:
            self.view.set_diagram(d)
        if self.palette.dtype != d.dtype or not self.palette.rows:     # what the palette shows now
            self.palette.rebuild(d.dtype)
        self.rebuild_insert_menu()
        self.tabbar.rebuild()
        self.set_tool("select")
        self.selection_changed()
        self.zoom_changed(self.view.zoom)
        self.explorer.refresh()

    def reveal(self, didx, sid):
        d = self.project.diagrams[didx]
        if d is not self.current:
            self.open_diagram(d)
        s = d.get(sid)
        if s is not None:
            self.view.select([s])
            self.scroll_to(s)

    def scroll_to(self, s):
        c, z = self.view.canvas, self.view.scale
        region = c.cget("scrollregion").split()
        if len(region) < 4:
            return
        rw, rh = float(region[2]), float(region[3])
        vw, vh = c.winfo_width(), c.winfo_height()
        x, y = s.cx * z, s.cy * z
        x0, x1 = c.canvasx(0), c.canvasx(vw)
        y0, y1 = c.canvasy(0), c.canvasy(vh)
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            c.xview_moveto(max(0, (x - vw / 2) / rw))
            c.yview_moveto(max(0, (y - vh / 2) / rh))

    def close_tab(self, d):
        if len(self.open_tabs) == 1:
            return
        i = self.open_tabs.index(d)
        self.open_tabs.remove(d)
        if d is self.current:
            self.open_diagram(self.open_tabs[max(0, i - 1)])
        else:
            self.tabbar.rebuild()

    def new_diagram(self, dtype):
        info = DIAGRAM_TYPES[dtype]
        n = sum(1 for d in self.project.diagrams if d.dtype == dtype) + 1
        self.touch()
        d = Diagram(dtype, "%s %d" % (info["title"], n))
        self.project.diagrams.append(d)
        self.open_diagram(d)

    def rename_diagram(self, d):
        name = simpledialog.askstring("Rename diagram", "New name:", initialvalue=d.name,
                                      parent=self.root)
        if name and name.strip():
            self.rename_diagram_live(d, name.strip())
            self.props.show()

    def rename_diagram_live(self, d, name):
        if not name or name == d.name:
            return
        self.touch(("dname", id(d)))
        d.name = name
        self.tabbar.rebuild()
        self.schedule_tree()

    def duplicate_diagram(self, d):
        self.touch()
        nd = Diagram.from_dict(json.loads(json.dumps(d.to_dict())))
        nd.name = d.name + " copy"
        self.project.diagrams.append(nd)
        self.open_diagram(nd)

    def delete_diagram(self, d):
        if len(self.project.diagrams) == 1:
            messagebox.showinfo("Delete diagram", "A project needs at least one diagram.")
            return
        if not messagebox.askyesno("Delete diagram", "Delete '%s'?" % d.name):
            return
        self.touch()
        i = self.project.diagrams.index(d)
        self.project.diagrams.remove(d)
        if d in self.open_tabs:
            self.open_tabs.remove(d)
        if d is self.current or not self.open_tabs:
            self.current = None
            self.open_diagram(self.project.diagrams[max(0, i - 1)])
        else:
            self.tabbar.rebuild()
            self.explorer.refresh()

    def rename_project(self):
        name = simpledialog.askstring("Rename project", "Project name:",
                                      initialvalue=self.project.name, parent=self.root)
        if name and name.strip():
            self.rename_project_live(name.strip())
            self.props.show()

    def rename_project_live(self, name):
        if not name or name == self.project.name:
            return
        self.touch(("pname",))
        self.project.name = name
        self.update_title()
        self.schedule_tree()

    # ---------------------------------------------------------- data types
    def edit_types(self):
        c = theme.C
        top = tk.Toplevel(self.root)
        top.title("Data types")
        top.configure(bg=c["panel"], padx=16, pady=14)
        top.transient(self.root)
        top.grab_set()
        tk.Label(top, text="Predefined types", bg=c["panel"], fg=c["muted"],
                 font=theme.font(12, "bold")).grid(row=0, column=0, sticky="w")
        tk.Label(top, text=",  ".join(PRIMITIVES), bg=c["panel"], fg=c["text"], wraplength=theme.px(360),
                 justify="left", anchor="w").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 10))
        tk.Label(top, text="Your own types (shown in every Type list)", bg=c["panel"], fg=c["muted"],
                 font=theme.font(12, "bold")).grid(row=2, column=0, sticky="w")
        lb = tk.Listbox(top, height=8, bg=c["entry"], fg=c["text"], bd=0, highlightthickness=1,
                        highlightbackground=c["border"], selectbackground=c["accent"],
                        selectforeground=c["accent_fg"], activestyle="none")
        lb.grid(row=3, column=0, sticky="nsew", pady=4)
        for t in self.project.types:
            lb.insert("end", t)
        var = tk.StringVar()
        e = ttk.Entry(top, textvariable=var)
        e.grid(row=4, column=0, sticky="ew", pady=4)

        def add(_=None):
            n = var.get().strip()
            if n and n not in self.project.types and n not in PRIMITIVES:
                self.touch()
                self.project.types.append(n)
                lb.insert("end", n)
                var.set("")
                self.schedule_tree()

        def remove():
            sel = lb.curselection()
            if sel:
                self.touch()
                del self.project.types[sel[0]]
                lb.delete(sel[0])
                self.schedule_tree()

        e.bind("<Return>", add)
        ttk.Button(top, text="Add", command=add).grid(row=4, column=1, padx=(6, 0))
        ttk.Button(top, text="Remove selected", command=remove).grid(row=3, column=1, sticky="n",
                                                                     padx=(6, 0), pady=4)
        tk.Label(top, text="Classes, interfaces, enumerations and data types of your diagrams\n"
                           "are also offered as types automatically.", bg=c["panel"], fg=c["muted"],
                 justify="left").grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 8))
        ttk.Button(top, text="Close", style="Accent.TButton", command=top.destroy).grid(
            row=6, column=1, sticky="e")
        top.columnconfigure(0, weight=1)
        e.focus_set()

    # --------------------------------------------------------- view toggles
    def toggle_grid(self):
        self.view.toggle_grid()
        self.v_grid.set(self.view.show_grid)
        self._grid_on = self.view.show_grid
        self.btn["grid"].set_active(self.view.show_grid)

    def toggle_grid_menu(self):
        if self.v_grid.get() != self.view.show_grid:
            self.toggle_grid()

    def toggle_snap(self):
        self.view.snap_on = not self.view.snap_on
        self.v_snap.set(self.view.snap_on)
        self._snap_on = self.view.snap_on
        self.btn["snap"].set_active(self.view.snap_on)

    def toggle_snap_menu(self):
        if self.v_snap.get() != self.view.snap_on:
            self.toggle_snap()

    # ---- "fit elements to their text" ----
    def sync_fit(self):
        """Make the switch (model flag, toolbar button, menu tick) show the project's setting."""
        on = self.project is not None and self.project.fit_text
        model.FIT_ALL = on
        self.v_fit.set(on)
        if "fit" in self.btn:
            self.btn["fit"].set_active(on)

    def toggle_fit(self):
        self.set_fit_text(not self.project.fit_text)

    def toggle_fit_menu(self):
        if self.v_fit.get() != self.project.fit_text:
            self.set_fit_text(self.v_fit.get())

    def set_fit_text(self, on):
        """ON: every element grows until all its text shows (and remembers its old size).
        OFF: elements that were only enlarged by the switch go back to their old size; the
        ones the user resized meanwhile are left as they are."""
        on = bool(on)
        p = self.project
        if on == p.fit_text:
            self.sync_fit()
            return
        self.view.end_inline(False)
        self.touch()
        p.fit_text = on
        model.FIT_ALL = on
        changed = 0
        for d in p.diagrams:
            for s in d.shapes:
                if on:
                    w, h = s.w, s.h
                    s.fit()
                    if (s.w, s.h) != (w, h):
                        if s.free is None:
                            s.free = [w, h]
                        changed += 1
                elif s.free is not None:
                    fw, fh = s.fitted(*s.free)
                    if (s.w, s.h) == (fw, fh):          # still exactly as the switch left it
                        s.w, s.h = s.free
                        changed += 1
                    s.free = None
                    s.manual = s.cuts_text()
        self.sync_fit()
        self.view.redraw()
        self.props.show()
        self.edit_finished()
        if on:
            self.set_status("Fit to text is ON: %s." % (
                "%d element(s) were enlarged so all their text shows" % changed
                if changed else "all text already fits"))
        else:
            self.set_status("Fit to text is OFF: %s." % (
                "%d element(s) went back to the size they had" % changed
                if changed else "you can make elements smaller than their text"))

    def toggle_panel(self, which):
        m = self.main
        if which == "left":
            w, on, width = self.left, self.v_expl.get(), self.sizes[0]
            if on:
                m.add(w, before=m.panes()[0], minsize=theme.px(170), width=width, stretch="never")
            else:
                self.sizes = (w.winfo_width(), self.sizes[1])
                m.forget(w)
        else:
            w, on, width = self.props, self.v_props.get(), self.sizes[1]
            if on:
                m.add(w, minsize=theme.px(230), width=width, stretch="never")
            else:
                self.sizes = (self.sizes[0], w.winfo_width())
                m.forget(w)

    def toggle_theme(self):
        name = "dark" if theme.C["name"] == "light" else "light"
        try:
            self.sizes = (self.left.winfo_width() or self.sizes[0],
                          self.props.winfo_width() or self.sizes[1])
        except tk.TclError:
            pass
        sel = list(self.view.selection)
        theme.set_theme(name)
        theme.apply_style(self.root)
        self.build_ui()
        self.view.set_diagram(self.current)
        if self.current is not None:
            self.palette.rebuild(self.current.dtype)
        self.tabbar.rebuild()
        self.explorer.refresh()
        self.view.select(sel)
        self.zoom_changed(self.view.zoom)
        self.update_buttons()

    # ---------------------------------------------------------------- files
    def update_title(self):
        if self.project is None:
            self.root.title(APP_NAME)
            return
        name = os.path.basename(self.path) if self.path else self.project.name
        self.root.title("%s%s - %s" % (name, " *" if self.dirty else "", APP_NAME))

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(APP_NAME, "Save the changes to this project first?")
        if answer is None:
            return False
        return self.save() if answer else True

    def new_project(self):
        """Ask for a name and the diagrams to start with, then open that as a new project."""
        answer = new_project_dialog(self)
        if answer is None or not self.confirm_discard():
            return
        name, items = answer
        project = Project(name)
        for dtype, dname in items:
            project.diagrams.append(Diagram(dtype, dname))
        self.load(project, None)
        self.set_status("Created project '%s'" % name)

    def load(self, project, path):
        self.view.end_inline(False)
        self.project = project
        for dg in project.diagrams:
            dg.freeze_links()               # every line stays fastened where it is drawn
        self.sync_fit()
        self.path = path
        self.dirty = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.current = project.diagrams[0]
        self.open_tabs = [self.current]
        self.view.set_diagram(self.current)
        self.open_diagram(self.current)
        self.update_workspace()

    def open_project(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(filetypes=[("UML project", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            project = model.load_project(path)
        except (OSError, ValueError, KeyError, TypeError) as err:
            messagebox.showerror("Open", "Cannot open this file:\n%s" % err)
            return
        self.load(project, path)
        self.set_status("Opened %s" % path)

    def save(self):
        if not self.path:
            return self.save_as()
        return self.write(self.path)

    def save_as(self):
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            filetypes=[("UML project", "*.json")],
                                            initialfile=self.project.name)
        return self.write(path) if path else False

    def write(self, path):
        try:
            model.save_project(path, self.project)
        except OSError as err:
            messagebox.showerror("Save", "Cannot save:\n%s" % err)
            return False
        self.path = path
        self.dirty = False
        self.update_title()
        self.set_status("Saved %s" % path)
        return True

    @staticmethod
    def _file_name(name):
        """A diagram name as a file name ('Class: bank (EA02)' has a colon, which Windows refuses)."""
        out = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in name).strip(" .")
        return out or "diagram"

    def export_png(self):
        """PNG at 2x size (sharp when pasted into Word), cut to the measured extent of the
        drawing, so no text is cropped; elements too small for their text are enlarged."""
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG image", "*.png")],
                                            initialfile=self._file_name(self.current.name))
        if not path:
            return
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            info = pngexport.export_png(path, self.current, theme.LIGHT, 2.0, theme.FAMILY)
        except (OSError, pngexport.FontError) as err:
            messagebox.showerror("Export", "Cannot export:\n%s" % err)
            return
        finally:
            self.root.config(cursor="")
        note = ""
        if info["enlarged"]:
            note = ", %d element%s enlarged so the text fits" % (info["enlarged"], "" if info["enlarged"] == 1 else "s")
        self.set_status("Exported %s (%d x %d px%s)" % (path, info["width"], info["height"], note))

    def export_svg(self):
        path = filedialog.asksaveasfilename(defaultextension=".svg", filetypes=[("SVG image", "*.svg")],
                                            initialfile=self._file_name(self.current.name))
        if not path:
            return
        try:
            render.export_svg(path, self.current, theme.LIGHT)
        except OSError as err:
            messagebox.showerror("Export", "Cannot export:\n%s" % err)
            return
        self.set_status("Exported %s" % path)

    def _class_model_check(self):
        by_name, _ = codegen.class_diagram_items(self.project)
        if not by_name:
            messagebox.showinfo("Export", "There is no named class, interface or enumeration "
                                          "in a class diagram yet.")
            return False
        return True

    def export_cs(self):
        """One .cs skeleton file per class / interface / enumeration."""
        if not self._class_model_check():
            return
        folder = filedialog.askdirectory(title="Folder for the C# files")
        if not folder:
            return
        files = codegen.cs_files(self.project)
        try:
            for name, text in files.items():
                with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                    f.write(text)
        except OSError as err:
            messagebox.showerror("Export", "Cannot export:\n%s" % err)
            return
        self.set_status("Wrote %d C# files to %s" % (len(files), folder))

    def import_cs(self):
        """Reads C# files and puts what they declare into a new class diagram (see importer.py).
        Only the elements and their members come over; no lines are drawn."""
        paths = filedialog.askopenfilenames(
            title="C# files to import",
            filetypes=[("C# source", "*.cs"), ("All files", "*.*")])
        if not paths:
            return
        decls, problems = [], []
        for path in paths:
            try:
                with open(path, "rb") as f:
                    raw = f.read()
            except OSError as err:
                problems.append("%s (%s)" % (os.path.basename(path), err.strerror or err))
                continue
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1250", errors="replace")     # old Hungarian Windows files
            found, _notes = importer.read_types(text)
            if not found:
                problems.append("%s (no class, interface, enumeration or struct in it)"
                                % os.path.basename(path))
            decls += found
        if not decls:
            messagebox.showinfo("Import C# code", "Nothing to import.\n\n" + "\n".join(problems))
            return
        names = {d.name for d in self.project.diagrams}
        name, n = "Imported classes", 1
        while name in names:
            n += 1
            name = "Imported classes %d" % n
        self.touch()
        diagram, report = importer.build_class_diagram(self.project, decls, name)
        self.project.diagrams.append(diagram)
        self.open_diagram(diagram)
        self.view.zoom_fit()
        self.set_status("Imported %d elements into '%s'" % (len(diagram.shapes), name))
        messagebox.showinfo("Import C# code",
                            importer.report_text(report, len(paths) - len(problems), problems))

    def on_close(self):
        if self.confirm_discard():
            self.root.destroy()


def enable_hidpi():
    """Tell Windows this program draws at the real screen resolution. Without this,
    Windows stretches the whole window as a bitmap on 125 % / 150 % display scaling,
    which makes everything blurry."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


if __name__ == "__main__":
    enable_hidpi()
    tk_root = tk.Tk()
    App(tk_root)
    tk_root.mainloop()
