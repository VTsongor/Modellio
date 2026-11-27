"""Code and model export of the class diagrams (no tkinter in this file).

java_files(project)  ->  {"Name.java": source}   skeleton classes, as a modelling tool generates
xmi(project)         ->  str                     XMI 2.5 model interchange file (UML class model)

Rules follow the lectures: an attribute with multiplicity 0..* becomes a list, an
association becomes a member variable named by its role, generalization is "extends",
interface realization is "implements", a qualified association becomes a map.
"""
import re
from xml.sax.saxutils import quoteattr

from model import CLASS_LIKE

JAVA_TYPES = {"string": "String", "integer": "int", "bool": "boolean", "date": "Date",
              "double": "double", "float": "float", "long": "long", "short": "short",
              "byte": "byte", "char": "char", "object": "Object"}
BOXED = {"int": "Integer", "boolean": "Boolean", "double": "Double", "float": "Float",
         "long": "Long", "short": "Short", "byte": "Byte", "char": "Character"}
DEFAULTS = {"int": "0", "boolean": "false", "double": "0.0", "float": "0f", "long": "0L",
            "short": "0", "byte": "0", "char": "'\\0'", "void": None}
VIS_JAVA = {"+": "public ", "-": "private ", "#": "protected ", "~": ""}
VIS_XMI = {"+": "public", "-": "private", "#": "protected", "~": "package"}


def _ident(name, fallback="Unnamed"):
    name = re.sub(r"\W", "", name or "")
    return name if name and not name[0].isdigit() else (fallback if not name else "_" + name)


def jtype(t):
    t = (t or "").strip()
    return JAVA_TYPES.get(t.lower(), t) if t.lower() in JAVA_TYPES else (t or "Object")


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
    t = jtype(typ)
    if qual:
        key = jtype(qual.split(":")[-1].strip() or "Object")
        return "Map<%s, %s>" % (BOXED.get(key, key), BOXED.get(t, t)), \
               "new HashMap<%s, %s>()" % (BOXED.get(key, key), BOXED.get(t, t))
    if is_many(mult):
        b = BOXED.get(t, t)
        return "List<%s>" % b, "new ArrayList<%s>()" % b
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


# ------------------------------------------------------------------ Java
def java_files(project):
    by_name, links = class_diagram_items(project)
    ext, impl, fields, uses = {}, {}, {}, {}
    imports = {}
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
                    (VIS_JAVA.get(vis or "-", "private "), typ, name, init, l.kind))
            dst_nav = (l.nav in ("target", "both") or l.dst_role or
                       l.kind in ("aggregation", "composition"))
            src_nav = l.nav in ("source", "both") or l.src_role
            if dst_nav:
                add(a, b, l.dst_role, l.dst_vis, l.dst_label, l.src_qual)
            if src_nav:
                add(b, a, l.src_role, l.src_vis, l.src_label, l.dst_qual)

    def sig(o):
        return (o["name"], tuple(jtype(p["type"]) for p in o["params"]))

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
        """Operations a concrete class inherits as abstract / from an interface and
        has to implement (the generator writes them as stubs, like Modelio does)."""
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
                    todo.append(o)
                    seen.add(sig(o))
        return todo

    files = {}
    for name, s in by_name.items():
        if name.lower() in JAVA_TYPES:
            continue                      # built-in type (date -> java.util.Date): no file
        out, need = [], set()
        cname = _ident(name)
        if s.doc.strip():
            out += ["/**"] + [" * " + ln for ln in s.doc.strip().splitlines()] + [" */"]
        if s.kind == "enum":
            lits = ", ".join(_ident(x["name"], "LITERAL") for x in s.literals)
            out.append("public enum %s {" % cname)
            out.append("    " + lits)
            out.append("}")
        else:
            kw = "interface" if s.kind == "interface" else "class"
            head = "public " + ("abstract " if is_abstract(s) else "") + kw + " " + cname
            parents = [_ident(p) for p in ext.get(name, [])]
            ifaces = [_ident(p) for p in impl.get(name, [])]
            if kw == "interface":
                if parents + ifaces:
                    head += " extends " + ", ".join(parents + ifaces)
            else:
                if parents:
                    head += " extends " + parents[0]
                if ifaces:
                    head += " implements " + ", ".join(ifaces)
            out.append(head + " {")
            if kw == "class":
                for a in s.attrs:
                    typ, init = _field_type(a["type"], a["mult"])
                    if init is None and a.get("default"):
                        init = a["default"]
                    line = "    %s%s%s%s %s" % (VIS_JAVA.get(a["vis"], "private "),
                                                "static " if a.get("static") else "",
                                                "final " if a.get("readonly") else "",
                                                typ, _ident(a["name"], "attribute"))
                    out.append(line + ((" = " + init) if init else "") + ";")
                    need.add(typ)
                for vis, typ, fname, init, kind in fields.get(name, []):
                    out.append("    %s%s %s%s;" % (vis, typ, fname, (" = " + init) if init else ""))
                    need.add(typ)
            for o in s.ops:
                ret = jtype(o["ret"]) if o["ret"] else "void"
                params = ", ".join("%s %s" % (jtype(p["type"]), _ident(p["name"], "arg"))
                                   for p in o["params"])
                need.update([ret] + [jtype(p["type"]) for p in o["params"]])
                if kw == "interface":
                    out.append("    %s %s(%s);" % (ret, _ident(o["name"], "operation"), params))
                    continue
                mods = VIS_JAVA.get(o["vis"], "public ") + ("static " if o.get("static") else "")
                if o.get("abstract"):
                    out.append("    %sabstract %s %s(%s);" % (mods, ret, _ident(o["name"], "operation"), params))
                else:
                    out.append("    %s%s %s(%s) {" % (mods, ret, _ident(o["name"], "operation"), params))
                    out.append("        // TODO: implement")
                    dflt = DEFAULTS.get(ret, "null")
                    if dflt is not None:
                        out.append("        return %s;" % dflt)
                    out.append("    }")
            for o in missing_ops(name):
                ret = jtype(o["ret"]) if o["ret"] else "void"
                params = ", ".join("%s %s" % (jtype(p["type"]), _ident(p["name"], "arg"))
                                   for p in o["params"])
                out.append("    @Override")
                out.append("    public %s %s(%s) {" % (ret, _ident(o["name"], "operation"), params))
                out.append("        // TODO: implement")
                dflt = DEFAULTS.get(ret, "null")
                if dflt is not None:
                    out.append("        return %s;" % dflt)
                out.append("    }")
            for u in sorted(set(uses.get(name, []))):
                if u.lower() not in JAVA_TYPES:
                    out.append("    // dependency: uses %s" % u)
            out.append("}")
        text = "\n".join(out)
        head = []
        if re.search(r"\bList<|\bArrayList<", text):
            head += ["import java.util.List;", "import java.util.ArrayList;"]
        if "Map<" in text:
            head += ["import java.util.Map;", "import java.util.HashMap;"]
        if re.search(r"\bDate\b", text):
            head.append("import java.util.Date;")
        files[cname + ".java"] = ("\n".join(head) + "\n\n" if head else "") + text + "\n"
    return files


# ------------------------------------------------------------------ XMI
def xmi(project):
    by_name, links = class_diagram_items(project)
    ids = {}

    def sid(prefix, key):
        return ids.setdefault((prefix, key), "%s_%d" % (prefix, len(ids) + 1))

    types = {}                                      # primitive type name -> id

    def type_ref(name):
        if name in by_name:
            return sid("c", name)
        if name not in types:
            types[name] = sid("t", name)
        return types[name]

    def mult(lo, hi, indent):
        return ('%s<lowerValue xmi:type="uml:LiteralInteger" value="%s"/>\n'
                '%s<upperValue xmi:type="uml:LiteralUnlimitedNatural" value="%s"/>\n'
                % (indent, lo, indent, hi))

    def bounds(m):
        m = (m or "").strip()
        if not m:
            return "1", "1"
        if ".." in m:
            lo, hi = [x.strip() for x in m.split("..", 1)]
        else:
            lo = hi = m
        lo = "0" if lo in ("*", "n", "m") else lo
        return lo, ("*" if hi in ("*", "n", "m") else hi)

    rels = {}                                       # owner name -> [xml]
    assoc_xml = []
    for d, l in links:
        a, b = d.get(l.src), d.get(l.dst)
        if a is None or b is None or a.kind not in CLASS_LIKE or b.kind not in CLASS_LIKE:
            continue
        if l.kind == "generalization":
            rels.setdefault(a.name, []).append(
                '      <generalization xmi:id="%s" general="%s"/>' % (sid("g", l.id), sid("c", b.name)))
        elif l.kind == "realization":
            assoc_xml.append(
                '    <packagedElement xmi:type="uml:InterfaceRealization" xmi:id="%s" name=%s '
                'client="%s" supplier="%s" contract="%s"/>' % (
                    sid("ir", l.id), quoteattr(l.label or ""), sid("c", a.name), sid("c", b.name),
                    sid("c", b.name)))
        elif l.kind == "dependency":
            assoc_xml.append(
                '    <packagedElement xmi:type="uml:Dependency" xmi:id="%s" name=%s '
                'client="%s" supplier="%s"/>' % (
                    sid("dep", l.id), quoteattr(l.stereo or l.label or ""), sid("c", a.name),
                    sid("c", b.name)))
        elif l.kind in ("association", "aggregation", "composition"):
            e1, e2 = sid("e", "%d.src" % l.id), sid("e", "%d.dst" % l.id)
            agg = {"aggregation": "shared", "composition": "composite"}.get(l.kind, "none")
            lo1, hi1 = bounds(l.src_label)
            lo2, hi2 = bounds(l.dst_label)
            vis1 = VIS_XMI.get(l.src_vis or "+", "public")
            vis2 = VIS_XMI.get(l.dst_vis or "+", "public")
            nav_dst = l.nav in ("target", "both")
            nav_src = l.nav in ("source", "both")
            nav = " ".join(x for x, on in ((e1, nav_src), (e2, nav_dst)) if on)
            # the diamond sits at the source (the whole); the part end carries the kind
            end = ('      <ownedEnd xmi:id="%s" name=%s visibility="%s" type="%s" association="%s"'
                   ' aggregation="%s">\n%s      </ownedEnd>')
            assoc_xml.append(
                '    <packagedElement xmi:type="uml:Association" xmi:id="%s" name=%s memberEnd="%s %s"%s>\n'
                '%s\n%s\n    </packagedElement>' % (
                    sid("as", l.id), quoteattr(l.label or ""), e1, e2,
                    (' navigableOwnedEnd="%s"' % nav) if nav else "",
                    end % (e1, quoteattr(l.src_role or ""), vis1, sid("c", a.name), sid("as", l.id),
                           "none", mult(lo1, hi1, "        ")),
                    end % (e2, quoteattr(l.dst_role or ""), vis2, sid("c", b.name), sid("as", l.id),
                           agg, mult(lo2, hi2, "        "))))

    body = []
    for name, s in by_name.items():
        cid = sid("c", name)
        kind = {"interface": "uml:Interface", "enum": "uml:Enumeration",
                "datatype": "uml:DataType"}.get(s.kind, "uml:Class")
        attrs = ' isAbstract="true"' if s.abstract and s.kind == "class" else ""
        el = ['    <packagedElement xmi:type="%s" xmi:id="%s" name=%s%s>' % (kind, cid, quoteattr(name), attrs)]
        if s.doc.strip():
            el.append('      <ownedComment xmi:id="%s" body=%s/>' % (sid("cm", name), quoteattr(s.doc.strip())))
        el += rels.get(name, [])
        if s.kind == "enum":
            for lit in s.literals:
                el.append('      <ownedLiteral xmi:id="%s" name=%s/>' % (
                    sid("lit", name + "." + lit["name"]), quoteattr(lit["name"])))
        else:
            for a in s.attrs:
                lo, hi = bounds(a["mult"])
                el.append('      <ownedAttribute xmi:id="%s" name=%s visibility="%s" type="%s"%s%s%s>' % (
                    sid("at", name + "." + a["name"]), quoteattr(a["name"]),
                    VIS_XMI.get(a["vis"], "private"), type_ref(a["type"] or "int"),
                    ' isStatic="true"' if a.get("static") else "",
                    ' isReadOnly="true"' if a.get("readonly") else "",
                    "" if not a.get("default") else ""))
                el.append(mult(lo, hi, "        ").rstrip("\n"))
                if a.get("default"):
                    el.append('        <defaultValue xmi:type="uml:LiteralString" value=%s/>' % quoteattr(a["default"]))
                el.append("      </ownedAttribute>")
            for o in s.ops:
                key = name + "." + o["name"] + "(" + ",".join(p["type"] for p in o["params"]) + ")"
                el.append('      <ownedOperation xmi:id="%s" name=%s visibility="%s"%s%s>' % (
                    sid("op", key), quoteattr(o["name"]), VIS_XMI.get(o["vis"], "public"),
                    ' isStatic="true"' if o.get("static") else "",
                    ' isAbstract="true"' if (o.get("abstract") or s.kind == "interface") else ""))
                for p in o["params"]:
                    el.append('        <ownedParameter xmi:id="%s" name=%s direction="in" type="%s"/>' % (
                        sid("pa", key + "." + p["name"]), quoteattr(p["name"]), type_ref(p["type"] or "int")))
                if o["ret"] and o["ret"] != "void":
                    el.append('        <ownedParameter xmi:id="%s" direction="return" type="%s"/>' % (
                        sid("rt", key), type_ref(o["ret"])))
                el.append("      </ownedOperation>")
        el.append("    </packagedElement>")
        body.append("\n".join(el))
    prim = ['    <packagedElement xmi:type="uml:PrimitiveType" xmi:id="%s" name=%s/>' % (i, quoteattr(n))
            for n, i in types.items()]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<xmi:XMI xmi:version="2.5.1" xmlns:xmi="http://www.omg.org/spec/XMI/20131001" '
            'xmlns:uml="http://www.omg.org/spec/UML/20161101">\n'
            '  <uml:Model xmi:id="model" name=%s>\n%s\n  </uml:Model>\n</xmi:XMI>\n' % (
                quoteattr(project.name or ""), "\n".join(prim + body + assoc_xml)))
