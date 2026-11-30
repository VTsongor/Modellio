"""Reusable widgets: tooltip, icon button, scroll frame, section, list editor."""
import tkinter as tk
from tkinter import ttk

import icons
import theme

# The first line of every drop-down whose box may be left empty. Picking it empties the box, so
# nobody has to select the text and press Delete.
EMPTY_CHOICE = "(empty)"


def with_empty(values):
    """The values of a drop-down with the '(empty)' line in front (an empty value in the list is
    dropped: it would only show as a blank line)."""
    return [EMPTY_CHOICE] + [v for v in values if v]


def editable_combo(parent, var, values, on_change, required=False, **kw):
    """A drop-down in which you can also type. 'values' is a list or a function giving the list
    (asked each time the list opens). on_change(text) is called for everything typed or picked.

    required=False: the box may be empty, so the list starts with '(empty)', which gives
    on_change('').
    required=True: the box always has a value. There is no '(empty)' line, an emptied box is
    not passed on, and when you leave it empty the last value comes back."""
    def items():
        vals = values() if callable(values) else values
        return [v for v in vals if v] if required else with_empty(vals)

    w = ttk.Combobox(parent, textvariable=var, values=items(), **kw)
    w.configure(postcommand=lambda: w.configure(values=items()))
    last = [var.get()]                             # the last non-empty value (for required)

    def changed(*_):
        text = var.get()
        if text == EMPTY_CHOICE and not required:
            return
        if required:
            if not text.strip():
                return
            last[0] = text
        on_change(text)

    def left(_):
        if required and not var.get().strip() and last[0]:
            var.set(last[0])

    var.trace_add("write", changed)
    w.bind("<FocusOut>", left, add="+")
    w.bind("<<ComboboxSelected>>", lambda e: var.get() == EMPTY_CHOICE and var.set(""))
    return w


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


class TypeBox(tk.Frame):
    """A box for choosing a type: you can type in it, and a drop-down list helps.

    * The list shows the types that start with what is typed (all of them for the arrow button).
    * Up / Down move in the list, Enter or a click takes the highlighted type.
    * Only an existing type is accepted - a primitive type, a data type of the project or a class,
      interface, enumeration or data type drawn in any diagram (project.type_names()). What was
      typed is checked when you press Enter or leave the box: if it is not an existing type (or
      the box was emptied) the box goes back to the type it had and the status bar says so, because
      an attribute, a parameter and an operation's return value always have a type.
      Upper / lower case is corrected.
    The box is a ttk Combobox, so the drop-down button looks like the one of every other list; the
    list itself is a separate borderless window, so the text box keeps the keyboard focus."""

    _open_box = None
    _bound = False

    def __init__(self, parent, app, value, on_commit, width=12):
        c = theme.C
        super().__init__(parent, bg=c["panel"])
        self.app, self.on_commit = app, on_commit
        self.value = value or ""              # the accepted value
        self.var = tk.StringVar(value=self.value)
        self.pop = self.lb = None
        self._quiet = False                   # True while the text is set by the program
        self._dead = False
        self._lost_job = None                 # pending check after the text box lost the focus
        self.entry = ttk.Combobox(self, textvariable=self.var, width=width)
        self.entry.pack(side="left", fill="x", expand=True)
        self.var.trace_add("write", self._typed)
        e = self.entry
        e.bind("<ButtonPress-1>", self._press, add=False)      # (before the combobox's own handler)
        e.bind("<Down>", lambda ev: self._arrow_key(1))
        e.bind("<Up>", lambda ev: self._arrow_key(-1))
        e.bind("<Return>", self._enter)
        e.bind("<KP_Enter>", self._enter)
        e.bind("<Escape>", self._escape)
        e.bind("<FocusOut>", self._focus_out)
        e.bind("<FocusIn>", self._focus_in)
        self.bind("<Destroy>", self._destroyed)
        if not TypeBox._bound:                # one handler for the whole program
            TypeBox._bound = True
            self.winfo_toplevel().bind_all("<Button-1>", TypeBox._click_anywhere, add="+")

    def _press(self, ev):
        """A click on the drop-down button opens our list (not the combobox's own, empty one)."""
        try:
            part = str(self.entry.tk.call(str(self.entry), "identify", "element", ev.x, ev.y))
        except tk.TclError:
            return None
        if part.endswith("downarrow"):
            self.toggle_all()
            return "break"
        return None

    # ---- the list of types ----
    def types(self):
        return self.app.project.type_names()

    def matches(self, text):
        t = text.strip().lower()
        return [n for n in self.types() if n.lower().startswith(t)] if t else self.types()

    def _typed(self, *_):
        if self._quiet or self._dead:
            return
        items = self.matches(self.var.get())
        if items:
            self._show(items)
        else:
            self._close()

    def toggle_all(self):
        if self.pop is not None:
            self._close()
        else:
            self.entry.focus_set()
            items = self.types()
            self._show(items, current=self.var.get().strip())

    def _show(self, items, current=None):
        c = theme.C
        if TypeBox._open_box not in (None, self):
            TypeBox._open_box._close()
        TypeBox._open_box = self
        if self.pop is None:
            self.pop = tk.Toplevel(self)
            self.pop.wm_overrideredirect(True)
            try:
                self.pop.wm_attributes("-topmost", True)
            except tk.TclError:
                pass
            frame = tk.Frame(self.pop, bg=c["border"], padx=1, pady=1)
            frame.pack(fill="both", expand=True)
            self.sb = ttk.Scrollbar(frame, orient="vertical")
            self.lb = tk.Listbox(frame, activestyle="none", exportselection=False,
                                 bg=c["entry"], fg=c["text"], bd=0, highlightthickness=0,
                                 selectbackground=c["accent_soft"], selectforeground=c["text"],
                                 font="TkDefaultFont", yscrollcommand=self.sb.set)
            self.sb.configure(command=self.lb.yview)
            self.lb.pack(side="left", fill="both", expand=True)
            self.lb.bind("<Button-1>", self._pick_click)
            self.lb.bind("<Motion>", self._hover)
            self.sb.bind("<Button-1>", lambda ev: None)
        self.lb.delete(0, "end")
        for n in items:
            self.lb.insert("end", n)
        rows = min(len(items), 8)
        self.lb.configure(height=rows)
        if len(items) > rows:
            self.sb.pack(side="right", fill="y")
        else:
            self.sb.pack_forget()
        if current in items:
            i = items.index(current)
            self.lb.selection_set(i)
            self.lb.see(i)
        self.pop.update_idletasks()
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height()
        width = max(self.winfo_width(), 150)
        height = self.pop.winfo_reqheight()
        if y + height > self.winfo_screenheight() - 40:        # no room below: open upwards
            y = self.entry.winfo_rooty() - height
        self.pop.wm_geometry("%dx%d+%d+%d" % (width, height, x, y))
        self.pop.lift()

    def _close(self):
        if TypeBox._open_box is self:
            TypeBox._open_box = None
        if self.pop is not None:
            try:
                self.pop.destroy()
            except tk.TclError:
                pass
        self.pop = self.lb = None

    def _destroyed(self, ev):
        if ev.widget is self:
            self._dead = True
            if self._lost_job is not None:
                self.after_cancel(self._lost_job)
                self._lost_job = None
            self._close()

    @staticmethod
    def _click_anywhere(ev):
        box = TypeBox._open_box
        if box is None or box._dead:
            return
        path = str(ev.widget)                 # (a string on Windows for some pop-up windows)
        if path.startswith(str(box)) or (box.pop is not None and path.startswith(str(box.pop))):
            return
        box.commit()                          # (also closes the list)

    # ---- choosing ----
    def _hover(self, ev):
        if self.lb is not None:
            i = self.lb.nearest(ev.y)
            self.lb.selection_clear(0, "end")
            if 0 <= i < self.lb.size():
                self.lb.selection_set(i)

    def _pick_click(self, ev):
        if self.lb is None:
            return "break"
        i = self.lb.nearest(ev.y)
        if 0 <= i < self.lb.size():
            self._take(self.lb.get(i))
        return "break"                        # do not let the list take the keyboard focus

    def _take(self, name):
        self._set_text(name)
        self._close()
        self.commit()
        try:
            self.entry.focus_set()
            self.entry.icursor("end")
        except tk.TclError:
            pass

    def _arrow_key(self, step):
        if self.pop is None:
            text = self.var.get().strip()
            items = self.types() if self.canonical(text) is not None else self.matches(text)
            if items:
                self._show(items, current=text)
            return "break"
        n = self.lb.size()
        sel = self.lb.curselection()
        i = (sel[0] + step) if sel else (0 if step > 0 else n - 1)
        i = max(0, min(n - 1, i))
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.see(i)
        return "break"

    def _enter(self, ev=None):
        if self.pop is not None and self.lb.curselection():
            self._take(self.lb.get(self.lb.curselection()[0]))
        else:
            self.commit()
        return "break"

    def _escape(self, ev=None):
        if self.pop is not None:
            self._close()
        self._set_text(self.value)
        return "break"

    # ---- leaving the box ----
    # On Windows a click on the pop-up list takes the keyboard focus away from the text box
    # *before* the list receives the click. Checking the text right then would see the half-typed
    # "D", find no such type and empty the box. So the check waits a moment and is skipped when
    # the focus is back or the mouse is on the list (the click is about to choose from it).
    def _focus_out(self, ev=None):
        if self._lost_job is None and not self._dead:
            self._lost_job = self.after(120, self._focus_lost)

    def _focus_in(self, ev=None):
        if self._lost_job is not None:
            self.after_cancel(self._lost_job)
            self._lost_job = None

    def _focus_lost(self):
        self._lost_job = None
        if self._dead:
            return
        try:
            if self.focus_get() is self.entry:
                return
        except (KeyError, tk.TclError):       # (Tk cannot name some pop-up windows)
            pass
        if self.pop is not None and self._pointer_on_popup():
            return
        self.commit()

    def _pointer_on_popup(self):
        try:
            px, py = self.winfo_pointerxy()
            x, y = self.pop.winfo_rootx(), self.pop.winfo_rooty()
            return x <= px < x + self.pop.winfo_width() and y <= py < y + self.pop.winfo_height()
        except tk.TclError:
            return False

    # ---- checking what was typed ----
    def canonical(self, text):
        return self.app.project.canonical_type(text)

    def _set_text(self, text):
        self._quiet = True
        try:
            self.var.set(text)
        finally:
            self._quiet = False

    def commit(self):
        """Accept the text if it is an existing type; otherwise the box goes back to the type it had
        (a type is always needed). A box that was already empty stays empty."""
        if self._dead:
            return
        text = self.var.get().strip()
        self._close()
        if text == self.value:                # nothing was changed (an old value stays as it is)
            self._set_text(self.value)
            return
        canon = self.canonical(text)
        if not canon:                         # not a type, or the box was emptied
            self._set_text(self.value)
            if self.value or text:            # (said last, so nothing overwrites it)
                if not text:
                    self.app.set_status("A type is needed here, so the box keeps '%s'." % self.value)
                else:
                    self.app.set_status("'%s' is not an existing type, so the type was not changed. "
                                        "Pick one from the list, or create a class with that name first."
                                        % text)
            return
        self._set_text(canon)
        if canon != self.value:
            self.value = canon
            self.on_commit(canon)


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

    def reveal(self, widget):
        """Scroll until 'widget' (somewhere inside .inner) is in view; a widget taller than the
        window is brought to the top."""
        self.update_idletasks()
        total, view = self.inner.winfo_height(), self.canvas.winfo_height()
        if total <= view or total <= 0:
            return
        top = widget.winfo_rooty() - self.inner.winfo_rooty()
        bottom = top + widget.winfo_height()
        y0 = self.canvas.canvasy(0)
        if top < y0 or bottom - top > view:
            self.canvas.yview_moveto(max(0, top - 8) / total)
        elif bottom > y0 + view:
            self.canvas.yview_moveto(max(0, bottom - view + 8) / total)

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
      on_add()                       after a row was added (add button or quick add)
      note(item) -> str              a warning shown under the form of the selected item
    """

    def __init__(self, parent, app, items, spec, height=5, tag="li",
                 on_field=None, on_any=None, note=None, on_add=None, on_pick=None):
        c = theme.C
        super().__init__(parent, bg=c["panel"])
        self.app, self.items, self.spec = app, items, spec
        self.sel = None
        self.loading = False
        self.tag = tag
        self.on_field, self.on_any, self.note = on_field, on_any, note
        self.on_add = on_add
        self.on_pick = on_pick          # on_pick(index or None): the selected row changed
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
            self.quick_msg = tk.Label(self, text="", bg=c["panel"], fg=c["danger"], anchor="w",
                                      justify="left", wraplength=theme.px(250))
            self.quick.trace_add("write", lambda *a: self.quick_msg.pack_forget())

        mid = tk.Frame(self, bg=c["panel"])
        mid.pack(fill="x")
        self._mid = mid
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
            self._picked()

    def _picked(self):
        if self.on_pick:
            self.on_pick(self.sel)

    def select_index(self, i):
        """Select a row from outside (a click on the element in the diagram)."""
        if i is None or not 0 <= i < len(self.items):
            return
        self.sel = i
        self.tree.selection_set(str(i))
        self.tree.see(str(i))
        self.build_form()

    def add(self):
        self.app.touch()
        item = self.spec["new"](self.items)
        self.items.append(item)
        self._added()
        self.sel = len(self.items) - 1
        self.reload()
        self.build_form()
        self._picked()
        self.app.content_changed()
        self._any()

    def quick_add(self, _=None):
        text = self.quick.get().strip()
        if not text:                    # nothing typed: add a new default item, like the + button
            self.add()
            return
        item = self.spec["parse"](text)
        if item is None:
            msg = "Cannot understand '%s'. %s" % (text, self.spec.get("hint", ""))
            self.app.set_status(msg)
            self.quick_msg.config(text=msg)             # and say it right under the box
            self.quick_msg.pack(fill="x", pady=(0, 4), before=self._mid)
            return
        bad = self._unknown_types(item, self.spec)
        if bad:                                         # a type is always needed: nothing is added
            msg = ("No such type: %s. Use an existing type, or create a class with that name first."
                   % ", ".join("'%s'" % b for b in bad))
            self.app.set_status(msg)
            self.quick_msg.config(text=msg)
            self.quick_msg.pack(fill="x", pady=(0, 4), before=self._mid)
            return
        self.app.touch()
        self.items.append(item)
        self._added()
        self.quick.set("")
        self.sel = len(self.items) - 1
        self.reload()
        self.build_form()
        self._picked()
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
        self._picked()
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
        self._picked()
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
                    w = editable_combo(self.form, var, f["values"],
                                       lambda text, k=key, i=item: self._set(i, k, text), width=12)
                elif t == "type":          # an existing type only (see TypeBox)
                    w = TypeBox(self.form, self.app, item.get(key, ""),
                                lambda v, i=item, k=key: self._set(i, k, v), width=12)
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

    def _added(self):
        if self.on_add:
            self.on_add()

    def _unknown_types(self, item, spec):
        """The types in a quick-added item that do not exist (the others get their upper / lower
        case corrected). Every type field needs a type, so a missing one is not accepted either."""
        bad = []
        for f in spec["fields"]:
            if f["type"] == "type":
                v = item.get(f["key"], "")
                canon = self.app.project.canonical_type(v)
                if not canon:
                    bad.append(v or "(none)")
                else:
                    item[f["key"]] = canon
            elif f["type"] == "list":
                for sub in item.get(f["key"], []):
                    bad += self._unknown_types(sub, f["spec"])
        return bad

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
