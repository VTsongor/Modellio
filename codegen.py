"""Code and model export of the class diagrams (no tkinter in this file).

cs_files(project)  ->  {"Name.cs": source}   C# skeleton classes, as a modelling tool generates

Rules: an attribute with multiplicity 0..* becomes a list, an association becomes a member
variable named by its role, generalization is ": Base", interface realization is ": IName",
a qualified association becomes a dictionary.
"""
import re

from model import CLASS_LIKE

CS_TYPES = {"string": "string", "integer": "int", "int": "int", "bool": "bool",
            "boolean": "bool", "date": "DateTime", "double": "double", "float": "float",
            "long": "long", "short": "short", "byte": "byte", "char": "char",
            "object": "object", "void": "void"}
VIS_CS = {"+": "public ", "-": "private ", "#": "protected ", "~": "internal "}


def cstype(t):
    t = (t or "").strip()
    return CS_TYPES.get(t.lower(), t) if t else "object"


def _ident(name, fallback="Unnamed"):
    name = re.sub(r"\W", "", name or "")
    return name if name and not name[0].isdigit() else (fallback if not name else "_" + name)


def is_many(mult):
    """True for multiplicities that allow more than one value (*, 0..*, 1..*, 2..5 ...)."""
    mult = (mult or "").strip()
    if not mult:
        return False
    hi = mult.split("..")[-1].strip()
    if hi in ("*", "n", "m"):
        return True
    return hi.isdigit() and int(hi) > 1


def _decap(name):
    return name[:1].lower() + name[1:] if name else name


def _field_type(typ, mult, qual=""):
    t = cstype(typ)
    if qual:
        key = cstype(qual.split(":")[-1].strip() or "object")
        return "Dictionary<%s, %s>" % (key, t), "new Dictionary<%s, %s>()" % (key, t)
    if is_many(mult):
        return "List<%s>" % t, "new List<%s>()" % t
    return t, None


def class_diagram_items(project):
    """(shapes, links, owner) of every class diagram of the project; shapes are
    de-duplicated by name (an element drawn in two diagrams is one class)."""
    shapes, links, by_name = [], [], {}
    for d in project.diagrams:
        if d.dtype != "class":
            continue
        for s in d.shapes:
            if s.kind in CLASS_LIKE and s.name:
                by_name.setdefault(s.name, s)
        shapes.extend(s for s in d.shapes if s.kind in CLASS_LIKE and s.name)
        links.extend((d, l) for l in d.links)
    return by_name, links


# ------------------------------------------------------------------ C#
def cs_files(project):
    by_name, links = class_diagram_items(project)
    ext, impl, fields, uses = {}, {}, {}, {}
    for d, l in links:
        a, b = d.get(l.src), d.get(l.dst)
        if a is None or b is None or a.kind not in CLASS_LIKE or b.kind not in CLASS_LIKE:
            continue
        if l.kind == "generalization":
            ext.setdefault(a.name, []).append(b.name)
        elif l.kind == "realization":
            impl.setdefault(a.name, []).append(b.name)
        elif l.kind == "dependency":
            uses.setdefault(a.name, []).append(b.name)
        elif l.kind in ("association", "aggregation", "composition"):
            def add(owner, target, role, vis, mult, qual):
                typ, init = _field_type(target.name, mult, qual)
                name = _ident(role or _decap(target.name))
                fields.setdefault(owner.name, []).append(
                    (VIS_CS.get(vis or "-", "private "), typ, name, init, l.kind))
            dst_nav = (l.nav in ("target", "both") or l.dst_role or
                       l.kind in ("aggregation", "composition"))
            src_nav = l.nav in ("source", "both") or l.src_role
            if dst_nav:
                add(a, b, l.dst_role, l.dst_vis, l.dst_label, l.src_qual)
            if src_nav:
                add(b, a, l.src_role, l.src_vis, l.src_label, l.dst_qual)

    def sig(o):
        return (o["name"], tuple(cstype(p["type"]) for p in o["params"]))

    def ancestors(n):
        out, todo = [], list(ext.get(n, []) + impl.get(n, []))
        while todo:
            x = todo.pop(0)
            if x not in out and x in by_name:
                out.append(x)
                todo += ext.get(x, []) + impl.get(x, [])
        return out

    def is_abstract(s):
        return s.kind == "class" and (s.abstract or any(o.get("abstract") for o in s.ops))

    def missing_ops(n):
        """Operations a concrete class inherits as abstract / from an interface and has to
        implement: [(operation, True when it comes from an abstract class)]."""
        s = by_name[n]
        if s.kind != "class" or is_abstract(s):
            return []
        anc = ancestors(n)
        done = {sig(o) for x in [n] + anc if by_name[x].kind == "class"
                for o in by_name[x].ops if not o.get("abstract")}
        todo, seen = [], set()
        for x in anc:
            sx = by_name[x]
            for o in sx.ops:
                if (sx.kind == "interface" or o.get("abstract")) and sig(o) not in done \
                        and sig(o) not in seen:
                    todo.append((o, sx.kind != "interface"))
                    seen.add(sig(o))
        return todo

    def params_of(o):
        out = []
        for p in o["params"]:
            txt = "%s %s" % (cstype(p["type"]), _ident(p["name"], "arg"))
            if p.get("default"):
                txt += " = " + p["default"]
            out.append(txt)
        return ", ".join(out)

    def method(o, indent, mods, body=True, override=False):
        ret = cstype(o["ret"]) if o["ret"] else "void"
        head = "%s%s%s%s %s(%s)" % (indent, mods, "override " if override else "", ret,
                                    _ident(o["name"], "Operation"), params_of(o))
        if not body:
            return [head + ";"]
        return [head, indent + "{", indent + "    throw new NotImplementedException();",
                indent + "}"]

    files = {}
    for name, s in by_name.items():
        if name.lower() in CS_TYPES:
            continue                      # a built-in type (date -> DateTime): no file of its own
        out = []
        cname = _ident(name)
        if s.doc.strip():
            out += ["/// <summary>"] + ["/// " + ln for ln in s.doc.strip().splitlines()] + ["/// </summary>"]
        if s.kind == "enum":
            lits = ", ".join(_ident(x["name"], "Literal") for x in s.literals)
            out += ["public enum %s" % cname, "{", "    " + lits, "}"]
        else:
            kw = "interface" if s.kind == "interface" else "class"
            head = "public " + ("abstract " if is_abstract(s) else "") + kw + " " + cname
            parents = [_ident(p) for p in ext.get(name, [])]
            ifaces = [_ident(p) for p in impl.get(name, [])]
            bases = parents[:1] + ifaces if kw == "class" else parents + ifaces
            if bases:
                head += " : " + ", ".join(bases)
            out += [head, "{"]
            if kw == "class":
                for a in s.attrs:
                    typ, init = _field_type(a["type"], a["mult"])
                    if init is None and a.get("default"):
                        init = a["default"]
                    line = "    %s%s%s%s %s" % (VIS_CS.get(a["vis"], "private "),
                                                "static " if a.get("static") else "",
                                                "readonly " if a.get("readonly") else "",
                                                typ, _ident(a["name"], "attribute"))
                    out.append(line + ((" = " + init) if init else "") + ";")
                for vis, typ, fname, init, kind in fields.get(name, []):
                    out.append("    %s%s %s%s;" % (vis, typ, fname, (" = " + init) if init else ""))
            for o in s.ops:
                if kw == "interface":
                    out += method(o, "    ", "", body=False)
                    continue
                mods = VIS_CS.get(o["vis"], "public ") + ("static " if o.get("static") else "")
                if o.get("abstract"):
                    out += method(o, "    ", mods + "abstract ", body=False)
                else:
                    out += method(o, "    ", mods)
            for o, from_class in missing_ops(name):
                out += method(o, "    ", "public ", override=from_class)
            for u in sorted(set(uses.get(name, []))):
                if u.lower() not in CS_TYPES:
                    out.append("    // dependency: uses %s" % u)
            out.append("}")
        text = "\n".join(out)
        usings = []
        if "NotImplementedException" in text or re.search(r"\bDateTime\b", text):
            usings.append("using System;")
        if re.search(r"\b(List|Dictionary)<", text):
            usings.append("using System.Collections.Generic;")
        files[cname + ".cs"] = ("\n".join(usings) + "\n\n" if usings else "") + text + "\n"
    return files
