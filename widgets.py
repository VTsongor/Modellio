"""Reusable widgets: tooltip, icon button, scroll frame, section, list editor."""
import tkinter as tk
from tkinter import ttk

import icons
import theme


class Tooltip:
    def __init__(self, widget, text, delay=550):
        self.w, self.text, self.delay = widget, text, delay
        self.tip = None
        self.job = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _enter(self, _):
        self._hide()
        self.job = self.w.after(self.delay, self._show)

    def _show(self):
        text = self.text() if callable(self.text) else self.text
        if not text:
            return
        c = theme.C
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        x = self.w.winfo_rootx() + 8
        y = self.w.winfo_rooty() + self.w.winfo_height() + 4
        self.tip.wm_geometry("+%d+%d" % (x, y))
        tk.Label(self.tip, text=text, bg=c["text"], fg=c["panel"], padx=8, pady=4,
                 font="TkDefaultFont").pack()

    def _hide(self, _=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class IconButton(tk.Label):
    """Flat toolbar button showing an icon."""

    def __init__(self, parent, icon, command, tip="", size=20, pad=6, bg=None):
        c = theme.C
        self.bgc = bg or c["panel"]
        self.icon, self.size = icon, size
        self.command = command
        self.enabled = True
        self.active = False
        root = parent.winfo_toplevel()
        self._img = icons.get(root, icon, size, bg=self.bgc)
        self._img_off = icons.get(root, icon, size, ink=c["border"], bg=self.bgc)
        self._img_hot = icons.get(root, icon, size, ink=c["accent"], bg=c["accent_soft"])
        self._img_hover = icons.get(root, icon, size, bg=c["hover"])
        super().__init__(parent, image=self._img, bg=self.bgc, bd=0, padx=pad, pady=pad,
                         cursor="hand2")
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<ButtonRelease-1>", self._click)
        if tip:
            Tooltip(self, tip)

    def _paint(self, hover):
        c = theme.C
        if not self.enabled:
            self.config(image=self._img_off, bg=self.bgc, cursor="arrow")
        elif self.active:
            self.config(image=self._img_hot, bg=c["accent_soft"], cursor="hand2")
        elif hover:
            self.config(image=self._img_hover, bg=c["hover"], cursor="hand2")
        else:
            self.config(image=self._img, bg=self.bgc, cursor="hand2")

    def _click(self, e):
        if self.enabled and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()

    def set_enabled(self, ok):
        self.enabled = ok
        self._paint(False)

    def set_active(self, on):
        self.active = on
        self._paint(False)


class ScrollFrame(tk.Frame):
    """A vertically scrollable frame; put children into .inner."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.bar.grid(row=0, column=1, sticky="ns")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner.bind("<Configure>", self._conf)
        self.canvas.bind("<Configure>", self._resize)
        for w in (self, self.canvas, self.inner):
            w.bind("<Enter>", self._bind_wheel)
            w.bind("<Leave>", self._unbind_wheel)

    def _set(self, lo, hi):
        self.bar.set(lo, hi)
        if float(lo) <= 0 and float(hi) >= 1:
            self.bar.grid_remove()
        else:
            self.bar.grid()

    def _conf(self, _):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize(self, e):
        self.canvas.itemconfigure(self.win, width=e.width)

    def _bind_wheel(self, _):
        self.canvas.bind_all("<MouseWheel>", self._wheel)
        self.canvas.bind_all("<Button-4>", self._wheel)
        self.canvas.bind_all("<Button-5>", self._wheel)

    def _unbind_wheel(self, e):
        # only unbind when the pointer really left the whole frame
        x, y = self.winfo_pointerxy()
        w = self.winfo_containing(x, y)
        while w is not None:
            if w is self:
                return
            w = w.master
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    def _wheel(self, e):
        # On Windows the drop-down list of a combobox is a Tk window Python never wrapped,
        # so e.widget is then a plain path string instead of a widget object.
        try:
            cls = e.widget.winfo_class() if isinstance(e.widget, tk.Misc) \
                else self.tk.call("winfo", "class", e.widget)
        except tk.TclError:
            return
        if cls in ("Treeview", "Text", "Listbox", "TCombobox", "TScrollbar"):
            return
        if getattr(e, "num", 0) == 4:
            d = -1
        elif getattr(e, "num", 0) == 5:
            d = 1
        else:
            d = -1 if e.delta > 0 else 1
        if self.bar.winfo_ismapped():
            self.canvas.yview_scroll(d * 3, "units")

    def clear(self):
        for ch in self.inner.winfo_children():
            ch.destroy()
        self.canvas.yview_moveto(0)


class Section(tk.Frame):
    """A collapsible group with a header. Fill .body."""

    def __init__(self, parent, app, title, key=None):
        c = theme.C
        super().__init__(parent, bg=c["panel"])
        self.key = key or title
        self.app = app
        root = parent.winfo_toplevel()
        self.header = tk.Frame(self, bg=c["panel2"], cursor="hand2")
        self.header.pack(fill="x")
        self.chev = tk.Label(self.header, bg=c["panel2"])
        self.chev.pack(side="left", padx=(8, 4), pady=5)
        self.title = tk.Label(self.header, text=title.upper(), bg=c["panel2"], fg=c["muted"],
                              font=theme.font(11, "bold"))
        self.title.pack(side="left", pady=5)
        self.body = tk.Frame(self, bg=c["panel"])
        self._imgs = (icons.get(root, "chev_d", 12, ink=c["muted"], bg=c["panel2"]),
                      icons.get(root, "chev_r", 12, ink=c["muted"], bg=c["panel2"]))
        for w in (self.header, self.chev, self.title):
            w.bind("<Button-1>", self.toggle)
        self.open = app.section_state.get(self.key, True)
        self._apply()

    def _apply(self):
        self.chev.config(image=self._imgs[0 if self.open else 1])
        if self.open:
            self.body.pack(fill="x", padx=10, pady=(6, 8))
        else:
            self.body.pack_forget()

    def toggle(self, _=None):
        self.open = not self.open
        self.app.section_state[self.key] = self.open
        self._apply()


# ---------------------------------------------------------------- lists
class ListEditor(tk.Frame):
    """Table-like editor for a list of dicts (attributes, operations ...).

    spec = {"display": fn(item) -> str, "new": fn(items) -> item,
            "fields": [ {key, label, type, ...} ], "parse": fn(text) -> item,
            "hint": str}
    field types: entry, combo (options=[(value, label)]), editable (values=[...]),
    type, check, list

    Optional callbacks (used to keep related things in step with the list):
      on_field(item, key, old, new)  after one field of an item was edited
      on_any()                       after any change: field edit, add, remove, move
      note(item) -> str              a warning shown under the form of the selected item
    """

    def __init__(self, parent, app, items, spec, height=5, tag="li",
                 on_field=None, on_any=None, note=None):
        c = theme.C
        super().__init__(parent, bg=c["panel"])
        self.app, self.items, self.spec = app, items, spec
        self.sel = None
        self.loading = False
        self.tag = tag
        self.on_field, self.on_any, self.note = on_field, on_any, note
        self.note_label = None
        root = parent.winfo_toplevel()

        if spec.get("parse"):
            top = tk.Frame(self, bg=c["panel"])
            top.pack(fill="x", pady=(0, 4))
            self.quick = tk.StringVar()
            e = ttk.Entry(top, textvariable=self.quick)
            e.pack(side="left", fill="x", expand=True)
            e.bind("<Return>", self.quick_add)
            Tooltip(e, spec.get("hint", ""))
            b = ttk.Button(top, text="Add", style="Mini.TButton", command=self.quick_add)
            b.pack(side="left", padx=(4, 0))

        mid = tk.Frame(self, bg=c["panel"])
        mid.pack(fill="x")
        holder = tk.Frame(mid, bg=c["border"], padx=1, pady=1)
        holder.pack(side="left", fill="x", expand=True)
        self.tree = ttk.Treeview(holder, show="tree", height=height, selectmode="browse")
        self.tree.column("#0", stretch=True)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        side = tk.Frame(mid, bg=c["panel"])
        side.pack(side="left", padx=(4, 0), anchor="n")
        for icon, cmd, tip in (("plus", self.add, "Add"), ("minus", self.remove, "Remove"),
                               ("up", lambda: self.move(-1), "Move up"),
                               ("down", lambda: self.move(1), "Move down")):
            IconButton(side, icon, cmd, tip, size=14, pad=4).pack()
        self.form = tk.Frame(self, bg=c["panel"])
        self.form.pack(fill="x", pady=(6, 0))
        if spec.get("hint"):
            tk.Label(self, text=spec["hint"], bg=c["panel"], fg=c["muted"], anchor="w",
                     justify="left", font=theme.font(11), wraplength=theme.px(250)).pack(fill="x", pady=(4, 0))
        self.reload()

    # ---- list handling ----
    def reload(self):
        self.tree.delete(*self.tree.get_children())
        for i, item in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), text="  " + self.spec["display"](item))
        if self.sel is not None and self.sel < len(self.items):
            self.tree.selection_set(str(self.sel))
        else:
            self.sel = None
            self.build_form()

    def on_select(self, _):
        sel = self.tree.selection()
        idx = int(sel[0]) if sel else None
        if idx != self.sel:
            self.sel = idx
            self.build_form()

    def add(self):
        self.app.touch()
        item = self.spec["new"](self.items)
        self.items.append(item)
        self.sel = len(self.items) - 1
        self.reload()
        self.build_form()
        self.app.content_changed()
        self._any()

    def quick_add(self, _=None):
        text = self.quick.get().strip()
        if not text:
            return
        item = self.spec["parse"](text)
        if item is None:
            self.app.set_status("Cannot understand '%s'. %s" % (text, self.spec.get("hint", "")))
            return
        self.app.touch()
        self.items.append(item)
        self.quick.set("")
        self.sel = len(self.items) - 1
        self.reload()
        self.build_form()
        self.app.content_changed()
        self._any()

    def remove(self):
        if self.sel is None:
            return
        self.app.touch()
        del self.items[self.sel]
        self.sel = min(self.sel, len(self.items) - 1) if self.items else None
        self.reload()
        self.build_form()
        self.app.content_changed()
        self._any()

    def move(self, delta):
        i = self.sel
        if i is None or not 0 <= i + delta < len(self.items):
            return
        self.app.touch()
        self.items[i], self.items[i + delta] = self.items[i + delta], self.items[i]
        self.sel = i + delta
        self.reload()
        self.app.content_changed()
        self._any()

    # ---- form of the selected item ----
    def build_form(self):
        for ch in self.form.winfo_children():
            ch.destroy()
        if self.sel is None:
            return
        c = theme.C
        item = self.items[self.sel]
        self.loading = True
        self.form.columnconfigure(1, weight=1)
        r = 0
        for f in self.spec["fields"]:
            t, key = f["type"], f["key"]
            if t == "list":
                tk.Label(self.form, text=f["label"], bg=c["panel"], fg=c["muted"],
                         anchor="w").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 2))
                ListEditor(self.form, self.app, item[key], f["spec"], height=3,
                           tag="sub").grid(row=r + 1, column=0, columnspan=2, sticky="ew")
                r += 2
            elif t == "check":
                var = tk.BooleanVar(value=bool(item.get(key)))
                cb = ttk.Checkbutton(self.form, text=f["label"], variable=var,
                                     command=lambda v=var, k=key, i=item: self._set(i, k, v.get()))
                cb.grid(row=r, column=0, columnspan=2, sticky="w", pady=1)
                r += 1
            else:
                tk.Label(self.form, text=f["label"], bg=c["panel"], fg=c["muted"],
                         anchor="w").grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
                var = tk.StringVar()
                if t == "combo":
                    opts = f["options"]
                    to_label = {v: l for v, l in opts}
                    var.set(to_label.get(item.get(key), ""))
                    w = ttk.Combobox(self.form, textvariable=var, state="readonly",
                                     values=[l for _, l in opts], width=12)
                    w.bind("<<ComboboxSelected>>",
                           lambda e, v=var, k=key, i=item, o=opts: self._set(
                               i, k, {l: val for val, l in o}.get(v.get(), "")))
                elif t == "editable":      # free text with a drop-down of suggestions
                    var.set(item.get(key, ""))
                    w = ttk.Combobox(self.form, textvariable=var, width=12, values=f["values"])
                    var.trace_add("write", lambda *a, v=var, k=key, i=item: self._set(i, k, v.get()))
                elif t == "type":
                    var.set(item.get(key, ""))
                    w = ttk.Combobox(self.form, textvariable=var, width=12,
                                     values=self.app.project.type_names())
                    w.configure(postcommand=lambda w=w: w.configure(
                        values=self.app.project.type_names()))
                    var.trace_add("write", lambda *a, v=var, k=key, i=item: self._set(i, k, v.get()))
                else:
                    var.set(item.get(key, ""))
                    w = ttk.Entry(self.form, textvariable=var, width=12)
                    var.trace_add("write", lambda *a, v=var, k=key, i=item: self._set(i, k, v.get()))
                w.grid(row=r, column=1, sticky="ew", pady=2)
                r += 1
        self.note_label = None
        if self.note:
            self.note_label = tk.Label(self.form, text="", bg=c["panel"], fg=c["danger"],
                                       anchor="w", justify="left", wraplength=theme.px(240))
            self.note_label.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(6, 0))
            r += 1
            self.update_note()
        self.loading = False

    def update_note(self):
        """Show (or hide) the warning for the selected item."""
        lab = self.note_label
        if lab is None or self.sel is None or self.sel >= len(self.items):
            return
        try:
            text = self.note(self.items[self.sel])
            if text:
                lab.configure(text="\u26a0 " + text)
                lab.grid()
            else:
                lab.configure(text="")
                lab.grid_remove()
        except tk.TclError:
            pass                      # the form was rebuilt while we were updating

    def refresh(self):
        """Redraw the list and the form after the items were changed from outside."""
        self.reload()
        if self.sel is not None:
            self.build_form()

    def _any(self):
        if self.on_any:
            self.on_any()

    def _set(self, item, key, value):
        if self.loading or item.get(key) == value:
            return
        old = item.get(key)
        self.app.touch((self.tag, id(item), key))
        item[key] = value
        for i, it in enumerate(self.items):
            if it is item and self.tree.exists(str(i)):
                self.tree.item(str(i), text="  " + self.spec["display"](item))
        if self.on_field:
            self.on_field(item, key, old, value)
        self.update_note()
        self.app.content_changed()
        self._any()
