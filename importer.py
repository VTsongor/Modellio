"""Reads C# source code into class diagram elements (no tkinter in this file).

read_types(text)  ->  (declarations, notes)   what one .cs file declares: classes, interfaces,
                                              enumerations and structs with their members
build_class_diagram(project, declarations, name)  ->  (Diagram, report)

Only the declarations are read: method bodies are skipped. Nothing is drawn between the
elements (no generalization, association or dependency lines). A property or field becomes
an attribute, a method (and a constructor) becomes an operation.
"""
import re

import model

TYPE_WORDS = ("class", "struct", "interface", "enum", "record", "delegate")
MODIFIERS = {"public", "private", "protected", "internal", "static", "abstract", "sealed",
             "virtual", "override", "readonly", "const", "new", "partial", "extern", "unsafe",
             "async", "volatile", "required", "file", "ref"}
COLLECTIONS = {"List", "IList", "IEnumerable", "ICollection", "IReadOnlyList", "IReadOnlyCollection",
               "HashSet", "ISet", "SortedSet", "Queue", "Stack", "LinkedList", "Collection",
               "ObservableCollection", "BindingList", "Array"}
# C# names that mean one of the program's predefined types
SYSTEM_TYPES = {"object": "Object", "Object": "Object", "DateTime": "Date", "DateOnly": "Date",
                "Int32": "int", "Int64": "long", "Int16": "short", "Byte": "byte",
                "Single": "float", "Double": "double", "Boolean": "bool", "Char": "char",
                "String": "string"}


# ---------------------------------------------------------------------------- tokens
def _scan_char(text, i):
    n = len(text)
    i += 1
    while i < n:
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "'":
            return i + 1
        if text[i] == "\n":
            return i
        i += 1
    return n


def _scan_hole(text, i):
    """Inside the {...} of an interpolated string: the index after the closing brace."""
    depth, n = 1, len(text)
    while i < n and depth:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == '"':
            i = _scan_string(text, i)
            continue
        elif c == "'":
            i = _scan_char(text, i)
            continue
        i += 1
    return i


def _scan_string(text, i, verbatim=False, interp=False):
    """text[i] is the opening quote: the index after the closing one."""
    n = len(text)
    if text.startswith('"""', i):                       # raw string literal
        q = 3
        while i + q < n and text[i + q] == '"':
            q += 1
        end = text.find('"' * q, i + q)
        return n if end < 0 else end + q
    i += 1
    while i < n:
        c = text[i]
        if c == '"':
            if verbatim and i + 1 < n and text[i + 1] == '"':
                i += 2
                continue
            return i + 1
        if c == "\\" and not verbatim:
            i += 2
            continue
        if interp and c == "{":
            if i + 1 < n and text[i + 1] == "{":
                i += 2
                continue
            i = _scan_hole(text, i + 1)
            continue
        i += 1
    return n


def tokenize(text):
    """[(kind, value)] with kind id / num / str / chr / op. Comments and preprocessor lines are
    dropped, a string (also an interpolated or verbatim one) is one token."""
    toks, i, n = [], 0, len(text)
    line_start = True
    while i < n:
        c = text[i]
        if c == "\n":
            line_start = True
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if c == "#" and line_start:                      # #region, #if ...
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        line_start = False
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c == '"':
            j = _scan_string(text, i)
            toks.append(("str", text[i:j]))
            i = j
            continue
        if c in "$@":
            j = i
            while j < n and text[j] in "$@":
                j += 1
            if j < n and text[j] == '"' and j - i <= 2:
                prefix = text[i:j]
                k = _scan_string(text, j, verbatim="@" in prefix, interp="$" in prefix)
                toks.append(("str", text[i:k]))
                i = k
                continue
        if c == "'":
            j = _scan_char(text, i)
            toks.append(("chr", text[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_" or (c == "@" and i + 1 < n and (text[i + 1].isalpha() or text[i + 1] == "_")):
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            toks.append(("id", text[i:j].lstrip("@")))
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and text[i + 1].isdigit()):
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_."):
                j += 1
                if j < n and text[j] in "+-" and text[j - 1] in "eE" and not text[i:j].lower().startswith("0x"):
                    j += 1
            toks.append(("num", text[i:j]))
            i = j
            continue
        if text.startswith("=>", i) or text.startswith("::", i):
            toks.append(("op", text[i:i + 2]))
            i += 2
            continue
        toks.append(("op", c))
        i += 1
    return toks


def _join(tokens):
    """The text of a type written with these tokens."""
    out, prev = "", None
    for kind, v in tokens:
        if v == ",":
            out += ", "
        else:
            if prev is not None and prev[0] in ("id", "num") and kind in ("id", "num"):
                out += " "
            out += v
        prev = (kind, v)
    return out.strip()


# ---------------------------------------------------------------------------- parser
def _new_decl(kind, name, abstract=False):
    return {"kind": kind, "name": name, "abstract": abstract, "attrs": [], "ops": [],
            "literals": [], "notes": []}


class _Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0
        self.types = []
        self.notes = []            # things that were left out, from outside any type

    # -- stream helpers
    def eof(self):
        return self.i >= len(self.t)

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else ("eof", "")

    def val(self, k=0):
        return self.peek(k)[1]

    def is_op(self, v, k=0):
        tok = self.peek(k)
        return tok[0] == "op" and tok[1] == v

    def is_id(self, v=None, k=0):
        tok = self.peek(k)
        return tok[0] == "id" and (v is None or tok[1] == v)

    def skip_balanced(self, open_, close):
        """The current token is open_: skip up to and including its matching close."""
        depth = 0
        while not self.eof():
            if self.is_op(open_):
                depth += 1
            elif self.is_op(close):
                depth -= 1
                if depth <= 0:
                    self.i += 1
                    return
            self.i += 1

    def skip_to_semicolon(self):
        depth = 0
        while not self.eof():
            tok = self.peek()
            if tok[0] == "op":
                v = tok[1]
                if v in ("(", "[", "{"):
                    depth += 1
                elif v in (")", "]", "}"):
                    if depth == 0:
                        return
                    depth -= 1
                elif v == ";" and depth == 0:
                    self.i += 1
                    return
            self.i += 1

    def skip_member(self):
        """Skip the rest of a member we do not use: up to its ';' or through its { } block."""
        while not self.eof():
            if self.is_op(";"):
                self.i += 1
                return
            if self.is_op("{"):
                self.skip_balanced("{", "}")
                return
            if self.is_op("}"):
                return
            if self.is_op("("):
                self.skip_balanced("(", ")")
                continue
            self.i += 1

    def skip_body(self):
        if self.is_op("{"):
            self.skip_balanced("{", "}")
        elif self.is_op("=>"):
            self.i += 1
            self.skip_to_semicolon()
        elif self.is_op(";"):
            self.i += 1

    def skip_generic_args(self):
        """At '<': skip a generic argument / parameter list (Box<T>, where it ends at the '>')."""
        depth = 0
        while not self.eof():
            tok = self.peek()
            if tok == ("op", "<"):
                depth += 1
            elif tok == ("op", ">"):
                depth -= 1
                if depth <= 0:
                    self.i += 1
                    return
            elif tok == ("op", ";") or tok == ("op", "{"):
                return                                  # not a generic list after all
            self.i += 1

    # -- scopes
    def parse_all(self):
        while not self.eof():
            self.parse_scope(None)
            if self.is_op("}"):
                self.i += 1
        return self.types

    def parse_scope(self, decl):
        """Members of a namespace or of the type 'decl', up to the closing brace (not consumed)."""
        while not self.eof():
            if self.is_op("}"):
                return
            start = self.i
            self.parse_member(decl)
            if self.i == start:
                self.i += 1

    def parse_member(self, decl):
        if self.is_op(";"):
            self.i += 1
            return
        while self.is_op("["):                          # attributes: [Serializable]
            self.skip_balanced("[", "]")
        mods = []
        while self.peek()[0] == "id" and self.val() in MODIFIERS:
            mods.append(self.val())
            self.i += 1
            while self.is_op("["):
                self.skip_balanced("[", "]")
        if self.peek()[0] != "id" and not self.is_op("~") and not self.is_op("("):
            self.skip_member()
            return
        word = self.val()
        if word == "namespace":
            self.i += 1
            while self.is_id() or self.is_op("."):
                self.i += 1
            if self.is_op("{"):
                self.i += 1
                self.parse_scope(None)
                if self.is_op("}"):
                    self.i += 1
            elif self.is_op(";"):
                self.i += 1
            return
        if word in ("using", "extern") and decl is None:
            self.skip_to_semicolon()
            return
        if word in TYPE_WORDS and (word != "record" or self.peek(1)[0] == "id"):
            if word == "delegate":
                self.note(decl, "delegate " + self._name_before_paren())
                self.skip_to_semicolon()
            else:
                self.parse_type(mods)
            return
        if decl is None:                                # top-level statements and the like
            self.skip_member()
            return
        self.parse_type_member(decl, mods)

    def note(self, decl, what):
        (decl["notes"] if decl is not None else self.notes).append(what)

    # -- types
    def parse_type(self, mods):
        kw = self.val()
        self.i += 1
        kind = {"class": "class", "struct": "datatype", "interface": "interface",
                "enum": "enum", "record": "class"}[kw]
        if kw == "record" and self.is_id("class"):
            self.i += 1
        elif kw == "record" and self.is_id("struct"):
            self.i += 1
            kind = "datatype"
        if self.peek()[0] != "id":
            self.skip_member()
            return
        decl = _new_decl(kind, self.val(), "abstract" in mods)
        self.i += 1
        self.types.append(decl)
        if self.is_op("<"):
            self.skip_generic_args()
        if kw == "record" and self.is_op("("):          # record Person(string Name, int Age)
            for p in self.parse_params():
                decl["attrs"].append({"vis": "+", "name": p["name"], "type": p["type"],
                                      "static": False, "readonly": True, "default": ""})
        while not self.eof() and not self.is_op("{") and not self.is_op(";"):
            if self.is_op("("):                         # : Base(args)
                self.skip_balanced("(", ")")
            else:
                self.i += 1                             # : Base, IFoo   where T : class
        if self.is_op(";"):
            self.i += 1
            return
        if self.is_op("{"):
            self.i += 1
            if kind == "enum":
                self.parse_enum(decl)
            else:
                self.parse_scope(decl)
            if self.is_op("}"):
                self.i += 1

    def parse_enum(self, decl):
        while not self.eof() and not self.is_op("}"):
            while self.is_op("["):
                self.skip_balanced("[", "]")
            if self.is_id():
                decl["literals"].append({"name": self.val()})
                self.i += 1
            depth = 0                                   # skip '= value' up to the comma
            while not self.eof():
                tok = self.peek()
                if tok[0] == "op":
                    v = tok[1]
                    if v in ("(", "[", "{"):
                        depth += 1
                    elif v in (")", "]", "}"):
                        if depth == 0:
                            break
                        depth -= 1
                    elif v == "," and depth == 0:
                        self.i += 1
                        break
                self.i += 1

    # -- members of a class, struct, interface
    def parse_type_member(self, decl, mods):
        word = self.val()
        if word == "event":
            self.note(decl, "event " + self._name_before_end())
            self.skip_member()
            return
        if self.is_op("~"):
            self.note(decl, "finalizer")
            self.skip_member()
            return
        if self.is_id() and self.is_op("(", 1):
            if word == decl["name"] and "static" not in mods:     # constructor
                self.i += 1
                params = self.parse_params()
                self._skip_to_body()
                self.skip_body()
                decl["ops"].append({"vis": self._vis(mods, decl), "name": word, "params": params,
                                    "ret": "void", "static": False, "abstract": False})
            else:
                self.note(decl, "static constructor" if word == decl["name"] else word)
                self.skip_member()
            return
        rtype = self.parse_type_tokens()
        if rtype is None:
            self.skip_member()
            return
        if self.is_id("operator"):
            self.note(decl, "operator")
            self.skip_member()
            return
        if self.is_id("this") and self.is_op("[", 1):
            self.note(decl, "indexer")
            self.skip_member()
            return
        if not self.is_id():
            self.skip_member()
            return
        name = self.val()
        self.i += 1
        while True:                                     # Name<T>  or  IFoo.Name  (explicit implementation)
            if self.is_op("<"):
                self.skip_generic_args()
            elif self.is_op(".") and self.peek(1)[0] == "id":
                self.i += 1
                name = self.val()
                self.i += 1
            else:
                break
        vis = self._vis(mods, decl)
        static = "static" in mods or "const" in mods
        rtext = _join(rtype)
        label = "%s.%s" % (decl["name"], name)
        if self.is_op("("):                             # method
            params = self.parse_params()
            self._skip_to_body()
            self.skip_body()
            decl["ops"].append({"vis": vis, "name": name, "params": params, "ret": rtext,
                                "static": static,
                                "abstract": "abstract" in mods and decl["kind"] != "interface"})
        elif self.is_op("{"):                           # property
            writable = self.parse_accessors()
            if self.is_op("="):
                self.i += 1
                init = self._read_initializer()
            else:
                init = []
            if decl["kind"] == "interface":
                self.note(decl, "property " + label)
            else:
                decl["attrs"].append({"vis": vis, "name": name, "type": rtext, "static": static,
                                      "readonly": not writable, "default": self._default_of(init)})
        elif self.is_op("=>"):                          # property with an expression body
            self.i += 1
            self.skip_to_semicolon()
            if decl["kind"] == "interface":
                self.note(decl, "property " + label)
            else:
                decl["attrs"].append({"vis": vis, "name": name, "type": rtext, "static": static,
                                      "readonly": True, "default": ""})
        else:                                           # field(s):  int a;   int a = 1;   int a, b;
            while True:
                init = []
                if self.is_op("="):
                    self.i += 1
                    init = self._read_initializer()
                if decl["kind"] == "interface":
                    self.note(decl, "field " + name)
                else:
                    decl["attrs"].append({"vis": vis, "name": name, "type": rtext, "static": static,
                                          "readonly": "readonly" in mods or "const" in mods,
                                          "default": self._default_of(init)})
                if self.is_op(",") and self.peek(1)[0] == "id":
                    self.i += 1
                    name = self.val()
                    self.i += 1
                    continue
                break
            if self.is_op(";"):
                self.i += 1
            else:
                self.skip_member()

    def _name_before_paren(self):
        j, last = self.i, ""
        while j < len(self.t) and self.t[j] not in (("op", ";"), ("op", "(")):
            if self.t[j][0] == "id":
                last = self.t[j][1]
            j += 1
        return last

    def _name_before_end(self):
        j, last = self.i, ""
        while j < len(self.t) and self.t[j] not in (("op", ";"), ("op", "{")):
            if self.t[j][0] == "id":
                last = self.t[j][1]
            j += 1
        return last

    def _skip_to_body(self):
        """After a parameter list: skip 'where T : class' and the like up to the body."""
        while not self.eof() and not (self.is_op("{") or self.is_op(";") or self.is_op("=>")
                                      or self.is_op("}")):
            if self.is_op("("):                         # : base(x => x)   where T : new()
                self.skip_balanced("(", ")")
            else:
                self.i += 1

    def _vis(self, mods, decl):
        if "public" in mods:
            return "+"
        if "protected" in mods:
            return "#"
        if "internal" in mods:
            return "~"
        if "private" in mods:
            return "-"
        return "+" if decl["kind"] == "interface" else "-"

    def _read_initializer(self):
        """The tokens of '= ...' up to the ';' that ends the member (not consumed)."""
        toks, depth = [], 0
        while not self.eof():
            tok = self.peek()
            if tok[0] == "op":
                v = tok[1]
                if v in ("(", "[", "{"):
                    depth += 1
                elif v in (")", "]", "}"):
                    if depth == 0:
                        break
                    depth -= 1
                elif v == ";" and depth == 0:
                    break
            toks.append(tok)
            self.i += 1
        return toks

    @staticmethod
    def _default_of(init):
        """The initial value as text if it is a plain literal, else ''."""
        if len(init) == 1 and init[0][0] in ("num", "str", "chr"):
            return init[0][1]
        if len(init) == 1 and init[0] in (("id", "true"), ("id", "false"), ("id", "null")):
            return init[0][1]
        if len(init) == 2 and init[0] == ("op", "-") and init[1][0] == "num":
            return "-" + init[1][1]
        return ""

    def parse_accessors(self):
        """At '{' of a property: True when it can be set from outside (a public 'set')."""
        self.i += 1
        writable = False
        while not self.eof() and not self.is_op("}"):
            while self.is_op("["):
                self.skip_balanced("[", "]")
            restricted, public = False, False
            while self.is_id() and self.val() in ("private", "protected", "internal", "public"):
                if self.val() == "public":
                    public = True
                else:
                    restricted = True
                self.i += 1
            if self.is_id("set"):
                if not restricted or public:
                    writable = True
            elif not (self.is_id("get") or self.is_id("init")):
                self.i += 1
                continue
            self.i += 1
            if self.is_op("{"):
                self.skip_balanced("{", "}")
            elif self.is_op("=>"):
                self.i += 1
                self.skip_to_semicolon()
            elif self.is_op(";"):
                self.i += 1
        if self.is_op("}"):
            self.i += 1
        return writable

    def parse_type_tokens(self):
        """Read a type (names, generic arguments, tuple, array brackets, ?) and return its tokens."""
        toks = []
        if self.is_op("("):                             # tuple
            start = self.i
            self.skip_balanced("(", ")")
            toks = list(self.t[start:self.i])
        elif self.is_id():
            toks.append(self.peek())
            self.i += 1
            while True:
                if self.is_op("::") or (self.is_op(".") and self.peek(1)[0] == "id"):
                    toks.append(self.peek())
                    toks.append(self.peek(1))
                    self.i += 2
                elif self.is_op("<"):
                    depth = 0
                    while not self.eof():
                        tok = self.peek()
                        toks.append(tok)
                        self.i += 1
                        if tok == ("op", "<"):
                            depth += 1
                        elif tok == ("op", ">"):
                            depth -= 1
                            if depth == 0:
                                break
                        elif tok in (("op", ";"), ("op", "{")):
                            return None
                else:
                    break
        else:
            return None
        while True:
            if self.is_op("?"):
                toks.append(self.peek())
                self.i += 1
            elif self.is_op("[") and all(self.peek(k) == ("op", ",") for k in range(1, self._rank_len())):
                for _ in range(self._rank_len() + 1):
                    toks.append(self.peek())
                    self.i += 1
            else:
                break
        return toks

    def _rank_len(self):
        """For '[' ',' ... ']' at the current position: the index of the ']' (else 0)."""
        k = 1
        while self.is_op(",", k):
            k += 1
        return k if self.is_op("]", k) else 0

    def parse_params(self):
        """At '(': the parameters as [{"name", "type", "default"}]; the ')' is consumed."""
        self.i += 1
        params, cur, depth, angle = [], [], 0, 0

        def flush():
            p = self._param(cur)
            if p:
                params.append(p)
            cur.clear()

        while not self.eof():
            tok = self.peek()
            if tok[0] == "op":
                v = tok[1]
                if v in ("(", "[", "{"):
                    depth += 1
                elif v in (")", "]", "}"):
                    if depth == 0:
                        if v == ")":
                            self.i += 1
                        break
                    depth -= 1
                elif v == "<":
                    angle += 1
                elif v == ">":
                    angle -= 1
                elif v == "," and depth == 0 and angle <= 0:
                    flush()
                    self.i += 1
                    continue
            cur.append(tok)
            self.i += 1
        flush()
        return params

    @staticmethod
    def _param(toks):
        toks = list(toks)
        while toks and toks[0] == ("op", "["):          # [NotNull] string s
            depth = 0
            for k, tok in enumerate(toks):
                if tok == ("op", "["):
                    depth += 1
                elif tok == ("op", "]"):
                    depth -= 1
                    if depth == 0:
                        toks = toks[k + 1:]
                        break
            else:
                return None
        eq = next((k for k, tok in enumerate(toks) if tok == ("op", "=")), None)
        head, tail = (toks[:eq], toks[eq + 1:]) if eq is not None else (toks, [])
        while head and head[0][0] == "id" and head[0][1] in ("this", "ref", "out", "in", "params",
                                                              "scoped", "readonly"):
            head = head[1:]
        if len(head) < 2 or head[-1][0] != "id":
            return None
        default = _Parser._default_of(tail)
        if not default and len(tail) == 1 and tail[0][0] == "id":
            default = tail[0][1]                        # = default   = Color.Red is not a single token
        return {"name": head[-1][1], "type": _join(head[:-1]), "default": default}


def read_types(text):
    """What one C# file declares: ([declaration], [notes about things left out]).

    A declaration is a dict with kind (class / interface / enum / datatype), name, abstract,
    attrs, ops, literals (types are still the C# text) and notes."""
    p = _Parser(tokenize(text))
    types = p.parse_all()
    return types, p.notes


# ---------------------------------------------------------------------------- the diagram
_QUALIFIER = re.compile(r"(?:\b[A-Za-z_]\w*\s*\.\s*)+(?=[A-Za-z_])")


def _clean(text):
    text = text.replace("global::", "")
    text = _QUALIFIER.sub("", text)                    # System.Collections.Generic.List -> List
    text = text.replace("?", "")
    return re.sub(r"\s+", " ", text).strip()


def _split_args(inner):
    parts, depth, cur = [], 0, ""
    for ch in inner:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return parts


def split_type(raw):
    """(element type, is a list / array, may be empty, whole type) of a C# type written as text.
    'List<Item>' -> ('Item', True, False, 'List<Item>'); 'string?' -> ('string', False, True, 'string')."""
    nullable = raw.rstrip().endswith("?")
    full = _clean(raw)
    m = re.match(r"^Nullable<(.+)>$", full)
    if m:
        full, nullable = m.group(1).strip(), True
    elem, many = full, False
    arr = re.search(r"(\[[,\s]*\])+$", elem)
    if arr:
        elem, many = elem[:arr.start()].strip(), True
    else:
        m = re.match(r"^(\w+)<(.+)>$", elem)
        if m and m.group(1) in COLLECTIONS and len(_split_args(m.group(2))) == 1:
            elem, many = m.group(2).strip(), True
    return SYSTEM_TYPES.get(elem, elem), many, nullable, SYSTEM_TYPES.get(full, full)


def build_class_diagram(project, decls, name="Imported classes"):
    """Make a class diagram of the declarations. Names the program does not know (decimal,
    Dictionary<string, int>, a type from another library ...) are added to the project's own
    types, so every type list stays valid. Elements are laid out in rows; no lines are drawn.
    Returns (diagram, report)."""
    merged = {}
    report = {"class": 0, "interface": 0, "enum": 0, "datatype": 0, "notes": [], "new_types": []}
    for decl in decls:                                  # partial classes and repeated names: one element
        have = merged.get(decl["name"])
        if have is None:
            merged[decl["name"]] = have = _new_decl(decl["kind"], decl["name"])
        elif have["kind"] != decl["kind"]:
            report["notes"].append("%s is declared twice with a different kind; the first one is used"
                                   % decl["name"])
            continue
        have["abstract"] = have["abstract"] or decl["abstract"]
        for key in ("attrs", "ops", "literals"):
            seen = {_member_key(key, m) for m in have[key]}
            for m in decl[key]:
                if _member_key(key, m) not in seen:
                    have[key].append(m)
                    seen.add(_member_key(key, m))
        for n in decl["notes"]:
            report["notes"].append("%s: %s" % (decl["name"], n))

    imported = set(merged)

    def known(t):
        if t in imported:
            return t
        c = project.canonical_type(t)
        if c:
            return c
        if t not in project.types:
            project.types.append(t)
            report["new_types"].append(t)
        return t

    diagram = model.Diagram("class", name)
    shapes = []
    for decl in merged.values():
        s = diagram.add_shape(decl["kind"], 0, 0)
        s.name = decl["name"]
        s.abstract = decl["abstract"] and decl["kind"] == "class"
        for a in decl["attrs"]:
            elem, many, nullable, _full = split_type(a["type"])
            s.attrs.append({"vis": a["vis"], "name": a["name"], "type": known(elem) if elem else "",
                            "mult": "*" if many else ("0..1" if nullable else ""),
                            "default": a["default"], "static": a["static"], "readonly": a["readonly"]})
        for o in decl["ops"]:
            ret = ""
            if o["ret"]:
                ret = known(split_type(o["ret"])[3])
            ps = [{"name": p["name"], "type": known(split_type(p["type"])[3]), "default": p["default"]}
                  for p in o["params"]]
            s.ops.append({"vis": o["vis"], "name": o["name"], "params": ps, "ret": ret,
                          "static": o["static"], "abstract": o["abstract"]})
        s.literals = [dict(l) for l in decl["literals"]]
        report[decl["kind"]] += 1
        s.fit()
        shapes.append(s)

    x0 = y0 = 40
    gap = 50
    area = sum((s.w + gap) * (s.h + gap) for s in shapes)
    row_w = max([s.w for s in shapes] + [int((area * 1.6) ** 0.5)])     # roughly a 16:10 block
    x, y, row_h = x0, y0, 0
    for s in shapes:                                    # rows, left to right
        if x > x0 and x + s.w > x0 + row_w:
            x, y, row_h = x0, y + row_h + gap, 0
        s.x, s.y = x, y
        x += s.w + gap
        row_h = max(row_h, s.h)
    return diagram, report


def _member_key(kind, m):
    if kind == "attrs":
        return (m["name"], m["type"])
    if kind == "ops":
        return (m["name"], tuple(p["type"] for p in m["params"]))
    return m["name"]


def report_text(report, files, problems=()):
    """The message shown after an import."""
    parts = []
    for kind, one, many in (("class", "class", "classes"), ("interface", "interface", "interfaces"),
                            ("enum", "enumeration", "enumerations"), ("datatype", "struct", "structs")):
        n = report[kind]
        if n:
            parts.append("%d %s" % (n, one if n == 1 else many))
    text = "Added %s from %d file%s." % (", ".join(parts) or "nothing", files, "" if files == 1 else "s")
    text += "\nNo lines are drawn between them."
    if report["new_types"]:
        text += "\n\nTypes the program did not know were added to Diagram > Data types: %s." % \
                ", ".join(report["new_types"][:8]) + (" ..." if len(report["new_types"]) > 8 else "")
    if report["notes"]:
        shown = report["notes"][:10]
        text += "\n\nLeft out (the program has no place for them):\n  " + "\n  ".join(shown)
        if len(report["notes"]) > len(shown):
            text += "\n  ... and %d more" % (len(report["notes"]) - len(shown))
    if problems:
        text += "\n\nCould not read:\n  " + "\n  ".join(problems)
    return text
