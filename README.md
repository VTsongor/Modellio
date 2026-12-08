# UML Studio

A desktop UML editor written in Python 3 with tkinter (no third-party packages). It runs on
Windows and Linux.

## What you can draw

| Diagram | Elements | Links |
|---|---|---|
| Class | class (abstract, static members, stereotype), interface, enumeration, data type | association (roles, multiplicity, navigability, role visibility, qualifier, self-loop), aggregation, composition, generalization, realization, dependency |
| Use case | actor (primary / secondary, stereotype), use case (with extension points), system boundary | association, include, extend (extension point + condition), generalization |
| Sequence | lifeline (`name : Type`), activation box on a lifeline, combined fragment alt / opt / loop / par (draggable operand dividers) | synchronous, asynchronous, return, self message, create (to the lifeline head), destroy (ends in an X) |
| Activity | initial, action, call activity, accept event, time event, send signal, decision / merge, fork / join, object node, pin, final, flow final, partition (swimlane), interruptible region | control flow (guard), object flow, exception flow |
| State machine | initial, state (entry / do / exit, internal activities), state / composite state with any number of regions (each holds its own elements), submachine state, decision, fork / join, history H / H\*, entry / exit points, final, terminate | transition (event [guard] / action) |

Every diagram can also have notes and constraints (`{OCL text}`), attached to any element.

## Starting it

Python 3 with tkinter is needed.

**Windows**

1. Install Python 3 from python.org. In the installer tick "Add python.exe to PATH"
   (tkinter is included by default).
2. Double-click `run.bat`, or open a terminal in this folder and run `python main.py`.

**Linux**

```
sudo apt install python3-tk      # Debian / Ubuntu (Fedora: sudo dnf install python3-tkinter)
python3 main.py                  # or: ./run.sh
```

The program starts empty, with no project. Create a project (File > New project) or open a saved
one (File > Open) to begin; the menus and buttons that need a project are greyed out until then.

## Using it

### Projects and diagrams

* **New project** (File > New project, Ctrl+N, or the first toolbar button) opens a dialog:
  1. Type the project name.
  2. Add the diagrams the project should start with, using the buttons Class, Use case,
     Sequence, Activity and State machine (each with the icon of its diagram type). Every
     button press adds one diagram to the list. Each row shows the icon and the type of the
     diagram (it stays visible whatever you name the diagram), its own name field, so you can
     rename it right there, and an x to remove it again. You can add several diagrams of the
     same type.
  3. Press Create. The project opens with its first diagram shown. At least one diagram is
     needed.
* **Open** (File > Open, Ctrl+O) loads a project saved earlier.
* A project can get more diagrams at any time: the `+` button next to the diagram tabs, the
  Diagram menu, or a right-click in the model explorer (New diagram). The Diagram menu and the
  explorer's right-click menu also rename, duplicate and delete a diagram. Each open diagram has
  its own tab; the x on a tab only closes the tab, the diagram stays in the project.
* Creating or opening another project replaces the open one. If it has unsaved changes the
  program asks whether to save them first.

### Elements and links

* Add an element: pick it in the palette (grouped, collapsible) or in the Insert menu, then click
  the canvas, or drag a rectangle to give it the size you want. Double-click a palette item to
  keep the tool active and place several; `Esc` ends it.
* Add a link: pick a link in the palette, press on the source element and drag to the target (or
  click the source, then the target). Combinations that make no sense (e.g. an include between two
  actors) are refused, and the target highlights red or green while you drag. Click the same
  element twice to make a self-loop. Drag the dot in the middle of a selected link to bend it.
* A link stays fastened to the spot of the element where you drew it: moving or resizing the
  element does not make the line slide to another side. To move an end, select the link and drag
  the green dot at that end along the element's border.
* Sequence diagrams: connect two lifelines with a message. A synchronous call is a solid line with a
  filled arrowhead and it gets its answer by itself: a Return message (dashed line, open arrowhead)
  is drawn a little below it. What the call returns is the "Returns" field in the call's Properties
  (or the Return message's own name); it can stay empty.
  **Calling an operation:** if the receiving lifeline has a type that is a class with operations
  (its own or inherited through generalization / realization), or has no type but is named like
  such a class, the operations are offered in two places. (1) Right after you draw a call (Sync,
  Async or Create), the name box opens on the diagram with the list of the operations under it;
  the same happens on double-click or F2 on a call. Click one (or use the arrow keys and Enter)
  and the message gets its name and its parameter names as the arguments, in one undo step.
  Typing narrows the list down (any part of the name, case does not matter); a name that is
  not an operation can still be typed and is taken as it is (Enter); Esc cancels. (2) The Name
  box in the Properties panel is the same list. For a call to a class without operations, or
  to a lifeline without a type, nothing opens by itself and the name is typed as before.
  Deleting the call deletes its return too.
  An asynchronous call is a solid line with an open arrowhead. Create (solid, open arrowhead,
  ends at the head of the new lifeline) and destroy (solid, open arrowhead, ends in an X on the
  lifeline) are drawn with their stereotype. A message to the same lifeline is drawn as a loop.
* The little boxes on a lifeline (activation boxes) are elements of their own. Where a message is
  drawn to or from a lifeline, a box is made there (or the box already at that height is used).
  Click a box to select it, drag its handles to change its height and width, or type its size in
  the Properties panel. Draw a message to or from a box instead of the lifeline to connect to
  that box, and no new box is made. The box stays centred on its lifeline and moves sideways with
  it; Delete on a box removes the box and leaves its messages on the lifeline. The Activation box
  tool in the palette adds one by hand (click or drag on a lifeline).
* Inside a class, interface, data type or enumeration, click one attribute, operation or literal
  to select just that row: it is marked in the diagram and the Properties panel shows only that
  row's form. Delete removes only that row. Click the header to select the whole element again;
  dragging from a row still moves the element.
* Rename with F2 or a double-click. Right-click for the context menu (rename, clipboard, bring to
  front / send to back, straighten line, ...).
* Move elements with the mouse or the arrow keys (Shift = 10 px). Move a state or partition
  and everything inside it moves along.
* **Free or inside, decided by where the pointer is.** With a tool active, move the pointer over
  the diagram: over empty canvas the new element will be *free* (it belongs to no state); over a
  state, composite state, partition, interruptible region or system boundary that element is
  highlighted (outline and a tint) and the status line says what will happen, e.g. "Final node:
  goes inside A, region 2. Click to place it." A state with several regions highlights the one
  region under the pointer, so the element lands in that region and not across the line. This
  applies to the elements that belong there: in a state the other states and the pseudo-states
  (initial, final, terminate, choice, fork / join, history), in a partition or region the
  activity nodes, in a system boundary the use cases (an actor is never put inside the boundary,
  so nothing is highlighted for it). The element is placed inside the highlighted part (below
  its title band; the container only grows if the element really does not fit). Pins and entry /
  exit points highlight the element they go on and show a marker where they will sit on its
  border. The Region tool shows the dashed line it will add. Esc cancels, and the highlight
  disappears when the pointer leaves the diagram.
* **Moving things in and out.** Drag an existing element the same way: while it is over another
  state / region / partition the target is highlighted ("Let go to drop it there"), and on
  release it is inside it; drop it on empty canvas and it is free again; drop it into another
  region of the same state and it moves to that region. Moving it inside the one it is already in
  highlights nothing. A drop is one undo step. What is inside an element is part of it: it moves
  with it (also the contents of every region) and is listed below it in the model explorer. A simple state that has something inside it (or more than one region) is drawn
  like a composite state: name on top, body below.
* **Pins, entry points and exit points sit ON an element.** Click on an action (or call
  activity, accept event, send signal, time event) with the Pin tool, or on a state with the
  Entry / Exit point tool, and it snaps onto the nearest border of that element; clicking on empty
  canvas does not place one (the status line says why). It stays on that border when the element is
  moved, resized or aligned, is deleted with it and is copied with it. Drag it to slide it along
  the border, round the corner, or onto another element; the arrow keys slide it too. A pin has a
  Direction (Input / Output) in the Properties panel, drawn as an arrow inside the pin: into
  the action for an input pin, out of it for an output pin. Old files: pins are attached to the
  element they sat on when the file is opened.
* **Regions of a state:** choose the **Region** tool in the palette (State machine diagram, under
  States) and click on a state: a dashed line is drawn where you click and the state gets one more
  region. Each region has room for a state (90 px): the line is moved down a little if you
  clicked near the top of a region, and what lies below it moves down if there is not enough room
  under the line. Click again for more regions (also between two others). Undo takes the last one
  away. The Regions box in the Properties panel (simple and composite states, 1 to 20) does the
  same by number: a new region is added below the others and what is already inside stays where
  it is. Each region holds its own elements: an element belongs to the
  region it lies in, and the model explorer shows a Region node for each. Select the state and
  drag the small square handles on its right edge to move the dividers (regions stay at least
  24 px tall and the other dividers do not move). With fewer regions the last ones are merged
  into the one above.

### Properties panel (right side)

Select an element or a link to edit it. The panel shows the fields that element has.

* Class, interface, data type: an attribute list and an operation list. Each item has a form
  (visibility, name, type, multiplicity, default value, static, read-only; operations also have
  a return type, abstract and a parameter list). There is also a quick-add line above each list:
  typing `- age : int [0..1] = 18` or `+ getName(id : int) : String` and pressing Enter adds the
  item. Rows can be moved up and down. Attributes and operations can be hidden with
  "Show attributes" / "Show operations".
* Add getter and setter (button under the attribute list): with an attribute selected, creates
  `getX()` and `setX(value)` for it. If you change the attribute's type later, the getter and
  setter get the new type too (unless you edited them yourself). For a read-only attribute a
  warning tells you that a setter should not exist; nothing is deleted for you. A static
  attribute gets static accessors.
* Types: the type boxes (attribute type, return type, parameter type) accept only an existing
  type: a primitive type (`int`, `long`, `short`, `byte`, `float`, `double`, `boolean`, `char`,
  `String`, `Date`, `Object`, `void`, `integer`, `bool`, `string`), a data type of your own
  (Diagram > Data types...) or any class, interface, enumeration or data type drawn in the
  project. A class you draw is a usable type immediately. You can type in the box, and a list
  shows the types that start with what you typed (Up / Down and Enter, or a click, take one; the
  button at the right edge shows all of them, like in every other list). An attribute, a
  parameter and the return value of an operation always have a type, so the box is never empty:
  when you press Enter or leave the box, a name that is not a type (or no name at all) puts the
  old type back and the status bar says so. A quick-add line that names an unknown type adds
  nothing and says which type is unknown; a quick-add line without a type gets `int` for an
  attribute or parameter and `void` for an operation.
* Empty boxes: a drop-down in which the box may be left empty has the line `(empty)` at the top
  of its list; picking it empties the box, so you do not have to select the text and press
  Delete. That is the case for the attribute multiplicity, the actor stereotype, the type of a
  lifeline or object, the extension point of an extend line and the multiplicities at the ends
  of a line. Boxes that must keep a value have no such line: the types (see above), the
  operator of a combined fragment (alt, opt, loop, par), "Refers to" of a submachine state once it
  is set, the visibility, the number of regions and the orientation of a fork.
* Enumeration: literal list. Fragment: operands with guards. Use case: extension points. Actor:
  stereotype (primary / secondary). State and composite state: entry / do / exit and internal
  activities, number of regions (1-20). Pin: direction (Input / Output) and the action it is on.
* Links: label, guard, action, arguments, role names, multiplicities, navigability, role
  visibility and qualifier, depending on the link.
* Fill and line colours of an element.
* Arrange: select two or more elements (Shift+click, or drag a box around them) and the panel
  shows Left / Center / Right / Top / Middle / Bottom, and with three or more also Space
  horizontally / Space vertically. Buttons that cannot work are greyed out. A composite state
  takes its contents along.

### Fit elements to their text

A toolbar button next to the grid / snap buttons (also in the View menu).

* Off (default): you can drag an element, a class for example, smaller than its text. Text that
  no longer fits is left out: a too-long line ends with "...", rows below the bottom edge are not
  drawn. The element keeps that size when you edit it. An element you did not cut by hand still
  grows by itself when you add text, and anything you add through the lists is made visible.
* On: every element in the project grows until all its text shows and cannot be made smaller than
  its text. Switching it off again puts back exactly the sizes the elements had before (an
  element you resized yourself while it was on keeps the size you gave it).

The switch is saved with the project and is part of undo / redo. PNG and SVG export follow it.

### Model explorer, palette, tabs

* Model explorer (left): all diagrams and elements, with a filter box. What lies inside a state,
  partition or boundary is listed below it (a state with several regions has a Region node for
  each), and pins and entry / exit points are listed below the element they sit on; while the
  filter is used the list is flat. Click an element to jump to it. Right-click a diagram to rename, duplicate or delete it.
* The Diagram menu also has Data types... and Rename project.
* Drag the thin separators between the explorer, palette, canvas and properties panel to resize
  them. The View menu hides and shows them.

### View

* Grid and snap to grid (toolbar and View menu), smart alignment guides while moving (hold Alt to
  disable).
* Zoom with Ctrl + mouse wheel, Ctrl+0 (100 %) and Ctrl+9 (fit to window). Pan with the middle
  mouse button.
* Dark theme (the default) and light theme: View > Switch light / dark theme.

### Editing

Copy, cut, paste, duplicate, delete, select all, undo and redo (the whole project, including
diagram changes).

### Saving and exporting

* File > Save / Open: a project is saved as a readable JSON file (`*.json`) with every diagram, its
  elements and links, and the custom data types.
* File > Import C# code (class diagram): pick one or more `.cs` files and the program adds a new
  class diagram, "Imported classes", with one element for every class, interface, enumeration and
  struct (a `record` becomes a class). Only the elements and their members are made, **no lines**
  are drawn between them. A field or property becomes an attribute (`static`, `readonly` / no
  public setter and `= value` are kept), a method becomes an operation, a constructor too (with the return type `void`,
  because every operation has a return type), the
  visibility (`public`, `private`, `protected`, `internal` = package) is kept. `List<Item>`, `Item[]`
  and `Item?` give the type `Item` with multiplicity `*` / `0..1`; a type the program does not know
  (`decimal`, `Dictionary<string, int>`, ...) is added to Diagram > Data types, so it stays valid in
  every type list. Method bodies are not read. Left out, and listed in the message after the
  import: interface properties, events, indexers, operators, finalizers, delegates. Partial
  classes are merged, nested classes become separate elements, and the base class / interfaces
  of a class are ignored (no generalization lines). Import is one undo step.
* File > Export diagram as PNG: the current diagram as a PNG at twice the screen size, drawn on a
  white page in the light theme whatever theme the editor is in (the file carries its print size, so
  Word places it at normal size). The image is cut to exactly what is drawn, plus a margin, so
  nothing is cropped, and an element that is too small for its text is enlarged in the picture
  (the diagram itself is not changed). An element you cut short on purpose while "Fit elements to
  their text" is off is exported the way it looks on screen. Needs a TrueType font on the
  computer: Segoe UI or Arial on Windows, DejaVu Sans / Liberation / Noto on Linux.
* File > Export diagram as SVG: the vector version.
* File > Export C# code (class diagrams): one `.cs` skeleton per class, interface and
  enumeration with fields for the attributes, `List<T>` for multiplicities of `0..*`, fields from
  association roles, `: Base, IName` for generalization and realization, and stubs for inherited
  abstract operations. The methods throw `NotImplementedException`.

### Keyboard and mouse

| | |
|---|---|
| Ctrl+N / O / S, Ctrl+Shift+S | new / open / save / save as |
| Ctrl+Z, Ctrl+Y | undo, redo |
| Ctrl+C / X / V / D | copy, cut, paste, duplicate |
| Delete, Ctrl+A | delete (the selected row of a class, if one is selected), select all |
| F2 or double-click | rename |
| Arrow keys (+Shift) | nudge 1 px (10 px) |
| Shift+click, drag on empty space | multi-select |
| Alt + drag | move without alignment guides |
| Ctrl + wheel, Ctrl+0, Ctrl+9 | zoom, 100 %, fit to window |
| Middle mouse drag | pan |
| Esc | cancel the tool / clear the selection |
| Right-click | context menu |
