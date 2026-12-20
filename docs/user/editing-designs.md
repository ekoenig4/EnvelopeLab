# Editing designs

Every change you make — dragging a point, typing a value, placing a notch — is one command
in the undo history. Nothing is edited by hand in JSON.

## Undo, redo, history, snapshots and versions

* **Edit ▸ Undo / Redo** (Ctrl+Z / Ctrl+Y) step through the full history; the menu names
  the edit. The **History** panel lists every edit; click an entry to return to that
  state (you can redo forward again).
* **Snapshots** (History ▸ Snapshots, or Edit ▸ Take snapshot…) keep a named copy of the
  design; *Restore* is itself undoable.
* **Versions** (Edit ▸ Commit version…) give the design a new `version_id` whose parent is
  the previous one, with a message. *Check out* returns to a committed version.
  *Delete version…* (History panel, Versions tab) removes the selected version from the
  project after asking: it cannot be undone, the current design is not changed, and the
  removal is written to the provenance log. A later version still names the removed one
  as its parent, shown as *(removed)*.
* An edit that would make the design invalid (e.g. fewer than 3 gores) is refused, and the
  status bar says why; the design is unchanged.

## The standard-gore editor

The editor's title bar always shows the key figures of the design (volume, height,
maximum diameter and gross lift) and a chip with the **lift margin** after rigging and
payload: ✓ when it is positive, ▲ when it is negative. Below it, a **status banner**
states the worst problem of the design, with the same symbols as the 3D view:

| Banner | When |
|---|---|
| ✕ **The design has errors — outputs are not final.** | the live outputs cannot be computed, or a design check reports an error |
| ▲ **The shape will not hold under load.** | *Shape under load* finds spans that need compression (drawn red on the canvas) |
| ▲ **Negative lift margin.** | the envelope cannot lift its rigging and payload at the operating conditions |

Both limits together read **A design limit is exceeded.** The banner cannot be closed;
it goes when the design is fixed. With *Check the shape under load* off, compression is
not checked and not reported. The boxes of the side column (*Shape under load*, *Solved
shape*, *Constraint locks*, *Live outputs*, ...) are drawn as cards.

### Panels and print roll

The box at the top of the editor's side column changes how the envelope is divided into
panels, at any time after the project is started (each change is one undoable edit):

* **Gores N**: the number of gores. Every panel gets narrower with more gores (special
  shapes keep their place by gore number). Tick *Fixed N* under *Constraint locks* to
  lock it.
* **Panel rows** and **Space equally**: divide every gore into this many panel rows, all
  the same length along the load tape, lettered A, B, C ... from the mouth. Each new row
  keeps the material zone, half-gore cut and settings (label, grain, seam allowance) of
  the old row at its middle; turning vents and single-panel zones (appliques) move to
  the new rows over the same stretch of tape. Notches, tape paths, feature marks and
  manual outlines placed on the old rows are removed, since their positions belong to
  the old panels (*Edit ▸ Undo* brings back the old rows and their marks). Rows with
  measured seam bows (flat-chord gores) cannot be redivided: use the crest loft or
  straight seams first. Rows of different heights are still made with *Split row* and
  *Merge with next* under the rows table, or by typing heights.
* **Half gores**: cut each panel in two, a left and a right half, sewn together down
  the gore centre (the **centre seam**). Each half is about half as wide on the print
  roll. *All rows*, *Rows too wide* (only the rows with a piece larger than the roll) or
  *None*; the *half gores* column of the *Panel rows* table, and the *Half gores* box of
  *Selected row* in Patterns, set one row. The sewn envelope is the same, so simulations
  stay current; the patterns, build pack and mass change (the halves' extra seam
  allowance and the centre seam's thread).
* **Print roll**: whether every piece fits the roll (*Preferences ▸ Print roll width*),
  e.g. *▲ 4 piece(s) of row A, B, C, D LARGER THAN THE 1524 mm roll*. **Suggest…** works
  out what would make them fit, without changing anything: the fewest gores (*14 gores or
  more (now 8)*), half gores for the rows that are too wide, or the fewest equal panel
  rows (*7 equal panel rows or more (now 4)*: shorter panels turned across the roll).

In the build pack each half has its own template and DXF (*row C left half*, *row C right
half*, each cut once per gore); the sewing schedule starts with the centre seams.

* **Profile canvas**: drag a control point; the curve follows while you drag, and
  releasing the mouse makes one edit. Radii cannot become negative.
  The canvas also marks where the panels lie: a tick across the curve at every row seam,
  and the row letter beside its stretch of tape. Selecting a row in the *Panel rows*
  table highlights its stretch in orange. The marks follow the curve while you drag, as
  the fitted rows will. A green dashed line from the axis marks the **equator**, the
  widest point of the envelope, labelled with its diameter. *Live outputs* say how far
  above the mouth the equator is and how far along the tape (also as a percentage of the
  tape length).
  Dash-dot lines from the axis mark the **mouth** and the **top (parachute) hole**,
  labelled with their diameters. With a parachute, a purple dashed line marks its seated
  **edge**, the overlap down the tape from the top hole, labelled with the parachute's
  diameter; it moves when the overlap is changed in the Rigging panel. *Live outputs*
  list the mouth and top-hole diameters and the parachute diameter.
* **Control-point table**: type exact radius and height values (m). *Insert point after*
  adds a point on the curve halfway to the next one; *Delete point* removes one.
  *Set profile from file…* takes the profile of a shape file (`.yaml`) or another project
  (`.elproj`) into the open design: its control points, interpolation and segments.
  Everything else stays (rows, zones, construction, parachute and rigging). The rows are
  refitted to the new tape length, and the design's stated mouth and top-hole diameters
  follow the new profile. Locks still apply, so with *Fixed volume* the imported shape is
  scaled to keep the volume; unlock them to take the shape exactly. It is one edit, and
  *Undo* restores the previous profile.
* **Editing many points at once** (*Edit selected points*):
    * *Select* points by clicking one, Ctrl/Shift+clicking to add or remove one, dragging
      a box on empty canvas, or selecting rows in the table (the two follow each other).
      *Select all* takes every point. Selected points are orange.
    * *Drag* any selected point to move the whole selection.
    * *Soft radius* (m, along the profile) and *falloff*: neighbours within the radius
      follow a drag, scale or rotation, less the further away they are (*smooth*,
      *linear*, *sharp*, *sphere* or *constant*). Use it to push a shoulder out or pull a
      neck in without kinks. *Off* moves only the selected points.
    * *Scale* the selection about its centre (% across and up). *Rotate* it about its
      centre (degrees, counter-clockwise).
    * *Straighten* makes a straight section. The points between the first and last
      selected point go onto the line joining those two.
    * *Smooth* evens out the selected points (all points when none is selected). The
      mouth and top points stay put.
    * *Curvature comb*: red spikes show how sharply the profile bends. Wiggles, flat spots
      and kinks (one tall spike) stand out.
    * *Simplify within* a tolerance (mm) replaces all control points by as few as keep the
      profile within it. The mouth and top points stay, and the status line says how many
      points remain and the largest change. If no profile with fewer points meets the
      tolerance, nothing changes. Use it after importing or tracing a profile with many
      points.

    Each of these is one undoable edit. The constraint locks are applied to the result as
    to any profile edit, and rows stay fitted
    ([theory](../theory/profile-editing.md)).
* **Reference profiles** (below the point tools): other outlines drawn dashed over the
  profile for comparison, each in its own colour with a legend at the top left.
    * *Add from file…* reads a shape file (`.yaml`) or another project (`.elproj`).
    * *Snapshot current* keeps the profile as it is now, so later edits can be compared
      with it.
    * In the table, untick a reference to hide it or type over its name to rename it.
      *Δz* shifts it up or down (m) to line it up with the design. *Max distance* is the
      largest gap between it and the current profile.
    * *Use as profile* makes the selected reference the design's profile. Its outline is
      fitted with as few spline control points as keep it within 2 mm (a reference with
      straight sections needs many; *Set profile from file…* takes a file's profile
      exactly). It is one undoable edit.
    * *Remove* deletes the selected reference.

  A reference keeps its own copy of the outline, 401 points along the tape. It does not
  change when the design or its file changes. References are saved with the project and
  change nothing in the design.
* **Panel rows**: name, finished height along the tape (m) and fabric zone per row;
  *Split row*, *Merge with next*, and *Fit rows to meridian*. With *Keep panel rows
  fitted* (Preferences, on by default) every profile edit rescales the rows in the same
  command.
    * Type over a row's name to rename it. Its pattern marks, panel zones and turning
      vents follow.
    * Clear a row's zone to use the design's first zone. The pattern view's *Fabric zone*
      choice edits the same setting.

* **Gore construction**: *Gores cut as* chooses how the gores are cut.
    * *Lobe (straight seams)* is the default. The gore is cut wider than the
      tape-to-tape chord and bulges between the tapes, set by the gore loft below.
    * *Flat chord (bowed seams)* cuts every row as a flat trapezoid between the tapes.
      The gore is lofted lengthwise instead: its horizontal seams bow outward.

  Switching resets the loft: lobe gores lose their seam bows, and flat-chord gores get a
  default crest loft (2 % of the tape radius, tapered to zero at both ends). With
  *Fixed volume* locked, the profile is corrected to keep the volume, because a flat-chord
  gore holds less than a lobed one. *Profile between points* chooses a smooth *Spline*,
  *Straight segments* (for a measured pattern whose panel sides are straight),
  *Segments (lines, arcs, curves)*, or *Anchors and handles*. The locks and the row fit
  follow that choice.
* **Segment profiles**: with *Segments*, each control point is a joint, and the table
  gets three columns:
    * *span to next*: how the profile runs to the next point. A *line* gives a straight
      cone or cylinder section; an *arc* a circular arc; a *curve* a smooth spline.
      Consecutive curves form one smooth run.
    * *smooth joint*: ticked, the profile has no corner at the point. A ring-less point is
      smooth; a point drawn with a dark ring is a corner.
    * *arc bulge*: the arc's bulge, tan of a quarter of its angle. Positive bows outward
      going up; 0 is straight and 1 a half circle. A greyed value is set by the
      neighbouring span: an arc with a smooth start follows the span before it, and an
      arc with a corner start before a smooth line ends tangent to that line.

    At a smooth joint the more flexible span adapts: lines are fixed, an arc or curve
    takes the neighbour's tangent. A smooth joint that cannot be met, such as two lines
    at an angle, is listed as a warning with the angle of the kink.

    Switching from *Spline* or *Straight segments* to *Segments* keeps the exact shape
    (all curves, or all lines), so you can then change only the spans you want: for
    example a straight cylinder in the middle and an arc shoulder. *Insert point after*
    splits a span into two that draw the same. *Delete point* merges two spans. *Straighten*
    turns the spans it covers into lines. *Simplify* is for spline and straight-segment
    profiles only. Shape files cannot describe segment profiles yet.
* **Anchors and handles**: the control points become anchors, as in a vector drawing
  program. Each point has two tangent handles that shape the curve on either side of it.
    * Select points to see their green handles, and those of their neighbours. Drag a
      handle to shape the curve: a longer handle makes the curve fuller on that side.
    * Each point has a kind, set in the table's *point kind* column or from the
      right-click menu on the point:
        * *smooth*: the handles stay in line, so the profile has no kink there.
        * *symmetric*: the handles stay in line and equally long.
        * *corner*: the handles move freely; the point is drawn with a dark ring.
    * Right-click the curve between two points to make that span *straight* (no
      handles) or *curved* (handles a third of the span long, to pull out).
      *Straighten* with two neighbouring points selected also makes their span straight.
    * Switching from *Spline* draws exactly the same profile, so you can start from
      your current shape. *Straight segments* become spans without handles. *Segments*
      are matched within 0.2 mm, with lines kept straight.
    * Moving, scaling and rotating points carries their handles with them. *Insert
      point after* splits a span without changing the curve. *Delete point* refits the
      two spans as one. *Simplify* refits the profile with fewer anchors within the
      tolerance.
    * The locks scale the handles with the points, so smooth points stay smooth.
    * A point set smooth where the profile still kinks (for example a handle of zero
      length beside a curved span) is listed as a warning.
    * *Adopt* and *Fit to flight shape* keep an anchor profile. *Compensate* needs a
      spline or straight segments. Shape files cannot describe anchor profiles yet.
* **Gore loft** (lobe gores): how far each gore bulges between its two load tapes. Each row of the
  table is a *station* along the tape (0 at the mouth, 1 at the top opening) and its
  *lobe ratio* \(k = \rho/r\), the radius of the fabric lobe over the tape radius; the
  ratio is interpolated between stations and held beyond the first and last. *Extra
  width* shows how much wider than the straight tape-to-tape chord the flat gore is.
    * \(k = 1\) (no loft, the default) is the classic small-bulge gore, \(w = \pi r/N\).
    * \(k > 1\) makes flatter lobes and narrower gores; less fabric and less volume.
    * \(k < 1\) makes fuller lobes and wider gores, down to a half circle at
      \(k = \sin(\pi/N)\), the smallest value accepted.

  *Add station* inserts one in the middle of the widest gap without changing the loft
  until you edit it; *Remove station* deletes the selected one; *Small bulge (no loft)*
  clears the table. The flat patterns, the 3D lobes, the volume, lift and mass all
  follow the loft, and the simulation sews the lofted panels. With *Fixed volume* locked,
  a loft edit also corrects the profile to keep the volume. See
  [theory](../theory/gore-geometry.md#gore-loft-lobe-bulge-between-tapes-goreloft).
* **Crest loft and seam bows** (flat-chord gores): the seams bow in one of three ways.
    * *Crest loft*: the bows are computed from a *crest fraction*, the crest offset in %
      of the tape radius, and a *taper* table of stations along the tape. Edit the
      fraction and the table; *Add station* and *Remove station* work as for the gore
      loft. The panel-row table shows the computed bows read-only, in mm.
      *Follows seam* puts a station on a row's bottom seam, for example *bottom of F*. It
      then moves with that seam when rows are resized, renamed or split, or when the
      profile changes. Typing a station number frees it again. A seam's bow comes from
      the crest offset where the tape turns near that seam (at the seam itself for
      straight tape segments). So for no loft below row F and the full loft from F up,
      set taper 0 at *bottom of E* and 1 at *bottom of F*: the E–F seam is the first to
      bow.
    * *Measured bows*: each row has its own bottom and top bow, typed in the panel-row
      table in mm, positive outward. *Freeze as measured bows* turns the crest loft's
      bows into measured ones, so you can adjust single seams; the panels do not change.
      Editing a bow keeps every other row's bow.
    * *Straight seams*: no bows. *Use crest loft* goes back to the default crest loft.

  The status line gives how much the seam bows add to the gore centreline, over the
  flat trapezoids. *Split
  row* puts a straight seam inside a row with measured bows, and *Merge with next*
  keeps the outer seams' bows. The design volume does not include the crest; see
  [theory](../theory/gore-geometry.md#flat-chord-gores-and-the-crest-loft-flat_chord_rows-crestloft).
* **Constraint locks**: *Fixed height*, *Fixed volume*, *Fixed maximum diameter*,
  *Fixed mouth diameter*, *Fixed top (parachute) hole diameter* and *Fixed N* hold the
  value the quantity had when the lock was switched on. Profile edits are corrected to
  keep every locked value (lengths within 1 mm, volume within 0.1 %); an edit that cannot
  is refused. With height, diameter *and* volume locked, the fullness of the profile
  changes, which also moves the mouth radius unless the mouth diameter is locked too.
  The mouth and top-hole locks hold the first and last control points' radii. While
  locked, that point is drawn with a dotted ring, it moves only up and down when dragged
  (also during the drag), its radius cell in the table is read-only, and it cannot be
  deleted. Typing a mouth or top-hole
  target also sets the design's stated mouth diameter, or its parachute hole and crown
  ring diameters.
  The field beside each lock shows the current value. Type a target there to lock the
  quantity at that value: the profile is solved to it in one step, keeping the other
  locks; a target that cannot be met is refused. See
  [theory](../theory/design-editing.md).

### Shape under load

The **Shape under load** box checks the drawn profile at the design's operating
conditions while you edit it. It takes milliseconds and needs no simulation. A span drawn
in **thick red** would need the fabric to be compressed around the envelope (or along
it). Fabric cannot take compression, so that part will not keep the drawn shape. The
status line says how much of the tape that is and where along it. Everything not red is
held by fabric tension. The check redraws while you drag a point, so you can watch a span
turn red as you over-curve it.

* **Show natural shape** draws (dashed, cyan) the shape whose whole load the tapes
  carry, with your mouth, top opening and tape length. Most good gore designs are far
  from it, because their fabric carries tension around the envelope. It is shown for
  comparison.
* **Snap to a shape that holds** changes only the red spans. Each is given the most
  curvature the load can hold there, and everything else keeps its curvature. Mouth, top
  opening and tape length stay. The profile is refitted within the *Fit tolerance*
  (5 mm). One undoable edit. Unlock *Fixed height*, *Fixed volume* and *Fixed maximum
  diameter* first.

A snapped shape still grows a few centimetres when inflated, from tape and fabric
stretch. Run a solve and use *Compensate* below for that. On the generic fixture the
drawn profile's lowest quarter collapses inward by 62 mm when solved; snapped, it does
not, and the largest deviation halves (103 → 48 mm). See
[theory](../theory/profile-physics.md).

### Solved shape vs profile

The patterns cut from a profile do not inflate exactly onto it. Tapes stretch, gores
lobe and the crown flattens. The **Solved shape vs profile** box draws the tape line of
the latest **Preview** (orange) and **CalculiX** (green) run over the profile canvas,
mirrored like the profile. Each line has a check box to show or hide it. Under each check
box, the run is summarised: its date and mesh, the largest and RMS distance from the
intended profile, and the change of height and maximum diameter.

A few centimetres on an envelope several metres tall are hard to see, so *Show
deviation* (× 1 to × 50) draws the solved lines that many times further from the intended
profile. The numbers are never scaled.

A **stale** run (the design changed since) is drawn dotted and flagged in amber. A run
that is **not converged** is drawn dotted and flagged in red: its shape is not final.
Neither can drive a profile update.

Two buttons change the profile from the run chosen under *Update from*:

* **Compensate towards intended profile** changes the cut so that the inflated tapes land
  on the profile you drew. The first step keeps your drawn profile as the **intended
  profile** (dash-dot purple line). The drawn control points become the *cut* line. Run
  the solver again and repeat: the box lists the largest deviation before each step, so
  you can see it shrink. A third to a half of the error typically goes per step. Lower
  the *Step factor* if a step does not reduce the deviation. *Restore intended profile*
  sets the drawn profile back to the target in one undoable edit. *Keep cut, clear
  target* stops compensating and keeps the current cut.
* **Adopt solved shape** replaces the drawn profile by the solved tape line, so the
  profile shows what the patterns fly. It drops any intended profile.

Both buttons work only from a current, converged run. Both add control points where the
solved line needs them, until the new profile follows it within the *Fit tolerance*
(5 mm by default; the solved line is only known to about the mesh size). Each is one
undoable edit. Unlock *Fixed height*, *Fixed volume*, *Fixed maximum diameter* and the
mouth and top-hole diameter locks first, because the update changes them on purpose. A
*Segments* profile (lines and arcs) cannot follow a solved line. *Compensate* needs
*Profile between points* set to *Spline* or *Straight segments*. *Adopt* turns a
*Segments* profile into a spline in the same undoable edit. The ghost lines are shown
either way.

**Fit profile to simulated shape** does the whole of *Adopt* in one click:

* If there is a current, converged run, it fits the profile to that run. It tries the
  solver under *Update from* first, then the other one.
* If there is none, it starts a preview run (progress in the status bar). When that run
  has converged, it fits the profile to it.
* If the preview does not converge, the profile is not changed, and the box says so in
  red capitals.

**Take out the stretch (cut the flight shape)** is ticked by default. Fit then cuts the
inflated *shape* at the current tape length, with the mouth and the top opening kept at
their sizes. The inflated tapes are slightly stretched (0.1–0.4 % on a full-size
envelope), so cutting the inflated line as it is would make the patterns grow by that
much every time you fit again. The box reports the stretch taken out. Untick it to adopt
the inflated tape line as it is, like *Adopt*.

Repeated flight-shape fits keep the tape length. The shape can still move a little each
time, because re-cut patterns change the equilibrium. On the full-size test envelope it
keeps getting taller and narrower by about 50 mm per fit after ten fits. Check the
deviation after each fit and stop when it no longer matters for your design
([theory](../theory/profile-matching.md#flight-shape)).

The button is unavailable while another run is in progress. Undo takes the fit back in
one step. Afterwards every run is stale, because the profile they solved has changed.

A practical loop: compensate from fast **Preview** runs until the deviation is small,
then run **CalculiX** once to verify, and compensate from it if needed. See
[theory](../theory/profile-matching.md).

## Properties and materials

Select a section in the **Design Tree** (operating conditions, tapes, seam types,
parachute, rigging, turning vents, …) and edit its fields in **Properties**; the
parachute, red line, flying wires and turning vents are added and checked in the
**Rigging** panel ([guide](rigging.md)). Values are SI: lengths m, temperatures K (°C shown
beside), pressure Pa, masses kg.

The **tapes** section sets the tape classes and **vertical_length**, the way the vertical
load tapes are cut:

* *fabric_edge* (default): each tape is as long as the gore edge it is sewn to. A flat
  gore's edge is longer than the design's tape line near the mouth and the top, so these
  tapes hang partly slack and the fabric carries much of the vertical load.
* *tape_line*: each tape is cut to the row's tape length and the gore edge is eased onto
  it, so the tapes carry the vertical load. The simulation models the tapes at that length
  ([theory](../theory/gore-geometry.md#vertical-tape-length)). With few gores (8 or fewer)
  the eased fabric just above the mouth can keep the preview from converging. The result
  then says NOT CONVERGED; a coarser mesh or more gores help.

Each field gets the editor its value needs:

* **Numbers and text** are typed. **Lists** are separated by commas (`E, F`), and
  name-to-value maps are typed as `name=value, name=value` (for example the fixed sizes
  of a scale variant).
* **Yes/no fields** are check boxes, and **fields with fixed choices** (for example a
  vent's direction or a value's source tag) are drop-down lists.
* **Optional values** have a *Clear* button. Clearing a value the design needs, such as
  a centre ring's diameter while the ring is there, is refused.
* **Optional sections**, for example the parachute's crown and centre rings, have *Add*
  and *Remove* buttons. *Add* starts from the rigging defaults.
* **Lists of entries** have *Add* and *Remove* buttons per entry. This covers turning
  vents, seam types, features, scale variants and panel zones, which give single panels
  of a row their own zone. A new entry copies the last one under a free name; a new panel
  zone takes the first free panel.

Fields that another editor owns are shown greyed out with that editor's name: the
profile, rows, gore count, construction and lofts belong to the gore editor, and the zones
to the **Materials** panel. Every change is one undoable step. A value the design schema
refuses is reported and changes nothing.

The **Materials** panel lists your fabric library with source
tags and maps each material zone to a fabric. Type over a zone's name to rename it: every
row, panel zone, parachute and scoop that uses it follows. *Add zone* refuses a name the
design already has. *Remove zone* is refused while anything uses the zone, and the message
says what does. The library is shared by all your designs:
create fabrics there once (**New fabric…**, **Duplicate…**) and use them anywhere; see
[Creating fabrics for all your designs](fabric-library.md).

## The 3D design surface

The 3D view draws the design as a solid surface, so individual gores and panels can be
picked out:

* every panel is drawn in its fabric's colour (its panel zone's, else its row's), with
  every second gore slightly darker;
* the vertical seams (load tapes) are thick dark lines, and the horizontal row seams
  thinner grey rings.

Between the tapes, each gore shows the loft you set in the gore editor, as cut:
* **Lobe gores** bulge as the lobe of their loft (a circle through the tapes without one).
* **Flat-chord gores** are the flat chord between the tapes with the crest raised by the
  crest offset, a parabola across the gore, so the horizontal seams bow outward
  mid-gore. With a crest loft the offset is \(\lambda\tau r\). With measured seam bows
  it is the offset those bows imply at each seam. With straight seams the gores are flat.
  The layer's label says which one is drawn.

How far the fabric really stands out under pressure is a result of the preview and
CalculiX solves.

Other layers:
* **Panel details:** the outlines of the panels in a panel zone, and the tape paths and
  feature locations placed in the pattern view (on every panel of the row, since a row
  is cut once per gore).
* **Special shapes**, each with its feed holes as magenta rings. They are moved onto the
  drawn surface, but are placed and simulated on the surface through the tapes.
* **Parachute and rigging:** the parachute, rigging, turning vents and scoop.

Notches, labels, grain and seam allowances belong to the cut panels and appear in the 2D
pattern view only.

## The 2D pattern view

The pattern view fills the **Patterns** mode (Ctrl+2), beside the Materials panel. The
pieces come in the order they are sewn up a gore: the scoop (if any), the panel rows from
the mouth up (e.g. the Nomex mouth row, then the nylon rows), the parachute's radial panel
and its circular centre panel. **Layout** in the toolbar chooses how they are arranged:

* *Side by side* (default): in that order, left to right on shelves. The number of
  shelves is the one that draws the pieces largest in the view, and the pieces are
  re-arranged when the view is resized. In a wide window the pieces come out 2–4 times
  larger than stacked: 2.6 times for the 4-row test envelope and 4.1 times for a 12-row
  full-size one.
* *Assembled gore*: stacked up one gore as they are sewn, the scoop at the bottom and the
  parachute's centre panel on top, so you can see how the rows meet.
* Rows cut as half gores show their centre seam dashed blue and *(2 half gores)* in
  their label.
* *On the print roll*: every piece (each half of a half-gore row) as its 1:1 page is printed, one page after another
  down a strip of the print roll (**Print roll width** in **Preferences**): the roll's
  width runs across the view between two blue edges, its length runs down. Each piece is
  turned as it is printed (a quarter turn if its height fits across the roll, else
  upright, else turned to its narrowest), and the note beside its page says how much of
  the roll's width it takes and how it is turned. A piece wider than the roll at any turn
  is noted **▲ LARGER THAN THE … ROLL** (with its narrowest width); in the other layouts
  it is labelled *▲ larger than the … roll*. Split the row (more panel rows) or join
  paper to print it. The special shapes' pieces have the same view
  ([special shapes](special-shape-primitives.md)).

**Page on print roll** under *Selected row* says the same for the selected row: e.g.
*2508 mm across the 3700 mm roll, 2085 mm along it; turned 90° (its height across the
roll)*, or **LARGER THAN THE 1524 mm ROLL** in bold amber.

Under the drawing, the *Selected row* form sits beside the balloon in 3D with that row
highlighted: its band round the envelope and one of its panels outlined
([the balloon in every mode](main-window.md#the-balloon-in-every-mode)). The Shape
mode's editor has the same view under the profile.

The pattern view shows only the base envelope. The envelope panels a special shape is
sewn on (its footprint line, match marks and feed holes) are shown with that shape, in the
**Special shapes** mode under *Envelope panels* (see
[special shapes](special-shape-primitives.md)).

The layout is for display only: it does not change the cut files. Each panel row is drawn as cut (dashed) and finished (solid,
filled with the zone's fabric colour) outlines with its label, grain arrow, notches, tapes
and features; the parachute and scoop panels are read-only here (edit them in the
Rigging panel and Properties).
For the selected row you can set the label, grain direction, zone, seam allowance (for all
rows or this row), add notches, tape paths across the panel and feature locations (drag a
feature to move it). *Marks on this row* lists them; *Remove selected mark* deletes one.

Patterns are **regenerated automatically** after every edit (and when a project is
opened), so the view always shows the current design. A status banner over the view, with
the same symbols as the other windows, always says what it shows: ✓ **Patterns are
current**, or ✕ **Patterns could not be regenerated** with the reason (for example rows
that no longer fit the tape), in which case the pieces shown are from before the edit.
To regenerate only on request, untick *Regenerate patterns after every edit* in
**Preferences**: edits then leave the patterns ◷ **STALE** (greyed) until you press
**Regenerate patterns** (on the banner, in the toolbar or F5). Automatic regeneration
became the default in this version; it applies once to settings saved before, and a
choice saved after that is kept.

**Overlay: Deviation from design** (toolbar) colours the flat panels by where the solved
envelope of the latest current, converged run (CalculiX if there is one, else the preview)
lies outside (red) or inside (blue) the design, as in the 3D view. Every gore of a row is
cut from the same panel, so each point of a panel shows the gore that deviates most there;
hover the panel for the value and the gore. A note under the toolbar names the run and the
full scale. Without a current, converged run, or while the patterns are stale, the note
says so and nothing is drawn. Display only: the cut files are not affected.

### Manual outline overrides

*Edit outline (manual override)* shows handles on the selected row's finished outline.
Moving one replaces the generated outline by yours: a **manual override**. It is

* drawn red and labelled **MANUAL OVERRIDE** in the view and the design tree;
* listed in **Validation / Warnings**, together with any seam whose two sides now differ
  by more than 3 mm (vertical seams: the row's left and right sides; horizontal seams:
  the top of one row and the bottom of the next);
* recorded in the **Provenance** log (who, when, largest vertex movement, edge lengths);
  undoing it is logged too;
* an input of the simulation: existing results become **STALE**.

If the design geometry changes after the override was drawn, Validation reports the
override as outdated. *Remove manual override* restores the generated outline.

**Shape the side with anchors (manual override)** (under the selected row) makes the
override from the row's right side as anchors and tangent handles instead of loose
points. It starts from the outline as it is: the generated side fitted within 0.5 mm, or
the points of an existing override as corner anchors. The shared curve editor appears
under the button: drag anchors and handles, double-click the curve to add an anchor,
right-click for an anchor's kind or a span's shape. The dashed curve is the left side,
always the mirror image of the right, so the two gore seams of the row keep one length;
the top and bottom edges stay straight between the corners. A side must run up from its
bottom anchor to its top anchor and stay on its side of the centreline; a change that
does not is refused. Dragging the outline's points in *Edit outline* afterwards makes it
a point override again (undo brings the side back).

## What an edit makes stale

| Edit | Stale afterwards |
|---|---|
| Profile, gore count, rows | patterns, assembly, rest mesh, simulations, flattening, nesting, export |
| Seam allowance | patterns, nesting, export (the rest mesh and simulations stay current) |
| Labels, notches | patterns, nesting, export |
| Grain, row zone | patterns, rest mesh, simulations, nesting, export |
| Manual outline, tape paths, feature locations | patterns, assembly, rest mesh, simulations, flattening, nesting, export |
| Operating conditions, zone fabrics, tapes | simulations (fabrics also nesting and export) |
| Values of a library fabric the design uses (edited in the Materials panel) | simulations, nesting, export (the project file is unchanged) |

Staleness compares fingerprints of the inputs, so undoing an edit makes a result current
again. The **Derived artifacts** node of the design tree shows the state of each.
