# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]
- Changed: **Numba is a normal dependency** (ADR-0091), so every installation has the
  compiled preview solver; `pip install -e ".[gui]"` alone used to leave it out without
  saying so. The `fast` extra is empty and still accepted. Results are unchanged.
- Changed: the **preview solver finishes with Newton steps** (ADR-0090), which makes
  special shapes 5 to 20 times faster and a full envelope about 5 times (a 2,656 m³ project
  at the default mesh: envelope 17.9 s to 3.2 s, its slowest shape 88 s to 3.7 s). The
  equilibrium and the convergence criterion are the same. Results move within the solver's
  tolerance: there, positions by at most 0.011 mm, stresses by 2.5e-5 and tape tensions
  by 2.4e-6 of their maximum; no benchmark value changes. Should the steps fail, the solver
  relaxes to the end as before. `SolverSettings(newton=False)` turns them off.
- Changed: **special shapes move at once in the 3D views** (ADR-0089). A shape you nudge or
  type a new position for is drawn at its new place in the next frame, and a dragged shape
  follows the pointer together with its mirror twin (before, only a ring or a ball moved).
  **Mesh shapes** now have a fast preview like the others. The main 3D view redraws only
  what changed instead of rebuilding the whole scene on every edit. Designs, build packs
  and results are unchanged.
- Changed: editing a project with mesh shapes is faster: the mesh is no longer copied
  number by number on every edit. Nothing in the project file changes.
- Changed: the envelope's seam model is built faster: an edge outline that repeats on every
  gore has its seam allowance measured once. The model is unchanged, bit for bit.
- Changed: placing domes and revolved shapes is faster: a lookup table that only
  simulations need is made when one asks for it. Every piece is unchanged, bit for bit.
- Changed: the **longest page** of the print roll and of width-only paper now goes up to
  **100 m** (was 5 m), and nested sheets are up to that long (ADR-0088). Pages over
  5.08 m (200 in) are written with the PDF 1.6 page unit (*UserUnit*); the export says so,
  since some viewers ignore it and show those pages too short. Pages up to 5.08 m are
  unchanged.
- Added: a **longest page for the print roll** (default 5 m, ADR-0087), set beside the
  roll width in *Export build pack* and in Preferences (*Print roll longest page*), and
  for a scale model's *Maximum width only* paper, beside its width. It replaces the
  nesting's *Longest sheet*: nested sheets follow the stock's longest page, and so do
  the per-piece templates. A piece longer than it is printed on consecutive pages along its length,
  overlapping 10 mm, with a join line and crosses, and a calibration pair on every page.
  Page breaks fall between labels. The output QA checks the limit. Build-pack format 9
  (`max_page_length_mm` in the index). With the default 5 m, a piece longer than 5.08 m,
  which no PDF reader shows whole, is now split.
- Added: a **progress window while a build pack is exported**, saying what is being
  written (pieces, each template, the nesting, each document), with a *Cancel* button
  that stops the export at its next step.
- Changed: **build-pack export is about 3 times faster** (the sample with three shapes and
  every document: 78 s to 27 s; a 1:3 model of a 2,600 m³ special shape: 72 s to 49 s).
  The label placement's free-room scan and the CAD preview images are computed in bulk.
  Every template, nested sheet, document and image is unchanged, byte for byte.
- Fixed: the print summary on a scale model's *Maximum width only* paper compared page
  counts ("4 sheets instead of 49 - saves 45 sheets"), though nested pages run up to the
  longest sheet (5 m). On that paper, as on the roll, it now gives the length of paper
  each way and reports the saving in length (for example 19.4 m of paper instead of
  38.8 m, 45 fewer pages).
- Added: after a build-pack export, a **print summary** in a message and the status bar:
  the pages (or sheets of paper) of the templates in `print/`, for how many pieces, and
  how many are split across sheets (full size, the roll they use). With nesting, it also
  names the nested file and says it is in the pack folder, not in `print/`. It gives the
  pieces it holds, the pieces that could not be nested and why, and the pages and roll
  with nesting against without. When a scale model's pieces are mostly larger than a
  sheet, it suggests a larger paper or a smaller scale.
- Changed: **one pair of calibration lines per printed page** (ADR-0086). The pieces on a
  full-size nested roll sheet no longer draw their own calibration lines: each sheet has
  one pair for all of them, along the bottom above the footer and up the left side, as a
  scale model's nested sheets of paper already did. Small pieces then need smaller label
  blocks, or none. Check the lines before cutting the pieces apart. The per-piece
  templates and tiled sheets keep their own pair (each is a printed page), and no outline
  or calibration value changes. The pieces are laid out differently (on the sample with
  three shapes: the same 5 sheets, 115 mm more roll), and a nested page is now at least
  as long as its line along the page.
- Fixed: a **scale model's marks scale with its pieces**. The attachment-side ticks
  (40 mm long and apart), the sewing directions' inset from their edge, a feed hole's
  label offset, the merge distances of shared pieces' marks, and the DXF's match-mark
  crosses and text heights were drawn at full-size distances on model pieces a few cm
  across. They are now the full-size ones times the model's factor (at least 0.05). No
  outline, seam length or calibration value changes; full-size output is unchanged.
- Fixed: a **scale model's revolved shape is now cut from the full-size pieces scaled**.
  Its gores switched to a different development when their footprint rose less than the
  fixed 1 mm across them at model size (but more at full size), so their shape differed
  from the full-size pieces scaled by up to 3.2 % of their size (1.9 mm on a 1:20 bulb
  gore). The 1 mm threshold now scales with the model: the difference is below 1e-6.
  Full-size patterns are unchanged.
- Added: **nesting for scale models and a longest-sheet setting** (ADR-0085). With *Nest
  pieces on shared sheets* ticked, a scale model also writes
  `<name>-nested-paper.pdf`: its pieces nested on sheets of the chosen paper (portrait or
  landscape, whichever needs fewer sheets; a width-only size: that wide), inside the
  printer margin, with one pair of calibration lines per sheet. For example, 10 small
  pieces of a 1:20 model on US Letter print on 4 sheets instead of 10. Full-size nested
  roll sheets now stop at the *Longest sheet* you set (default 5 m, as before). The
  index's `nested` record adds `margin_mm` (and, for a model, `paper` and
  `template_pages`); the output QA checks the sheets of paper. Full-size output is
  unchanged.
- Fixed: a skin piece's sewing directions ("sew to P2 (its left side)") could be placed
  across a small piece and off its far side (on most scale-model pieces), with a leader
  line running off the page: they were moved a fixed 80 mm in from their edge. They now
  move at most 40 % of the way to the piece's centre. Full-size pieces at least 0.4 m
  across are unchanged; no geometry, seam length or calibration value changes.
- Changed: template and nested-sheet **labels are placed so they never overlap and stay
  legible** (ADR-0083, ADR-0084): every label inside its piece where it can, clear of
  every drawn line and other label, at least 8 pt. When a piece has no room for its
  essentials (header, notes, title, calibration lines, warp arrow), they go in one small
  label block that may hang over the cut line, placed to hang out as little as it can,
  with white-backed text and the cut and sew lines drawn through it. The blue dimension
  lines are drawn inside the sewn outline. A match mark off its piece is named in red
  instead of drawn off the page. The output QA checks all of it. No pattern geometry,
  DXF, seam length or calibration value changes; pages of small pieces may be a little
  larger by the part of the block that hangs out.
- Fixed: nesting a piece whose label area lies left of its outline could place a
  neighbour on the piece (the outline's skyline profile slid to the area's left edge).
- Added: **nested roll sheets** for the build pack (ADR-0082). *Nest pieces on shared
  roll sheets* in the export dialog (or `export_build_pack(..., nest=NestSettings())`)
  also writes `<name>-nested-roll.pdf`: every 1:1 template laid several to a page across
  the full roll width (pages up to 5 m, pieces 10 mm apart, tapered pieces interlocked
  head to tail), so far fewer sheets need printing; e.g. 23 special-shape and parachute
  pages (42.5 m of roll) become 5 sheets (22.1 m). Pieces wider than the roll stay on
  their own page and are listed. The per-piece templates are unchanged; the output QA
  checks the nested sheets (every piece once, on the sheet, the gap kept). No pattern or
  result changes.
- Fixed: on macOS running a simulation a second time could crash the app inside the
  mesher (Gmsh), which was restarted on a background thread. Gmsh now starts once, when
  the window opens, and stays running. Background threads also get a 32 MB stack
  instead of macOS's 512 KB default.
- Added: **manual panel outlines shaped by their side with anchors** (project format 17,
  ADR-0081): *Shape the side with anchors* under the selected row in the pattern editor.
  You shape the right side with anchors and tangent handles; the left side mirrors it, so
  both gore seams keep one length. Point overrides and generated outlines are unchanged.
- Added: **appliqué and crown-cap outlines with anchors and handles** (project format 16,
  ADR-0080): choose *Anchors and handles* as an overlay's outline or as a cap shape. The
  present outline is converted and looks the same, then you shape it in the shared curve
  editor. A symmetric polygon keeps its mirror axes. Files without curve outlines are
  stored as before.
- Added: the envelope profile can be drawn with **anchors and handles** (design schema 10,
  ADR-0079): choose *Anchors and handles* under *Profile between points*. Your current
  spline is kept exactly. Drag the tangent handles of the selected points, set a point
  smooth, symmetric or corner in the table or from its right-click menu, and make a span
  straight or curved. The locks, rows, references and point tools keep working. Designs
  in the other modes are unchanged.
- Added: **basic shapes** for revolved profiles (ADR-0078): start a profile from a circle
  (ball), ellipse, triangle (cone), rectangle (cylinder) or teardrop of the sizes you give,
  or shape the selection: a ball, ellipsoid, cone point or flat top from the selected anchor
  to the axis, or a straight line or arc of a radius between two neighbouring anchors.
- Added: **Add anchor** and **Delete anchor** buttons in the curve editor, and *Add anchor
  here* / *Delete anchor* in its right-click menu (double-click and the Delete key still
  work).
- Added: zoom and pan in every profile editor (envelope profile, revolved shape points
  and anchors): the wheel zooms about the pointer, a middle drag pans, + / − zoom, and F,
  the Fit button or a double click on empty space shows the whole profile. Edits no longer
  refit a zoomed view.
- Added: revolved special shapes can be edited as **anchors and tangent handles** (project
  format 15, ADR-0076, ADR-0077): **Convert to anchors** in the Profile tab fits the
  profile within a tolerance (a 32-point antenna becomes about 10 anchors within 1 mm) and
  shows the new shared curve editor (drag anchors or handles, soft selection, insert,
  delete, smooth / symmetric / corner anchors, straight or curved spans, simplify, scale,
  rotate, curvature comb). Splits and concave parts work on it; **Back to points**
  reverses it. Shapes not converted are unchanged.
- Added: the profile editor finds the **concave parts** of a revolved shape's outline
  (where it curves away from the axis, such as the neck between a stalk and a ball;
  ADR-0075): drawn over the outline, their start, sharpest point and end listed with % of
  the profile, radius and height, and **Put a split at the selected point** puts a
  horizontal split exactly there; a dragged split snaps onto those points.
- Fixed: an appliqué outline corner next to the centre of a symmetric polygon is moved onto
  one mirror axis only (it was moved onto both, up to 1.75 mm instead of at most 1 mm).
- Added: **Delete version…** in the History panel's Versions tab removes a committed
  version from the project (asks first; logged in the provenance; the current design is
  unchanged).
- Changed: the build pack prints each envelope panel once (pack format 8, ADR-0074): the
  special shapes', feed holes' and overlays' markings of every gore are drawn on the
  row's template, each labelled with its shape and gore, instead of a full extra copy of
  the panel per gore. Every template now reads in black and white: each marking has its
  own line pattern and match-mark symbol, the sew line is dotted, trim lines are heavy
  dash-dot, dimension lines have end ticks, and the legend names lines by pattern.
- Added: scale-model packs can split pieces larger than the paper across several sheets
  (pack format 7, ADR-0073): tick *Split pieces larger than the paper across several
  sheets* and print a larger model on the same paper. Sheets overlap by 10 mm with dashed
  join lines and crosses; each has its own header, calibration lines and sheet number.
- Changed: special shapes, overlays and symmetry axes keep their place on the balloon when
  the envelope's gore count, size or profile changes (ADR-0072): each keeps its share of
  the turn round the axis and of the tape from the mouth, in the same undo step. Before,
  they kept their gore number and their tape position in metres.
- Changed: a special shape's extra feed holes are placed from its base point (m round the
  envelope and up the tape, project format 14, ADR-0071), so moving the shape, its group
  or its mirror twin carries them. Older projects have their holes converted where they
  were; the holes table shows where each lands on the envelope.
- Added: a horizontal split can follow a **circle**, **the footprint**, or a **custom**
  line set by its height at every seam (project format 13, ADR-0070), for revolved and
  mesh shapes, chosen in the splits table. A leaning shape can now be split low down (a
  20° dome at 10 % of its profile, refused as a circle). Patterns, checks, simulation,
  3D view, sewing guide and build pack follow the line; circle splits are unchanged.
- Added: mesh-form special shapes can be split across into tiers, like revolved profiles
  (ADR-0069): **Add split** in the layout tab cuts every panel by a plane square to the
  shape's axis, in per cent of its height (pieces `P3A`, `P3B`, ...). The patterns, checks,
  simulation, 3D view, sewing guide and build pack follow; a split below the footprint or
  into the cap is refused with the allowed range.
- Changed: each special shape's `<shape>-build.pdf` is now a **sewing guide** (ADR-0068):
  a cut table (which template each piece is cut from, as printed or turned over, and its
  rim page), a seam map (every piece flat with every edge numbered), and every seam in
  order naming both edges and where to start. Its steps are followed virtually on the
  pieces' edges and the guide says VERIFIED only when they sew one skin open only at the
  rim; the pack's QA repeats the check. The picture instructions cite the same seam
  numbers.
- Added: **Standardize panels in the build pack**, a special-shape setting (project format
  12, ADR-0067). The rim gores that differ only where the rim crosses the curved envelope
  are cut from one template (the deepest, cut along all their outlines), and each rim is
  marked from a small *mark only* rim page and trimmed. A 10-gore antenna and its mirror
  twin print one rim template and ten rim pages instead of ten 3 m templates. The shape and its
  simulation are unchanged.
- Changed: template pages print up to eight note lines (was three), the legend below them.
- Changed: identical special-shape skin pieces share one printed template (pack format
  6, ADR-0066). Pieces whose outlines agree within 1 mm when moved, turned or turned over
  are cut from one PDF in `print/`: a mirrored appendage's pieces from its twin's
  templates turned over, and the mirror pairs of a symmetric shape. The page gives the
  total cut count, lists every piece and carries every piece's marks and sewing
  directions. A 6-gore ear and its mirror print 7 templates instead of 14; the QA
  re-measures every shared piece from the DXFs.
- Changed: the 3D view turns with the mouse as the build pack's 3D page does. The balloon
  turns about its vertical axis and tilts, but never rolls, so it no longer slowly tips
  away from upright. It turns 0.01 rad per pixel (faster than before), the right button
  pans (it used to zoom), and a drag is drawn once per pass of the event loop, so the
  view keeps up with the mouse on a slow renderer.
- Fixed: a scale model's 3D page now has every object and Shape of the application's 3D
  view, scaled: the inflated preview and CalculiX envelope and special shapes, and the
  overlays (it drew only the scaled design). Analysis colours are left out (they do not
  scale); each inflated Shape's banner says it is the full-size run's shape (ADR-0065).
- Fixed: the build pack's 3D page draws the seams of the inflated envelope and special
  shapes, the envelope's panel details and the symmetry axes, as the 3D view does.
- Changed: a build pack's printable 1:1 templates are in their own folder, `print/`, and
  nothing else is: send that folder to the printer. Pack format 5 (ADR-0064); the index,
  the documents and the QA give the new paths.
- Changed: the build pack's 3D page works like the application's 3D view: a **Shape**
  choice (Designed, Inflated (preview), Inflated (CalculiX), as the project has them;
  opening on the one the view showed) and an **Objects** list that turns the envelope,
  each special shape, each overlay and the rigging on and off. The special shapes are now
  always drawn (inflated when the run solved them, else as designed, and their row says
  so). Each Shape has its run's banner. Viewer format 2.
- Added: **scale-model packs**. *Scale model* in **File ▸ Export build pack…** writes a
  1:n model of the envelope, its special shapes and overlays: every length of the design
  divided by n, every piece whole on one sheet (US Letter, Legal, Tabloid, A4, A3, a
  custom width x height, or a maximum width of any length; turned to fit), and every
  document of the full-size pack at model size except the lift charts. Weights, loads,
  strengths, lift and factors of safety are printed *n/a (scale model)*. **Fit to paper**
  finds the largest whole-number scale at which every piece fits; pieces that do not fit
  are named in the dialog and marked in red on their pages. The seam allowance is set at
  model size (default 5 mm) or scaled with the piece, and the dialog shows the model's
  volume, height and width. `index.json` gains `scale_model` (`null` for full-size
  packs; ADR-0062, ADR-0063). Full-size results are unchanged; documents print values
  under 10 mm to 0.1 mm, under a foot to 0.1 in and volumes under 100 m³ to three
  significant figures, and on pieces under 0.4 m the blue dimension lines' inset scales
  with the piece.
- Added: the crown temperature limit of the lift charts can be set per project in the
  Lift charts tab (*Crown temperature limit*, with its source tag). By default it is still
  the lowest service temperature of the design's fabrics (120 °C *assumed* when a fabric
  is not in the library). A limit above the fabrics' is flagged in red on the form, the
  charts and the PDF. Project format 11 (ADR-0061); older projects take the limit from the
  fabrics. No result changes by default.
- Changed: the gross-lift chart is read against the **crown** temperature (the one the
  pilot measures) instead of the mean gas temperature, so the crown limit is one red line
  and the shaded region means what it says; each point's lift still uses the mean that
  crown temperature gives. With a fixed offset of 0 it is the spreadsheet chart exactly.
  No lift value changes.
- Changed (changes results): the lift charts now take the mean gas temperature from the
  envelope's shape by default (level-1 stratification, ADR-0060): an assumed linear
  temperature profile from the mouth (50 % of the crown's rise above ambient, *assumed*)
  to the crown, averaged over the design's volume by height, never less than the 20 K
  offset below the crown (now a floor). On the generic test envelopes the offset at the
  crown limit goes from 20 K to 31 / 27 / 23 K at 0 / 15 / 30 °C ambient, and the load at
  the limit falls by 9 / 7 / 4 % (2,605 m³: 826 → 753 kg, 651 → 605 kg,
  493 → 474 kg at sea level). *Fixed offset* restores the previous charts. New
  Stratification chart (tab and PDF page) with the profile and its pressure. Project
  format 10; older projects open with the defaults.
- Added: the **gross lift vs mean envelope temperature** chart (the classic builders'
  lift chart; one per altitude, with the envelope + rigging and design-load lines and the
  mean temperature at which the crown reaches its limit) in the Lift charts tab and as
  page 2 of the lift-chart PDF, and a **Theory** tab and PDF page stating the equations,
  constants and assumptions with the design's own values. The theory page compares the
  model with the Balloon Builders Journal lift spreadsheet; new benchmarks reproduce that
  spreadsheet (within 1e-4 with exact constants; it is 0.23–0.27 % higher as published,
  from °F + 459 and R = 53.34). No numerical result changes.
- Added: a **Lift charts** tab in the main window (Ctrl+8) shows the design's lift charts
  (maximum load, top temperature needed per altitude, ceiling) beside the settings of
  their curves. Edits redraw the charts at once and are saved to the project as one undo
  step. **Export PDF…** writes the charts with their CSV. Same data as the build pack;
  no numerical result changes.
- Added: *Design ▸ Lift charts…* chooses the lift charts' curves per project: altitudes,
  ambient temperatures, ISA deviations, the load-axis end, the lowest tabulated top
  temperature and the top-to-mean offset with its source tag. Values are typed in
  metric or English units, with a preview, and saved in the project. Project format 9:
  versions 1 to 8 read with the default curves (ADR-0059). Default charts are unchanged.
- Added: lift charts. The new `envelopelab.lift_chart` solves the static equilibrium
  V (rho_amb - rho_int) = envelope + rigging + load for whichever of top (crown)
  temperature, ambient temperature, altitude and load is unknown. The mean gas
  temperature is the top temperature minus an offset (20 K, tagged *assumed*). The build
  pack gains `<name>-lift-chart.pdf` (maximum load at the top-temperature limit, top
  temperature needed per load, ceiling) and `<name>-lift-chart.csv` (every equilibrium
  point with its status). The charts show metric and English units (kg/lb, °C/°F,
  m/ft). Points above the fabric limit are shaded and marked, never dropped. No
  existing result changes.
- Changed: the 3D view opens a project on its most up-to-date shape (CalculiX, else
  preview, else design; only a current, converged run) in *Layer colour*, and results
  are no longer coloured by factor of safety unless chosen. Zones below the limit are
  still listed in the run banner.
- Fixed: after reopening a project the factor-of-safety colouring was missing (the
  envelope showed its panel colours under *Colour by: Factor of safety*) and the run banner
  listed no zones below the limit. A run's result file now keeps each triangle's fabric
  strength and zone as solved, so a reopened run shows the same factors of safety and
  failing zones; a part that cannot give the chosen field is drawn plain, never in panel
  colours. Factors of safety are unchanged; older runs need one re-run.
- Fixed: after reopening a project the 3D view lost the rest mesh and drew an inflated
  envelope plain blue. A run's result file now keeps each triangle's panel and the sewn
  seams, and the rest mesh is drawn from the latest current run. Runs saved before this
  fix need one re-run for their panel colours.
- Fixed: an inflated special shape was coloured unlike its design in the 3D view. Its
  tiers were not kept (a split shape's upper tiers took the first tier's colour, e.g. a
  red ball on a black stalk drawn black) and its cap was guessed from its size and height
  (a shaped or moved cap came out the wrong size, e.g. an eye's white centre 58 % too
  large). Each inflated triangle now takes the piece, tier and cap of the designed skin
  triangle it starts on; the result file stores the tiers. Simulate the shapes again for
  the corrected colours (older results load as before). No numerical result changes.
- Fixed (changes results): the gores of a **leaning** dome or revolved shape were cut
  short of cloth where the footprint slants across them, more the more it leans: about
  2 % in total at 10°, 6 % at 20°, 17 % at 35° (up to 33 % for one gore) on a 5 m
  stalk-and-ball antenna. Such gores are now developed along true parallels and cut along
  the footprint; the cut cloth matches the upright shape (−0.7 % for that antenna with 12
  gores, at every lean) and its preview solve converges in about half the iterations,
  without the large-strain warning. Re-export the build pack of any leaning dome or
  revolved shape. Upright shapes and every benchmark are unchanged.
- Fixed: a tall or leaning dome, tube or revolved shape near the crown could not be placed
  ("the skin does not reach the envelope") when the search below its base ran through the
  balloon and out of its far side, e.g. a stalk-and-ball antenna converted from a mesh,
  leaning 35°. The footprint is now the crossing next to the base; shapes that placed
  before keep exactly the same footprint.
- Fixed: a special shape on a straight stretch of the envelope (for example between the
  control points of a profile of straight segments) was refused as "the envelope is not
  convex round the feature". A straight stretch is now a cone (meridian radius infinite),
  whose starting stresses are exact (hoop p R2, meridional p R2/2; new benchmark rows);
  only an envelope curving inward is refused, with a message naming where. Results of
  shapes on curved parts of the envelope are unchanged.
- Changed: the 3D view's layer tree is now an **Objects** list (the envelope, each
  special shape and overlay, rigging, symmetry axes, reference and rest meshes, each with
  a check box), and a **Shape** choice draws them *Designed*, *Inflated (preview)* or
  *Inflated (CalculiX)*; it replaces the *Run* list. Special shapes keep their latest
  simulation by each solver, so their CalculiX result can be shown next to the preview's.
  A finished run switches to its inflated shape.
- Changed: the inflated envelope is drawn like the design with *Colour by: Layer colour*
  (panel and fabric colours, darker alternate gores, seam lines, no solver mesh edges in
  *Shaded*). Unconverged runs keep their red mesh edges.
- Fixed: choosing *Layer colour* in *Colour by* was immediately replaced by the factor of
  safety, so a result could not be shown in its own colours.
- Added: **Preferences ▸ Positions shown in**: metres (default) or balloon coordinates,
  gore + fraction across it (0 at one seam, 1 at the other) and panel row + fraction up
  it. The shape placement form, feed-hole table, overlay editor, gore-map pointer, 3D drag
  messages and symmetry-axis labels follow it. On a special shape, positions use the
  shape's own frame: horizontal splits in m along the skin or % of the profile, where the
  panels meet in m or fractions of the widest radius (the default, metres, changes how
  these two were shown). Display only: projects store the same values and no result
  changes.
- Added: **Convert to revolved…** for mesh shapes that are round about their axis (an
  antenna, a ball). A revolved profile is fitted to the mesh (plane sections, resampled
  points) and its largest and RMS deviation from the mesh are shown before converting; a
  mesh more than 5 % off its widest radius is flagged as not round. The converted shape
  keeps its name, placement, fabric, feed holes, cap and group, and can then be split
  across and edited in the profile editor. One undo step; no file-format change.
- Added: visual profile editor for revolved shapes (Profile tab). Drag points (with soft
  selection), double-click to add, Delete to remove, **Scale…** the whole shape or the
  selected points, and drag horizontal splits along the outline; tier letters are shown.
  Each drag is one undo step. The point table stays for exact values. Existing shapes'
  results are unchanged.
- Added: **Resize…** for mesh (free-form) shapes in Placement & size. The form shows the
  mesh's size (up the tape, across, height, m); the dialog scales it about its base point,
  in proportion or one direction only, as one undo step, and a linked mirror twin follows.
  Results of shapes that are not resized are unchanged.
- Changed: EnvelopeLab now needs **Python 3.12** (ADR-0057); Python 3.11 is no longer
  supported or tested. CI runs Python 3.12 on Linux, macOS, Windows and WSL 2 Ubuntu
  24.04, and the install scripts stop with a message on Python 3.11. No numerical results
  change.
- Added: **overlays** (appliqués) sewn on top of the envelope, anywhere and across seams
  (ADR-0056, project format 8). In Special shapes, **Add shape ▸ Overlay (appliqué)**:
  a circle, ellipse, rectangle, polygon (its corners dragged, added and removed in the
  drawing of the piece, with optional mirror axes so it stays symmetric, and a dial to
  scale it) or an outline imported from DXF/SVG, placed,
  dragged and nudged like a shape, coloured like a panel. The build pack cuts each one
  (1:1 template, cut once) and marks the line to sew it on every panel it crosses, with
  numbered marks at the seams; the fit on the curved envelope is reported (warning above
  1 % ease). Each overlay's own pattern is shown in the Cut pieces, Checks and Envelope
  panels tabs and can be exported alone (1:1 PDF + DXF); the build pack's index lists
  the overlays and its build order cuts and sews them. No existing result changes.
- Added: a **Colours** mode to colour every panel of the envelope and of the special
  shapes (ADR-0055, project format 8). It shows the panels as a flat grid with a colour
  picker like office and image-editing programs (theme colours with tints and shades,
  standard and recent colours, the colours in the design, a hex code field, More
  colours…), and tools to paint, fill a row or a gore, take a colour with the eyedropper
  and repeat every N gores. Colours are for display only: they change no fabric, mass,
  pattern or simulation result, and make only a written build pack stale. The colours are drawn on the
  balloon in every 3D view (the balloon beside the grid, the mode inlays, On the
  balloon, 3D / Simulation), toggled by **Show on the 3D views**. The build pack
  carries them: each panel template and DXF says how many to cut in each colour and for
  which gores (each skin piece its colour), `cad/index.json` lists them, the planning
  documents add a colour plan and the cloth per colour, the 3D view shows them and the
  output QA checks them. Uncoloured designs export as before. On rows cut as half
  gores each half can have its own colour (grid, 3D views, half templates, colour plan).
- Added: shape a special shape's crown cap (ADR-0054, project format 7). **Cap shape**
  (Panel layout, under Where the panels meet) offers the footprint scaled to the cap
  diameter, an ellipse, a polygon by points (straight or smooth) or an outline imported
  from a DXF or SVG file. The cap is cut from the skin inside the outline and flattened,
  the gores end on its edge; the balloon, cut pieces, simulation and build pack follow.
  Round caps are unchanged (bit-identical results).
- Added: **Split panel in two** in a special shape's Panel layout cuts the picked gore
  or panel into two of half its width, keeping every other seam in place (one undo
  step). The picked gore or panel (a row of the widths tables) is highlighted in amber
  on the balloon, in the cut pieces and in the Where the panels meet circle.
- Fixed: **Across** of Where the panels meet moved the point towards the previous gore,
  not the next one as labelled, and the circle was drawn mirrored relative to the
  balloon seen from outside; both now match the balloon. The seam turn's and cap
  direction's descriptions now say that 90° turns towards the previous gore (their
  behaviour is unchanged).
- Added: move where a mesh shape's panels meet (ADR-0053). The **Where the panels meet**
  pad and Across/Up boxes now work on mesh shapes such as eye pods: the seams are cut
  straight from the rim to the point and the panels meet there, with or without a cap.
  Mesh shapes left on their axis are unchanged.
- Added: set where a special shape's panels meet with relative coordinates (ADR-0052,
  project format 6). **Where the panels meet** (Panel layout, at the top of the renamed
  *Where the panels meet (crown)* box) is a top-down pad of the shape: click or drag the
  point, or type **Across** and **Up** as fractions of the shape's widest radius (0, 0:
  the tip). The point keeps its place when the shape is resized; mirror twins mirror it.
  Replaces the *Move the cap* distance and angle (older files read unchanged and show
  their move as fractions). No results change for existing shapes.
- Changed: special shape edits show almost at once (ADR-0051). Every view of the
  balloon draws a fast preview of the shape's skin on each change (about 25–45 ms to
  compute for the fixture shapes, where the full placement takes 0.3–0.5 s); the full
  placement (pieces, checks) runs when the edits pause for 350 ms. The shape no longer
  disappears while it is placed again: the newest preview or placement stays on screen
  (status "updating…"). Checks, pieces, simulations and exports always use the full
  placement; the envelope surface is built once per envelope. No results change.
- Changed: special shapes on the balloon (Special shapes mode and the 3D inlays of the
  other modes) are drawn by their cut panels, in alternating fabric shades with their
  seams, splits and cap, instead of as solid pink objects; the selected shape is tinted
  magenta. Drawing only; no results change.
- Added: pointing at or editing any design number draws where it acts on the balloon in
  amber, in every 3D view, and a focused number turns the views to face it (ADR-0050).
- Added: Properties numbers change in real time with the wheel or ↑/↓ (Shift ×10,
  Ctrl ×0.1); spin boxes and profile point drags update the views as they move, and one
  continuous change is one undo step.
- Changed: live edits no longer stutter (p95 frame gap 17–30 ms, was up to 117 ms):
  edits are coalesced per frame, roll fits are memoised and shortlisted, display outlines
  thinned, summary panels refresh after the edit stops. Numerical results are unchanged.
- Added: where a special shape's panels meet at the crown (ADR-0049, project format 5).
  **Panels at the crown** (Panel layout) gives the crown its own seam turn and widths;
  the seams turn smoothly from the rim to the crown angles. **Move the cap** shifts a
  dome's or revolved shape's cap off the tip, still covering it. The pieces, cap, checks,
  simulation skin and build pack follow; shapes without a crown layout are unchanged
  (bit-identical results). Turned seams and moved caps distort the pieces a little more,
  as the area distortion check reports (e.g. 3.2 % to 6.3 % for an 8-gore dome with its
  rim's unequal widths made equal at the crown).
- Fixed: the gore map of the Special shapes mode (On the balloon) could only be panned
  with the right mouse button and had no visible way back to the whole map. Every 2D view
  of the mode (gore map, envelope panels, cut pieces) now pans with a drag on empty space
  or with the middle or right button, and has a **Fit** button (as well as the double
  click); the envelope panels pan at any zoom.
- Added: **Panel rows** and **Space equally** (Shape mode, Panels and print roll): divide
  every gore into any number of panel rows of equal length along the tape, in one
  undoable edit. Zones, half gores, row settings, turning vents and appliques follow the
  rows by position; marks placed on the old rows are removed. **Suggest…** now also gives
  the fewest equal rows at which every panel fits the print roll.
- Added: half gores (ADR-0048, design schema version 9). Any panel row can be cut as two
  halves sewn down the gore centre, about half as wide on the print roll: Shape mode's
  new **Panels and print roll** box (all rows, the rows too wide, none), the rows table
  and Patterns. The build pack cuts and sews the halves (centre seams first); the mass
  estimate adds their extra allowance and thread (+2·a·h per panel, e.g. +0.12 m² per
  panel of the 8-gore fixture's rows at 25 mm). The sewn shape and simulations are
  unchanged; designs without half gores give the same results and fingerprints as before.
- Added: the gore count sits at the top of the Shape mode (Panels and print roll), with
  the print-roll fit status and **Suggest…**: the fewest gores at which every panel fits
  the roll, the rows half gores would fix, or the rows to split.
- Added: the Shape, Patterns and Rigging modes show the balloon in 3D beside their
  editor, with the selected panel row, control point or rigging component highlighted
  and faced (as the Special shapes' On the balloon tab); click a rigging card to select
  its component (ADR-0047).
- Added: the 3D / Simulation mode highlights and faces the selection, nudges a selected
  special shape with the same arrows and steps as On the balloon, and opens the live
  symmetry-axis placement (**Symmetry axis…**); pressing a shape with Drag selects it.
  Selecting a shape there no longer switches to the Special shapes mode.
- Added: the Patterns mode shows the base envelope's pieces on the print roll (Layout ▸
  *On the print roll*): each 1:1 page turned as printed, one after another down a strip
  of the roll, as the special shapes' roll view does; *Selected row* says how the row's
  page goes on the roll, and pieces larger than the roll are labelled in every layout.
  The special shapes' roll view now runs down the view the same way.
- Changed: symmetry axes are placed on the On the balloon tab instead of in a dialog: the
  axis follows the pointer on the gore map and the 3D view (snapped to gore centres and
  seams), a click puts it there, and the mirror images it would make are drawn dashed
  while you decide. **Mirror…** and **Mirror group…** work the same way, or across an
  existing axis; an axis can be dragged on the gore map, its twins following.
- Changed: **On the balloon** is the first tab of the Special shapes mode and opens by
  default. Nudge the selected shape with ◀ ▶ ▲ ▼ (10-250 mm steps) or the arrow keys in
  either view, or drag it in the 3D view as well as on the gore map. The 3D view is drawn
  by the graphics card when the 3D View is on.
- Fixed: the Special shapes mode was slow to respond: an edit took about 3 s (the roll
  check's narrowest-turn search ran in Python per hull edge, and was repeated on every
  refresh), the placement views redrew point by point, and hidden result tabs were
  refilled on every change. An edit now takes well under 0.1 s on the GUI thread and
  views redraw in 2-5 ms (software drawing); results are unchanged.
- Added: the Special shapes mode shows where the shapes sit on the balloon, in an
  **On the balloon** tab of its right column: a 3D sketch (turn, zoom; faces the selected shape) and a gore map (the gores
  side by side as cut) with every footprint, feed hole and symmetry axis. Click a shape
  on the map to select it, drag it to move it.
- Added: symmetry axes and linked mirror twins (ADR-0043). Named axes (a gore line,
  shown as *centre of gore 6* or *seam 6|7*) are listed under the shapes and drawn on
  the envelope in the 3D view. **Mirror…** adds a shape's mirror twin across an axis;
  editing or dragging either side keeps the other its mirror image (position, lean,
  feed holes, panel layout, sizes, mesh geometry), moving an axis moves its twins, and
  **Unlink** frees a twin. **Mirror group…** now makes linked twins across an axis.
- Changed: 1:1 template pages are drawn in the print roll's frame (pack format 4,
  ADR-0042): the page width runs across the roll and is never wider than it, the height
  along the roll, so pages print at 100 % without rotating. Pieces are turned on the page
  to fit (row height across the roll first, then upright, then the narrowest turn, so a
  long diagonal piece that fitted no axis now fits); each page's bottom margin says how
  it goes on the roll. The Special shapes panel shows each piece's width across the roll
  and its turn, and **Show as printed on the roll** draws them along a strip of the roll.
  Envelope panels lie on the roll as before (row height across) but their pages are now
  turned a quarter. No pattern geometry changes.
- Added: shape groups (ADR-0041): several special shapes form one object (a head with
  ears and a nose). A **Group** field in the shape editor; **Move group…** (turn round
  the envelope, move along the tape), **Mirror group…** (a mirrored copy of the other
  side, or in place, about a gore line) and **Export group to Blender…**; dragging a
  grouped shape moves the whole group. The build pack lists the groups and names each
  skin sheet's object. Shapes keep their own patterns; no numerical result changes.
- Added: panel layout of special shapes (ADR-0040). A **Panel layout** tab sets the seam
  turn (where the panels meet round the axis), the relative width of every gore or panel,
  and horizontal splits that cut every piece across into tiers (`Ear-G3A`, `Ear-G3B`, …),
  each flattened on its own and sewn edge to edge (new *split seam match* check). The
  build pack, its QA seam pairs, sewing directions, assembly instructions, the 3D view
  and the shape simulation follow the layout. Mesh shapes take the turn and widths.
  Shape files accept `seam_offset_deg`, `panel_widths` and `splits`.
- Changed: the project format is version 4 (shape panel layouts); versions 1 to 3 still
  open, their shapes with equal, unturned and unsplit pieces. Shapes with the default
  layout give bit-identical patterns and simulations.
- Added: warnings on every panel larger than the print roll. A **Print roll width**
  preference (default 60 in) is compared with each special-shape piece's and envelope
  row's 1:1 page; a piece larger than the roll both ways is marked in the Special shapes
  panel (table column, amber in the drawing, a *roll width* check) and listed in
  Validation / Warnings. The build-pack export starts from the same width.
- Fixed: the preview and CalculiX simulations failed to build the model ("unknown piece")
  when a row name was not all capital letters, e.g. BARD92's row `i`; results of designs
  with capital-letter row names are unchanged.
- Fixed: exporting a build pack failed when a special shape's name had a space
  ("too many values to unpack"); the export's 3D page showed the design only when the 3D
  view had not been opened since the last change; a special shape's preview simulation
  was labelled verified when the envelope had a current CalculiX run (CalculiX verifies
  the envelope only).
- Added: a marked sheet per envelope panel that carries a shape or a feed hole
  (`<name>-panel-H-gore-3.pdf`; the row sheets are now clean), picture assembly
  instructions for the base envelope and each special shape
  (`<name>-assembly-*.pdf`), and a 3D page per special shape with its simulation's
  metrics (`<name>-<shape>-3d.html`).
- Changed: every piece of a build pack has its own 1:1 PDF, one page showing the whole
  piece (ADR-0038): `<name>-panel-A.pdf` per envelope row, `<name>-parachute-panel.pdf`
  and `-parachute-centre.pdf`, and `<name>-<shape>-<piece>.pdf` for every special-shape
  skin piece. No more pair files, grouped file, per-shape pattern files or pages split
  into bands; a piece larger than the roll both ways stays whole and its page says so.
- Changed: the build pack's 3D page opens in a realistic look, like the builder's pack:
  fabric colours (the inflated envelope in its zones' fabrics), smooth shading with sun,
  sky and ground light, a sky-and-ground background, and a basket under the flying
  wires; the factor-of-safety, deviation and other colourings stay in *Colour by*.
- Added: the build pack's combined CAD files, as in the builder's pack:
  `<name>-panels.dxf` (full envelope development with the features),
  `-panel-templates.dxf` (panels on a grid) and `-appendage-patterns.dxf` (skin and
  parachute pieces), in mm, each with a PNG preview drawn without an imaging library.
- Changed: the build pack's appendage and top-and-bottom documents follow the builder's
  pack: per special shape `<name>-<shape>.pdf` (spec, skin cut list, match marks, feed
  holes, checks) and `<name>-<shape>-build.pdf` (generated build procedure with notes
  lines); `-turning-vents.pdf` and `-vent-panels.pdf` when there are vents;
  `-parachute.pdf` (pattern data and every rigging length) and `-scoop.pdf` (scoop,
  each flying wire, legs). They replace the earlier rigging sheet (PDF/CSV).
- Changed: the build pack's layout and planning documents follow the builder's pack:
  `<name>-layout-diagram.html` (gore x row grid in the zone colours, features located),
  `-panel-map.html/.csv`, `-gore-layout.pdf` (all gores developed with features, then one
  page per gore), `-panel-dimensions.html/.csv` (finished and cut sizes, across the bolt,
  along the table, spares, fabric totals), `-panel-loft.html/.csv` (widths at 0-100 %)
  and `-sewing-schedule.html` (seam specs, tape schedule with waste, assembly sequence,
  every seam). They replace the earlier cut list and PDF/CSV sewing schedule; the pack QA
  checks the panel dimensions against every row header.
- Changed: the build pack's documents follow the builder's pack: a three-sheet A3
  `<name>-00-BUILD-PACK-INDEX.pdf` (key dimensions metric + English, features, shop
  limits with the largest cut piece, printing rules, grouped file index tagged REF / 1:1
  / CAD, build order naming each step's sheet, airworthiness note), an A4 metric +
  English `<name>-spec-summary.pdf`, and `<name>-build-log.pdf` sign-off sheets; every
  document is named after the design. The earlier cover and spec summary are replaced.
- Changed: build pack format 3 (ADR-0037), laid out like a shop pack: the 1:1 templates
  are named after the design and grouped (`<slug>-panels-A-B.pdf`, a row carrying a
  shape's markings on its own `<slug>-panel-D.pdf` with every gore's marks over the one
  panel, `-panels-grouped.pdf`, `-parachute-patterns.pdf`, `-<shape>-patterns.pdf`);
  every page is as large as its piece with one side within the roll (no more taped
  strips), with the panel letter, cut count, fabric, finished dimensions, warp arrow,
  legend and calibration lines across and along. The per-piece DXFs and `index.json`
  moved to `cad/`; `pattern.pdf` is gone. AGENTS.md §6.6 page-size rule changed to match.
- Added: **File ▸ Export build pack…** with a dialog (folder, roll width, documents). The
  pack (format `envelopelab-build-pack/2`, ADR-0036) can now hold a cover and index
  (provenance, safety notice, every value tagged assumed, file list), a spec summary, a
  cut list (pieces, areas, fabric totals, tapes), a rigging sheet (lengths, loads,
  strengths with source, FoS, FAILS) and a sewing schedule (every seam in order with a
  check box), as PDF and CSV/JSON, and `3d-view.html`: a self-contained offline 3D view
  of the design, rigging, shapes and the chosen run, with the app's colourings (FoS
  bands, deviation, ...) and status banner. The pack QA checks the documents. No
  numerical result changes.
- Changed: the Rigging window in the shared design: key figures in the toolbar (rigging
  mass, lowest factor of safety against the requirement, limit load factor), a status
  banner worst first (a failing factor of safety named with its value, rigging not
  complete, or checked with what is not assessed), and one card per element with its own
  status chip, Add / Remove button, values and a lines table (count, length, limit load,
  strength with source, factor of safety, mass). No value changes.
- Changed: the application looks the same on every system: Qt's Fusion style and a light
  palette from the theme's colours everywhere (a dark system theme or the native style no
  longer changes it). Where the system font is only DejaVu Sans (WSL), it uses Segoe UI
  from the Windows installation under WSL, else Noto Sans, Inter, Cantarell or Ubuntu;
  `scripts/install_env.sh` installs Noto Sans. Status symbols no font can draw fall back
  to ASCII. The 3D view's tool rail buttons have a visible frame.
- Added: `envelopelab --scale FACTOR` (the same as `QT_SCALE_FACTOR`) for WSL on a scaled
  Windows display; `--diagnose` prints the Qt style, font, DPI and status symbols.
- Changed: the 3D view treats a run as the whole balloon (approved mockup, board 4). The
  *Run* list has one entry per solve, the envelope and the shapes solved with it
  ("Preview run · envelope + 2 shapes"; CalculiX a second entry); shapes are no longer
  separate runs. *Colour by* colours every part together on one shared scale; a result
  field hides the design surfaces and *Deviation from design* shows them. One banner, worst
  part first, naming the part. Grouped layer tree (Design, Result, Rigging, Reference) with
  a box per group; run details per part; *Go to part* in the camera bar; the Probe names the
  part. Display only.
- Added: special-shape simulations have the envelope's colour maps in the 3D view. Each
  solved shape is in the *Run* list (*Dome (inflated)*) with factor of safety warp/weft,
  principal and warp/weft resultants, wrinkling, displacement and the deviation from its
  designed skin; the banner and run details describe it. Shape runs now store their skin's
  results (`skin_*` arrays, optional: earlier runs have none and must be run again). The
  per-triangle factor uses warp and weft as for the envelope; the shape summary's skin
  factor stays the conservative min(N_ult) / N1 bound (never higher, tested). No existing
  result changes.
- Added: *Deviation from design* heat map: where the solved envelope lies outside (red) or
  inside (blue) the designed shape, in mm, measured along the design's outward normal at
  the run's nodes (`envelopelab.project.deviation`). In the 3D view it colours the design
  surface (a new *Colour by* field); in the Patterns view *Overlay: Deviation from design*
  maps it onto the flat panels (each point shows the gore that deviates most). Current,
  converged runs only. On the standard-gore fixture's preview: -239 mm (inside, near the
  mouth, where the shape check reports compression) to +121 mm. No existing result
  changes. Diverging colours are the project's own ramp (no new dependency).
- Changed: patterns are regenerated automatically after every edit and when a project
  opens (Preferences, *Regenerate patterns after every edit*, now on by default; it costs
  under 1 ms per edit on the fixtures). Settings saved by an earlier version take the new
  default once (preferences version 2); turning it off is kept. When regeneration fails,
  the Patterns banner says why instead of only "stale". Patterns and cut files are
  unchanged.
- Changed: the 3D view's layer list, legend and *Run* list use short layer names
  (*Design surface*, *Preview result*, *Dome (inflated)*, ...), with the full description
  as the tooltip. A stale or unconverged layer still says so on its row (*◷ stale*,
  *✕ not converged*; plain words in the scene legend), and the stale banner no longer
  repeats the run id (it is in the run details). Display only.
- Changed: the envelope panels a special shape is sewn on (its footprint sew line, match
  marks and feed holes) moved from the Patterns view to the Special shapes window, in a
  new *Envelope panels* tab shown with the selected shape (opens zoomed on the marked
  area; double click for the whole panels). The Patterns view now shows only the base
  envelope, and its *Show special shapes* option is gone. Display only: the build pack's
  marking sheets are unchanged.
- Changed: the Validation / Warnings strip uses the shared design: count chips per
  severity (✕ errors, ▲ warnings, i notes, or ✓ no problems), the severity's symbol and
  colour on every finding, and a *Show* menu filtering errors, warnings and notes (the
  counts always include every finding). Display only.
- Changed: the 2D pattern view uses the shared design: its state (current, not
  generated, STALE) is the shared status banner with a *Regenerate patterns* button on it
  when needed, and the *Selected row* form is drawn as a card. Display only.
- Changed: the standard-gore editor uses the shared design: the key figures (volume,
  height, maximum diameter, gross lift) and a lift-margin chip in its title bar, a status
  banner stating the worst design problem (errors, compression under load, negative lift
  margin), the side column's boxes as cards, and the theme's status colours in place of
  hard-coded reds. Display only.
- Changed: the Simulation Runs panel uses the shared design: an action toolbar (*Run
  Preview* as the main action), the CalculiX version as a status chip or a banner saying
  why it is disabled, a status chip per run (current, stale, FoS fail, not converged), a
  solver colour swatch, a *Min FoS* column (lowest fabric factor of safety of a current
  converged preview run, FAIL below 5) and an empty-state message. Display only.
- Changed: the 3D view is reorganised (approved mockup): a toolbar chooses the run, the
  field to colour by and the display mode (shaded, with mesh edges, wireframe), with a
  screenshot button; a status banner across the view states the run's state worst first
  (not converged, stale, factor of safety or temperature limit exceeded, current but not
  verified with CalculiX, verified) and cannot be dismissed; tools sit on a rail left of
  the view, an orientation cube in its corner, the camera buttons below it; the side
  panel shows the layers with colour swatches, a *Run details* card (solver, status,
  iterations, residual, mesh, load case, run time, volume, material sources) and the
  *Probe* read-out. A shared theme (`envelopelab_app.theme`: colours, status banner and
  chip) is applied to the whole application, for the other windows to follow.
- Added: colour a run by fabric factor of safety (warp or weft), principal, warp and weft
  resultants, wrinkle state or displacement. Factors below the required factor (5,
  assumed) are always orange and labelled FAIL. Fields a run cannot give are listed but
  disabled with the reason. Preview runs now store their warp/weft resultants
  (`fabric_resultants`, ADR-0035); existing results are unchanged, older runs and
  CalculiX runs cannot be coloured by factor of safety.
- Fixed: the *attachment ease* check failed on most special shapes (on the Smalley 90K
  alien design 6.5 mm per match-mark interval on the antennae and 20.5 mm on the eye pods,
  against a 3 mm limit) although the rim and the marked line differed by only 0.5 % and
  0.12 % in total: the envelope marks sat at the same angles as the rim marks, so the
  difference bunched into a few intervals. The envelope marks now divide the marked line
  in the rim marks' proportions and the ease is spread evenly (1.2 mm and 2.5 mm at most
  there; the marks move round the shape by at most 1.5°). Marking sheets change
  accordingly; match marks carry `host_phi_deg`.
- Changed: special shapes solved with the envelope use an element size of footprint
  length / 40 (100 to 300 mm) instead of / 100 (60 to 300 mm), set from a mesh study on the
  Smalley 90K alien design (ADR-0034): its four shapes solve in 105 s instead of 374 s
  (four threads), with shape heights within 0.15 % of the 60/229 mm results (antenna
  3.258 against 3.254 m, eye pod 1.178 against 1.176 m). Peak values still change with the
  mesh, so every shape result now carries a `peak_values_mesh_dependent` warning.
- Changed (physics): wrinkled fabric now carries its tension along the direction that
  maximises the uniaxial energy (Pipkin–Steigmann relaxed energy), instead of the major
  direction of the trial stress, and is slack only when no direction is stretched. For
  isotropic fabric nothing changes; for orthotropic fabric the law is now the gradient of
  an energy, so the preview solver no longer cycles on wrinkled caps: special shapes that
  never converged at their automatic element size now do (Smalley 90K eye pod at 232 mm in
  14,956 iterations, antenna at 60 mm in 15,762; before, both stopped at a residual of
  about 0.3 after 200,000). Results move slightly: Smalley 90K at 800 mm volume −0.025 %,
  maximum tape tension +0.004 %; the generic validation envelope at 600 mm volume −0.07 %,
  mean tape tension −11 %, 99th-percentile fabric tension +8 % (ADR-0033).
- Changed: a run's special shapes are solved in parallel threads (one per shape, leaving
  one processor for the window; at most two for CalculiX), each reported as soon as it is
  ready.
- Changed: special shapes from meshes are placed about 7 times faster (the alien design's
  four shapes: 31 s to 4 s; an eye pod 10.2 s to 1.3 s). Mesh cuts split only the
  triangles they cross and find every crossing in one vectorised bisection, the
  flattening uses the closed-form 2D rotation and pre-built sparse matrices, and the
  conformal start is solved directly. Patterns are unchanged (largest difference
  0.000001 mm). The app shows each shape as soon as it is placed, and an edit made while
  shapes are being placed no longer waits for the out-of-date ones to finish.
- Changed: the Special shapes screen is reorganised so it is no longer squeezed. It uses
  the whole window (design tree and properties folded away, warnings strip compact but
  always shown, both restored in the other modes) and has three columns: the shape list
  with its buttons; the editor in tabs (*Placement & size*, *Profile* for revolved shapes,
  *Feed holes & cap*, *Simulation*); and the results in tabs (*Cut pieces*, *Checks*,
  *Attachment*). The cut-piece drawing lays the pieces out in rows to fill its area,
  names each one, zooms with the mouse wheel, pans by dragging and fits on a double
  click. Stored window layouts from earlier versions are reset once (layout version 2).
  Display only; no pattern or result changes.
- Changed: special shapes whose gores or panels met in a point (domes, revolved profiles
  ending on the axis, pointed tubes, mesh shapes) now have their tops sewn round a
  **cap**, a round piece of measurable diameter, as points are made in practice
  (ADR-0032). Each shape's *Cap diameter* (project field `cap_diameter`) is automatic by
  default: every piece's top at least 100 mm wide, d = M x 100 mm / pi (637 mm for 20
  panels, 509 mm for 16), at most half the base diameter; 0 brings the pieces to a point.
  Existing projects get automatic caps when opened. Results change: a capped dome or
  revolved shape stops where it is as wide as the cap (designed height
  h sqrt(1 - (r_c/a)^2), e.g. 0.600 to 0.585 m for the special-shape fixture's dome) and
  gains a `-TIP` piece; a mesh shape keeps its designed surface and gains a cap piece
  cut from its top, so its panels lose that area. The flat cap flattens the inflated top
  (a free-form test shape stood 14 mm, 1.2 %, lower than designed) and the preview solver
  converges more slowly, or not at all for some large caps, round its edge. The tip
  disc's sheet ticks where every seam meets it and names each piece between its ticks.
- Fixed: a mesh shape's panel was split the wrong way round when its boundary loop
  started part-way along the rim (the rim's direction was tested before the loop was
  turned to start at the rim).
- Added: special shapes check that every feed hole is clear of the seams of the envelope
  panel it is cut in, by the hole tape's width plus the seam allowance (*feed hole clear
  of seams*, an error when too close), and **Move feed holes clear of seams** moves the
  extra holes that are too close the least distance, inside their panels and footprints
  (one undo step). Shapes are placed again when the seam allowance or the tapes change.
- Added: *Show special shapes* in the 2D pattern view (on by default) adds every envelope
  panel a special shape is sewn on, gore by gore, with the footprint line and its
  shape-side ticks, the match marks naming their skin pieces and the feed holes at cut and
  finished size; each row lists the gores it carries shapes on. Display only.
- Added: build packs say where and how special shapes are sewn on. Marking sheets draw
  each feed hole at its cut and finished size with the hem (double fold over the hole
  tape by default), tick the side of the footprint line the shape covers, name the skin
  piece beside every match number and say when a panel lies under a shape; skin pieces
  say what each edge is sewn to (rim with its mark numbers, neighbouring pieces, tip disc
  or apex); envelope row sheets list the gores that carry a marking sheet or feed hole.
- Added: **Run Preview** and **Run CalculiX** also solve every placed special shape that
  has a feed hole, after the envelope, with the same solver and load case (each shape's
  own sub-model, element size footprint length / 100 between 60 and 300 mm, assumed;
  CalculiX from a preview of the same sub-model). The 3D view shows them as sewn and
  inflated (ADR-0031). *Simulate shape* still solves one shape with a chosen size.
- Changed: project format version 3 keeps the latest simulation of every special shape
  (summary, factor of safety, provenance, the envelope run it was solved with and the
  solved skin) with the project, so it is shown again, current or STALE, after reopening
  (ADR-0030). Version 1 and 2 files open unchanged; older releases cannot open version 3
  files.
- Changed: the 3D view draws special shapes as sewn instead of as a plain pink surface:
  every gore or panel in the skin fabric's colour (every second one darker), with the
  seams between the pieces and the rim drawn as lines. A shape simulation is drawn the
  same way as *as sewn and inflated*, and the designed shape is hidden while that result
  is current (tick it to compare). Display only; no pattern or result changes.
- Fixed: special-shape simulations put rim nodes on the straight segment between two
  footprint nodes where a load tape or row seam crossed the footprint, up to 10 mm inside
  a curved footprint, and moved a skin seam's end along the rim by up to 0.3 mesh sizes
  where a tape crossed next to it. The cut skin was strained there before any pressure
  (up to 21 % on a 9 m teardrop pod) and the solver reported false stress peaks. Every
  rim node now lies on the designed footprint and seam ends stay put (a tape crossing
  next to one meets the rim there). That pod (20 panels, 0.25 m mesh, preview solver,
  not verified): lowest skin FoS 2.6 → 67.6, converged in 147 000 iterations instead
  of 404 000, height 1.298 → 1.305 m (designed 1.300 m). The validation study on
  `special-shape-primitives` is unchanged within its tolerances (only one mesh lost 3
  of 1435 nodes). Imported build-pack pods are unaffected.
- Fixed: the parachute's red-line kinematic limit (*max travel*) was the last path sample before the travel stopped increasing, so the refined full-open pull could exceed it (by 1.9 µm in the case found). The limit is now the refined peak of the path (+3.2 µm in that case).
- Changed: the 2D pattern view puts the pieces side by side on shelves that fill the view
  (*Layout: Side by side*, the new default), re-arranged when the view is resized,
  instead of one tall column with empty space on both sides. In a wide window the pieces
  draw 2.6 times larger for the 4-row test envelope and 4.1 times for a 12-row full-size
  one. *Layout: Assembled gore* keeps the stacked view. Display only; the cut files are
  unchanged.
- Added: in the 3D view, *Face seam* / *Face gore* look straight at seam or gore *k*,
  *Zoom to layer* fits the view to the selected layer, and *Save view* keeps named
  viewpoints per project file between sessions.
- Added: viewpoint controls in the 3D view. *Front*, *Back*, *Side*, *Top*, *Into mouth*
  and *Isometric* views fit the whole scene, *◀ Gore* and *Gore ▶* turn the view one gore
  about the envelope axis, and *Orthographic* switches to a parallel projection. Each has
  a key (1, 3, 7 with Ctrl for the opposite side, 0, Home, 4/6, 5) that works over the 3D
  view itself, where VTK's own keys used to take them (its 3 turned on stereo rendering).
- Fixed: the 3D view slowed the whole window down, especially on software OpenGL (WSLg,
  Mesa llvmpipe). The render widget redrew 5 times a second even when nothing changed
  (about 0.1 s a frame for a large window there). The scene was also rebuilt with one
  render per added actor, and the rest mesh drew every tape as its own actor (473 actors
  on the 2600 m³ full-size fixture). The timer is off, a rebuild renders once, and the
  tapes are one actor (12 actors). Measured under Xvfb with llvmpipe on that fixture:
  switching to the Simulate tab 22.0 → 0.5 s, a run arriving 24.2 → 0.3 s, and no
  stalls at all while idle with the 3D view shown.
- Added: *Fit profile to simulated shape* takes the stretch out by default (*Take out the
  stretch (cut the flight shape)*). It cuts the inflated shape at the current tape length,
  with the mouth and top opening kept, so repeated fits no longer lengthen the tapes by
  the stretch: +0.39 % (tape-line tapes) or +0.67 % (gore-edge tapes) per cycle on the
  full-size fixture with plain adoption. The shape itself still drifts, taller and
  narrower by about 50 mm per cycle after ten cycles there; see
  `docs/theory/profile-matching.md`. Untick the box for the previous behaviour.
- Fixed: the window froze around runs of large designs. Building the solver model scanned
  the whole mesh once per tape: 88 s on the 2600 m³ full-size fixture at 800 mm, in a
  worker thread that held the interpreter lock and could not be stopped, so *Stop*
  waited up to a minute. Each edge length is now looked up in one table per mesh: 3.5 s,
  results bit-identical. The gore editor's solved-shape panel re-read every run's tape
  line on every refresh, including when a run started or ended (0.5 s each on that
  fixture). It now keeps them until the run, the design or the target changes, and it
  measures deviations with a k-d tree (16 ms instead of 4.4 s for 3000 points, same
  values). Headless measurement on that fixture: the longest freeze is 0.15 s, against
  81 s (Stop) and about 1 s (Start, run finished) before.
- Added: vertical load tapes can be cut to the design's tape line (`tapes.vertical_length:
  tape_line`) instead of to the gore edge they are sewn to (`fabric_edge`, the default and
  the behaviour until now). The simulation then models the tapes at the tape length, with
  the longer gore edge eased onto them, so the tapes carry the vertical load. Full-size
  fixture (2600 m³, 20 gores), 800 mm mesh: the bottom and top tapes carry 327 and 321 N
  against 205 and 76 N, and the height error falls from +507 to +483 mm. The solve takes
  29.6k iterations (38 s) instead of 17.0k (21 s). The middle rows' tapes still carry
  37–60 N of about 450 N, because the fabric there is not cut longer than the tape.
  Design schema version 8; earlier designs migrate as `fabric_edge`, and their results are
  unchanged.
- Added: *Fit profile to simulated shape* in the gore editor replaces the drawn profile
  with the simulated tape line in one click. It uses the latest current, converged run
  (CalculiX or preview). Without one, it runs the preview first. An unconverged run
  never changes the profile. *Adopt solved shape* (and the fit) now also work on a
  *Segments* profile, which becomes a spline in the same undoable edit.
- Faster preview solves: with the `fast` extra (Numba) the whole dynamic-relaxation
  iteration now runs compiled, not just the element forces. Generic 8-gore fixture:
  800 mm mesh 24.2 → 6.1 s, 1600 mm 2.9 → 0.7 s. Results agree with the Python loop to
  round-off: equilibrium positions within 0.21 µm, volume identical, iteration counts
  within a few percent (39,829 against 37,620 at 800 mm). No benchmark or golden value
  moved.
- Known limitation: on a snapped profile (spans at zero hoop stress) kinetic damping is
  sensitive to round-off. The same preview can converge or run to its iteration limit
  on either loop. Viscous damping (`damping="viscous"`, 0.05) converges it reliably
  (71k iterations on the fixture).
- Fixed: the progress bar of preview and CalculiX runs stayed near the start until the
  very end. It now follows the best residual so far and the share of the iteration
  limit, so it never moves backwards and fills by the time the run ends, converged or
  stopped at its limit. CalculiX moves during each `ccx` job. The text gives the
  elapsed time, the time to the iteration limit, and *about N s left* once the residual
  is clearly falling (or a warning that it may not converge in time).
- Added: the gore editor checks the profile under load while it is edited (membrane
  statics, milliseconds). Spans that would need hoop or meridional compression, which
  fabric cannot carry and which therefore do not keep their shape, are drawn red, live
  while dragging. *Show natural shape* draws the zero-hoop-stress shape for comparison.
  *Snap to a shape that holds* limits the curvature of the red spans only. Generic
  fixture, converged previews at 800 mm: drawn, 23 % of the tape fails the check, the
  lowest quarter collapses inward by 62 mm, largest deviation 103 mm; snapped, no
  compression, no collapse, largest deviation 48 mm. The snapped preview needs 211k
  iterations, above the default limit of 200k.
- CalculiX runs converge. A CalculiX run now always starts from a preview equilibrium of
  the same mesh. Without a current one it solves the preview first and keeps it as a
  run. From that start the tension-field states and wrinkle directions stay frozen until
  the passes settle, and are then checked against the tension-field law (new acceptance
  criterion, within 0.2 %). Generic 8-gore fixture, 800 mm mesh: before, 60 passes in
  147 s (cold) or 129 s (warm), not converged; now 1 pass in 4.4 s after an 18 s
  preview, converged, with height and volume equal to the preview's. Validation envelope
  (`docs/validation/preview-vs-calculix.md`): CalculiX 30–35 % faster (35.1 → 23.5 s on
  the finest level). Its results are unchanged within 1e-7 relative; preview values on
  that page moved by up to 5e-8 relative from earlier solver commits now regenerated.
  Cold starts are unchanged.
- The gore editor draws the solved tape line of the latest preview and CalculiX run over
  the profile, with its deviation from the intended profile (largest and RMS distance,
  height and diameter change). Stale and unconverged runs are drawn dotted and flagged.
  *Compensate towards intended profile* changes the cut so the inflated tapes land on
  the drawn profile, one step per solve. The intended profile is kept in the project
  file as `profile_target`. On the generic fixture the deviation fell 103 → 47 → 32 → 21
  → 16 mm in four preview steps. *Adopt solved shape* makes the drawn profile the solved
  line. Both need a current, converged run. New run result arrays carry the gore count.
- Added: *Set profile from file…* in the gore editor takes a shape file's or project's
  profile into the open design (points, interpolation, segments). The rows are refitted,
  the locks applied, and the edit can be undone. *Use as profile* does the same from a
  reference profile, fitted with a spline within 2 mm.
- Added: reference profiles in the gore editor. Another envelope's outline, from a
  shape file or project, or a snapshot of the current profile, is drawn dashed over the
  design. Each can be shown or hidden, renamed and shifted vertically, and the table
  shows its largest distance from the current profile. References are saved in the
  project file (`references`) and change nothing in the design.
- Fixed: with the mouth or top-hole diameter locked, the opening's control point could
  be dragged sideways on the canvas and stayed drawn there although the design had not
  changed. It now keeps the locked radius during the drag. Its radius cell is read-only,
  deleting it is refused, and the canvas redraws whenever the locks undo an edit.
- Added: the profile canvas also marks the mouth, the top (parachute) hole and the
  seated parachute edge with their diameters, and the live outputs list them.
- Added: the profile canvas marks every row seam with a tick and each row's letter, and
  highlights the row selected in the table. A dashed line marks the equator (the widest
  point, with its diameter); the live outputs give its height above the mouth and its
  position along the tape.
- Added: segment profiles. *Profile between points* gains *Segments*: every span between
  control points is a line, a circular arc (bulge) or part of a smooth curve, and each
  joint is a corner or smooth (G1). Smooth joints that cannot be met are listed as kinks.
  Converting a spline or straight-segment profile keeps its exact shape. Design schema
  version 7 (ADR-0025); older designs are unchanged.
- Added: editing many profile points at once in the gore editor. Points are selected on
  the canvas (click, Ctrl+click or box) or in the table. A drag moves the selection, and
  a soft radius with a falloff makes the neighbours follow. Also *Scale*, *Rotate*,
  *Straighten* (a straight section), *Smooth*, and a curvature comb.
- Added: *Simplify* replaces the profile's control points with as few as keep it within
  a tolerance (mm). It uses Ramer-Douglas-Peucker for straight segments and greedy
  insertion for splines, keeps the mouth and top points, and refuses when no profile
  with fewer points meets the tolerance.
- Added: build packs include the parachute: `parachute-panel.dxf` (the radial panel, cut
  once per radial panel) and `parachute-centre.dxf` (the centre circle, cut once), with
  their radial seams and centre seam checked by the output QA. A parachute whose pattern
  cannot be made stops the export with the reason.
- Added: the parachute can have a flat circular centre panel
  (`parachute.centre_panel_diameter`). Its radial panels are then trapezoids sewn to the
  circle, instead of wedges that run to the centre ring. The pattern view, the 3D view and
  the Rigging panel show it, and new parachutes get one a quarter of the hole diameter
  across. Design schema version 6 (ADR-0024); older designs keep their wedges, so their
  results do not change.
- Added: the parachute's overlap with the envelope and its centre-panel diameter are set
  in a **Parachute** box in the Rigging panel.
- Added: *Fixed mouth diameter* and *Fixed top (parachute) hole diameter* constraint
  locks in the gore editor; profile edits keep the locked end radii, and a typed target
  solves the design to it, keeping the other locks.
- Fixed: in a Wayland session (WSLg under Windows 11, many Linux desktops) Qt chose its
  Wayland platform, where the 3D view's render window crashes the application.
  EnvelopeLab now selects Qt's X11 platform (`xcb`) when an X server is present, unless
  `QT_QPA_PLATFORM` is set.
- A crash log (`~/.local/state/envelopelab/crash.log` on Linux and WSL) records the
  versions and display settings of each start, and the Python stack of a crash or an
  unhandled error. `envelopelab --diagnose` prints them with the OpenGL renderer.
- CI also runs on Windows with WSL 2 Ubuntu 24.04: the Linux install script, the full
  verification, and the 3D renderer and launcher under Xvfb.
- Crest-loft taper stations can follow a row seam (*Follows seam* in the gore editor,
  `bottom of <row>` in shape files). They stay on the seam when rows are resized,
  renamed or split. Design schema version 5 (ADR-0023); version-4 designs open unchanged.
- The 3D view shows the gore design as edited:
  - flat-chord gores with their crest raised by the crest loft or by the offset the
    measured seam bows imply (`crest_offsets_from_bows`), seams bowing outward;
  - panel zones in their fabric's colour and outlined;
  - the pattern view's tape paths and feature locations;
  - the feed holes of special shapes, with the shapes moved onto the drawn surface.
  Display only: designs, volumes and results are unchanged.
- Fixed: a set `ENVELOPELAB_CCX` that did not work stopped the search for CalculiX, so a
  working `ccx` on PATH was ignored, and nothing said why. EnvelopeLab now tries the
  preference, `ENVELOPELAB_CCX` and PATH in turn. Quoted paths, `%VARIABLES%` and folders
  are accepted. The Runs panel shows where it looked and why each place failed, and so
  does `python -m calculix_adapter`.
- CalculiX on Windows: step-by-step instructions (Windows zip from the CalculiX site, or
  conda-forge), a *Browse…* button for the CalculiX executable in Preferences, and
  detection of the Windows executable names `ccx_static.exe` and `ccx_dynamic.exe` (and
  `ccx_2.23`) on PATH.
- Windows install script: `scripts\install_env.cmd` (or `install_env.ps1`) finds or
  installs Python, creates the virtualenv, installs EnvelopeLab and checks that it starts;
  it works where PowerShell blocks scripts, and can add a desktop shortcut.
- Every part of a design can be changed in the GUI. Zones can be renamed (every reference
  follows), and *Add zone* and *Remove zone* refuse duplicates and zones in use. Rows can
  be renamed in the gore editor, and a row's zone is set in one place (gore editor or
  pattern view). Single notches, tape paths and feature locations can be removed. Extra
  feed holes of special shapes are edited in a table. Locks take a typed target value. A
  test fails when a new design field has no editor. Findings now report panel zones with
  an undefined zone.
- The Properties panel builds its editors from the design schema. Yes/no fields get a
  check box, fields with fixed choices a drop-down list, and optional values a *Clear*
  button. Optional sections (parachute rings, red line, flying wires, scoop) can be
  added and removed. Turning vents, seam types, features, scale variants and panel zones
  can be added and removed one by one. Fields owned by the gore editor or the Materials
  panel are read-only. Fixed: the flying-wire count could not be edited; control points
  and row letters could be edited there without the locks. Scale variants appear in the
  design tree.
- Fixed: changing the gore construction, the profile interpolation, the crest loft or
  the panel zones did not mark the patterns, meshes and results built from the design as
  stale. Designs that do not use them keep their fingerprints.
- The gore editor edits flat-chord gores: construction (lobe or flat chord), profile
  between points (spline or straight segments), the crest loft (fraction and taper
  stations), measured seam bows per row in mm, *Freeze as measured bows*, *Use crest
  loft* and *Straight seams*. The new-design wizard can start a flat-chord or
  straight-segment design.
- Fixed: splitting a row with measured seam bows was refused, and merging two such rows
  kept the lower row's top bow instead of the upper row's. Split rows keep their zone,
  and row letters go on past Z (AA, AB, …).
- Fixed: editing a design whose profile has straight tape segments
  (`profile_interpolation: linear`) used a spline for the locks, the row refit and the
  editor's curve, so a locked volume was held on the wrong profile (6.2 % off for a
  six-point test profile). Only linear-profile designs change. New edit
  `set_profile_interpolation` switches a design between spline and straight segments.
- Example shape files `tests/fixtures/flat_chord_pattern/` (synthetic): a 16-gore,
  10-row flat-chord pattern set and a special-shape file that `extends` it. The
  shape-family validation page now also checks the flat-chord fixture's design.
- Shape files can carry special shapes (`special_shapes`), placed by gore and row; a
  position `above` the bottom seam is measured up the panel centreline, as on the cut
  panel. **New design ▸ From shape file** puts them in the new project.
- A special shape can have several feed holes anywhere inside its footprint
  (`feed_holes`). Each is checked, cut in the sub-model and drawn on the build pack,
  including on a panel that only has a hole.
- Special shapes on flat-chord gores map to the cut panels exactly (straight sides, bowed
  seams), on the marking sheets too. Lobe-gore results are unchanged.
- Shape files, format version 2 (ADR-0022): a shape file now describes a whole pattern
  set, and **New design ▸ From shape file** builds all of it into the design.
  - Version-1 files load unchanged.
  - New optional sections:
    - a profile known only from the mouth to the top opening (`profile.span: cut`);
    - straight tape segments between stations (`interpolation: linear`);
    - flat-chord gores with measured seam bows or a crest loft;
    - named panel rows with zones;
    - single-panel zones;
    - the parachute seal overlap and crown ring;
    - rigging (parachute, red line, flying wires, scoop, turning vents) merged over the
      defaults;
    - `extends`, a file built on another one.
  - When a file gives its own rows and zones, the tab uses them instead of its row-count
    and fabric choices.
- Flat-chord gores (design schema version 4, ADR-0021). A new gore construction cuts
  every row as a flat tape-to-tape trapezoid with straight sides, and lofts the gore
  lengthwise: its horizontal seams bow outward as parabolas, given per row (measured) or
  from a crest loft (crest offset as a fraction of the radius with a taper).
  - Profiles can use straight tape segments between control points.
  - Single panels can get their own material zone (appliques, doublers).
  - Row letters may have up to 8 characters.
  - Version-3 designs open unchanged; their results are bit-identical.
  - The design volume of a flat-chord gore is that of the flat-gore polygon.
- The `gui` extra excludes PySide6 6.12: that release drops a reference to `None` on
  every Qt call that returns nothing, so on Python 3.11 the application (and the test
  suite) aborted with "Fatal Python error: none_dealloc" after a while.
- Special shapes: new *attachment ease* check. The skin rim is sewn to the footprint
  line marked on the flat envelope panels, which differs from the rim because the flat
  gores carry the lobe bulge; the difference is now measured between every pair of
  match marks and is an error above 3 mm (a 0.5 m dome low on the 8-gore fixture eases
  4.7 mm into one interval; default-size shapes under 1 mm). No pattern changes.
- Build packs list each shape's rim and its marked footprint lines as a sewn pair with
  the planned ease (`ease_mm`), and the output QA checks the files against it.
- Drag special shapes in the 3D view: with **Drag special shapes** on (or **Drag in 3D
  view…** in the Special shapes panel), press on a shape and drag it over the envelope; a
  ring previews where its base will sit, and releasing moves it (gore, tape position and
  position across the gore; lean kept) as one undo step.
- Special shapes in the 3D view are drawn in their layer colour; they were drawn with
  their dense mesh edges and looked like black blobs.
- Special shapes in the desktop application: a new **Special shapes** mode adds domes,
  tubes, revolved profiles and imported Blender meshes to a standard envelope, edits
  them with undo, shows their pattern checks, cut pieces and attachment lines, simulates
  them with the preview solver, and exports the build pack and a Blender scene. Shapes
  are placed in a background thread, so editing never waits for them. Unplaceable
  shapes, failed checks, unconverged, failing or stale shape simulations are listed in
  Validation / Warnings. The 3D / Simulation and History shortcuts move to Ctrl+5 and
  Ctrl+6.
- Project files are now format version 2 (ADR-0020): they store the special shapes.
  Version 1 files open unchanged (no shapes); older releases cannot open version 2 files.
- Placing a special shape is 2-2.5x faster (the footprint search samples 241 instead of
  801 points before bisecting); footprints and cut outlines change by less than 0.5 µm.
  On the special-shape validation page the dome study's inflated heights move by at
  most 3.6 µm and its lowest factor of safety by at most 0.24 % (90.34 to 90.56); every
  check still passes.
- Faster preview solves (ADR-0019): the solver's element kernel (membrane strain,
  tension-field stress, internal and pressure forces, nodal sums) runs as one compiled
  loop when the optional `fast` extra (Numba) is installed: 3-4x faster (fixture envelope
  at 1600 mm 10.2 s to 3.3 s, a dome sub-model 3.7 s to 0.9 s). Without it, precomputed
  operators make it 1.1-1.4x faster. Results change only by round-off (largest node
  difference 0.34 µm, iteration counts within a few percent); no benchmark moved. The
  application stays responsive while a solve runs.
- Smoother editing in the desktop application: every panel redraws at most once per
  edit, panels in other workflow modes wait until they are shown, the meridian spline and
  the panel rows are computed once per edit, and rigging lines are drawn as one 3D actor
  per kind. With the 3D view on, an edit takes 25-35 ms instead of 160 ms, undo 20-25 ms
  instead of 100 ms, a mode switch about 30 ms instead of 110 ms and opening a project
  30-40 ms instead of 280 ms. The window appears before the 3D renderer has loaded.
- Free-form special shapes from a mesh (ADR-0018, `FreeformShape`,
  `envelopelab.features.freeform`): import a closed shape modelled in Blender (OBJ, STL
  or PLY), place it on the envelope, and EnvelopeLab clips it at the envelope (the cut
  edge is the footprint), cuts it into panels along half-planes through its axis and
  flattens each panel. Footprint and seam edges keep their exact lengths and the
  interior strain is reported. The same attachment lines, match marks, build-pack
  export, Blender scene and as-cut sub-model as the other shapes. New rows in
  `validation/special-shape-primitives.md`. No existing numerical result changes.
- Blender mesh exchange (ADR-0017, `envelopelab.io.blender`, `envelopelab.features.scene`):
  export the envelope, each special shape as designed and each solved skin as one OBJ
  scene with named objects, written Y up so Blender's default OBJ import shows it upright
  in metres (an unconverged solve is named `..._UNCONVERGED`). STL export, and reading
  OBJ, STL and PLY shapes back with Blender's default axes.
- Build-pack export (ADR-0016, `envelopelab.export`): cutting patterns of the envelope
  rows and of every special shape's pieces, plus marking sheets for the envelope panels
  each shape crosses (footprint line, numbered match marks, feed hole). One DXF per
  sheet in mm, one `pattern.pdf` at 1:1 on roll-width pages (60 in by default; wide
  sheets are split into strips), and `index.json` with pieces, cut counts, fabrics,
  finished sizes and sewn edge pairs. Generated calibration lines and headers. The output
  QA of AGENTS.md §6.6 (`envelopelab.export.qa.check_pack`) now runs in
  `scripts/verify.py`. The Reality Check PDF writes its page size with two decimals; its
  content is unchanged.
- Special-shape primitives: a third shape, `Revolved`, spins any profile you give as
  points (spline or straight segments) about the feature's axis: noses, bulbs, onions,
  balls, flared horns. It closes in an apex or a flat tip disc, has the same attachment
  lines, match marks, cutting pattern, checks and sub-model as the dome and the tube, and
  a single straight segment is developed exactly. A profile that flares outward at its
  base now drops straight down the axis to the envelope. New rows in
  `validation/special-shape-primitives.md`. No existing numerical result changes.
- Special-shape primitives (ADR-0015, `envelopelab.features.primitives`): place a dome
  (blister, lobe, ear) or a tube (horn, nose, mast, leaned or not) on a standard-gore
  design by gore, tape position and lean. EnvelopeLab derives the footprint, its run
  across every envelope panel in that panel's pattern coordinates, numbered match marks
  on the envelope and on the skin, and the skin's cutting pattern: exact developments
  for tube panels, and classic gores laid out with true-length seams for domes. It also
  checks rim length, seam pairs and flattening distortion. `primitive_appendage` builds a
  sub-model whose skin rests in the cut pieces (new builder skin mode `designed`, on the
  true envelope surface), so the preview solver and CalculiX show how the sewn shape
  holds under pressure. Python API only for now (no app or design file yet).
  New generated page `validation/special-shape-primitives.md`. No existing numerical
  result changes.
- `scripts/install_env.sh` now installs the OpenMP runtime the Gmsh wheel needs
  (`libgomp1` on Debian/Ubuntu) and checks that Gmsh loads. Fixes "build pack import
  failed: libgomp.so.1: cannot open shared object file" on minimal installs such as WSL
  Ubuntu 24.04.
- Gore loft (ADR-0014): the bulge of each gore between its load tapes is now a design
  input, the lobe-radius ratio k = ρ/r along the gore (stations as fractions of the tape
  length, interpolated). Set it in the standard-gore editor's **Gore loft** table, as one
  ratio in the new-design wizard, or as a `loft` block in shape files. Flat patterns, the
  mass estimate, volume, gross lift, lift margin, the volume lock, the 3D lobes and the
  simulation's sewn panels all follow it. Design schema version 3 (`gores.loft`; v2 files
  migrate to no loft). Designs without a loft are unchanged (k = 1, the small-bulge gore):
  no existing numerical result changes. New analytic benchmarks for the lofted volume and
  area (`validation/analytic-geometry.md`).
- Main window: workflow modes (Shape, Patterns, Rigging, 3D / Simulation, History; Ctrl+1
  to Ctrl+5) replace the nine dock panels. The Design Tree / Properties sidebar and the
  Validation / Warnings strip stay visible in every mode, and mode tabs show ● and [STALE].
  The window now resizes down to under 1280 × 800 px (it could not shrink below
  2137 × 1036 px with a project open). The layout is remembered between sessions, and
  **View ▸ Save layout / Load saved layout / Reset layout** were added (ADR-0013).
- Shape files (`envelopelab.shape` v1, ADR-0012): a normalized gore table (radius against
  tape length, fractions of the gore length) plus the three held values that fix a design,
  with explicit units. `envelopelab.project.shape_family` solves any three held values
  (e.g. the mouth diameter) for the gore length and cut stations and makes a standard-gore
  design. The app has a new **New design ▸ From shape file** tab. Fixture
  `tests/fixtures/smalley_90k` (Balloon Builders Journal 90K table with its source
  spreadsheet) and a generated page `validation/shape-families.md`. No existing numerical
  result changes. Against its spreadsheet, the Smalley table's integrated volume
  coefficient is 0.15 % higher (0.12605 vs 0.12586), so holding its 92,000 ft³ gives gores
  0.05 % shorter (90.035 ft vs 90.081 ft).
- New-design wizard: **Save as my defaults** / **Reset to built-in defaults** (stored in the
  application settings). **File ▸ New from template…** starts a new design as a copy of a
  saved project's design state (`ProjectSession.from_template`,
  `envelopelab.project.templates.state_from_template`).
- 2D pattern view: pieces are stacked vertically as sewn up a gore (scoop, rows from the
  mouth up, parachute on top) in their own full-height column right of the 3D view.
- 3D view: the design surface is solid, coloured by each row's fabric with alternate gores
  shaded, and draws the vertical (load-tape) and horizontal (row) seams, so individual
  gores and panels are visible (`envelopelab.project.gore_design.display_surface`).
- Panel layout from the mouth up: a mouth row in its own fabric (Nomex by default in the
  wizard, configurable height), N body rows (nylon), and the parachute as the top panel.
  Panel rows carry an optional design-level material zone (`gores.panel_rows[].zone`,
  ADR-0011); the pattern view's row zone still overrides it.
- Parachute crown ring (rim of the crown opening) and centre ring (apex, where the
  panels now end): circumference, limit hoop force, factor of safety and mass.
- Optional scoop below the mouth over consecutive gores (depth, flare, fabric zone):
  flat panels that match the mouth row, mass, burner-frame clearance warning.
- Parachute, red line, flying wires and turning vents are part of the design (design
  schema v2, ADR-0010; v1 documents migrate on load, their hash checked first).
  `envelopelab.rigging` computes the seated parachute and its flat panels, shroud and
  centralising line lengths, the shroud lines' limit tension, the red-line pull to open the
  parachute, the red-line route and length, flying-wire and crow's-foot geometry and limit
  tensions, and turning-vent thrust, torque, air and heat loss; every factor-of-safety
  failure, unreachable opening and inconsistent placement is a Validation error. Benchmarks
  against hand calculations: `validation/rigging-benchmarks.md`. Guides: `user/rigging.md`,
  `theory/rigging.md`.
- New designs get a default parachute (one shroud line per load tape), red line and flying
  wires to a four-point burner frame; generic line and cable strengths are `assumed`.
- **Changed result:** the live lift margin now subtracts the parachute and rigging mass
  (parachute fabric, tapes and thread, lines, wires, crow's-foot legs, vent control lines).
  Designs without rigging (all migrated v1 designs) are unchanged; for a new 2000 m^3,
  12-gore design from the wizard (generic 65 g/m^2 fabric) the margin drops by 6.2 kg
  (of which 1.8 kg are the default crown and centre rings).
- Turning vents marked `simulate_open` are left open (`open_seams`) in the preview and
  CalculiX models; other vents are simulated closed, as before.
- Desktop application: Rigging panel (add/remove, lengths, loads, factors of safety, mass),
  Parachute / Rigging / Turning vents in the Design Tree and Properties (with units), a
  parachute and rigging layer in the 3D view, and the rigging mass in the live outputs.
- Shared fabric library: fabrics created once can be used in every design. The library is
  a per-user SQLite file (`materials.sqlite` in the application data folder, or
  `$ENVELOPELAB_MATERIAL_LIBRARY` / Preferences → Fabric library file), replacing the
  in-memory library that was reset at every start. The Materials panel gains **New fabric…**,
  **Duplicate…**, **Edit…** and **Delete**, backed by a fabric form with a source tag on every
  value. `FabricLibraryRepository.add_fabric` / `update_fabric` / `delete_fabric` validate
  every write (`validate_fabric`). Example fabrics are read-only. Library files carry a
  layout version (1; version 0 files are upgraded). See `user/fabric-library.md`,
  `formats/fabric-library.md` and ADR-0009.
- Staleness: the values of the library fabrics a design uses are a new external input group,
  `fabric_properties`, read by simulation and nesting. Editing a fabric marks the results
  built from it stale in every design that uses it, without marking the project modified.
  Runs saved before this change show as stale once in the application (they did not record
  fabric values); fingerprints computed without a library are unchanged.
- Desktop application: software OpenGL (`LIBGL_ALWAYS_SOFTWARE=1`) is selected
  automatically under WSL, where the GPU driver drew the window black; new launcher options
  `--software-gl` and `--hardware-gl`. An explicit `LIBGL_ALWAYS_SOFTWARE` is respected.
- `scripts/install_env.sh`: one-command environment setup for Linux and containers (system
  libraries for Gmsh, Qt and VTK via apt/dnf/pacman/zypper, CalculiX, Xvfb, virtualenv,
  `pip install -e .[dev,docs,gui]`, and a headless start check of the application); CI
  installs its Linux packages with it. New guide `user/installation.md` with per-distribution
  package lists and troubleshooting for the "Qt platform plugin xcb" start-up error.
- Desktop application shell (`envelopelab`, extra `gui`: PySide6, PyVista, pyvistaqt;
  ADR-0007): project open/save/save-as, recent projects, preferences, status bar,
  autosave and crash recovery; dockable Design Tree, Properties, Validation / Warnings,
  Materials and History panels with unsaved (●) and [STALE] indicators; undo/redo with
  full history, named snapshots and design versions; new-design wizard (standard gore from
  target volume/height/width, special shape from a mesh; design from measurements is a
  stub).
- `envelopelab.project`: project sessions (every edit an undoable command on
  `CommandStack`, snapshots, versions, provenance), fingerprint-based dependency graph of
  derived artifacts (a seam-allowance change marks patterns, nesting and export stale but
  not the rest mesh or simulations), gore live outputs and constraint locks. New file
  formats `envelopelab.project` v1 (`*.elproj`) and `envelopelab.autosave` v1 (ADR-0008,
  generated page `formats/project-file.md`).
- `CommandStack`: listeners, history, `go_to`, undo/redo texts and clean (saved) state.
- `FabricLibraryRepository.fabric()`, `.fabrics()` and `.catalog()` (thread-safe copy).
- Fixture `tests/fixtures/standard_gore/design.elproj`: the generic 8-gore design as a
  project. No existing numerical result changes.
- Standard-gore editor (draggable profile points, exact numeric entry, panel rows,
  height/volume/diameter/N locks, live area, volume, lift, mass and lift margin) and 2D
  pattern editor (seam allowance, grain, labels, zones, notches, tape paths, feature
  locations, flagged manual outline overrides with provenance and seam matching). Docs:
  `user/first-design.md`, `user/editing-designs.md`, `theory/design-editing.md`.
- Simulation Runs panel with separate Run Preview / Run CalculiX actions (Run CalculiX
  disabled with installation instructions when ccx is missing; ccx runs as an external
  process with a progress monitor), solver, convergence, residual and run time for every
  run, stale runs never shown as current; 3D view (design surface, rest mesh, preview,
  CalculiX and reference layers with distinct labels and colours, section plane, picking,
  spline widget). `envelopelab.project.simulation`: design -> build pack -> solver model
  pipeline and run records. Docs: `user/running-simulations.md`.
- `calculix_adapter.run_calculix`: optional `progress` callback (`CalculixProgress`) and
  `cancel` token (stops ccx, `CalculixCancelledError`). Results are bit-identical with and
  without them.
- `envelopelab.solvers.model`: gas chambers (`PressureChamber`, `SolverModel.chambers`,
  `tri_chambers`, `triangle_pressure`); closures may belong to a chamber. Preview solver
  and CalculiX adapter share the definition; chamber volumes and per-gas lift in the
  results (`chamber_volumes`). Models without chambers give bit-identical results.
- `envelopelab.features`: special-shape feature model (`features:` section of the build
  pack: ram-air pods, blisters, tubular and line-supported appendages, reinforced holes,
  rim tapes), pressure communication from feed holes with an `assumed` loss factor
  (default 0.1 in the fixtures), designed rim ease over match points, seam classification
  (matched / designed ease / seam error), construction-sequence, ordinate and doubler
  checks, appendage sub-model and tube builders (Gmsh), and appendage metrics identical
  for preview and CalculiX results.
- `envelopelab.report`: Reality Check report (three shape states, deviation heat map,
  dimensions, load paths, factors of safety, findings, convergence, sensitivity sweep)
  exported as HTML, PDF, JSON (`envelopelab.reality-check` v1) and CSV; `verified` only
  for a converged CalculiX solve within the documented tolerances.
- `envelopelab.io.reference_mesh`: OBJ/STL/PLY reference meshes, ICP registration (Open3D
  optional extra `registration`, MIT; SciPy fallback), signed distance, volume notation
  parsing.
- `envelopelab.solvers.dynamic_relaxation.enclosed_volume`: capped volume of a surface.
- Generated page `validation/special-shape-fixtures.md` (+ `.json`): hemispherical blister
  (preview and CalculiX), rim-tape load transfer (CalculiX golden: host N1 at the rim
  173.7 -> 326.8 N/m without the rim-to-tape connection), designed ease, Alien features.
  No existing numerical result changes.
- Alien fixture: `features:` and `reference:` sections and a reference mesh generated
  from the pack's 3D concept page.
- Documentation: `user/reality-check-report.md`, `theory/appendage-pressure-and-load-paths.md`,
  ADR-0006. Appendage external aerodynamics and turbulent flow are outside the model scope.
- `calculix_adapter` (`solvers/calculix_adapter`, optional): verification solve of a
  `SolverModel` with the external program CalculiX CrunchiX (`ccx`, GPL-2.0-or-later, not
  bundled). M3D3 membranes with per-element orientation and anisotropic material, as-sewn
  initial stress, tension-field wrinkling by iterative membrane properties that reproduce
  the preview's law at convergence, tension-only SPRINGA tapes, hydrostatic pressure, cap
  and dead loads as consistent nodal forces, fixed nodes and symmetry planes. Staged
  passes (held prestress job, balanced release job with ramped continuation and
  stabilisation), explicit convergence criteria, `not converged` findings otherwise.
  `find_calculix` / `require_calculix` detect `ccx` (`ENVELOPELAB_CCX` or `PATH`) and
  explain how to install it; nothing else in EnvelopeLab needs CalculiX.
- `envelopelab.solvers.simulation.SimulationResult`: solver-independent result (nodes,
  elements, stress resultants, tape tensions, reactions, residual and iteration history,
  solver version, mesh size, elapsed time, findings); `from_preview` normalises a preview
  result.
- `envelopelab.solvers.manifest.RunManifest` (`envelopelab.run-manifest` v1): design and
  model hash, material sources, solver settings, git commit, Python and dependency
  versions, mesh settings, random seed; fingerprint and field-by-field differences.
- `envelopelab.validation.comparison.compare_results`: aligns two results and compares
  height, maximum width, volume, displacement, stress resultants and tape tensions,
  flagging differences above 5 %.
- `envelopelab.solvers.dynamic_relaxation.ModelEvaluator`: the preview model's
  deformation, loads, volume and tape tensions at given positions (no numerical change).
- Generated page `validation/preview-vs-calculix.md` (+ `.json` data, `.svg` plot):
  CalculiX sphere and cylinder benchmarks, preview vs CalculiX on the generic envelope and
  a three-level CalculiX mesh-convergence study. No existing numerical results change.
- Documentation: `theory/verification-solver.md`, `dev/calculix-installation.md`, ADR-0005
  (CalculiX verification solver; both solvers retained) and a CalculiX section in
  `user/simulation-preview.md`.
- CI installs `calculix-ccx` on Linux (CalculiX tests are skipped with a message
  elsewhere); `mypy` now also checks `solvers/`.
- `envelopelab.solvers`: interactive preview solver for the inflated equilibrium of an
  as-sewn envelope (`dynamic_relaxation.solve`). Dynamic relaxation with kinetic damping
  (viscous optional), orthotropic constant-strain membrane triangles in grain axes
  (isotropic default), tension-field wrinkling with probable-wrinkle-zone output,
  tension-only tapes and cables, follower hydrostatic pressure
  dp = (rho_amb - rho_int) g max(z - z_mouth, 0), pressure closures
  (parachute, end caps), fabric and tape weight, point/line/distributed loads, fixed or
  prescribed nodes and symmetry planes. Convergence at relative residual 1e-6; every other
  stop is an explicit `not_converged` error. `SolverJob` runs a solve on a worker thread
  with progress callbacks and cancellation; warm starts from a previous shape.
- `envelopelab.solvers.model.model_from_rest_model`: solver model from a build pack's rest
  model (grain and zone per instance, one tape per seam `load_tape`, mouth fixed).
- `envelopelab.solvers.results`: displacement, principal and warp/weft stress-resultant,
  strain, wrinkle-state, released-compression and tape-tension fields with units; deformed
  mesh (OBJ); global force-balance table; factors of safety by zone, seam and tape; JSON
  export `envelopelab.preview-result` v1 with reproducibility metadata.
- `envelopelab.materials.membrane`: `MembraneMaterial` and `TapeMaterial` with a unit and
  source tag on every value.
- Generic spherical-envelope fixture (`tests/fixtures/spherical_envelope`) and generated
  page `validation/preview-solver-benchmarks.md` (sphere, cylinder, hydrostatic pressure,
  lift, elastic catenary, tension-field shear, global equilibrium, mesh refinement). No
  existing numerical results change.
- Documentation: theory page `theory/dynamic-relaxation.md`, user guide
  `user/simulation-preview.md` and ADR-0004 (dynamic relaxation for the preview solver).
- `envelopelab.io.pattern_import`: DXF pattern import with ezdxf, driven by a per-build-pack
  YAML mapping (layer roles for cut, sew, dimension, feature, tape, match-mark, notch,
  grain and label layers; label regular expressions; units; allowances); packs with cut
  and sew lines or cut lines only; full provenance (file, layer, handle, mapping version).
- `envelopelab.geometry.polygon`: outline validation (closed, simple, oriented, nonzero
  area), mitred allowance offsets with loop trimming, windowed corner detection.
- `envelopelab.assembly`: finished panel outlines, assembly spec (gore rings, instance
  overrides, parts, seams, openings), seam graph with CSV/JSON export, seam-length audit
  with designed ease, Gmsh triangulation and virtual sewing into one tagged rest mesh,
  mesh validation, initial 3D guess and the `envelopelab.rest-model` v1 JSON file.
- Import reports (panel inventory, seam audit, seam graph, mesh report, warnings) in
  HTML/CSV/JSON and the `envelopelab-import` command.
- Generic standard-gore and special-shape fixtures and the Alien build pack as a
  regression fixture; generated pages `validation/pattern-import-fixtures.md` and
  `formats/pattern-import-mapping.md`.
- New runtime dependencies: ezdxf, gmsh, PyYAML (ADR-0003). No existing numerical results
  change.
- `envelopelab.atmosphere`: ISA (0–32 km), ideal-gas density with optional humidity
  correction, gross lift and hydrostatic differential pressure.
- `envelopelab.geometry.gore`: meridian profile (volume, area, height, width, length),
  small-bulge and chord/lobe gore widths, panel row splitting with cut outlines
  (mitre/bevel corners) and loft tables, and the inverse widths → profile fit with
  outlier rejection.
- `envelopelab.mass_estimate`: fabric by zone, tapes, thread and lift margin.
- Theory pages for atmosphere and gore geometry; generated analytic benchmark page.
- Initial scaffold with design schema, fabric library, and command pattern base.
