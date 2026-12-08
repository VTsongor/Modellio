"""The properties panel (right side)."""
import tkinter as tk
from tkinter import colorchooser, ttk

import icons
import model
import theme
from model import (CLASS_LIKE, END_KINDS, FRAGMENT_OPERATORS, LINK_KINDS, NOTE_KINDS, SHAPE_KINDS,
                   VISIBILITY, Link, Shape, attr_text, new_attr, new_literal, new_op,
                   new_operand, new_param, op_text, param_text, parse_attr, parse_op)
from panels import panel_header
from widgets import ListEditor, ScrollFrame, Section, editable_combo

VIS_OPTIONS = [(v, "%s  %s" % (v, name)) for v, name in VISIBILITY]
MULTIPLICITIES = ["1", "0..1", "*", "0..*", "1..*"]
ACTOR_STEREOTYPES = ["primary", "secondary"]

PARAM_SPEC = {
    "display": param_text,
    "new": lambda items: new_param(len(items) + 1),
    "fields": [{"key": "name", "label": "Name", "type": "entry"},
               {"key": "type", "label": "Type", "type": "type"},
               {"key": "default", "label": "Default", "type": "entry"}],
}
ATTR_SPEC = {
    "display": attr_text,
    "new": lambda items: new_attr(len(items) + 1),
    "parse": parse_attr,
    "hint": "Quick add, e.g.  - name : String [0..1] = \"x\"   (+ public, - private, # protected, ~ package)",
    "fields": [{"key": "vis", "label": "Visibility", "type": "combo", "options": VIS_OPTIONS},
               {"key": "name", "label": "Name", "type": "entry"},
               {"key": "type", "label": "Type", "type": "type"},
               {"key": "mult", "label": "Multiplicity", "type": "editable",
                "values": ["0..1", "1", "0..*", "*", "1..*", "2..5"]},
               {"key": "default", "label": "Default", "type": "entry"},
               {"key": "static", "label": "Static", "type": "check"},
               {"key": "readonly", "label": "Read-only", "type": "check"}],
}
OP_SPEC = {
    "display": op_text,
    "new": lambda items: new_op(len(items) + 1),
    "parse": parse_op,
    "hint": "Quick add, e.g.  + getName(id : int) : String",
    "fields": [{"key": "vis", "label": "Visibility", "type": "combo", "options": VIS_OPTIONS},
               {"key": "name", "label": "Name", "type": "entry"},
               {"key": "ret", "label": "Return type", "type": "type"},
               {"key": "static", "label": "Static", "type": "check"},
               {"key": "abstract", "label": "Abstract", "type": "check"},
               {"key": "params", "label": "Parameters", "type": "list", "spec": PARAM_SPEC}],
}
LITERAL_SPEC = {
    "display": lambda l: l["name"],
    "new": lambda items: new_literal(len(items) + 1),
    "parse": lambda t: {"name": t.strip()} if t.strip() else None,
    "hint": "Type a literal name and press Enter.",
    "fields": [{"key": "name", "label": "Name", "type": "entry"}],
}
EXTPT_SPEC = {
    "display": lambda e: e["name"],
    "new": lambda items: {"name": "point%d" % (len(items) + 1)},
    "parse": lambda t: {"name": t.strip()} if t.strip() else None,
    "hint": "Type the name of an extension point and press Enter.",
    "fields": [{"key": "name", "label": "Name", "type": "entry"}],
}
OPERAND_SPEC = {
    "display": lambda o: "[%s]" % o["guard"] if o["guard"] else "(no guard)",
    "new": lambda items: new_operand(len(items) + 1),
    "fields": [{"key": "guard", "label": "Guard", "type": "entry"}],
}


class Form:
    """Label / widget rows in a two column grid."""

    def __init__(self, parent, app):
        self.p, self.app, self.r = parent, app, 0
        parent.columnconfigure(1, weight=1)

    def _label(self, text, r, span=False):
        c = theme.C
        l = tk.Label(self.p, text=text, bg=c["panel"], fg=c["muted"], anchor="w")
        if span:
            l.grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 2))
        else:
            l.grid(row=r, column=0, sticky="w", padx=(0, 8), pady=3)

    def entry(self, label, value, setter):
        self._label(label, self.r)
        var = tk.StringVar(value=value)
        e = ttk.Entry(self.p, textvariable=var)
        e.grid(row=self.r, column=1, sticky="ew", pady=3)
        var.trace_add("write", lambda *a: setter(var.get()))
        self.r += 1
        return e

    def combo(self, label, value, values, setter, editable=False, options=None, required=False):
        """options = [(value, label)] for a fixed list with separate labels. An editable list may be
        left empty (it has an '(empty)' line) unless required=True."""
        self._label(label, self.r)
        var = tk.StringVar()
        if options:
            var.set(dict(options).get(value, ""))
            w = ttk.Combobox(self.p, textvariable=var, values=[l for _, l in options],
                             state="readonly")
            w.bind("<<ComboboxSelected>>",
                   lambda e: setter({l: v for v, l in options}.get(var.get(), "")))
        elif editable:
            var.set(value)
            w = editable_combo(self.p, var, values, setter, required=required)
        else:
            var.set(value)
            w = ttk.Combobox(self.p, textvariable=var, values=values, state="readonly")
            w.bind("<<ComboboxSelected>>", lambda e: setter(var.get()))
        w.grid(row=self.r, column=1, sticky="ew", pady=3)
        self.r += 1
        return w

    def spin(self, label, value, lo, hi, setter):
        """A whole number between lo and hi (arrow buttons, or typed). Anything else is undone."""
        self._label(label, self.r)
        var = tk.StringVar(value=str(value))
        last = [value]

        def commit(_e=None):
            try:
                n = int(var.get())
            except ValueError:
                n = None
            if n is None or not lo <= n <= hi:
                var.set(str(last[0]))
                return
            if n != last[0]:
                last[0] = n
                setter(n)

        w = ttk.Spinbox(self.p, from_=lo, to=hi, width=6, textvariable=var, command=commit)
        w.grid(row=self.r, column=1, sticky="w", pady=3)
        w.bind("<Return>", commit)
        w.bind("<FocusOut>", commit)
        self.r += 1
        return w

    def method_combo(self, label, value, ops, setter, pick, hint=""):
        """The name of a message: a list of the receiver's operations (shown as their signatures),
        in which a name can still be typed. Choosing an operation puts its name in the box and
        calls pick(operation)."""
        self._label(label, self.r)
        texts = [op_text(o) for o in ops]
        var = tk.StringVar(value=value)
        w = ttk.Combobox(self.p, textvariable=var, values=texts)
        w.grid(row=self.r, column=1, sticky="ew", pady=3)

        def changed(*_):
            if var.get() not in texts:                 # (a signature is the list being used)
                setter(var.get())

        def picked(_e):
            i = w.current()
            if 0 <= i < len(ops):
                pick(ops[i])
                var.set(ops[i]["name"])

        var.trace_add("write", changed)
        w.bind("<<ComboboxSelected>>", picked)
        self.r += 1
        if hint:
            tk.Label(self.p, text=hint, bg=theme.C["panel"], fg=theme.C["muted"],
                     wraplength=theme.px(250), justify="left", anchor="w").grid(
                         row=self.r, column=1, sticky="w")
            self.r += 1
        return w

    def check(self, label, value, setter):
        var = tk.BooleanVar(value=bool(value))
        cb = ttk.Checkbutton(self.p, text=label, variable=var, command=lambda: setter(var.get()))
        cb.grid(row=self.r, column=0, columnspan=2, sticky="w", pady=2)
        self.r += 1

    def text(self, label, value, setter, height=4):
        c = theme.C
        self._label(label, self.r, span=True)
        t = tk.Text(self.p, height=height, wrap="word", bg=c["entry"], fg=c["text"],
                    insertbackground=c["text"], relief="flat", bd=0, padx=6, pady=5,
                    highlightthickness=1, highlightbackground=c["border"],
                    highlightcolor=c["accent"], font="TkDefaultFont", undo=True)
        t.insert("1.0", value)
        t.grid(row=self.r + 1, column=0, columnspan=2, sticky="ew")
        t.bind("<KeyRelease>", lambda e: setter(t.get("1.0", "end-1c")))
        self.r += 2
        return t

    def info(self, label, value):
        self._label(label, self.r)
        tk.Label(self.p, text=value, bg=theme.C["panel"], fg=theme.C["text"], anchor="w",
                 justify="left").grid(row=self.r, column=1, sticky="w", pady=3)
        self.r += 1

    def widget(self, w, pady=(2, 2)):
        w.grid(row=self.r, column=0, columnspan=2, sticky="ew", pady=pady)
        self.r += 1
        return w

    def color(self, label, value, default, setter):
        c = theme.C
        self._label(label, self.r)
        box = tk.Frame(self.p, bg=c["panel"])
        box.grid(row=self.r, column=1, sticky="ew", pady=3)
        sw = tk.Label(box, width=4, bg=value or default, bd=1, relief="solid", cursor="hand2")
        sw.pack(side="left")

        def pick(_=None):
            res = colorchooser.askcolor(color=sw.cget("bg"), title=label)
            if res and res[1]:
                sw.config(bg=res[1])
                setter(res[1])

        sw.bind("<Button-1>", pick)
        ttk.Button(box, text="Default", style="Mini.TButton",
                   command=lambda: (sw.config(bg=default), setter(None))).pack(side="left", padx=6)
        self.r += 1
        if label.startswith("Fill"):
            row = tk.Frame(self.p, bg=c["panel"])
            row.grid(row=self.r, column=1, sticky="w", pady=(0, 3))
            for col in theme.PRESET_FILLS:
                s = tk.Label(row, width=2, bg=col, bd=1, relief="solid", cursor="hand2")
                s.pack(side="left", padx=(0, 3))
                s.bind("<Button-1>", lambda e, col=col: (sw.config(bg=col), setter(col)))
            self.r += 1


class PropertiesPanel(tk.Frame):
    def __init__(self, parent, app):
        c = theme.C
        super().__init__(parent, bg=c["panel"], highlightthickness=1,
                         highlightbackground=c["border"], highlightcolor=c["border"])
        self.app = app
        self.head = panel_header(self, "Properties", "class")
        self.title = tk.Label(self, text="", bg=c["panel"], fg=c["text"], anchor="w",
                              font=theme.font(15, "bold"), padx=12, pady=8)
        self.title.pack(fill="x")
        self.scroll = ScrollFrame(self, c["panel"])
        self.scroll.pack(fill="both", expand=True)
        self._imgs = []

    # ---- helpers ----
    def _section(self, title):
        s = Section(self.scroll.inner, self.app, title)
        s.pack(fill="x")
        return s.body

    def _setter(self, obj, attr):
        return lambda v: self.app.set_attr(obj, attr, v)

    def _name_and_args(self, f, l, dst):
        """The Name and Arguments rows of a message. When the receiving lifeline is typed as a
        class that has operations (own or inherited), Name is a list of them."""
        app = self.app
        host = app.current.host_of(dst)
        ops, cls = app.project.operations_for(host) if host is not None else ([], "")
        holder = {}
        if ops:
            f.method_combo("Name", l.label, ops, self._setter(l, "label"),
                           lambda op: self._pick_method(l, op, holder.get("args")),
                           hint="Operations of %s: pick one, or type a name." % cls)
        else:
            f.entry("Name", l.label, self._setter(l, "label"))
        holder["args"] = f.entry("Arguments", l.args, self._setter(l, "args"))
        return holder["args"]

    def _pick_method(self, l, op, args_entry):
        """The operation chosen for a message (see App.pick_method); the Arguments box shows it."""
        self.app.pick_method(l, op)
        if args_entry is not None:
            args_entry.setvar(str(args_entry.cget("textvariable")), l.args)

    def _member_editor(self, key):
        ed = {"attrs": getattr(self, "_attr_editor", None), "ops": getattr(self, "_ops_editor", None),
              "literals": getattr(self, "_lit_editor", None)}.get(key)
        return ed if ed is not None and ed.winfo_exists() else None

    def focus_member(self, key, index):
        """Show the form of one attribute / operation / literal (clicked in the diagram)."""
        ed = self._member_editor(key)
        if ed is not None:
            ed.select_index(index)
            self.scroll.reveal(ed)               # the list may be further down the panel

    def remove_member(self, key, index):
        """Delete one attribute / operation / literal; False when there is nothing to delete."""
        ed = self._member_editor(key)
        if ed is None or not 0 <= index < len(ed.items):
            return False
        ed.select_index(index)
        ed.remove()
        return True

    def refresh_ops(self):
        """The operations were changed from outside the Operations list: redraw that list."""
        ed = getattr(self, "_ops_editor", None)
        if ed is not None and ed.winfo_exists():
            ed.refresh()

    def refresh_attr_note(self):
        """The operations changed: a setter warning on the attribute form may have to appear or go."""
        ed = getattr(self, "_attr_editor", None)
        if ed is not None and ed.winfo_exists():
            ed.update_note()

    def show(self):
        view = self.app.view
        sel = view.selection
        self.scroll.clear()
        self._imgs = []
        self.spins = None
        self._attr_editor = self._ops_editor = self._lit_editor = None
        if self.app.project is None:             # no project open: nothing to edit
            self._set_title("")
            return
        if not sel:
            self._diagram()
        elif len(sel) > 1:
            self._multi(sel)
        elif isinstance(sel[0], Shape):
            self._shape(sel[0])
        else:
            self._link(sel[0])

    def _set_title(self, text, sub=""):
        self.title.config(text=text)

    # ---- no selection: diagram + project ----
    def _diagram(self):
        d, app = self.app.current, self.app
        self._set_title("Diagram")
        body = self._section("Diagram")
        f = Form(body, app)
        f.entry("Name", d.name, lambda v: app.rename_diagram_live(d, v))
        f.info("Type", model.DIAGRAM_TYPES[d.dtype]["title"])
        f.info("Elements", "%d elements, %d links" % (len(d.shapes), len(d.links)))
        body = self._section("Project")
        f = Form(body, app)
        f.entry("Name", app.project.name, app.rename_project_live)
        f.info("Diagrams", str(len(app.project.diagrams)))
        b = ttk.Button(body, text="Edit data types...", command=app.edit_types)
        b.grid(row=f.r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        body = self._section("Tips")
        tk.Label(body, justify="left", anchor="w", wraplength=theme.px(250), bg=theme.C["panel"],
                 fg=theme.C["muted"], text=(
                     "Pick an element in the palette, then click the canvas "
                     "(or drag to size it).\nDrag from one element to another to "
                     "connect them.\nDouble-click an element to rename it.\n"
                     "Select several elements (Shift+click, or drag a box around them) "
                     "to align and space them here.\n"
                     "Ctrl + mouse wheel zooms, middle mouse button pans.")).pack(fill="x")

    # ---- several elements ----
    def _multi(self, sel):
        app = self.app
        shapes = [s for s in sel if isinstance(s, Shape)]
        self._set_title("%d items selected" % len(sel))
        body = self._section("Arrange")
        grid = tk.Frame(body, bg=theme.C["panel"])
        grid.pack(fill="x")
        n = len(shapes)
        for i, (label, mode) in enumerate((("Left", "left"), ("Center", "hcenter"),
                                           ("Right", "right"), ("Top", "top"),
                                           ("Middle", "vcenter"), ("Bottom", "bottom"),
                                           ("Space horizontally", "hdist"),
                                           ("Space vertically", "vdist"))):
            b = ttk.Button(grid, text=label, style="Mini.TButton",
                           command=lambda m=mode: app.view.align(m))
            b.grid(row=i // 3 if i < 6 else 2 + (i - 6), column=i % 3 if i < 6 else 0,
                   columnspan=1 if i < 6 else 3, sticky="ew", padx=2, pady=2)
            if n < (3 if mode in ("hdist", "vdist") else 2):
                b.state(["disabled"])
        for c_ in range(3):
            grid.columnconfigure(c_, weight=1)
        hint = None
        if n < 2:
            hint = app.view.ALIGN_HINT
        elif n == 2:
            hint = "Spacing needs three or more elements; with two, use Left / Center / Top ... to line them up."
        if hint:
            tk.Label(body, text=hint, bg=theme.C["panel"], fg=theme.C["muted"], justify="left",
                     anchor="w", wraplength=theme.px(230)).pack(fill="x", pady=(6, 0))
        if shapes:
            body = self._section("Appearance")
            f = Form(body, app)
            f.color("Fill color", None, theme.C["f_class"],
                    lambda v: app.set_attr_many(shapes, "fill", v))
            f.color("Line color", None, theme.C["line"],
                    lambda v: app.set_attr_many(shapes, "line", v))

    # ---- one element ----
    def _shape(self, s):
        app = self.app
        info = SHAPE_KINDS[s.kind]
        self._set_title(info["title"])
        k = s.kind
        body = self._section("General")
        f = Form(body, app)
        if k == "fragment":
            f.combo("Operator", s.name, FRAGMENT_OPERATORS, self._setter(s, "name"), editable=True,
                    required=True)
        elif info.get("named"):
            f.entry("Name", s.name, self._setter(s, "name"))
        if k == "class":
            f.entry("Stereotype", s.stereo, self._setter(s, "stereo"))
            f.check("Abstract", s.abstract, self._setter(s, "abstract"))
            f.check("Show attributes", s.show_attrs, self._setter(s, "show_attrs"))
            f.check("Show operations", s.show_ops, self._setter(s, "show_ops"))
        elif k in ("interface", "datatype"):
            f.check("Show operations", s.show_ops, self._setter(s, "show_ops"))
        if k == "datatype":
            f.check("Show attributes", s.show_attrs, self._setter(s, "show_attrs"))
        if k == "actor":
            f.combo("Stereotype", s.stereo, ACTOR_STEREOTYPES, self._setter(s, "stereo"),
                    editable=True)
        if k == "activation":
            host = app.current.host_of(s)
            f.info("On lifeline", host.display_name() if host else "(none)")
        if k in ("lifeline", "object"):
            f.combo("Type", s.typ, lambda: [n for n in app.project.type_names()
                                            if n not in model.PRIMITIVES],
                    self._setter(s, "typ"), editable=True)
        if k == "submachine":
            f.combo("Refers to", s.typ, app.composite_names,
                    self._setter(s, "typ"), editable=True, required=True)
        if k in ("state", "composite"):
            f.spin("Regions", s.regions, 1, model.MAX_REGIONS, lambda v: app.set_regions(s, v))
        if k == "pin":
            host = app.current.get(s.host)
            f.combo("Direction", s.dir, None, self._setter(s, "dir"),
                    options=[("in", "Input"), ("out", "Output")])
            f.info("On action", (host.name or host.kind) if host else "(none)")
        if k in ("entrypoint", "exitpoint"):
            host = app.current.get(s.host)
            f.info("On state", (host.name or host.kind) if host else "(none)")
        if k == "fork":
            horizontal = s.w >= s.h
            f.combo("Orientation", "Horizontal" if horizontal else "Vertical",
                    ["Horizontal", "Vertical"], lambda v: app.set_orientation(s, v))
        if k in NOTE_KINDS:
            f.text("Constraint (OCL)" if k == "constraint" else "Text", s.doc,
                   self._setter(s, "doc"), height=5)
        elif k not in ("initial", "final", "flowfinal", "decision", "fork", "activation",
                       "terminate", "history", "deephistory", "pin", "entrypoint",
                       "exitpoint"):
            f.text("Documentation", s.doc, self._setter(s, "doc"), height=3)

        shown = lambda: app.row_added(s)        # a new row must be visible, whatever the size
        if k in ("class", "datatype"):
            body = self._section("Attributes")
            attr_ed = ListEditor(body, app, s.attrs, ATTR_SPEC, tag="attr", on_add=shown,
                                 on_pick=lambda i, s=s: app.view.set_member(s, "attrs", i),
                                 on_field=lambda it, key, old, new: app.attr_changed(
                                     s, it, key, old, new),
                                 note=lambda it: model.setter_warning(s, it))
            attr_ed.pack(fill="x")
            self._attr_editor = attr_ed
            ttk.Button(body, text="Add getter and setter", style="Mini.TButton",
                       command=lambda: app.add_accessors(s, attr_ed.sel)).pack(
                anchor="w", pady=(6, 0))
        if k in ("class", "interface", "datatype"):
            body = self._section("Operations")
            ops_ed = ListEditor(body, app, s.ops, OP_SPEC, tag="op", on_add=shown,
                                on_pick=lambda i, s=s: app.view.set_member(s, "ops", i),
                                on_any=self.refresh_attr_note)
            ops_ed.pack(fill="x")
            self._ops_editor = ops_ed
        if k == "enum":
            body = self._section("Literals")
            lit_ed = ListEditor(body, app, s.literals, LITERAL_SPEC, tag="lit", on_add=shown,
                                on_pick=lambda i, s=s: app.view.set_member(s, "literals", i))
            lit_ed.pack(fill="x")
            self._lit_editor = lit_ed
        if k == "fragment":
            body = self._section("Operands")
            ListEditor(body, app, s.operands, OPERAND_SPEC, height=3, tag="opd",
                       on_add=shown).pack(fill="x")
        if k == "usecase":
            body = self._section("Extension points")
            ListEditor(body, app, s.ext_points, EXTPT_SPEC, height=3, tag="ext",
                       on_add=shown).pack(fill="x")
        if k in ("state", "composite"):
            body = self._section("Internal activities")
            f = Form(body, app)
            f.entry("Entry /", s.entry, self._setter(s, "entry"))
            f.entry("Do /", s.doact, self._setter(s, "doact"))
            f.entry("Exit /", s.exit, self._setter(s, "exit"))

        body = self._section("Appearance")
        f = Form(body, app)
        f.color("Fill color", s.fill, theme.fill_of(k), self._setter(s, "fill"))
        f.color("Line color", s.line, theme.C["line"], self._setter(s, "line"))
        body = self._section("Geometry")
        self._geometry(body, s)

    def _geometry(self, body, s):
        app = self.app
        c = theme.C
        if s.kind in model.BORDER_KINDS and s.host is not None:
            self.spins = None
            tk.Label(body, text="Sits on the border of its element: drag it along the border "
                     "(or use the arrow keys).", bg=c["panel"], fg=c["muted"], anchor="w",
                     justify="left", wraplength=theme.px(230)).pack(fill="x")
            return
        grid = tk.Frame(body, bg=c["panel"])
        grid.pack(fill="x")
        spins = {}
        for i, (key, label) in enumerate((("x", "X"), ("y", "Y"), ("w", "Width"), ("h", "Height"))):
            tk.Label(grid, text=label, bg=c["panel"], fg=c["muted"]).grid(
                row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 6), pady=3)
            var = tk.StringVar(value=str(int(round(getattr(s, key)))))
            sp = ttk.Spinbox(grid, from_=0 if key in "xy" else 4, to=5000, width=6, textvariable=var,
                             command=lambda k=key, v=var: app.set_geometry(s, k, v.get()))
            sp.grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="ew", pady=3, padx=(0, 8))
            sp.bind("<Return>", lambda e, k=key, v=var: app.set_geometry(s, k, v.get()))
            sp.bind("<FocusOut>", lambda e, k=key, v=var: app.set_geometry(s, k, v.get()))
            spins[key] = var
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)
        self.spins = (s, spins)
        if SHAPE_KINDS[s.kind].get("fixed") or s.kind in CLASS_LIKE:
            tk.Label(body, text="Size follows the content." if s.kind in CLASS_LIKE
                     else "Fixed size.", bg=c["panel"], fg=c["muted"], anchor="w").pack(fill="x")

    # ---- a link ----
    def _link(self, l):
        app = self.app
        d = app.current
        info = LINK_KINDS[l.kind]
        self._set_title(info["title"])
        src, dst = d.get(l.src), d.get(l.dst)
        k = l.kind
        body = self._section("General")
        f = Form(body, app)
        if k == "transition":
            f.entry("Event", l.label, self._setter(l, "label"))
            f.entry("Guard", l.guard, self._setter(l, "guard"))
            f.entry("Action", l.action, self._setter(l, "action"))
        elif k in ("sync", "async"):
            args = self._name_and_args(f, l, dst)
            f.entry("Guard", l.guard, self._setter(l, "guard"))
            back = d.link_by_id(l.reply) if (k == "sync" and l.reply) else None
            if back is not None:               # the value the call gives back (may stay empty)
                f.entry("Returns", back.label, self._setter(back, "label"))
        elif k in ("create", "destroy"):
            self._name_and_args(f, l, dst)
        elif k == "return":
            f.entry("Returns", l.label, self._setter(l, "label"))
        elif k in ("flow", "objectflow"):
            f.entry("Name", l.label, self._setter(l, "label"))
            f.entry("Guard", l.guard, self._setter(l, "guard"))
        elif k == "exception":
            f.entry("Exception", l.label, self._setter(l, "label"))
        elif k == "extend":
            f.combo("Extension point", l.label,
                    lambda: [e["name"] for e in (dst.ext_points if dst else [])],
                    self._setter(l, "label"), editable=True)
            f.entry("Condition", l.guard, self._setter(l, "guard"))
        elif k in END_KINDS or k in ("generalization", "realization", "dependency"):
            f.entry("Name", l.label, self._setter(l, "label"))
        if k not in ("notelink", "include", "extend", "transition", "flow", "sync", "async",
                     "return", "create", "destroy", "objectflow", "exception"):
            f.text("Documentation", l.doc, self._setter(l, "doc"), height=2)
        f.info("From", (src.display_name() or SHAPE_KINDS[src.kind]["title"]) if src else "?")
        f.info("To", (dst.display_name() or SHAPE_KINDS[dst.kind]["title"]) if dst else "?")
        b = ttk.Button(body, text="Reverse direction", command=lambda: app.reverse_link(l))
        b.grid(row=f.r, column=0, columnspan=2, sticky="w", pady=(6, 0))

        if k in END_KINDS:
            body = self._section("Ends")
            f = Form(body, app)
            vis = [("", "(not shown)")] + VIS_OPTIONS
            f.entry("Source role", l.src_role, self._setter(l, "src_role"))
            f.combo("Role visibility", l.src_vis, None, self._setter(l, "src_vis"), options=vis)
            f.combo("Source multiplicity", l.src_label, MULTIPLICITIES,
                    self._setter(l, "src_label"), editable=True)
            f.entry("Source qualifier", l.src_qual, self._setter(l, "src_qual"))
            f.entry("Target role", l.dst_role, self._setter(l, "dst_role"))
            f.combo("Role visibility", l.dst_vis, None, self._setter(l, "dst_vis"), options=vis)
            f.combo("Target multiplicity", l.dst_label, MULTIPLICITIES,
                    self._setter(l, "dst_label"), editable=True)
            f.entry("Target qualifier", l.dst_qual, self._setter(l, "dst_qual"))
            f.combo("Navigable", l.nav, None, self._setter(l, "nav"),
                    options=[("none", "Not shown"), ("target", "To target"),
                             ("source", "To source"), ("both", "Both ways")])
        body = self._section("Appearance")
        f = Form(body, app)
        f.color("Line color", l.line, theme.C["line"], self._setter(l, "line"))
        if l.bends:
            b = ttk.Button(body, text="Straighten line", command=lambda: app.clear_bends(l))
            b.grid(row=f.r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        elif d.dtype != "sequence" and l.src != l.dst:
            tk.Label(body, text="Tip: drag the dot in the middle of the selected line to bend it.",
                     bg=theme.C["panel"], fg=theme.C["muted"], wraplength=theme.px(250), justify="left",
                     anchor="w").grid(row=f.r, column=0, columnspan=2, sticky="w", pady=(6, 0))
