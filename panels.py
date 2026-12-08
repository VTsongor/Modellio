"""Side panels: model explorer, palette and the diagram tab bar."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import icons
import theme
from model import (BORDER_HOSTS, BORDER_KINDS, CLASS_LIKE, COMMON_LINKS, COMMON_SHAPES, DIAGRAM_TYPES,
                   LINK_KINDS, NOTE_KINDS, PRIMITIVES, SHAPE_KINDS, shape_groups)
from widgets import IconButton, ScrollFrame, Tooltip

HIDDEN_IN_TREE = ("initial", "final", "flowfinal", "decision", "fork", "activation",
                  "terminate", "history", "deephistory")


def panel_header(parent, text, icon=None):
    c = theme.C
    f = tk.Frame(parent, bg=c["panel"])
    if icon:
        tk.Label(f, image=icons.get(parent.winfo_toplevel(), icon, 16, ink=c["muted"]),
                 bg=c["panel"]).pack(side="left", padx=(10, 4), pady=7)
    else:
        tk.Frame(f, width=10, bg=c["panel"]).pack(side="left")
    tk.Label(f, text=text.upper(), bg=c["panel"], fg=c["muted"],
             font=theme.font(11, "bold")).pack(side="left", pady=7)
    f.pack(fill="x")
    tk.Frame(parent, height=1, bg=c["border"]).pack(fill="x")
    return f


class Explorer(tk.Frame):
    def __init__(self, parent, app):
        c = theme.C
        super().__init__(parent, bg=c["panel"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"])
        self.app = app
        self.opened = {"p", "t"}
        self.collapsed = set()          # elements (with something below them) the user closed
        self._sync = False
        self._imgs = []
        panel_header(self, "Model explorer", "project")

        bar = tk.Frame(self, bg=c["panel"])
        bar.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(bar, image=icons.get(self.winfo_toplevel(), "search", 14, ink=c["muted"]),
                 bg=c["panel"]).pack(side="left", padx=(0, 4))
        self.filter = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.filter)
        e.pack(side="left", fill="x", expand=True)
        Tooltip(e, "Filter the tree by name")
        self.filter.trace_add("write", lambda *a: self.refresh())

        body = tk.Frame(self, bg=c["panel"])
        body.pack(fill="both", expand=True, padx=(4, 0), pady=(0, 4))
        self.tree = ttk.Treeview(body, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Button-3>", self._context)
        self.tree.bind("<Double-1>", self._double)
        self.menu = tk.Menu(self, tearoff=0)

    # ---- content ----
    def _img(self, name):
        img = icons.get(self.winfo_toplevel(), name, 16)
        self._imgs.append(img)
        return img

    def refresh(self):
        t = self.tree
        for iid in self._walk(""):
            if t.item(iid, "open"):
                self.opened.add(iid)
                self.collapsed.discard(iid)
            else:
                self.opened.discard(iid)
                if t.get_children(iid):
                    self.collapsed.add(iid)
        t.delete(*t.get_children())
        self._imgs = []
        app, project = self.app, self.app.project
        if project is None:                      # no project open: nothing to list
            return
        flt = self.filter.get().strip().lower()

        def ok(text):
            return not flt or flt in text.lower()

        t.insert("", "end", iid="p", text="  " + project.name, image=self._img("project"),
                 open=True)
        for i, d in enumerate(project.diagrams):
            kids = []
            for s in d.shapes:
                if s.kind in HIDDEN_IN_TREE:
                    continue
                label = s.name if s.kind not in NOTE_KINDS else s.doc.split("\n")[0][:28]
                if s.kind == "lifeline":
                    label = s.display_name()
                if ok(label) or ok(d.name):
                    kids.append((s, label))
            if flt and not kids and not ok(d.name):
                continue
            did = "d:%d" % i
            t.insert("p", "end", iid=did, text="  " + d.name,
                     image=self._img("d_" + d.dtype), open=(did in self.opened or bool(flt)))
            self._add_shapes(did, i, d, kids, nested=not flt)
        if not flt:
            t.insert("p", "end", iid="t", text="  Data types", image=self._img("folder"),
                     open="t" in self.opened)
            t.insert("t", "end", iid="t:pre", text="  Predefined", image=self._img("folder"),
                     open="t:pre" in self.opened)
            for n in PRIMITIVES:
                t.insert("t:pre", "end", iid="tp:" + n, text="  " + n, image=self._img("type"))
            t.insert("t", "end", iid="t:proj", text="  Project types", image=self._img("folder"),
                     open=True)
            seen = set()
            for n in project.types:
                seen.add(n)
                t.insert("t:proj", "end", iid="tu:" + n, text="  " + n, image=self._img("type"))
            for d in project.diagrams:
                for s in d.shapes:
                    if s.kind in CLASS_LIKE and s.name and s.name not in seen:
                        seen.add(s.name)
                        t.insert("t:proj", "end", iid="tc:%d:%d" % (project.diagrams.index(d), s.id),
                                 text="  " + s.name, image=self._img(s.kind))
        self.sync()

    def _add_shapes(self, did, i, d, kids, nested):
        """The elements of a diagram. What lies inside a state / partition / ... (or sits on an
        action, as a pin does) is listed below it - a state with several regions has a node
        for each region. While the filter is used the list is flat."""
        t = self.tree
        shown = {s.id for s, _ in kids}
        parent = {s.id: (d.parent_of(s) if nested else None) for s, _ in kids}
        parent = {sid: p for sid, p in parent.items() if p is not None and p.id in shown}
        below = {}
        for s, label in kids:
            below.setdefault(parent.get(s.id).id if s.id in parent else None, []).append((s, label))

        def add(at, s, label):
            iid = "s:%d:%d" % (i, s.id)
            t.insert(at, "end", iid=iid, text="  " + (label or s.kind), image=self._img(s.kind),
                     open=iid not in self.collapsed)
            mine = below.get(s.id, [])
            if s.kind in ("state", "composite") and s.regions > 1:
                groups = {}
                for c, cl in mine:
                    if c.kind in BORDER_KINDS:
                        add(iid, c, cl)                   # (entry / exit points: the state itself)
                    else:
                        groups.setdefault(min(s.region_at(c.cy), s.regions - 1), []).append((c, cl))
                for n in range(s.regions):
                    rid = "r:%d:%d:%d" % (i, s.id, n)
                    t.insert(iid, "end", iid=rid, text="  Region %d" % (n + 1),
                             image=self._img("region"), open=True)
                    for c, cl in groups.get(n, []):
                        add(rid, c, cl)
            else:
                for c, cl in mine:
                    add(iid, c, cl)

        for s, label in below.get(None, []):
            add(did, s, label)

    def _walk(self, node):
        for iid in self.tree.get_children(node):
            yield iid
            yield from self._walk(iid)

    def sync(self):
        """Highlight the current selection of the canvas in the tree."""
        app = self.app
        d = app.current
        if d is None or d not in app.project.diagrams:
            return
        i = app.project.diagrams.index(d)
        sel = app.view.selection
        iid = "d:%d" % i
        if len(sel) == 1 and hasattr(sel[0], "kind") and not hasattr(sel[0], "src"):
            cand = "s:%d:%d" % (i, sel[0].id)
            if self.tree.exists(cand):
                iid = cand
        if self.tree.exists(iid):
            self._sync = True
            try:
                self.tree.selection_set(iid)
                self.tree.see(iid)
            finally:
                self.after(50, self._unsync)

    def _unsync(self):
        self._sync = False

    # ---- events ----
    def _on_select(self, _):
        if self._sync:
            return
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        parts = iid.split(":")
        if parts[0] == "d":
            self.app.open_diagram(self.app.project.diagrams[int(parts[1])])
        elif parts[0] in ("s", "r"):                     # an element, or a region of a state
            self.app.reveal(int(parts[1]), int(parts[2]))
        elif parts[0] == "tc":
            self.app.reveal(int(parts[1]), int(parts[2]))

    def _double(self, e):
        iid = self.tree.identify_row(e.y)
        if iid in ("t", "t:proj") or iid.startswith("tu:"):
            self.app.edit_types()

    def _context(self, e):
        iid = self.tree.identify_row(e.y)
        m = self.menu
        m.delete(0, "end")
        if iid.startswith("d:"):
            idx = int(iid.split(":")[1])
            d = self.app.project.diagrams[idx]
            self.tree.selection_set(iid)
            m.add_command(label="Open", command=lambda: self.app.open_diagram(d))
            m.add_command(label="Rename...", command=lambda: self.app.rename_diagram(d))
            m.add_command(label="Duplicate", command=lambda: self.app.duplicate_diagram(d))
            m.add_separator()
            m.add_command(label="Delete", command=lambda: self.app.delete_diagram(d))
        elif iid == "p":
            m.add_command(label="Rename project...", command=self.app.rename_project)
        elif iid.startswith("t"):
            m.add_command(label="Edit data types...", command=self.app.edit_types)
        else:
            return
        m.add_separator()
        sub = tk.Menu(m, tearoff=0)
        for dtype, info in DIAGRAM_TYPES.items():
            sub.add_command(label=info["title"], command=lambda t=dtype: self.app.new_diagram(t))
        m.add_cascade(label="New diagram", menu=sub)
        m.tk_popup(e.x_root, e.y_root)


class Palette(tk.Frame):
    def __init__(self, parent, app):
        c = theme.C
        super().__init__(parent, bg=c["panel"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"])
        self.app = app
        self.rows = {}
        self.dtype = None
        self._imgs = []
        panel_header(self, "Palette", "class")
        self.scroll = ScrollFrame(self, c["panel"])
        self.scroll.pack(fill="both", expand=True)

    def rebuild(self, dtype):
        self.dtype = dtype
        c = theme.C
        info = DIAGRAM_TYPES[dtype]
        self.scroll.clear()
        self.rows = {}
        self._imgs = []
        host = self.scroll.inner
        self._row(host, "select", "Select", "Select and move elements (Esc)")
        groups = [(title, [("s:" + k, SHAPE_KINDS[k]["title"]) for k in kinds])
                  for title, kinds in shape_groups(dtype)]
        groups += [(info["link_group"], [("l:" + k, LINK_KINDS[k]["title"]) for k in info["links"]]),
                   ("Common", [("s:" + k, SHAPE_KINDS[k]["title"]) for k in COMMON_SHAPES] +
                    [("l:" + k, LINK_KINDS[k]["title"]) for k in COMMON_LINKS])]
        for title, rows in groups:
            key = "pal:" + title
            opened = self.app.section_state.get(key, True)
            head = tk.Frame(host, bg=c["panel2"], cursor="hand2")
            head.pack(fill="x", pady=(8, 0))
            chev = tk.Label(head, bg=c["panel2"])
            chev.pack(side="left", padx=(8, 4), pady=4)
            lab = tk.Label(head, text=title.upper(), bg=c["panel2"], fg=c["muted"],
                           font=theme.font(11, "bold"))
            lab.pack(side="left", pady=4)
            body = tk.Frame(host, bg=c["panel"])
            for tool, text in rows:
                self._row(body, tool, text, self._tip(tool))
            state = {"open": opened}

            def toggle(_e=None, body=body, chev=chev, state=state, key=key):
                state["open"] = not state["open"]
                self.app.section_state[key] = state["open"]
                self._paint_group(body, chev, state["open"])

            for w in (head, chev, lab):
                w.bind("<Button-1>", toggle)
            self._paint_group(body, chev, opened)
        self.highlight(self.app.view.tool if self.app.view else "select")

    @staticmethod
    def _tip(tool):
        kind = tool[2:]
        if tool.startswith("l:"):
            return "Click the source element, then the target (or drag between them)."
        if SHAPE_KINDS[kind].get("tool"):
            return ("Click, then click on a state: a dashed line divides it there, and each "
                    "region holds its own elements.")
        if kind in BORDER_HOSTS:
            on = "an action" if kind == "pin" else "a state"
            return ("Click, then click on %s: it snaps onto its border. "
                    "Double-click to keep the tool active." % on)
        return ("Click, then click or drag on the canvas (click inside a state, partition or "
                "boundary to put it there). Double-click to keep the tool active.")

    def _paint_group(self, body, chev, opened):
        c = theme.C
        root = self.winfo_toplevel()
        img = icons.get(root, "chev_d" if opened else "chev_r", 12, ink=c["muted"], bg=c["panel2"])
        self._imgs.append(img)
        chev.config(image=img)
        if opened:
            body.pack(fill="x", after=chev.master)
        else:
            body.pack_forget()

    def _row(self, parent, tool, text, tip):
        c = theme.C
        icon = tool[2:] if tool[1:2] == ":" else tool
        img = icons.get(self.winfo_toplevel(), icon, 22, bg=c["panel"])
        self._imgs.append(img)
        f = tk.Frame(parent, bg=c["panel"], cursor="hand2")
        f.pack(fill="x", padx=6, pady=1)
        il = tk.Label(f, image=img, bg=c["panel"])
        il.pack(side="left", padx=(6, 8), pady=3)
        tl = tk.Label(f, text=text, bg=c["panel"], fg=c["text"], anchor="w")
        tl.pack(side="left", fill="x", expand=True)
        self.rows[tool] = (f, il, tl)
        for w in (f, il, tl):
            w.bind("<Button-1>", lambda e, t=tool: self.app.set_tool(t))
            w.bind("<Double-Button-1>", lambda e, t=tool: self.app.set_tool(t, sticky=True))
            w.bind("<Enter>", lambda e, t=tool: self._hover(t, True))
            w.bind("<Leave>", lambda e, t=tool: self._hover(t, False))
        Tooltip(f, tip)

    def _hover(self, tool, on):
        if tool == self.app.view.tool:
            return
        self._paint(tool, theme.C["hover"] if on else theme.C["panel"], theme.C["text"])

    def _paint(self, tool, bg, fg):
        row = self.rows.get(tool)
        if not row:
            return
        f, il, tl = row
        f.config(bg=bg)
        il.config(bg=bg)
        tl.config(bg=bg, fg=fg)

    def highlight(self, tool):
        c = theme.C
        for t in self.rows:
            if t == tool:
                self._paint(t, c["accent_soft"], c["text"])
            else:
                self._paint(t, c["panel"], c["text"])


class TabBar(tk.Frame):
    MIN_W, PAD_W = 96, 70      # narrowest tab; width taken by icon, close button, margins (96 dpi px)

    def __init__(self, parent, app):
        c = theme.C
        super().__init__(parent, bg=c["panel2"])
        self.app = app
        self._imgs = []
        self._first = 0
        self._width = 0
        self.inner = tk.Frame(self, bg=c["panel2"])
        self.inner.pack(side="left", fill="y")
        self.menu = tk.Menu(self, tearoff=0)
        self.add_btn = IconButton(self, "plus", self._popup, "New diagram", size=14, pad=7,
                                  bg=c["panel2"])
        self.add_btn.pack(side="left", padx=4, pady=4)
        self.more_btn = IconButton(self, "chev_d", self._popup_all, "All open diagrams", size=14,
                                   pad=7, bg=c["panel2"])
        tk.Frame(self, height=1, bg=c["border"]).place(relx=0, rely=1.0, relwidth=1, anchor="sw")
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, e):
        if abs(e.width - self._width) > 6:
            self._width = e.width
            self.after_idle(self.rebuild)

    def _popup(self):
        self.menu.delete(0, "end")
        for dtype, info in DIAGRAM_TYPES.items():
            self.menu.add_command(label="New " + info["title"].lower(),
                                  command=lambda t=dtype: self.app.new_diagram(t))
        b = self.add_btn
        self.menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def _popup_all(self):
        m = tk.Menu(self, tearoff=0)
        for d in self.app.open_tabs:
            m.add_command(label=("\u2713  " if d is self.app.current else "     ") + d.name,
                          command=lambda d=d: self.app.open_diagram(d))
        b = self.more_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    @staticmethod
    def _fit(font, text, maxw):
        if font.measure(text) <= maxw:
            return text, False
        while text and font.measure(text + "\u2026") > maxw:
            text = text[:-1]
        return text.rstrip() + "\u2026", True

    def rebuild(self):
        c = theme.C
        for ch in self.inner.winfo_children():
            ch.destroy()
        self._imgs = []
        root = self.winfo_toplevel()
        tabs = list(self.app.open_tabs)
        n = len(tabs)
        nf = tkfont.Font(root=root, font=theme.font(13))
        bf = tkfont.Font(root=root, font=theme.font(13, "bold"))
        width = self.winfo_width()
        px = theme.px
        min_w, pad_w = px(self.MIN_W), px(self.PAD_W)
        avail = (width if width > 100 else px(900)) - px(44)      # room for the + button
        fit = max(1, avail // min_w)
        if n > fit:
            avail -= px(34)                                   # and for the overflow button
            fit = max(1, avail // min_w)
            idx = tabs.index(self.app.current) if self.app.current in tabs else 0
            first = max(0, min(self._first, n - fit))
            if idx < first:
                first = idx
            elif idx >= first + fit:
                first = idx - fit + 1
            self._first = first
            shown = tabs[first:first + fit]
            self.more_btn.pack(side="right", padx=(0, 4), pady=4)
        else:
            self._first = 0
            shown = tabs
            self.more_btn.pack_forget()
        natural = [bf.measure(d.name) + pad_w for d in shown]
        per = avail // max(1, len(shown))
        for d, nat in zip(shown, natural):
            active = d is self.app.current
            w = min(nat, per)
            bg = c["panel"] if active else c["panel2"]
            tab = tk.Frame(self.inner, bg=bg, cursor="hand2", width=w, height=px(34))
            tab.pack(side="left", fill="y")
            tab.pack_propagate(False)
            tk.Frame(tab, height=2, bg=c["accent"] if active else bg).pack(fill="x")
            row = tk.Frame(tab, bg=bg)
            row.pack(fill="both", expand=True)
            img = icons.get(root, "d_" + d.dtype, 16, bg=bg)
            cimg = icons.get(root, "close", 12, ink=c["muted"], bg=bg)
            self._imgs += [img, cimg]
            i = tk.Label(row, image=img, bg=bg)
            i.pack(side="left", padx=(10, 5))
            font = bf if active else nf
            text, cut = self._fit(font, d.name, w - pad_w)
            nl = tk.Label(row, text=text, bg=bg, fg=c["text"] if active else c["muted"],
                          font=theme.font(13, "bold") if active else theme.font(13))
            nl.pack(side="left")
            if cut:
                Tooltip(nl, d.name)
            x = tk.Label(row, image=cimg, bg=bg, cursor="hand2")
            x.pack(side="right", padx=(4, 8))
            for wd in (tab, row, i, nl):
                wd.bind("<Button-1>", lambda e, d=d: self.app.open_diagram(d))
                wd.bind("<Button-2>", lambda e, d=d: self.app.close_tab(d))
            x.bind("<Button-1>", lambda e, d=d: self.app.close_tab(d))
            x.bind("<Enter>", lambda e, x=x: x.config(bg=c["border"]))
            x.bind("<Leave>", lambda e, x=x, bg=bg: x.config(bg=bg))
