"""Colours, fonts and ttk styling (light and dark theme)."""
import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

LIGHT = {
    "name": "light",
    "app": "#e4e7ed", "panel": "#ffffff", "panel2": "#f3f4f7",
    "border": "#d3d8e0", "text": "#1f2937", "muted": "#6b7280",
    "accent": "#2563eb", "accent_fg": "#ffffff", "accent_soft": "#dbe8fe",
    "hover": "#eceff4", "entry": "#ffffff",
    "canvas": "#fcfcfd", "grid": "#eef0f4", "grid_major": "#e1e5eb",
    "line": "#374151", "shape_bg": "#ffffff", "shadow": "#e1e5ec",
    "guide": "#e11d74", "danger": "#dc2626", "ok": "#16a34a",
    "f_class": "#d6e6ff", "f_interface": "#e6defd", "f_enum": "#fdecb8",
    "f_datatype": "#fbd9ea", "f_usecase": "#dff1ff", "f_boundary": "#f4f6fa",
    "f_lifeline": "#d6e6ff", "f_fragment": "#fdecb8", "f_action": "#e3e8ff",
    "f_state": "#d9f5e3", "f_decision": "#fdecb8", "f_note": "#fff6bf",
    "f_activation": "#e5e7eb", "f_actor": "#ffffff",
    "f_object": "#ffe7d1", "f_partition": "#f5f7fb", "f_region": "#fbfbfd",
    "f_composite": "#ecf7f0",
}

DARK = {
    "name": "dark",
    "app": "#121318", "panel": "#21232a", "panel2": "#2a2d35",
    "border": "#383c47", "text": "#e5e7eb", "muted": "#9ca3af",
    "accent": "#60a5fa", "accent_fg": "#0b1220", "accent_soft": "#1f3a5f",
    "hover": "#2e323c", "entry": "#1a1c22",
    "canvas": "#1a1b20", "grid": "#1f2127", "grid_major": "#292c35",
    "line": "#aab2c0", "shape_bg": "#2b2e36", "shadow": "#101115",
    "guide": "#f472b6", "danger": "#f87171", "ok": "#4ade80",
    "f_class": "#2b4a78", "f_interface": "#46397a", "f_enum": "#6b5a1f",
    "f_datatype": "#6e2f50", "f_usecase": "#244d6b", "f_boundary": "#1f2127",
    "f_lifeline": "#2b4a78", "f_fragment": "#6b5a1f", "f_action": "#35407a",
    "f_state": "#265a3c", "f_decision": "#6b5a1f", "f_note": "#5c5420",
    "f_activation": "#3a3e48", "f_actor": "#2b2e36",
    "f_object": "#6b4a2b", "f_partition": "#23262e", "f_region": "#1e2027",
    "f_composite": "#223a2c",
}

# elements that share the fill colour of another kind
FILL_ALIAS = {"callactivity": "f_action", "acceptevent": "f_action", "timeevent": "f_action",
              "sendsignal": "f_action", "submachine": "f_state", "constraint": "f_note",
              "pin": "f_object", "history": "f_decision", "deephistory": "f_decision"}

C = dict(LIGHT)          # the current theme; always the same dict object
FAMILY = "Helvetica"
PRESET_FILLS = ["#d6e6ff", "#d9f5e3", "#fdecb8", "#fbd9ea",
                "#e6defd", "#ffd9cc", "#e5e7eb", "#ffffff"]


def fill_of(kind, palette=None):
    """Default fill colour of an element kind in a palette (the current theme if none given)."""
    pal = C if palette is None else palette
    return pal.get(FILL_ALIAS.get(kind, "f_" + kind), pal["shape_bg"])


def set_theme(name):
    C.clear()
    C.update(DARK if name == "dark" else LIGHT)


def hex_to_rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def shade(h, f):
    """f < 1 darkens, f > 1 lightens."""
    r, g, b = hex_to_rgb(h)
    if f <= 1:
        r, g, b = (int(v * f) for v in (r, g, b))
    else:
        r, g, b = (int(v + (255 - v) * (f - 1)) for v in (r, g, b))
    return "#%02x%02x%02x" % (min(r, 255), min(g, 255), min(b, 255))


def mix(a, b, t):
    """Colour t of the way from a to b (t=0 -> a, t=1 -> b)."""
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    return "#%02x%02x%02x" % (int(ra + (rb - ra) * t), int(ga + (gb - ga) * t),
                              int(ba + (bb - ba) * t))


def text_on(fill, default):
    """Readable text colour for a custom fill colour."""
    try:
        r, g, b = hex_to_rgb(fill)
    except (ValueError, IndexError):
        return default
    return "#111827" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#f9fafb"


SCALE = 1.0      # display scaling: 1.0 = 96 dpi, 1.5 = Windows "150 %", ...


def px(n):
    """A pixel size designed for a 96 dpi screen, scaled to this display."""
    return int(round(n * SCALE))


def detect_scale(root):
    """Work out the display scaling. Set the environment variable UML_SCALE (for example
    UML_SCALE=1.5) to override it."""
    global SCALE
    s = None
    env = os.environ.get("UML_SCALE")
    if env:
        try:
            s = float(env)
        except ValueError:
            s = None
    if s is None:
        try:
            s = root.winfo_fpixels("1i") / 96.0
        except tk.TclError:
            s = 1.0
    SCALE = max(1.0, min(3.0, round(s * 4) / 4))
    root.tk.call("tk", "scaling", SCALE * 96 / 72)      # keeps point-sized fonts in step


def init_fonts(root):
    global FAMILY
    detect_scale(root)
    avail = set(tkfont.families(root))
    for name in ("Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Roboto",
                 "Noto Sans", "Open Sans", "Ubuntu", "Cantarell", "DejaVu Sans",
                 "Arial", "Helvetica"):
        if name in avail:
            FAMILY = name
            break
    for n in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
              "TkCaptionFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(n).configure(family=FAMILY, size=10)
        except Exception:
            pass
    tkfont.nametofont("TkHeadingFont").configure(weight="bold")


def font(size_px, style="", raw=False):
    """A Tk font tuple with the size in pixels (negative = pixels). The size is for a
    96 dpi screen and is scaled to the display unless raw=True (the canvas already
    includes the display scale in its zoom)."""
    size = -max(1, int(round(size_px * (1 if raw else SCALE))))
    return (FAMILY, size, style) if style else (FAMILY, size)


def apply_style(root):
    c = C
    st = ttk.Style(root)
    st.theme_use("clam")
    root.configure(bg=c["app"])
    st.configure(".", background=c["panel"], foreground=c["text"],
                 fieldbackground=c["entry"], bordercolor=c["border"],
                 lightcolor=c["border"], darkcolor=c["border"],
                 troughcolor=c["panel2"], focuscolor=c["panel"],
                 font="TkDefaultFont")
    st.configure("TFrame", background=c["panel"])
    st.configure("TLabel", background=c["panel"], foreground=c["text"])
    st.configure("TSeparator", background=c["border"])

    for name in ("TEntry", "TSpinbox"):
        st.configure(name, padding=(px(6), px(4)), fieldbackground=c["entry"],
                     foreground=c["text"], insertcolor=c["text"],
                     bordercolor=c["border"], lightcolor=c["entry"],
                     darkcolor=c["entry"], arrowcolor=c["muted"],
                     background=c["panel2"])
        st.map(name, bordercolor=[("focus", c["accent"])],
               lightcolor=[("focus", c["accent"])],
               darkcolor=[("focus", c["accent"])])

    st.configure("TCombobox", padding=(px(6), px(4)), fieldbackground=c["entry"],
                 background=c["panel2"], foreground=c["text"],
                 arrowcolor=c["muted"], bordercolor=c["border"],
                 lightcolor=c["entry"], darkcolor=c["entry"],
                 selectbackground=c["entry"], selectforeground=c["text"],
                 insertcolor=c["text"])
    st.map("TCombobox", fieldbackground=[("readonly", c["entry"])],
           background=[("active", c["hover"])],
           bordercolor=[("focus", c["accent"])],
           lightcolor=[("focus", c["accent"])],
           darkcolor=[("focus", c["accent"])],
           foreground=[("readonly", c["text"])],
           selectbackground=[("readonly", c["entry"])],
           selectforeground=[("readonly", c["text"])])
    root.option_add("*TCombobox*Listbox.background", c["entry"])
    root.option_add("*TCombobox*Listbox.foreground", c["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", c["accent_fg"])
    root.option_add("*TCombobox*Listbox.borderWidth", 0)

    st.configure("TButton", padding=(px(10), px(4)), background=c["panel2"],
                 foreground=c["text"], bordercolor=c["border"],
                 lightcolor=c["panel2"], darkcolor=c["panel2"],
                 focuscolor=c["panel2"], relief="flat")
    st.map("TButton", background=[("pressed", c["border"]), ("active", c["hover"])],
           lightcolor=[("pressed", c["border"]), ("active", c["hover"])],
           darkcolor=[("pressed", c["border"]), ("active", c["hover"])])
    st.configure("Mini.TButton", padding=(px(6), px(2)))
    st.configure("Accent.TButton", background=c["accent"], foreground=c["accent_fg"],
                 bordercolor=c["accent"], lightcolor=c["accent"], darkcolor=c["accent"])
    st.map("Accent.TButton",
           background=[("pressed", shade(c["accent"], 0.75)),
                       ("active", shade(c["accent"], 0.88))],
           lightcolor=[("active", shade(c["accent"], 0.88))],
           darkcolor=[("active", shade(c["accent"], 0.88))])

    for name in ("TCheckbutton", "TRadiobutton"):
        st.configure(name, background=c["panel"], foreground=c["text"],
                     focuscolor=c["panel"], indicatorbackground=c["entry"],
                     indicatorforeground=c["accent_fg"],
                     upperbordercolor=c["border"], lowerbordercolor=c["border"],
                     indicatormargin=(0, 0, px(6), 0))
        st.map(name, background=[("active", c["panel"])],
               indicatorbackground=[("selected", c["accent"]),
                                    ("!selected", c["entry"])],
               upperbordercolor=[("selected", c["accent"])],
               lowerbordercolor=[("selected", c["accent"])])

    for orient in ("Vertical", "Horizontal"):
        st.layout("%s.TScrollbar" % orient, [
            ("%s.Scrollbar.trough" % orient, {"sticky": "nswe", "children": [
                ("%s.Scrollbar.thumb" % orient, {"expand": "1", "sticky": "nswe"})]})])
    st.configure("TScrollbar", background=c["border"], troughcolor=c["panel"],
                 bordercolor=c["panel"], lightcolor=c["border"],
                 darkcolor=c["border"], gripcount=0, width=px(9))
    st.map("TScrollbar", background=[("active", c["muted"]), ("pressed", c["muted"])],
           lightcolor=[("active", c["muted"])], darkcolor=[("active", c["muted"])])

    st.configure("Treeview", background=c["panel"], fieldbackground=c["panel"],
                 foreground=c["text"], rowheight=px(25), borderwidth=0, relief="flat",
                 lightcolor=c["panel"], darkcolor=c["panel"], bordercolor=c["panel"])
    st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.map("Treeview", background=[("selected", c["accent_soft"])],
           foreground=[("selected", c["text"])])

    st.configure("TPanedwindow", background=c["app"])
