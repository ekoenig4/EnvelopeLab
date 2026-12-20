# The main window

The window shows one **workflow mode** at a time. The mode tabs sit above the workspace;
the menu **View** lists the same modes with shortcuts:

| Mode | Shortcut | Shows |
|---|---|---|
| **Shape** | Ctrl+1 | The gore editor: meridian profile, control points, panel rows, constraint locks and live outputs |
| **Patterns** | Ctrl+2 | The 2D pattern view beside the **Materials** panel (fabric library and material zones) |
| **Rigging** | Ctrl+3 | The **Rigging** panel: parachute, red line, flying wires, turning vents, scoop |
| **Special shapes** | Ctrl+4 | The **Special Shapes** panel: domes, tubes, revolved and mesh shapes on the envelope, their cutting patterns and simulations ([guide](special-shape-primitives.md#in-the-desktop-application)) |
| **3D / Simulation** | Ctrl+5 | The 3D view above the **Simulation Runs** table |
| **Colours** | Ctrl+6 | The **Panel Colours** grid and colour picker: colour every panel of the envelope and the special shapes ([guide](panel-colours.md)) |
| **History** | Ctrl+7 | Undo history, snapshots, versions and provenance |
| **Lift charts** | Ctrl+8 | The **Lift Charts** of the design beside the curves they draw: maximum load, top temperature needed and ceiling, redrawn as you edit ([guide](lift-charts.md#the-lift-charts-mode)) |

Two areas stay visible in every mode:

* the **sidebar** on the left, with the **Design Tree** above **Properties**. Selecting an
  element in the tree shows its values in Properties, whatever the mode.
* the **Validation / Warnings** strip at the bottom. The layout cannot hide it, so errors,
  factor-of-safety failures and stale or unconverged results stay on screen while you
  work in any mode. Its header counts the findings with the same chips as the rest of the
  application (✕ errors, ▲ warnings, i notes, or ✓ *No problems found*), and each finding
  starts with its symbol, errors first. The **Show** menu ticks *Errors*, *Warnings* and
  *Notes* to show or hide those rows in the list (the button then says what it hides);
  the counts always include every finding. Click a
  finding to select the element it is about.

Mode tabs repeat the indicators of the panels they hold: **●** for unsaved changes and
**[STALE]** when a result they show is out of date (for example *Simulation Runs
[STALE]* after an edit, or *Patterns [STALE]* when automatic pattern regeneration is
turned off in Preferences, until you press **Regenerate patterns**). A stale panel's
title is drawn in red.

## Moving around the 3D view

The mouse works as on the build pack's 3D page. Drag with the left mouse button to turn
the balloon: a sideways drag turns it about its vertical axis, a drag up or down tilts it
(it stops just short of looking straight down or up). The balloon always stays upright on
screen, and a drag back to where it started brings the view back exactly. Drag with the
right or middle button (or Shift and the left button) to pan, so the balloon follows the
pointer, and turn the wheel to zoom. Click a face or an axis of the
**orientation cube** in the top right corner to look along it. The tools on the left of
the view are **Probe** (click an element for its zone and values), **Drag** (move special
shapes), **Profile** (edit the profile with the spline widget), **Section** (clip the
results with a plane) and **Reset** (reset the camera); what the toolbar, the status banner
and the run details show is described in
[Running simulations](running-simulations.md#results-in-the-3d-view). The row of buttons
under the view places the camera exactly:

| Button | Key | View |
|---|---|---|
| **Front** / **Back** | 1 / Ctrl+1 | From the front or back, mouth down |
| **Side** / **Other side** | 3 / Ctrl+3 | From either side, mouth down |
| **Top** / **Into mouth** | 7 / Ctrl+7 | Down onto the crown, or up into the mouth |
| **Isometric** | 0 | Three-quarter view from above |
| **Fit** | Home | The whole scene, keeping the current direction |
| **◀ Gore** / **Gore ▶** | 4 / 6 | Turn the view one gore (360° / gore count) about the envelope axis |
| **Orthographic** | 5 | Parallel projection on or off: no perspective, so profiles and lengths compare directly |

A second row places the camera on a part of the envelope and keeps viewpoints:

* **Face seam** / **Face gore** with the number beside them: look straight at vertical
  seam *k*, or at the centre of gore *k*, mouth down, with it running up the middle of
  the view. Seams and gores are numbered as in the Rigging panel (gore *k* lies between
  seams *k − 1* and *k*).
* **Zoom to layer**: fit the view to the object selected in the Objects list (the
  envelope, a special shape, the rest mesh, …) as it is drawn, keeping the viewing
  direction.
* **Views**: *Save view* remembers the current viewpoint and projection under a name.
  Choose it in the list to go back there, or *Delete view* to forget it. Saved views
  belong to the project file and are kept between sessions (in the application settings,
  not in the project).

A third row follows the **selection** (the element selected in the Design Tree, a
warning, or any mode): its name, **Face selection** (look straight at it; the view
turns to a new selection by itself), and, for a selected special shape, the **nudge**
arrows and step of the Special shapes' On the balloon tab (10-250 mm; Shift: five
steps). With **Drag** on, pressing a shape also selects it, so the arrows move it next.
The selection is drawn in magenta: a shape's footprint, a panel row's band, a control
point's ring, a rigging component's lines. **Symmetry axis…** opens the Special shapes
mode's On the balloon tab to place an axis, seeing it and the mirror images it would
make as you point. Selecting a shape while in this mode keeps the 3D view.

## The balloon in every mode

The **Shape**, **Patterns** and **Rigging** modes show the balloon in 3D beside their
editor (*On the balloon*), as the Special shapes mode does: the envelope with its seams,
the special shapes and symmetry axes, and the selected element in magenta, the view
turned to face it:

* **Shape**: under the profile. A control point picked on the profile is its ring round
  the envelope; a panel row picked in the table or the tree is its band, with one of its
  panels outlined.
* **Patterns**: beside the *Selected row* form; the selected row (the first one until
  you pick another).
* **Rigging**: beside the cards. Every rigging line is drawn grey; click a card (or edit
  one of its values) to highlight that component: the parachute with its shroud and
  centralizing lines, the flying wires, the red line, the turning vents, or the scoop's
  edge on the mouth.

Drag to turn, the wheel to zoom, double click to face the selection again. With the 3D
View on (Preferences) these views are drawn by the graphics card. Drag the splitter
handle to give a view more room.

**Profile editors** (the envelope profile in Shape mode, a revolved shape's Profile tab,
points or anchors): turn the **wheel** to zoom in about the pointer, **drag with the
middle button** to pan, press **+** / **−** to zoom about the middle, and press **F**,
click **⤢ Fit** in the corner or double click empty space to see the whole profile again.
The left button keeps editing as before (points, anchors, handles, selection boxes), at
any zoom, and edits leave a zoomed view where it is.

The number keys follow the numeric-keypad views of common 3D programs, and they work on
the number row too. They act when the 3D view or its panel has the keyboard focus (click
the view first). Stepping by gores keeps a seam or a gore centre in the same place on the
screen, so the gores can be checked one by one. The chosen view stays when the scene
changes, for example when a run finishes.

## Where a number acts, and changing it live

Point at any field that changes the design (in Properties, the gore editor, the rigging
cards or a special shape's layout) and the 3D views draw in amber where it acts: the
mouth for the mouth diameter, the band below the top for the seal overlap, a row's band
for its height, every gore seam for the gore count, the whole envelope for operating
conditions, a shape's seams, splits or cap for its layout values. The inlay caption names
it (for example "▶ mouth diameter: the mouth"). Click into the field and the views also
turn to face that place.

Numbers change in real time:

* in Properties, turn the mouse wheel over a number or press ↑/↓ to step it by one unit
  of its second digit (hold Shift for ×10, Ctrl for ×0.1);
* hold or scroll a spin box;
* drag a control point on the profile.

The views follow every step, and one continuous change is one undo step.

## Resizing

Every divider between areas can be dragged. A mode page or form that needs more space
than the window has scrolls instead of growing the window, so the window fits a
1280 × 800 screen, also with large system fonts. Only the
sidebar can be collapsed (drag its divider to the left edge, or **View ▸ Show sidebar**);
the mode page and the warnings strip always keep some space. The **Special shapes** mode
collapses the sidebar and makes the warnings strip compact (never hidden) while it is
shown, and puts both back as they were when you leave it; a layout saved there keeps
them as they are in the other modes.

## Saving, loading and resetting the layout

* The layout (mode, divider positions, window size and position) is remembered when you
  close the window and restored at the next start.
* **View ▸ Save layout** stores the current mode and divider positions.
  **View ▸ Load saved layout** returns to them (the window keeps its size).
* **View ▸ Reset layout** returns to the default divider positions and the Shape mode.

Layouts are stored in the application settings, not in the project file, so they apply to
every design. A layout stored by an older EnvelopeLab with a different window structure is
ignored and the defaults are used.
