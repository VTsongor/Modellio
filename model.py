"""Data model of the UML editor (no tkinter in this file).

A Project holds Diagrams, a Diagram holds Shapes (elements) and Links.
Class members are plain dicts so they are easy to edit and to save as JSON.
"""
import copy
import json
import math
import re

LINE_H = 17                                  # set by the app from the font
MEASURE = lambda text, bold=False: len(text) * 7   # replaced by the app
FIT_ALL = False      # the "fit elements to their text" switch (the app copies Project.fit_text here)

PRIMITIVES = ["int", "long", "short", "byte", "float", "double", "boolean",
              "char", "String", "Date", "Object", "void",
              "integer", "bool", "string"]      # the last three are the names the lecture uses
VISIBILITY = [("+", "public"), ("-", "private"), ("#", "protected"),
              ("~", "package")]
CLASS_LIKE = ("class", "interface", "enum", "datatype")
FRAGMENT_OPERATORS = ["alt", "opt", "loop", "par"]      # the ones taught (EA03 p.40)

# ---------------------------------------------------------------------------
# Element kinds.  geom: how a link leaves the shape.  container: drawn at the
# back and only clickable on its border/title.  fixed: cannot be resized.
# named: has an editable name (shown in the model tree, renamed in place).
# ---------------------------------------------------------------------------
SHAPE_KINDS = {
    "class": {"title": "Class", "w": 160, "h": 90, "geom": "rect", "name": "Class",
              "numbered": True, "named": True},
    "interface": {"title": "Interface", "w": 160, "h": 70, "geom": "rect",
                  "name": "Interface", "numbered": True, "named": True},
    "enum": {"title": "Enumeration", "w": 150, "h": 80, "geom": "rect",
             "name": "Enum", "numbered": True, "named": True},
    "datatype": {"title": "Data type", "w": 150, "h": 70, "geom": "rect",
                 "name": "DataType", "numbered": True, "named": True},
    "actor": {"title": "Actor", "w": 70, "h": 100, "geom": "rect",
              "name": "Actor", "numbered": True, "named": True},
    "usecase": {"title": "Use case", "w": 160, "h": 70, "geom": "ellipse",
                "name": "UseCase", "numbered": True, "named": True},
    "boundary": {"title": "System boundary", "w": 340, "h": 280, "geom": "rect",
                 "name": "System", "container": True, "named": True},
    "lifeline": {"title": "Lifeline", "w": 120, "h": 330, "geom": "rect",
                 "name": "Lifeline", "numbered": True, "named": True},
    "activation": {"title": "Activation box", "w": 14, "h": 80, "geom": "rect",
                   "name": ""},
    "fragment": {"title": "Combined fragment", "w": 300, "h": 160, "geom": "rect",
                 "name": "alt", "container": True, "named": True},
    "initial": {"title": "Initial node", "w": 26, "h": 26, "geom": "ellipse",
                "name": "", "fixed": True},
    "final": {"title": "Final node", "w": 32, "h": 32, "geom": "ellipse",
              "name": "", "fixed": True},
    "flowfinal": {"title": "Flow final", "w": 30, "h": 30, "geom": "ellipse",
                  "name": "", "fixed": True},
    "action": {"title": "Action", "w": 150, "h": 60, "geom": "rect",
               "name": "Action", "numbered": True, "named": True},
    "decision": {"title": "Decision / merge", "w": 54, "h": 54, "geom": "diamond",
                 "name": ""},
    "fork": {"title": "Fork / join", "w": 120, "h": 8, "geom": "rect", "name": ""},
    "state": {"title": "State", "w": 150, "h": 66, "geom": "rect",
              "name": "State", "numbered": True, "named": True},
    # --- activity diagram: events, objects, partitions
    "callactivity": {"title": "Call activity", "w": 150, "h": 60, "geom": "rect",
                     "name": "Activity", "numbered": True, "named": True},
    "acceptevent": {"title": "Accept event", "w": 140, "h": 50, "geom": "rect",
                    "name": "Event", "numbered": True, "named": True},
    "timeevent": {"title": "Accept time event", "w": 140, "h": 46, "geom": "rect",
                  "name": "Timeout", "named": True},
    "sendsignal": {"title": "Send signal", "w": 140, "h": 50, "geom": "rect",
                   "name": "Signal", "numbered": True, "named": True},
    "object": {"title": "Object node", "w": 120, "h": 46, "geom": "rect",
               "name": "Object", "numbered": True, "named": True},
    "pin": {"title": "Pin", "w": 14, "h": 14, "geom": "rect", "name": "",
            "named": True, "fixed": True},
    "partition": {"title": "Partition (swimlane)", "w": 230, "h": 400, "geom": "rect",
                  "name": "Partition", "numbered": True, "named": True, "container": True},
    "region": {"title": "Interruptible region", "w": 280, "h": 170, "geom": "rect",
               "name": "", "named": True, "container": True},
    # --- state machine: more states and pseudo-states
    "composite": {"title": "Composite state", "w": 380, "h": 240, "geom": "rect",
                  "name": "Composite", "numbered": True, "named": True,
                  "container": True, "linkable": True},
    "submachine": {"title": "Submachine state", "w": 170, "h": 66, "geom": "rect",
                   "name": "Submachine", "numbered": True, "named": True},
    "history": {"title": "History (shallow, H)", "w": 28, "h": 28, "geom": "ellipse",
                "name": "", "fixed": True},
    "deephistory": {"title": "History (deep, H*)", "w": 28, "h": 28, "geom": "ellipse",
                    "name": "", "fixed": True},
    "entrypoint": {"title": "Entry point", "w": 18, "h": 18, "geom": "ellipse",
                   "name": "Enter", "named": True, "fixed": True},
    "exitpoint": {"title": "Exit point", "w": 18, "h": 18, "geom": "ellipse",
                  "name": "Leave", "named": True, "fixed": True},
    "terminate": {"title": "Terminate", "w": 24, "h": 24, "geom": "ellipse",
                  "name": "", "fixed": True},
    # not an element: a tool that puts a region (a dashed divider) into the state clicked on
    "stateregion": {"title": "Region", "w": 0, "h": 0, "geom": "rect", "name": "",
                    "tool": True},
    "note": {"title": "Note", "w": 150, "h": 70, "geom": "rect", "name": ""},
    "constraint": {"title": "Constraint", "w": 200, "h": 56, "geom": "rect", "name": ""},
}

NOTE_KINDS = ("note", "constraint")
# small shapes that sit on the border of another shape (drawn in front, move with it)
BORDER_KINDS = ("pin", "entrypoint", "exitpoint")
ACTIVITY_NODES = ("action", "callactivity", "acceptevent", "sendsignal", "timeevent",
                  "object")
STATE_NODES = ("state", "composite", "submachine")
# which elements a border element (pin, entry / exit point) can sit on
PIN_HOSTS = tuple(k for k in ACTIVITY_NODES if k != "object")
BORDER_HOSTS = {"pin": PIN_HOSTS, "entrypoint": STATE_NODES, "exitpoint": STATE_NODES}
# what an element can hold when something is placed with a click inside it
STATE_CHILDREN = ("state", "composite", "submachine", "initial", "final", "terminate",
                  "decision", "fork", "history", "deephistory")
ACTIVITY_CHILDREN = ("initial", "action", "callactivity", "decision", "fork", "final",
                     "flowfinal", "acceptevent", "timeevent", "sendsignal", "object")
HOLDERS = {"state": STATE_CHILDREN, "composite": STATE_CHILDREN,
           "partition": ACTIVITY_CHILDREN, "region": ACTIVITY_CHILDREN,
           "boundary": ("usecase",)}
REGION_H = 90          # height of a region that is added to a state (room for a state in it)
REGION_MIN = 24        # no region is made thinner than this
MAX_REGIONS = 20

LINK_KINDS = {
    "association": {"title": "Association", "dash": False, "src": "none", "dst": "none", "label": ""},
    "aggregation": {"title": "Aggregation", "dash": False, "src": "diamond", "dst": "none", "label": ""},
    "composition": {"title": "Composition", "dash": False, "src": "fdiamond", "dst": "none", "label": ""},
    "generalization": {"title": "Generalization", "dash": False, "src": "none", "dst": "tri", "label": ""},
    "realization": {"title": "Realization", "dash": True, "src": "none", "dst": "tri", "label": ""},
    "dependency": {"title": "Dependency", "dash": True, "src": "none", "dst": "open", "label": ""},
    "include": {"title": "Include", "dash": True, "src": "none", "dst": "open", "label": ""},
    "extend": {"title": "Extend", "dash": True, "src": "none", "dst": "open", "label": ""},
    "sync": {"title": "Synchronous message", "dash": False, "src": "none", "dst": "filled", "label": "message"},
    "async": {"title": "Asynchronous message", "dash": False, "src": "none", "dst": "open", "label": "signal"},
    "return": {"title": "Return message", "dash": True, "src": "none", "dst": "open", "label": ""},
    "create": {"title": "Create message", "dash": False, "src": "none", "dst": "open", "label": ""},
    "destroy": {"title": "Destroy message", "dash": False, "src": "none", "dst": "open", "label": ""},
    "objectflow": {"title": "Object flow", "dash": False, "src": "none", "dst": "open", "label": ""},
    "exception": {"title": "Exception flow", "dash": False, "src": "none", "dst": "open", "label": ""},
    "flow": {"title": "Control flow", "dash": False, "src": "none", "dst": "open", "label": ""},
    "transition": {"title": "Transition", "dash": False, "src": "none", "dst": "open", "label": ""},
    "notelink": {"title": "Note link", "dash": True, "src": "none", "dst": "none", "label": ""},
}

END_KINDS = ("association", "aggregation", "composition")   # have roles / multiplicities

DIAGRAM_TYPES = {
    "class": {"title": "Class diagram", "link_group": "Relationships",
              "shapes": ["class", "interface", "enum", "datatype"],
              "links": ["association", "aggregation", "composition",
                        "generalization", "realization", "dependency"]},
    "usecase": {"title": "Use case diagram", "link_group": "Relationships",
                "shapes": ["actor", "usecase", "boundary"],
                "links": ["association", "include", "extend", "generalization"]},
    "sequence": {"title": "Sequence diagram", "link_group": "Messages",
                 "shapes": ["lifeline", "activation", "fragment"],
                 "links": ["sync", "async", "return", "create", "destroy"]},
    "activity": {"title": "Activity diagram", "link_group": "Flows",
                 "groups": [("Nodes", ["initial", "action", "callactivity", "decision",
                                       "fork", "final", "flowfinal"]),
                            ("Events and signals", ["acceptevent", "timeevent",
                                                    "sendsignal"]),
                            ("Objects", ["object", "pin"]),
                            ("Partitions and regions", ["partition", "region"])],
                 "links": ["flow", "objectflow", "exception"]},
    "state": {"title": "State machine diagram", "link_group": "Transitions",
              "groups": [("States", ["state", "composite", "submachine", "stateregion"]),
                         ("Pseudo-states", ["initial", "final", "terminate", "decision",
                                            "fork", "history", "deephistory"]),
                         ("Entry and exit points", ["entrypoint", "exitpoint"])],
              "links": ["transition"]},
}
for _info in DIAGRAM_TYPES.values():           # "shapes" is always the flat list
    if "groups" in _info:
        _info["shapes"] = [k for _t, ks in _info["groups"] for k in ks]


def shape_groups(dtype):
    """[(group title, [shape kinds])] used by the palette and the Insert menu."""
    info = DIAGRAM_TYPES[dtype]
    return info.get("groups") or [("Elements", info["shapes"])]
COMMON_SHAPES = ["note", "constraint"]
COMMON_LINKS = ["notelink"]

SHAPE_PROPS = {
    "name": "", "doc": "", "stereo": "", "abstract": False,
    "attrs": [], "ops": [], "literals": [], "typ": "",
    "operands": [{"guard": ""}], "entry": "", "doact": "", "exit": "",
    "fill": None, "line": None, "show_attrs": True, "show_ops": True,
    "regions": 1, "ext_points": [],
    "cuts": [],          # state: where regions 2..n begin (px below the title band); [] = evenly
    "host": None,        # activation box: the id of the lifeline it sits on;
                         # pin / entry / exit point: the id of the element it sits on
    "side": "left",      # pin / entry / exit point: the border it sits on (left right top bottom)
    "pos": 0.5,          # ... and how far along that border (0 .. 1)
    "dir": "in",         # pin: "in" (input) or "out" (output)
    "manual": False,     # made smaller than its text by hand: keep that size (switch off)
    "free": None,        # [w, h] the element had before the switch fitted it (to go back)
}
LINK_PROPS = {
    "label": None, "args": "", "guard": "", "action": "",
    "src_label": "", "dst_label": "", "src_role": "", "dst_role": "",
    "nav": "none", "doc": "", "bends": [], "y": 0, "line": None,
    "src_vis": "", "dst_vis": "", "src_qual": "", "dst_qual": "",
    # where on the shape the line is fastened: [fx, fy] as fractions of the shape's box
    # (None = not fixed yet). The point moves and scales with the shape and never re-aims.
    "src_anchor": None, "dst_anchor": None,
    "reply": None,       # synchronous call: the id of the return message that belongs to it
}


# ---------------------------------------------------------------------------
# Class members: text form, parsing and factories
# ---------------------------------------------------------------------------
def new_attr(n=1):
    return {"vis": "-", "name": "attribute%d" % n, "type": "int", "mult": "",
            "default": "", "static": False, "readonly": False}


def new_op(n=1):
    return {"vis": "+", "name": "operation%d" % n, "params": [], "ret": "void",
            "static": False, "abstract": False}


def new_param(n=1):
    return {"name": "param%d" % n, "type": "int", "default": ""}


def new_literal(n=1):
    return {"name": "LITERAL%d" % n}


def new_operand(n=1):
    return {"guard": "" if n == 1 else "else"}


def attr_text(a):
    s = "%s %s" % (a["vis"], a["name"])
    if a["type"]:
        s += " : " + a["type"]
    if a["mult"]:
        s += " [%s]" % a["mult"]
    if a["default"]:
        s += " = " + a["default"]
    if a.get("readonly"):
        s += " {readOnly}"
    return s


def param_text(p):
    s = "%s : %s" % (p["name"], p["type"]) if p["type"] else p["name"]
    if p["default"]:
        s += " = " + p["default"]
    return s


def op_text(o):
    s = "%s %s(%s)" % (o["vis"], o["name"], ", ".join(param_text(p) for p in o["params"]))
    if o["ret"]:
        s += " : " + o["ret"]
    return s


def _split_top(text):
    """Split at commas that are not inside <> or []."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch in "<[(":
            depth += 1
        elif ch in ">])":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


_ATTR_RE = re.compile(r"^\s*([+\-#~])?\s*(\w+)\s*(?::\s*([^=\[]+?))?\s*"
                      r"(?:\[([^\]]*)\])?\s*(?:=\s*(.+?))?\s*$")
_OP_RE = re.compile(r"^\s*([+\-#~])?\s*(\w+)\s*\((.*)\)\s*(?::\s*(.+?))?\s*$")
# the way it is written in C#: the return type first, then the name   ->  int Add(int a, string b)
_OP_C_RE = re.compile(r"^\s*([+\-#~])?\s*(\w+)\s+(\w+)\s*\((.*)\)\s*$")
_OP_NAME_RE = re.compile(r"^\s*([+\-#~])?\s*(\w+)\s*$")           # just a name: vakul
_ATTR_C_RE = re.compile(r"^\s*([+\-#~])?\s*(\w+)\s+(\w+)\s*(?:=\s*(.+?))?\s*$")   # int age = 18
_PARAM_C_RE = re.compile(r"^\s*(\w+)\s+(\w+)\s*(?:=\s*(.+?))?\s*$")                # int a


def parse_attr(text):
    """'+ name : String [0..1] = "x"'  ->  attribute dict (or None)."""
    c = _ATTR_C_RE.match(text)
    if c and ":" not in text:                     # C# order: type first, name second
        vis, typ, name, default = c.groups()
        return {"vis": vis or "-", "name": name, "type": typ, "mult": "",
                "default": default or "", "static": False, "readonly": False}
    m = _ATTR_RE.match(text)
    if not m:
        return None
    vis, name, typ, mult, default = m.groups()
    return {"vis": vis or "-", "name": name, "type": (typ or "int").strip(),
            "mult": mult or "", "default": default or "", "static": False,
            "readonly": False}


# ---- getters and setters of an attribute ------------------------------------------------------
# "Add getter and setter" writes getX() and setX(value) into the class. These helpers find
# those two operations again later, so a change of the attribute's type can be carried over.
# Nothing is stored for this: an operation counts as an accessor when its name and its type
# still look the way the generated one does, so it works on old files and after undo as well.

def accessor_names(a):
    cap = a["name"][:1].upper() + a["name"][1:]
    return "get" + cap, "set" + cap


def getter_type(type_):
    """The return type written into a generated getter: the attribute's type."""
    return type_ or ""


def setter_type(type_):
    """The type of the 'value' parameter written into a generated setter."""
    return type_ or ""


def make_getter(a):
    return {"vis": "+", "name": accessor_names(a)[0], "params": [], "ret": getter_type(a["type"]),
            "static": bool(a.get("static")), "abstract": False}


def make_setter(a):
    return {"vis": "+", "name": accessor_names(a)[1],
            "params": [{"name": "value", "type": setter_type(a["type"]), "default": ""}],
            "ret": "void", "static": bool(a.get("static")), "abstract": False}


def find_getter(s, a, type_=None):
    """The getter of attribute a in shape s (if type_ is given: only one that returns it)."""
    if not a["name"]:
        return None
    name = accessor_names(a)[0]
    for o in s.ops:
        if o["name"] == name and not o["params"] and (type_ is None or o["ret"] == getter_type(type_)):
            return o
    return None


def find_setter(s, a, type_=None):
    if not a["name"]:
        return None
    name = accessor_names(a)[1]
    for o in s.ops:
        if (o["name"] == name and len(o["params"]) == 1
                and (type_ is None or o["params"][0]["type"] == setter_type(type_))):
            return o
    return None


def retype_accessors(s, a, old_type, new_type):
    """Carry a type change of attribute a over to its getter and setter.

    Only operations that still look generated (right name, right old type) are touched;
    one the user changed by hand is left alone. Returns the names of the changed operations.
    """
    changed = []
    g = find_getter(s, a, old_type)
    if g is not None and g["ret"] != getter_type(new_type):
        g["ret"] = getter_type(new_type)
        changed.append(g["name"])
    st = find_setter(s, a, old_type)
    if st is not None and st["params"][0]["type"] != setter_type(new_type):
        st["params"][0]["type"] = setter_type(new_type)
        changed.append(st["name"])
    return changed


def setter_warning(s, a):
    """Text warning that a read-only attribute has a setter, or '' if it is fine.
    (A static attribute may have a static setter, so that is not a problem.)"""
    if not a.get("readonly"):
        return ""
    st = find_setter(s, a)
    if st is None:
        return ""
    return ("A read-only attribute should have no setter, but %s() exists. It was left in place - "
            "delete it from the Operations list if you do not want it." % st["name"])


def parse_param(text):
    c = _PARAM_C_RE.match(text)
    if c and ":" not in text:                     # C# order: 'int a'
        return {"name": c.group(2), "type": c.group(1), "default": c.group(3) or ""}
    m = re.match(r"^\s*(\w+)\s*(?::\s*([^=]+?))?\s*(?:=\s*(.+?))?\s*$", text)
    if not m:
        return None
    return {"name": m.group(1), "type": (m.group(2) or "int").strip(),
            "default": m.group(3) or ""}


def parse_op(text):
    """'+ getName(id : int, deep : boolean) : String'  ->  operation dict."""
    m = _OP_RE.match(text)
    if not m:
        c = _OP_C_RE.match(text)
        if c:                                     # 'void Run()', 'int Add(int a, int b)'
            vis, ret, name, params = c.groups()
            m = None
        else:
            n = _OP_NAME_RE.match(text)           # 'vakul'  ->  vakul()
            if not n:
                return None
            vis, name = n.groups()
            return {"vis": vis or "+", "name": name, "params": [], "ret": "void",
                    "static": False, "abstract": False}
    else:
        vis, name, params, ret = m.groups()
    plist = []
    for part in _split_top(params):
        p = parse_param(part)
        if p is None:
            return None
        plist.append(p)
    return {"vis": vis or "+", "name": name, "params": plist,
            "ret": (ret or "void").strip(), "static": False, "abstract": False}


def stereotype_of(s):
    if s.kind == "interface":
        return "interface"
    if s.kind == "enum":
        return "enumeration"
    if s.kind == "datatype":
        return "dataType"
    return s.stereo.strip()


def class_layout(s):
    """(header height, stereotype, sections) of a class-like box."""
    stereo = stereotype_of(s)
    head = 30 + (LINE_H - 2 if stereo else 0)
    secs = []
    if s.kind == "enum":
        secs.append({"key": "literals", "rows": [(l["name"], "") for l in s.literals]})
    else:
        if s.kind in ("class", "datatype") and s.show_attrs:
            secs.append({"key": "attrs", "rows": [
                (attr_text(a), "underline" if a.get("static") else "") for a in s.attrs]})
        if s.kind in ("class", "interface", "datatype") and s.show_ops:
            secs.append({"key": "ops", "rows": [
                (op_text(o), " ".join(x for x, on in (
                    ("underline", o.get("static")),
                    ("italic", o.get("abstract") or s.kind == "interface")) if on))
                for o in s.ops]})
    for sec in secs:
        sec["h"] = max(24, LINE_H * len(sec["rows"]) + 12)
    return head, stereo, secs


def member_rows(s):
    """[(key, index, top, bottom)] of the attribute / operation / literal rows of a class-like
    element; top and bottom are measured from the top of the element."""
    if s.kind not in CLASS_LIKE:
        return []
    head, _stereo, secs = class_layout(s)
    rows, y = [], head
    for sec in secs:
        for i in range(len(sec["rows"])):
            rows.append((sec["key"], i, y + 6 + i * LINE_H, y + 6 + (i + 1) * LINE_H))
        y += sec["h"]
    return rows


def member_at(s, px, py):
    """(key, index) of the row of a class-like element at (px, py), or None."""
    if not (s.x <= px <= s.x + s.w):
        return None
    rel = py - s.y
    for key, i, top, bottom in member_rows(s):
        if top <= rel < bottom and top < s.h:
            return (key, i)
    return None


def operand_splits(s):
    """Heights (from the top of a combined fragment) where operands 2..n begin.
    Operands start out equally tall; dragging a divider stores it as "at" (0..1)."""
    n = len(s.operands)
    if n <= 1:
        return []
    ats = [op.get("at") for op in s.operands[1:]]
    ok = (all(isinstance(a, (int, float)) and 0 < a < 1 for a in ats) and
          all(a < b for a, b in zip(ats, ats[1:])))
    if ok:
        return [a * s.h for a in ats]
    return [s.h * i / n for i in range(1, n)]


def state_lines(s):
    out = []
    for key, label in (("entry", "entry"), ("doact", "do"), ("exit", "exit")):
        if getattr(s, key).strip():
            out.append("%s / %s" % (label, getattr(s, key).strip()))
    return out


# ---------------------------------------------------------------------------
class Shape:
    nested = 0        # how many elements lie inside this one (set by Diagram.refresh)

    def __init__(self, sid, kind, x, y, w=None, h=None, fit=True, **props):
        info = SHAPE_KINDS[kind]
        self.id = sid
        self.kind = kind
        self.x = x
        self.y = y
        self.w = info["w"] if w is None else w
        self.h = info["h"] if h is None else h
        for key, default in SHAPE_PROPS.items():
            setattr(self, key, copy.deepcopy(props.get(key, default)))
        if "name" not in props:
            self.name = info["name"]
        if kind == "note" and "doc" not in props:
            self.doc = "Note"
        if fit:
            self.fit()

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def fit_need(self):
        """The size this element needs to show all of its text: (width, height, height_is_exact).
        A width or height of None means that this kind of element has no such need."""
        nw = nh = None
        exact = False
        if self.kind in CLASS_LIKE:
            head, stereo, secs = class_layout(self)
            nh, exact = head + sum(sec["h"] for sec in secs), True
            need = [110, MEASURE(self.name, True) + 28]
            if stereo:
                need.append(MEASURE("«%s»" % stereo) + 24)
            for sec in secs:
                need += [MEASURE(t) + 20 for t, _ in sec["rows"]]
            nw = max(need)
        elif self.kind == "state" and not self.compound():
            lines = state_lines(self)
            if lines:
                nh = 34 + LINE_H * len(lines) + 8
                nw = max(MEASURE(t) for t in lines) + 24
        elif self.kind == "lifeline":
            nw = MEASURE(self.display_name(), True) + 24
        elif self.kind in ("composite", "state"):          # (a state with regions / content)
            lines = state_lines(self)
            nw = max([MEASURE(self.name, True) + 40] + [MEASURE(t) + 40 for t in lines])
            cuts = self.stored_cuts()
            nh = self.state_head() + (cuts[-1] + 40 if cuts else 40 * max(1, self.regions))
        elif self.kind == "submachine":
            nw = MEASURE(self.display_name(), True) + 56
        elif self.kind == "object":
            nw = MEASURE(self.display_name(), True) + 24
        elif self.kind in ("acceptevent", "sendsignal", "callactivity"):
            nw = MEASURE(self.name, True) + 50
        elif self.kind == "usecase" and self.ext_points:
            rows = ["extension points"] + [e["name"] for e in self.ext_points]
            nh = LINE_H * (len(rows) + 1) + 40
            nw = max(MEASURE(r) for r in rows + [self.name]) + 56
        elif self.kind == "actor" and self.stereo.strip():
            nh = 118
        return nw, nh, exact

    def fitted(self, w, h):
        """The size (w, h) would become if it were fitted to the text."""
        nw, nh, exact = self.fit_need()
        if nw is not None:
            w = max(w, nw)
        if nh is not None:
            h = nh if exact else max(h, nh)
        return w, h

    def fit(self):
        """Grow the shape so that its text fits - unless it was made smaller by hand and the
        'fit elements to their text' switch is off."""
        if self.manual and not FIT_ALL:
            return
        self.w, self.h = self.fitted(self.w, self.h)

    def cuts_text(self):
        """True if the current size is too small for the text."""
        nw, nh, _ = self.fit_need()
        return (nw is not None and self.w < nw) or (nh is not None and self.h < nh)

    def show_new_row(self):
        """Something was added to one of this element's lists (attribute, operation ...): make the
        element tall enough to show it, even if it was cut shorter. The width is left as it is."""
        _, nh, _ = self.fit_need()
        if nh is not None and self.h < nh:
            self.h = nh
        if self.manual:                       # still too narrow? then it stays "cut by hand"
            self.manual = self.cuts_text()

    def sized_by_hand(self):
        """Call after the user resized the element: remember whether it now cuts its text."""
        if not FIT_ALL:
            self.manual = self.cuts_text()

    def display_name(self):
        if self.kind in ("lifeline", "submachine", "object") and self.typ:
            return "%s : %s" % (self.name, self.typ)
        return self.name

    # ---- states with regions / content -------------------------------------------------
    def compound(self):
        """True for a state drawn with its name on top and a body below (a composite state, or a
        simple state that has regions or something inside it)."""
        return self.kind == "composite" or (
            self.kind == "state" and (self.regions > 1 or self.nested > 0))

    def state_head(self):
        """Height of the title band (name + entry / do / exit lines) of a compound state."""
        return 34 + LINE_H * len(state_lines(self))

    def stored_cuts(self):
        """The dragged region dividers, if they are usable (right number, rising order)."""
        n = max(1, self.regions)
        c = self.cuts
        if (n > 1 and len(c) == n - 1 and all(isinstance(v, (int, float)) and v > 0 for v in c)
                and all(a < b for a, b in zip(c, c[1:]))):
            return list(c)
        return None

    def region_cuts(self):
        """Where regions 2..n of a state begin, in px below its title band. Evenly spaced until
        a divider is dragged (or a region is added); never closer than REGION_MIN."""
        n = max(1, self.regions)
        if n == 1:
            return []
        body = max(1.0, self.h - self.state_head())
        c = self.stored_cuts()
        if c:
            out, limit = [], body
            for v in reversed(c):
                v = min(v, limit - REGION_MIN)
                out.insert(0, v)
                limit = v
            if out[0] > 0:
                return out
        return [body * i / n for i in range(1, n)]

    def region_at(self, y):
        """0-based number of the region of this state that height y (canvas units) lies in."""
        cuts = self.region_cuts()
        off = y - self.y - self.state_head()
        return sum(1 for c in cuts if off >= c)

    def title_band(self):
        """('top' | 'left', size): the strip of a container that reacts to clicks."""
        k = self.kind
        if k == "partition":
            return ("left", 28) if self.w > self.h else ("top", 28)
        if k == "composite" or (k == "state" and self.compound()):
            return ("top", self.state_head())
        if k == "region":
            return ("top", 22)
        return ("top", 26)

    def contains(self, px, py):
        return (self.x <= px <= self.x + self.w and
                self.y <= py <= self.y + self.h)

    def hit(self, px, py):
        """Like contains(), but containers only react on border and title."""
        if self.kind == "activation":          # a thin box: allow a few pixels on both sides
            return self.x - 5 <= px <= self.x + self.w + 5 and self.y <= py <= self.y + self.h
        if not self.contains(px, py):
            return False
        if SHAPE_KINDS[self.kind].get("container"):
            band = 8
            side, size = self.title_band()
            in_title = (px <= self.x + size) if side == "left" else (py <= self.y + size)
            return (in_title or px <= self.x + band or
                    px >= self.x + self.w - band or py >= self.y + self.h - band)
        return True

    def edge_point(self, tx, ty):
        if self.kind == "fork":
            # synchronization bars: attach straight above/below (or beside) the other end
            if self.w >= self.h:
                px = min(max(tx, self.x + 6), self.x + self.w - 6)
                return (px, self.y if ty < self.cy else self.y + self.h)
            py = min(max(ty, self.y + 6), self.y + self.h - 6)
            return (self.x if tx < self.cx else self.x + self.w, py)
        dx, dy = tx - self.cx, ty - self.cy
        if dx == 0 and dy == 0:
            return (self.cx, self.cy)
        hw, hh = self.w / 2, self.h / 2
        geom = SHAPE_KINDS[self.kind]["geom"]
        if geom == "ellipse":
            t = 1 / math.sqrt((dx / hw) ** 2 + (dy / hh) ** 2)
        elif geom == "diamond":
            t = 1 / (abs(dx) / hw + abs(dy) / hh)
        else:
            t = min(hw / abs(dx) if dx else math.inf,
                    hh / abs(dy) if dy else math.inf)
        return (self.cx + dx * t, self.cy + dy * t)

    def anchor_point(self, a):
        """Absolute position of a stored anchor [fx, fy]."""
        return (self.x + a[0] * self.w, self.y + a[1] * self.h)

    def to_anchor(self, px, py):
        """The anchor for the point of the border that lies towards (px, py)."""
        bx, by = self.edge_point(px, py)
        return [(bx - self.x) / self.w if self.w else 0.5,
                (by - self.y) / self.h if self.h else 0.5]

    def handles(self):
        """Resize handles: name -> (x, y)."""
        x, y, w, h = self.x, self.y, self.w, self.h
        if SHAPE_KINDS[self.kind].get("fixed"):
            return {}
        if self.kind == "activation":            # taller / shorter, and a little wider / narrower
            return {"n": (x + w / 2, y), "s": (x + w / 2, y + h), "w": (x, y + h / 2),
                    "e": (x + w, y + h / 2)}
        if self.kind in CLASS_LIKE and FIT_ALL:    # fitted to the text: only the width is free
            return {"w": (x, y + h / 2), "e": (x + w, y + h / 2)}
        return {"nw": (x, y), "n": (x + w / 2, y), "ne": (x + w, y),
                "e": (x + w, y + h / 2), "se": (x + w, y + h),
                "s": (x + w / 2, y + h), "sw": (x, y + h), "w": (x, y + h / 2)}

    def to_dict(self):
        d = {"id": self.id, "kind": self.kind, "x": self.x, "y": self.y,
             "w": self.w, "h": self.h}
        for key in SHAPE_PROPS:
            d[key] = copy.deepcopy(getattr(self, key))
        return d

    @staticmethod
    def from_dict(d):
        props = {k: d[k] for k in SHAPE_PROPS if k in d}
        return Shape(d["id"], d["kind"], d["x"], d["y"], d["w"], d["h"], fit=False, **props)


class Link:
    def __init__(self, lid, kind, src, dst, **props):
        self.id = lid
        self.kind = kind
        self.src = src            # id of the source Shape
        self.dst = dst            # id of the target Shape
        for key, default in LINK_PROPS.items():
            setattr(self, key, copy.deepcopy(props.get(key, default)))
        if self.label is None:
            self.label = LINK_KINDS[kind]["label"]

    def to_dict(self):
        d = {"id": self.id, "kind": self.kind, "src": self.src, "dst": self.dst}
        for key in LINK_PROPS:
            d[key] = copy.deepcopy(getattr(self, key))
        return d

    @staticmethod
    def from_dict(d):
        props = {k: d[k] for k in LINK_PROPS if k in d}
        return Link(d["id"], d["kind"], d["src"], d["dst"], **props)


def link_text(l):
    """The text written in the middle of a link."""
    k = l.kind
    guard = "[%s]" % l.guard if l.guard else ""
    if k == "transition":
        t = l.label
        if guard:
            t = (t + " " if t else "") + guard
        if l.action:
            t += " / " + l.action
        return t
    if k in ("sync", "async"):
        return ((guard + " ") if guard else "") + "%s(%s)" % (l.label, l.args)
    if k in ("create", "destroy"):
        return "«%s»" % k + ("\n%s(%s)" % (l.label, l.args) if l.label else "")
    if k == "include":
        return "«include»"
    if k == "extend":
        return "«extend»" + ("\n" + l.label if l.label else "") + ("\n" + guard if guard else "")
    if k in ("flow", "return", "objectflow"):
        return ((guard + " ") if guard else "") + l.label
    return l.label


def link_heads(l):
    info = LINK_KINDS[l.kind]
    src, dst = info["src"], info["dst"]
    if l.kind in END_KINDS:
        if l.nav in ("target", "both") and dst == "none":
            dst = "open"
        if l.nav in ("source", "both") and src == "none":
            src = "open"
    return src, dst


def can_link(dtype, kind, src, dst):
    """Which elements may be connected by this kind of link."""
    for sh in (src, dst):
        info = SHAPE_KINDS[sh.kind]
        if info.get("container") and not info.get("linkable"):
            return False
    if kind == "notelink":
        return src.kind in NOTE_KINDS or dst.kind in NOTE_KINDS
    if src.kind in NOTE_KINDS or dst.kind in NOTE_KINDS:
        return False
    if src is dst and dtype in ("usecase", "activity"):
        return False
    if dtype == "sequence":
        ends = ("lifeline", "activation")
        if not (src.kind in ends and dst.kind in ends):
            return False
        if kind in ("create", "destroy"):
            return dst.kind == "lifeline" and src is not dst
        return True
    if dtype in ("activity", "state"):
        if src.kind in ("final", "flowfinal", "terminate") or dst.kind == "initial":
            return False
        if dtype == "activity":
            data = ("object", "pin")
            if kind == "flow" and (src.kind in data or dst.kind in data):
                return False                  # data moves along object flows
            if kind == "objectflow" and not (src.kind in data or dst.kind in data):
                return False                  # object flows touch an object or a pin
        return True
    if dtype == "usecase":
        if kind in ("include", "extend"):
            return src.kind == dst.kind == "usecase"
        if kind == "generalization":
            return src.kind == dst.kind
        return {src.kind, dst.kind} == {"actor", "usecase"}
    if dtype == "class":
        if kind == "realization":
            return src.kind != "interface" and dst.kind == "interface"
        if kind == "generalization":
            return src.kind == dst.kind
    return True


SEQ_MESSAGES = ("sync", "async", "return", "create", "destroy")
BAR_W = 14          # width of the execution specification boxes drawn on a lifeline
BAR_PAD = 8         # a box reaches this far above / below the message that starts or ends it
BAR_SHORT = 40      # length of the box of a call that gets no answer (asynchronous, or no return)
SELF_LOOP_H = 24    # height of a message a lifeline sends to itself
REPLY_GAP = 40      # a synchronous call gets its return message this far below it


def _seq_x(shape, other):
    if shape.kind == "activation":
        if other is None or other.cx >= shape.cx:
            return shape.x + shape.w
        return shape.x
    return shape.cx


def dist_to_segment(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Diagram:
    def __init__(self, dtype, name):
        self.dtype = dtype
        self.name = name
        self.shapes = []
        self.links = []
        self.next_id = 1
        self.zoom = 1.0           # view setting, not saved
        self.seq_boxes = True     # sequence diagram: the boxes on the lifelines are real elements

    # ---- shapes ---------------------------------------------------------
    def get(self, sid):
        for s in self.shapes:
            if s.id == sid:
                return s
        return None

    def add_shape(self, kind, x, y, w=None, h=None):
        info = SHAPE_KINDS[kind]
        props = {}
        if info.get("numbered"):
            props["name"] = info["name"] + str(
                sum(1 for s in self.shapes if s.kind == kind) + 1)
        shape = Shape(self.next_id, kind, max(0, x), max(0, y), w, h, **props)
        self.next_id += 1
        self.shapes.append(shape)
        return shape

    def add_link(self, kind, src, dst, y=0, **props):
        link = Link(self.next_id, kind, src.id, dst.id, y=y, **props)
        self.next_id += 1
        self.links.append(link)
        return link

    def link_by_id(self, lid):
        return next((l for l in self.links if l.id == lid), None)

    def remove_shape(self, shape):
        for b in self.attached(shape):               # its pins / entry / exit points go with it
            self._drop(b)
        if shape.kind == "lifeline":                  # its boxes go with it
            for b in self.boxes_of(shape):
                self._drop(b)
        elif shape.kind == "activation":              # the messages stay, on the lifeline
            host = self.host_of(shape)
            if host is not None:
                for l in self.links:
                    if l.src == shape.id:
                        l.src = host.id
                    if l.dst == shape.id:
                        l.dst = host.id
        self._drop(shape)

    def _drop(self, shape):
        self.links = [l for l in self.links
                      if l.src != shape.id and l.dst != shape.id]
        if shape in self.shapes:
            self.shapes.remove(shape)

    def remove_link(self, link):
        if link in self.links:
            self.links.remove(link)
        if link.kind == "sync" and link.reply:        # a call takes its return message along
            back = self.link_by_id(link.reply)
            if back is not None:
                self.links.remove(back)

    def ordered_shapes(self):
        back, mid, boxes, front = [], [], [], []
        for s in self.shapes:
            if SHAPE_KINDS[s.kind].get("container") or (s.kind == "state" and s.nested):
                back.append(s)
            elif s.kind == "activation":
                boxes.append(s)
            elif s.kind in BORDER_KINDS:
                front.append(s)
            else:
                mid.append(s)
        return back + mid + boxes + front

    def destroy_y(self, shape):
        """Where a destroy message ends the lifeline (None when it is never destroyed)."""
        ys = [l.y for l in self.links if l.kind == "destroy" and l.dst == shape.id]
        return min(ys) if ys else None

    # ---- execution specifications (the little boxes on a lifeline) ----------------------
    def msg_y(self, link):
        """The height a sequence message is drawn at (a create message meets the lifeline head)."""
        dst = self.get(link.dst)
        if link.kind == "create" and dst is not None and dst.kind == "lifeline":
            return dst.y + min(36, dst.h) / 2
        return link.y

    # ---- sequence diagrams: the boxes on a lifeline --------------------------------------
    def host_of(self, shape):
        """The lifeline a lifeline / activation box belongs to (None for anything else)."""
        if shape is None:
            return None
        if shape.kind == "lifeline":
            return shape
        if shape.kind == "activation" and shape.host:
            host = self.get(shape.host)
            if host is not None and host.kind == "lifeline":
                return host
        return None

    def boxes_of(self, life):
        return [s for s in self.shapes if s.kind == "activation" and s.host == life.id]

    def add_box(self, life, top, bottom):
        top = max(top, life.y + min(36, life.h))
        box = Shape(self.next_id, "activation", life.cx - BAR_W / 2, top, BAR_W,
                    max(10, bottom - top), host=life.id)
        self.next_id += 1
        self.shapes.append(box)
        return box

    def box_for(self, end, y, top, bottom):
        """The box a message meets at height y. 'end' itself when it is a box; for a lifeline a
        box already there, or a new one from top to bottom. A box found is grown so that
        it reaches from top to bottom (it is never made smaller)."""
        if end.kind == "activation":
            box = end
        else:
            box = next((b for b in self.boxes_of(end)
                        if b.y - BAR_PAD <= y <= b.y + b.h + BAR_PAD), None)
            if box is None:
                return self.add_box(end, top, bottom)
        if top < box.y:
            box.h += box.y - top
            box.y = top
        if bottom > box.y + box.h:
            box.h = bottom - box.y
        return box

    def cover_message(self, link):
        """Grow the boxes a message is fastened to until they reach the message."""
        y = self.msg_y(link)
        for sid in (link.src, link.dst):
            b = self.get(sid)
            if b is not None and b.kind == "activation":
                if y < b.y:
                    b.h += b.y - y
                    b.y = y
                elif y > b.y + b.h:
                    b.h = y - b.y

    def add_message(self, kind, src, dst, y, reply=True):
        """Draw a message between lifelines and / or boxes. Where it meets a lifeline a box is
        made (or the box that is already there is used); a synchronous call also gets its
        return message, with an empty value, a little below."""
        ha, hb = self.host_of(src), self.host_of(dst)
        if ha is None or hb is None:
            return self.add_link(kind, src, dst, y=y)
        if kind in ("create", "destroy"):
            at = hb.y + min(36, hb.h) / 2 if kind == "create" else y
            a = self.box_for(src, at, at - BAR_PAD, at + BAR_PAD)
            return self.add_link(kind, a, hb, y=y)
        if ha is hb:                                   # to itself: a loop on one box
            a = self.box_for(src, y, y - BAR_PAD, y + SELF_LOOP_H + BAR_PAD)
            return self.add_link(kind, a, a, y=y)
        if kind == "sync":
            y2 = y + REPLY_GAP
            b = self.box_for(dst, y, y, y2)
            a = self.box_for(src, y, y - BAR_PAD, y2 + BAR_PAD)
        elif kind == "async":
            b = self.box_for(dst, y, y, y + BAR_SHORT)
            a = self.box_for(src, y, y - BAR_PAD, y + BAR_PAD)
        else:                                          # return
            b = self.box_for(dst, y, y - BAR_PAD, y + BAR_PAD)
            a = self.box_for(src, y, y - BAR_PAD, y + BAR_PAD)
        link = self.add_link(kind, a, b, y=y)
        if kind == "sync" and reply:
            link.reply = self.add_link("return", b, a, y=y2, label="").id
        return link

    def align_boxes(self):
        """A box stays on its lifeline: centred on it, and not above its head."""
        for s in self.shapes:
            if s.kind != "activation":
                continue
            host = self.host_of(s)
            if host is None:
                continue
            s.x = host.cx - s.w / 2
            top = host.y + min(36, host.h)
            if s.y < top:
                s.y = top

    def _convert_old_boxes(self):
        """A sequence diagram saved while the boxes were only drawn (not stored): make real
        boxes where they were shown, fasten the messages to them, and pair every call with
        the return message that answered it."""
        for s in self.shapes:                          # hand-placed boxes: find their lifeline
            if s.kind == "activation" and not s.host:
                life = next((l for l in self.shapes if l.kind == "lifeline"
                             and l.x <= s.cx <= l.x + l.w), None)
                if life is not None:
                    s.host = life.id
        made = {}
        for sid, spans in self._derived_bars().items():
            life = self.get(sid)
            made[sid] = [self.add_box(life, top, bottom) for top, bottom in spans]
        for l in self.links:
            if l.kind not in SEQ_MESSAGES:
                continue
            y = self.msg_y(l)
            for end in ("src", "dst"):
                sh = self.get(getattr(l, end))
                if sh is None or sh.kind != "lifeline":
                    continue
                if end == "dst" and l.kind in ("create", "destroy"):
                    continue
                box = next((b for b in made.get(sh.id, ()) if b.y - 1 <= y <= b.y + b.h + 1), None)
                if box is not None:
                    setattr(l, end, box.id)
        used = set()
        for l in sorted((l for l in self.links if l.kind == "sync"), key=self.msg_y):
            a, b = self.host_of(self.get(l.src)), self.host_of(self.get(l.dst))
            if a is None or b is None or a is b:
                continue
            for r in self.links:
                if (r.kind == "return" and r.id not in used and self.msg_y(r) > self.msg_y(l)
                        and self.host_of(self.get(r.src)) is b and self.host_of(self.get(r.dst)) is a):
                    l.reply = r.id
                    used.add(r.id)
                    break

    def _derived_bars(self):
        """Only used to convert files saved when the boxes were not stored: the boxes the
        messages between lifelines implied, as {lifeline id: [(top, bottom), ...]}.

        * a synchronous call: the receiver is busy from the call until its return message (or
          BAR_SHORT further down when there is none); the sender waits for the whole time
        * an asynchronous call: the receiver gets a short box, the sender a box at the message
        * create / destroy / return: a box on the lifeline that sends (and, for a return, receives)
        A create message makes no box on the new lifeline and a destroy message none on the
        destroyed one."""
        lifes = {s.id: s for s in self.shapes if s.kind == "lifeline"}
        raw = {i: [] for i in lifes}

        def add(sid, top, bottom):
            if sid in raw:
                raw[sid].append((top, bottom))

        msgs = sorted((l for l in self.links if l.kind in SEQ_MESSAGES),
                      key=lambda l: (self.msg_y(l), l.id))
        answered = set()
        for l in msgs:
            y = self.msg_y(l)
            if l.src == l.dst:                                   # a message to itself
                add(l.src, y - BAR_PAD, y + SELF_LOOP_H + BAR_PAD)
            elif l.kind == "sync":
                reply = next((r for r in msgs if r.kind == "return" and r.id not in answered
                              and r.src == l.dst and r.dst == l.src and self.msg_y(r) > y), None)
                if reply is not None:
                    answered.add(reply.id)
                    end = self.msg_y(reply)
                    add(l.dst, y, end)
                    add(l.src, y - BAR_PAD, end + BAR_PAD)
                else:
                    add(l.dst, y, y + BAR_SHORT)
                    add(l.src, y - BAR_PAD, y + BAR_PAD)
            elif l.kind == "async":
                add(l.dst, y, y + BAR_SHORT)
                add(l.src, y - BAR_PAD, y + BAR_PAD)
            elif l.kind == "return":
                add(l.src, y - BAR_PAD, y + BAR_PAD)
                add(l.dst, y - BAR_PAD, y + BAR_PAD)
            else:                                                # create, destroy
                add(l.src, y - BAR_PAD, y + BAR_PAD)
        bars = {}
        for sid, spans in raw.items():
            sh = lifes[sid]
            top_limit = sh.y + min(36, sh.h)                     # below the head
            end = self.destroy_y(sh)
            joined = []
            for a, b in sorted(spans):
                a = max(a, top_limit)
                if end is not None:
                    b = min(b, end)
                if b <= a:
                    continue
                if joined and a <= joined[-1][1] + 6:
                    joined[-1] = (joined[-1][0], max(joined[-1][1], b))
                else:
                    joined.append((a, b))
            bars[sid] = joined
        return bars

    def seq_end_x(self, shape, other, y):
        """x where a message meets 'shape': the edge of a box facing the other end, or the
        lifeline itself."""
        return _seq_x(shape, other)

    # ---- pins, entry / exit points: they sit on the border of one element -----------------
    def attached(self, host):
        """The pins / entry / exit points that sit on 'host'."""
        return [s for s in self.shapes if s.kind in BORDER_KINDS and s.host == host.id]

    def host_near(self, kind, x, y, margin=12):
        """The element a pin / entry / exit point at (x, y) would sit on: the smallest element
        of the right kind that holds the point (or is closer than 'margin' to it)."""
        best = None
        for h in self.shapes:
            if (h.kind in BORDER_HOSTS.get(kind, ()) and h.x - margin <= x <= h.x + h.w + margin
                    and h.y - margin <= y <= h.y + h.h + margin):
                if best is None or h.w * h.h < best.w * best.h:
                    best = h
        return best

    @staticmethod
    def border_spot(host, x, y):
        """(side, position 0..1) of the point of host's border that is nearest to (x, y)."""
        near = [(abs(x - host.x), "left"), (abs(host.x + host.w - x), "right"),
                (abs(y - host.y), "top"), (abs(host.y + host.h - y), "bottom")]
        side = min(near, key=lambda t: t[0])[1]
        if side in ("left", "right"):
            pos = (y - host.y) / host.h if host.h else 0.5
        else:
            pos = (x - host.x) / host.w if host.w else 0.5
        return side, min(max(pos, 0.0), 1.0)

    @staticmethod
    def border_center(host, side, pos, size):
        """Where the centre of a border element of this size is, for a side and position."""
        length = host.h if side in ("left", "right") else host.w
        m = min(0.5, (size / 2 + 3) / max(1.0, length))             # stay off the corners
        pos = min(max(pos, m), 1 - m)
        if side == "left":
            return host.x, host.y + pos * host.h
        if side == "right":
            return host.x + host.w, host.y + pos * host.h
        if side == "top":
            return host.x + pos * host.w, host.y
        return host.x + pos * host.w, host.y + host.h

    def bind_border(self, s, host, x, y):
        """Put s on the border of host, on the side nearest to (x, y), and keep it there."""
        s.side, s.pos = self.border_spot(host, x, y)
        s.host = host.id
        self.place_border(s, host)

    def place_border(self, s, host=None):
        """Move s to where its side / position on the host put it."""
        host = host or self.get(s.host)
        if host is None:
            return
        cx, cy = self.border_center(host, s.side, s.pos, max(s.w, s.h))
        s.x, s.y = cx - s.w / 2, cy - s.h / 2

    def add_border(self, kind, host, x, y):
        """A pin / entry point / exit point on the border of host (near the point x, y)."""
        s = self.add_shape(kind, x, y)
        self.bind_border(s, host, x, y)
        return s

    def refresh(self):
        """Keep what depends on the layout in order: border elements stay on their element, and
        every state knows how many elements lie inside it. Cheap; called before drawing."""
        for s in self.shapes:
            if s.kind in BORDER_KINDS and s.host is not None:
                host = self.get(s.host)
                if host is None:
                    s.host = None                    # (its element is gone: it stays where it is)
                else:
                    self.place_border(s, host)
        for h in self.shapes:
            if h.kind == "state":
                h.nested = len(self.contents_of(h))

    # ---- containment -------------------------------------------------------------------
    def contents_of(self, container):
        """The shapes that lie completely inside a container (pins and the like excluded:
        they belong to the element they sit on)."""
        out = []
        for s in self.shapes:
            if s is container or s.kind in BORDER_KINDS:
                continue
            if (s.x >= container.x and s.y >= container.y and
                    s.x + s.w <= container.x + container.w and
                    s.y + s.h <= container.y + container.h):
                out.append(s)
        return out

    def children_of(self, container):
        """Everything that goes along when a container is moved: what lies inside it, and the
        pins / entry / exit points sitting on it or on those things."""
        out = self.contents_of(container)
        ids = {container.id} | {s.id for s in out}
        for s in self.shapes:
            if s.kind not in BORDER_KINDS:
                continue
            if s.host is not None:
                if s.host in ids:
                    out.append(s)
            elif (s.x >= container.x and s.y >= container.y and s.x + s.w <= container.x + container.w
                  and s.y + s.h <= container.y + container.h):
                out.append(s)                         # (a loose one from an old file)
        return out

    def parent_of(self, shape):
        """The element a shape belongs to, for the Explorer: the element a pin sits on, or the
        smallest state / partition / ... that has the shape completely inside it (else None)."""
        if shape.kind in BORDER_KINDS and shape.host is not None:
            return self.get(shape.host)
        best = None
        for h in self.shapes:
            if h is shape or h.kind not in HOLDERS or shape.kind in ("lifeline", "activation"):
                continue
            if (shape.x >= h.x and shape.y >= h.y and shape.x + shape.w <= h.x + h.w
                    and shape.y + shape.h <= h.y + h.h and h.w * h.h > shape.w * shape.h):
                if best is None or h.w * h.h < best.w * best.h:
                    best = h
        return best

    def holder_at(self, kind, x, y, exclude=()):
        """The smallest element that a shape of this kind, placed (or dropped) at (x, y), goes
        inside. 'exclude' are ids that cannot be it (the shape itself and what it carries)."""
        best = None
        for h in self.shapes:
            if h.id in exclude:
                continue
            if kind in HOLDERS.get(h.kind, ()) and h.contains(x, y):
                if best is None or h.w * h.h < best.w * best.h:
                    best = h
        return best

    def region_index(self, holder, y):
        """Which region of a state the height y is in (None when it has only one region)."""
        if holder.kind in ("state", "composite") and holder.regions > 1:
            return holder.region_at(y)
        return None

    def body_rect(self, holder, region=None):
        """(x0, y0, x1, y1): the area of a holder that things are put in - below its title band,
        and only the given region of a state."""
        x1, y1 = holder.x + holder.w, holder.y + holder.h
        if holder.kind in ("state", "composite"):
            head = holder.state_head()
            top = holder.y + head
            if region is not None:
                cuts = holder.region_cuts()
                if region > 0:
                    top = holder.y + head + cuts[region - 1]
                if region < len(cuts):
                    y1 = holder.y + head + cuts[region]
            return holder.x, top, x1, y1
        side, size = holder.title_band()
        return (holder.x + (size if side == "left" else 0),
                holder.y + (size if side == "top" else 0), x1, y1)

    def state_at(self, x, y):
        """The smallest state / composite state that holds the point (x, y)."""
        best = None
        for h in self.shapes:
            if h.kind in ("state", "composite") and h.contains(x, y):
                if best is None or h.w * h.h < best.w * best.h:
                    best = h
        return best

    def push_down(self, st, at, delta):
        """Make room inside a state: everything below 'at' (px below its title band) moves down
        by delta, the dividers below it too, and the state gets taller."""
        base = st.y + st.state_head() + at
        for c in self.contents_of(st):
            if c.cy >= base:
                c.y += delta
        st.cuts = [v + delta if v >= at else v for v in st.cuts]
        st.h += delta

    def region_line(self, st, y):
        """Where (px below the title band) a divider clicked at height y would really go: not
        closer than REGION_H to the top of its region, so that the new region has room."""
        cuts = st.region_cuts()
        off = y - st.y - st.state_head()
        top = max([c for c in cuts if c <= off] or [0])
        return max(off, top + REGION_H)

    def add_region(self, st, y):
        """Put a region into a state: a dashed divider where the user clicked (see region_line).
        If the part under the line is too short, what is below it moves down. What lies below the
        line becomes the new region."""
        st.cuts = st.region_cuts()                # fix the current positions
        body = st.h - st.state_head()
        off = self.region_line(st, y)
        bottom = min([c for c in st.cuts if c > y - st.y - st.state_head()] or [body])
        if bottom - off < REGION_H:
            self.push_down(st, bottom, REGION_H - (bottom - off))
        st.cuts = sorted(st.cuts + [off])
        st.regions = len(st.cuts) + 1
        return True

    def make_room(self, holder, child, pad=10):
        """Put a shape completely inside its holder - below the title band, inside the one region
        its centre is in. It is moved to fit; the holder (or the region) only gets bigger when the
        shape does not fit."""
        if holder.kind in ("state", "composite"):
            top, left = holder.y + holder.state_head(), holder.x
        else:
            side, size = holder.title_band()
            top = holder.y + (size if side == "top" else 0)
            left = holder.x + (size if side == "left" else 0)
        child.x = max(min(child.x, holder.x + holder.w - pad - child.w), left + pad)
        holder.w = max(holder.w, child.x + child.w + pad - holder.x)
        lo_abs, hi_abs = top, None                       # the vertical range it may use
        if holder.kind in ("state", "composite") and holder.regions > 1:
            holder.cuts = holder.region_cuts()           # fix the current positions
            cuts = holder.cuts
            r = sum(1 for c in cuts if child.cy - top >= c)
            lo_abs = top + (cuts[r - 1] if r else 0)
            hi_abs = top + cuts[r] if r < len(cuts) else None
        bottom = hi_abs if hi_abs is not None else holder.y + holder.h
        child.y = max(min(child.y, bottom - pad - child.h), lo_abs + pad)
        if hi_abs is not None:                           # a region in the middle: it grows
            need = child.y + child.h + pad - hi_abs
            if need > 0:
                self.push_down(holder, hi_abs - top, need)
        else:
            holder.h = max(holder.h, child.y + child.h + pad - holder.y)

    def shape_at(self, px, py):
        for s in reversed(self.ordered_shapes()):
            if s.hit(px, py):
                return s
        return None

    def children_of(self, container):
        """Shapes lying completely inside a container (boundary, fragment)."""
        out = []
        for s in self.shapes:
            if s is container:
                continue
            inside = (s.x >= container.x and s.y >= container.y and
                      s.x + s.w <= container.x + container.w and
                      s.y + s.h <= container.y + container.h)
            if (not inside and s.kind in BORDER_KINDS and
                    container.x - 12 <= s.cx <= container.x + container.w + 12 and
                    container.y - 12 <= s.cy <= container.y + container.h + 12):
                inside = True                 # sits on the border: still belongs to it
            if inside:
                out.append(s)
        return out

    # ---- links ----------------------------------------------------------
    def link_points(self, link):
        src, dst = self.get(link.src), self.get(link.dst)
        if self.dtype == "sequence":
            y = self.msg_y(link)
            if link.kind == "create" and dst.kind == "lifeline":
                x_dst = dst.x if src.cx < dst.cx else dst.x + dst.w     # ends at the lifeline's head
                return [(self.seq_end_x(src, dst, y), y), (x_dst, y)]
            if link.kind == "destroy" and dst.kind == "lifeline":
                return [(self.seq_end_x(src, dst, y), y), (dst.cx, y)]
            if src is dst:
                x = self.seq_end_x(src, None, y)
                return [(x, y), (x + 48, y), (x + 48, y + SELF_LOOP_H), (x, y + SELF_LOOP_H)]
            return [(self.seq_end_x(src, dst, y), y), (self.seq_end_x(dst, src, y), y)]
        if src is dst:
            x, y = src.x, src.y
            return [(x + src.w * 0.3, y), (x + src.w * 0.3, y - 32),
                    (x + src.w * 0.7, y - 32), (x + src.w * 0.7, y)]
        a1 = src.anchor_point(link.src_anchor) if link.src_anchor else None
        a2 = dst.anchor_point(link.dst_anchor) if link.dst_anchor else None
        if link.bends:
            first, last = link.bends[0], link.bends[-1]
            p1 = a1 or src.edge_point(first[0], first[1])
            p2 = a2 or dst.edge_point(last[0], last[1])
            return [p1] + [tuple(b) for b in link.bends] + [p2]
        if a1 and a2:                         # both ends fixed: nothing is calculated
            return [a1, a2]
        p1 = a1 or src.edge_point(dst.cx, dst.cy)
        p2 = a2 or dst.edge_point(src.cx, src.cy)
        if a1:
            p2 = a2 or dst.edge_point(*a1)
        elif a2:
            p1 = src.edge_point(*a2)
        elif dst.kind == "fork" and src.kind != "fork":
            p1 = src.edge_point(*p2)          # aim at the attach point on the bar
        elif src.kind == "fork" and dst.kind != "fork":
            p2 = dst.edge_point(*p1)
        group = [l for l in self.links
                 if not l.bends and {l.src, l.dst} == {link.src, link.dst}]
        if len(group) > 1 and not (a1 or a2):   # several links between the same two shapes
            a, b = sorted((src, dst), key=lambda s: s.id)
            dx, dy = b.cx - a.cx, b.cy - a.cy
            n = math.hypot(dx, dy) or 1
            off = (group.index(link) - (len(group) - 1) / 2) * 20
            ox, oy = -dy / n * off, dx / n * off
            p1 = (p1[0] + ox, p1[1] + oy)
            p2 = (p2[0] + ox, p2[1] + oy)
        return [p1, p2]

    def freeze_link(self, link):
        """Fasten both ends of a link where they are drawn right now, so that they stay on
        that spot of their shapes when the shapes are moved or resized. Only a link the user
        has not fixed yet is changed."""
        src, dst = self.get(link.src), self.get(link.dst)
        if self.dtype == "sequence" or src is None or dst is None or src is dst:
            return
        if link.src_anchor and link.dst_anchor:
            return
        pts = self.link_points(link)
        if not link.src_anchor:
            link.src_anchor = src.to_anchor(*pts[0])
        if not link.dst_anchor:
            link.dst_anchor = dst.to_anchor(*pts[-1])

    def freeze_links(self):
        for l in self.links:
            self.freeze_link(l)

    def link_side(self, link):
        """Unit normal pointing away from the other links between the same two shapes
        (None when the link is alone or in the middle), so its label can sit outside."""
        src, dst = self.get(link.src), self.get(link.dst)
        if self.dtype == "sequence" or src is dst or link.bends or link.src_anchor or link.dst_anchor:
            return None
        group = [l for l in self.links
                 if not l.bends and {l.src, l.dst} == {link.src, link.dst}]
        if len(group) < 2:
            return None
        k = group.index(link) - (len(group) - 1) / 2
        if k == 0:
            return None
        a, b = sorted((src, dst), key=lambda s: s.id)
        dx, dy = b.cx - a.cx, b.cy - a.cy
        n = math.hypot(dx, dy) or 1
        sgn = 1 if k > 0 else -1
        return (-dy / n * sgn, dx / n * sgn)

    def link_at(self, px, py, tol=6):
        for link in reversed(self.links):
            pts = self.link_points(link)
            for a, b in zip(pts, pts[1:]):
                if dist_to_segment(px, py, a, b) <= tol:
                    return link
        return None

    def bounds(self):
        """Bounding box of everything drawn: shapes plus the paths of all links
        (loops and bends can stick out of the shapes)."""
        if not self.shapes:
            return (0, 0, 0, 0)
        xs = [s.x for s in self.shapes] + [s.x + s.w for s in self.shapes]
        ys = [s.y for s in self.shapes] + [s.y + s.h for s in self.shapes]
        for l in self.links:
            if self.get(l.src) is None or self.get(l.dst) is None:
                continue
            for px, py in self.link_points(l):
                xs.append(px)
                ys.append(py)
        return (min(xs), min(ys), max(xs), max(ys))

    # ---- saving ---------------------------------------------------------
    def to_dict(self):
        d = {"type": self.dtype, "name": self.name, "next_id": self.next_id,
             "shapes": [s.to_dict() for s in self.shapes],
             "links": [l.to_dict() for l in self.links]}
        if self.dtype == "sequence":
            d["seq_boxes"] = 1                 # the boxes are stored (older files: only drawn)
        return d

    @staticmethod
    def from_dict(d):
        if d["type"] not in DIAGRAM_TYPES:
            raise ValueError("unknown diagram type: %s" % d["type"])
        diagram = Diagram(d["type"], d["name"])
        for sd in d["shapes"]:
            if sd["kind"] not in SHAPE_KINDS:
                raise ValueError("unknown element: %s" % sd["kind"])
            diagram.shapes.append(Shape.from_dict(sd))
        for ld in d["links"]:
            if ld["kind"] not in LINK_KINDS:
                raise ValueError("unknown link: %s" % ld["kind"])
            if diagram.get(ld["src"]) is None or diagram.get(ld["dst"]) is None:
                raise ValueError("a link points to a missing element")
            diagram.links.append(Link.from_dict(ld))
        ids = [s.id for s in diagram.shapes] + [l.id for l in diagram.links]
        diagram.next_id = max([d.get("next_id", 1)] + [i + 1 for i in ids])
        if diagram.dtype == "sequence":
            if not d.get("seq_boxes"):
                diagram._convert_old_boxes()
            diagram.align_boxes()
        diagram.freeze_links()            # files saved before fixed ends: fix them as drawn
        for sh in diagram.shapes:         # pins / entry / exit points of old files: find their element
            if sh.kind in BORDER_KINDS and (sh.host is None or diagram.get(sh.host) is None):
                sh.host = None
                host = diagram.host_near(sh.kind, sh.cx, sh.cy)
                if host is not None:
                    diagram.bind_border(sh, host, sh.cx, sh.cy)
        diagram.refresh()
        return diagram


class Project:
    def __init__(self, name="Untitled project"):
        self.name = name
        self.diagrams = []
        self.types = []           # data types defined by the user
        self.fit_text = False     # the "fit elements to their text" switch

    def type_names(self):
        """Every type that can be chosen for an attribute / parameter."""
        names = list(PRIMITIVES)
        names += [t for t in self.types if t not in names]
        for d in self.diagrams:
            for s in d.shapes:
                if s.kind in CLASS_LIKE and s.name and s.name not in names:
                    names.append(s.name)
        return names

    def canonical_type(self, name):
        """The existing type that 'name' means (upper / lower case ignored), '' for an empty
        name, or None if there is no such type."""
        name = (name or "").strip()
        if not name:
            return ""
        names = self.type_names()
        if name in names:
            return name
        lower = {}
        for n in names:
            lower.setdefault(n.lower(), n)
        return lower.get(name.lower())

    def operations_for(self, life):
        """(operations, class name) a message to this lifeline can call: the class it is typed as,
        or - when it has no type - the class its own name says (a lifeline called "Customer")."""
        cls = (life.typ or "").strip() or (life.name or "").strip()
        return self.operations_of(cls), cls

    def operations_of(self, class_name):
        """The operations a message to an object of this class can call: [operation dict].
        The class's own come first, then the ones it inherits (through generalization and
        realization lines of the diagram it is drawn in). Upper / lower case of the name is
        ignored; [] when no class, interface or data type has that name."""
        name = (class_name or "").strip().lower()
        out, seen = [], set()
        if not name:
            return out

        def take(shape, diagram, visited):
            if shape.id in visited:
                return
            visited.add(shape.id)
            for o in shape.ops:
                key = op_text(o)
                if key not in seen:
                    seen.add(key)
                    out.append(o)
            for l in diagram.links:                # up to the generalized / realized elements
                if l.src == shape.id and l.kind in ("generalization", "realization"):
                    up = diagram.get(l.dst)
                    if up is not None and up.kind in ("class", "interface", "datatype"):
                        take(up, diagram, visited)

        for d in self.diagrams:
            for s in d.shapes:
                if s.kind in ("class", "interface", "datatype") and s.name.strip().lower() == name:
                    take(s, d, set())
        return out

    def to_dict(self):
        return {"format": "uml-editor", "version": 2, "name": self.name,
                "types": list(self.types), "fit_text": self.fit_text,
                "diagrams": [d.to_dict() for d in self.diagrams]}

    @staticmethod
    def from_dict(data):
        p = Project(data.get("name", "Untitled project"))
        p.types = list(data.get("types", []))
        p.fit_text = bool(data.get("fit_text", False))
        p.diagrams = [Diagram.from_dict(d) for d in data["diagrams"]]
        if not p.diagrams:
            raise ValueError("the file contains no diagrams")
        return p


def save_project(path, project):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(project.to_dict(), f, indent=2, ensure_ascii=False)


def load_project(path):
    with open(path, encoding="utf-8") as f:
        return Project.from_dict(json.load(f))
