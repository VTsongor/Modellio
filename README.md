# UML Studio

A desktop UML editor written in **Python 3 + tkinter** (no third-party packages).
It covers the five diagram types of the course:

| Diagram | Elements | Links |
|---|---|---|
| Class | class, interface, enumeration, data type | association, aggregation, composition, generalization, realization, dependency |
| Use case | actor, use case, system boundary | association, include, extend, generalization |
| Sequence | lifeline, activation bar, combined fragment (alt/opt/loop/...) | synchronous, asynchronous, return message |
| Activity | initial, action, decision/merge, fork/join, final, flow final | control flow (with guards) |
| State machine | initial, state (entry/do/exit), decision, fork/join, final | transition (event [guard] / action) |

Notes can be added to every diagram and attached to any element.

## Running it

**Windows**

1. Install Python 3 from python.org. In the installer tick **"Add python.exe to PATH"**
   (tkinter is included by default).
2. Double-click `run.bat`, or open a terminal in this folder and run `python main.py`.

**Linux**

```
sudo apt install python3-tk      # Debian / Ubuntu (Fedora: sudo dnf install python3-tkinter)
python3 main.py                  # or: ./run.sh
```

Open `examples/webshop.json` (File > Open) to see one finished diagram of every type.

**Sharp display / display scaling.** The diagram canvas is vector drawing (not pictures), so
text and shapes stay sharp at every zoom level. On Windows the program declares itself
DPI-aware, so 125 % / 150 % display scaling no longer bitmap-stretches the window (the usual
cause of blurry text); the whole interface is scaled to match instead. If the size is wrong,
force a scale factor, e.g. in a terminal: `set UML_SCALE=1.5` and then `python main.py`
(Linux: `UML_SCALE=1.5 python3 main.py`).

## Using it

* **Add elements**: pick one in the *palette* (grouped, collapsible) or in the *Insert* menu, then
  click the canvas, or drag a rectangle to give it the size you want. Double-click a palette
  item to keep the tool active and place several; `Esc` ends it.
* **Add links**: pick a link in the palette, press on the source element and drag to the target
  (or click source, then target). Invalid combinations (e.g. an *include* between two actors)
  are refused, and the target highlights red/green while you drag. Click an element twice to make a
  self-loop. Drag the dot in the middle of a selected link to bend it.
* **Edit properties** in the right panel. For classes there are attribute / operation lists with a
  form (visibility, name, **type** drop-down, multiplicity, default value, static, read-only;
  operations also have a **return type** and a parameter list) *and* a quick-add line:
  `+ getName(id : int) : String` or `- age : int [0..1] = 18` is parsed for you.
  Link ends have role names, multiplicities and navigability.
* **Data types**: the type drop-downs offer the primitive types, your own types
  (Diagram > Data types...) and every class / interface / enumeration / data type in the project.
* **Resize the panes** by dragging the thin separators between the explorer, palette, canvas and
  properties panel. View menu hides/shows them.
* **Model explorer** (left): all diagrams and elements, with a filter box. Click an element to jump
  to it. Right-click a diagram to rename / duplicate / delete.
* Align / distribute (toolbar), smart alignment guides while moving (hold Alt to disable),
  grid and snapping, copy / cut / paste / duplicate, undo / redo, zoom, pan, dark theme,
  SVG export of the current diagram.

### Keyboard and mouse

| | |
|---|---|
| Ctrl+N / O / S, Ctrl+Shift+S | new / open / save / save as |
| Ctrl+Z, Ctrl+Y | undo, redo |
| Ctrl+C / X / V / D | copy, cut, paste, duplicate |
| Delete, Ctrl+A | delete, select all |
| F2 or double-click | rename |
| Arrow keys (+Shift) | nudge 1 px (10 px) |
| Shift+click, drag on empty space | multi-select |
| Ctrl + wheel, Ctrl+0, Ctrl+9 | zoom, 100 %, fit to window |
| Middle mouse drag | pan |
| Right-click | context menu (rename, clipboard, bring to front / send to back, straighten line, ...) |

## Project files

Projects are saved as readable JSON (`*.json`). They contain every diagram, its elements and
links, and the custom data types.

## Code structure

```
main.py         application window: menus, toolbar, panes, undo/redo, files, theme switch
model.py        the data model (Project > Diagram > Shape / Link), the rules of each diagram
                type, text parsers for attributes and operations, JSON save / load
render.py       draws a diagram. One drawing routine for two "painters": the Tk canvas and SVG
canvas_view.py  the editing surface: mouse / keyboard handling, selection, snapping, clipboard
panels.py       model explorer, palette, tab bar
props.py        properties panel and the list editors for attributes / operations / ...
widgets.py      small reusable widgets: icon button, tooltip, scroll frame, list editor
icons.py        all icons, drawn in code (anti-aliased), so there are no image files
theme.py        light and dark colour sets, fonts, ttk styling
```

The model knows nothing about tkinter, so it could be reused (or tested) on its own.
Undo/redo stores full snapshots of the project as JSON, which keeps it simple and reliable.

Needs Python 3.6 or newer. Developed and tested on Linux; written to be platform-neutral
(the few platform differences, such as the Alt modifier and mouse buttons, are handled in code).
