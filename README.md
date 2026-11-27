# UML Studio

A desktop UML editor written in **Python 3 + tkinter** (no third-party packages).
It covers the five diagram types of the course, with the notation taught in lectures EA02-EA05:

| Diagram | Elements | Links |
|---|---|---|
| Class | class (abstract, static members, stereotype), interface, enumeration, data type | association (roles, multiplicity, navigability, role visibility, qualifier, self-loop), aggregation, composition, generalization, realization, dependency |
| Use case | actor (primary / secondary, stereotype), use case (with extension points), system boundary | association, include, extend (extension point + condition), generalization |
| Sequence | lifeline (`name : Type`), execution specification, combined fragment alt / opt / loop / par (draggable operand dividers) | synchronous, asynchronous, return, self message, **create** (to the lifeline head), **destroy** (ends in an X) |
| Activity | initial, action, **call activity**, **accept event**, **time event**, **send signal**, decision/merge, fork/join, **object node**, **pin**, final, flow final, **partition (swimlane)**, **interruptible region** | control flow (guard), **object flow**, **exception flow** (zigzag) |
| State machine | initial, state (entry / do / exit, internal activities), **composite state with regions**, **submachine state**, decision, fork/join, **history H / H\***, **entry / exit points**, final, **terminate** | transition (event [guard] / action) |

Every diagram also has **notes** and **constraints** (`{OCL text}`), which can be attached to any element.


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
Open `examples/lecture_examples.json` to see the diagrams of the lectures EA02-EA05 redrawn in the
program (bank class diagram, flight use case, phone-service sequence, ticket-purchase and
parcel-pickup activities, adventure-game state machine) - together they use every element and
link kind above.

**Sharp display / display scaling.** The diagram canvas is vector drawing (not pictures), so
text and shapes stay sharp at every zoom level. On Windows the program declares itself
DPI-aware, so 125 % / 150 % display scaling no longer bitmap-stretches the window (the usual
cause of blurry text); the whole interface is scaled to match instead. If the size is wrong,
force a scale factor, e.g. in a terminal: `set UML_SCALE=1.5` and then `python main.py`
(Linux: `UML_SCALE=1.5 python3 main.py`).

## What the lectures describe, and where it is in the program

| Lecture topic | In UML Studio |
|---|---|
| Class: `[vis] name : type [mult] = default`, static (underlined), abstract (italic), `+ - # ~` | attribute / operation lists and the quick-add line; visibility, static, abstract, read-only checkboxes |
| Generate getter / setter | *Add getter and setter* button under the attribute list. If you later change the attribute's type, `getX` and `setX` get the new type too (unless you edited them yourself). The button always creates both; for a read-only attribute a warning tells you the setter should not exist (nothing is deleted for you), a static attribute gets static accessors |
| Multiplicity `1`, `0..1`, `*`, `1..*`, `m..n` | editable drop-downs on both link ends |
| Association roles, role visibility, navigability, qualifier, self-association | Properties > *Ends* (role, `+ - # ~`, arrow, qualifier box on the end) |
| Sequence: create / destroy message, execution specification, combined fragments with guards | *Create* / *Destroy* links, activation bar, fragment with operands; drag the dotted divider to resize operands |
| Activity: call activity, accept event, time event, send signal, object nodes, pins, partitions, interruptible region, exception | palette groups *Nodes*, *Events and signals*, *Objects*, *Partitions and regions* |
| State machine: composite states with 1-4 regions, submachine, history, entry / exit points, terminate | palette groups *States*, *Pseudo-states*, *Entry and exit points*; set *Regions* (1-4) in Properties; points snap onto the border and move with their state |
| Use case: primary / secondary actors, extension points, include / extend | actor *Stereotype* (primary / secondary) and use case *Extension points* in Properties |
| Constraints (OCL) | *Constraint* element |
| Modelio code generation (Java) | File > Export Java code - one `.java` skeleton per class / interface / enum: attributes, `List` for `0..*`, fields from association roles, `extends` / `implements`, stubs for inherited abstract operations |
| Modelio model exchange (XMI) | File > Export XMI model - UML 2.5 XMI of the class model (classes, interfaces, enums, attributes, operations, associations with ends, generalizations, realizations, dependencies) |

Not part of the program because they are theory rather than editor functions: UML profiles,
the MOF / meta-model levels, scenario text generation (the slides say it is not part of UML),
component and package diagrams (the course scope here is the five diagram types).

## Saving a diagram as a picture

**File > Export diagram as PNG...** writes the current diagram as a PNG at twice the screen size
(sharp when pasted into Word; the file also carries its print size, so Word places it at the
normal size). It is always drawn on a white page in the light theme, whatever theme the editor is in.

* **Nothing is cut off.** The program first measures everything it is about to draw - shapes, link
  labels and every piece of text - and cuts the image to exactly that, plus a margin.
* **Text always fits its element.** An element that is too small for its own text (for example
  a class whose name was typed longer than the box) is enlarged in the exported picture, using the
  same fitting the editor does when you type. Nothing is ever made smaller, and the diagram in the
  editor is not changed. The status bar says how many elements were enlarged.
* **The one exception is an element you cut short on purpose** while *Fit elements to their text*
  is off (see below): it is exported the way it looks on screen. Switch the option on first if you
  want everything in full.
* Needs a TrueType font on the computer: Segoe UI (or Arial) on Windows, DejaVu Sans / Liberation /
  Noto on Linux. If none can be found the program says so instead of writing a broken file.

**File > Export diagram as SVG...** is the vector version (scales without limit, but it is
drawn with whatever font the program that opens it has).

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
* **Data types**: the type boxes (attribute type, return type, parameter type) accept only an
  existing type: a primitive type (the Java-style ones and the lecture's `integer`, `bool`,
  `string`), your own types (Diagram > Data types...) or any class / interface / enumeration /
  data type drawn in the project - a class you draw is a usable type immediately. You can type in
  the box and a list shows the types that start with what you typed (Up / Down + Enter or a click
  takes one; the arrow button shows all of them). Press Enter or leave the box: a name that is not
  a type empties the box and the status bar says so. A type that was already there when you only
  visit the box is left alone. Quick add (`+ move(to : Foo) : Bar`) follows the same rule.
* **Resize the panes** by dragging the thin separators between the explorer, palette, canvas and
  properties panel. View menu hides/shows them.
* **Model explorer** (left): all diagrams and elements, with a filter box. Click an element to jump
  to it. Right-click a diagram to rename / duplicate / delete.
* **Fit elements to their text** (toolbar button next to the grid / snap buttons, or View menu).
  *Off* (the default): you can drag an element - a class, for example - smaller than its text. The
  text that no longer fits is left out: a too-long line ends with "...", rows below the bottom edge
  are not drawn. The element keeps that size when you edit it, and a class gets all eight resize
  handles. An element you did not cut by hand still grows by itself when you add text.
  *On*: every element in the project grows until all its text shows, and cannot be made smaller
  than its text. Switching it *off* again puts back exactly the sizes the elements had before
  (an element you resized yourself while it was on keeps the size you gave it). The switch is
  saved with the project and is part of undo / redo; PNG and SVG export follow it.
* Align / distribute (Properties panel, as soon as two or more elements are selected), smart alignment guides while moving (hold Alt to disable),
  grid and snapping, copy / cut / paste / duplicate, undo / redo, zoom, pan, dark theme (the default; View > Switch light / dark theme),
  PNG and SVG export of the current diagram, Java and XMI export of the class diagrams.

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
codegen.py      Java skeleton and XMI export of the class diagrams (no tkinter)
pngexport.py    PNG export: image writer, anti-aliased rasteriser, TrueType reader (no tkinter)
icons.py        all icons, drawn in code (anti-aliased), so there are no image files
theme.py        light and dark colour sets, fonts, ttk styling
```

The model knows nothing about tkinter, so it could be reused (or tested) on its own.
Undo/redo stores full snapshots of the project as JSON, which keeps it simple and reliable.

Needs Python 3.6 or newer. Developed and tested on Linux; written to be platform-neutral
(the few platform differences, such as the Alt modifier and mouse buttons, are handled in code).
