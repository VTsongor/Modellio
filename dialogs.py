"""Dialog windows of UML Studio."""
import tkinter as tk
from tkinter import messagebox, ttk

import icons
import theme
from model import DIAGRAM_TYPES
from widgets import IconButton

DEFAULT_PROJECT_NAME = "Untitled project"


def new_project_dialog(app):
    """Ask for the name of a new project and for the diagrams it starts with.

    Returns (project name, [(diagram type, diagram name), ...]) or None when cancelled."""
    c = theme.C
    root = app.root
    top = tk.Toplevel(root)
    top.title("New project")
    top.configure(bg=c["panel"], padx=18, pady=16)
    top.transient(root)
    top.resizable(False, False)
    top.grab_set()
    result = []

    def heading(text, row):
        tk.Label(top, text=text, bg=c["panel"], fg=c["muted"], font=theme.font(12, "bold"),
                 anchor="w").grid(row=row, column=0, columnspan=2, sticky="w")

    # ---- 1. the name ----
    heading("Project name", 0)
    name = tk.StringVar(value=DEFAULT_PROJECT_NAME)
    name_entry = ttk.Entry(top, textvariable=name, width=46)
    name_entry.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(3, 14))

    # ---- 2. the diagrams: one row per diagram, each with an editable name ----
    heading("Diagrams in the project", 2)
    box = tk.Frame(top, bg=c["panel"], highlightthickness=1, highlightbackground=c["border"],
                   padx=8, pady=6)
    box.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(3, 8))
    none_yet = tk.Label(box, text="No diagrams yet. Add them with the buttons below.",
                        bg=c["panel"], fg=c["muted"], anchor="w")
    none_yet.pack(fill="x", pady=4)
    rows = []                                   # (frame, diagram type, name variable)

    def default_name(dtype):
        title = DIAGRAM_TYPES[dtype]["title"]
        used = {var.get() for _, _, var in rows}
        n = 1
        while "%s %d" % (title, n) in used:
            n += 1
        return "%s %d" % (title, n)

    def remove(item):
        item[0].destroy()
        rows.remove(item)
        if not rows:
            none_yet.pack(fill="x", pady=4)

    def add(dtype):
        none_yet.pack_forget()
        row = tk.Frame(box, bg=c["panel"])
        row.pack(fill="x", pady=2)
        tk.Label(row, image=icons.get(root, "d_" + dtype, 16, bg=c["panel"]),
                 bg=c["panel"]).pack(side="left", padx=(2, 6))
        # the kind of diagram stays readable whatever the diagram is called
        tk.Label(row, text=DIAGRAM_TYPES[dtype]["title"], width=21, anchor="w", bg=c["panel"],
                 fg=c["muted"]).pack(side="left", padx=(0, 6))
        var = tk.StringVar(value=default_name(dtype))
        entry = ttk.Entry(row, textvariable=var, width=26)
        entry.pack(side="left", fill="x", expand=True)
        item = (row, dtype, var)
        rows.append(item)
        IconButton(row, "close", lambda it=item: remove(it), "Remove this diagram", size=12,
                   pad=5).pack(side="left", padx=(6, 0))
        entry.focus_set()
        entry.select_range(0, "end")

    heading("Add a diagram", 4)
    adders = tk.Frame(top, bg=c["panel"])
    adders.grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 16))
    for dtype, info in DIAGRAM_TYPES.items():
        ttk.Button(adders, text=info["title"].replace(" diagram", ""), style="Mini.TButton",
                   image=icons.get(root, "d_" + dtype, 16, bg=c["panel2"]), compound="left",
                   command=lambda t=dtype: add(t)).pack(side="left", padx=(0, 6))

    # ---- 3. create / cancel ----
    def create(_=None):
        if not rows:
            messagebox.showinfo("New project", "Add at least one diagram to the project.",
                                parent=top)
            return
        items = [(dtype, var.get().strip() or default_name(dtype)) for _, dtype, var in rows]
        result.append((name.get().strip() or DEFAULT_PROJECT_NAME, items))
        top.destroy()

    ttk.Button(top, text="Cancel", command=top.destroy).grid(row=6, column=0, sticky="e",
                                                             padx=(0, 6))
    ttk.Button(top, text="Create", style="Accent.TButton", command=create).grid(row=6, column=1,
                                                                               sticky="e")
    top.columnconfigure(0, weight=1)
    top.bind("<Return>", create)
    top.bind("<Escape>", lambda e: top.destroy())

    top.update_idletasks()                      # centre it over the main window
    x = root.winfo_rootx() + (root.winfo_width() - top.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + max(20, (root.winfo_height() - top.winfo_reqheight()) // 3)
    top.geometry("+%d+%d" % (max(0, x), max(0, y)))
    name_entry.focus_set()
    name_entry.select_range(0, "end")
    top.wait_window()
    return result[0] if result else None
