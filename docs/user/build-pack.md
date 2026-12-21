# Exporting a build pack

A build pack is a folder with everything needed to cut, sew and rig the balloon: the
cutting patterns at 1:1, the documents to work from, and a 3D view to look at. Export it
with **File ▸ Export build pack…** (or **Export build pack…** in the Special shapes
panel); the pack format is described in [Build pack](../formats/build-pack.md).

## The export dialog

* **Folder**: where the pack is written (created if needed; files of the same names are
  replaced). The last folder is remembered.
* **Roll width**: the width of the roll you print on (default 60 in). The 1:1 templates
  are written in the pack's `print/` folder, so the files to send for printing are that
  folder and nothing else. Every piece has its
  own 1:1 PDF whose one page shows the whole piece. **The page width runs across the
  roll and is never wider than it; the page height runs along the roll, as long as the
  piece needs.** Print every page at 100 % with the page width across the roll, without
  rotating it. To fit, the piece is turned on its page: a quarter turn first (the row
  height across the roll, as panels are cut across the bolt), then upright, then whatever
  turn is narrowest. The bottom margin of every page says so: an arrow across the page,
  *ACROSS THE ROLL: 1440 mm of the 1524 mm roll - piece turned 90 deg*. The UP / warp
  arrow turns with the piece, so lay the paper template on the cloth by that arrow.
  A piece wider than the roll at any turn is never split: its page says so in red, so you
  can join paper or plot it in parts.
  The dialog starts from the **Print roll width** in **Preferences**; with that width
  the Special shapes panel and **Validation / Warnings** already warn about every panel
  larger than the roll before you export.
  Beside it, **longest page** (0.2 m to 100 m, default 5 m) is the longest page your
  roll printer or print shop takes, along the roll. No page is longer; nested sheets
  are up to that long; a longer piece is printed on several pages along its length
  (see *Long pieces* below). It starts from **Print roll longest page** in
  **Preferences**. Pages longer than 5.08 m (200 in) use the PDF 1.6 page unit
  (*UserUnit*): print them from a reader that honours it, such as Adobe Acrobat. Some
  viewers ignore it and show such a page several times too short, so the export says
  when a pack has such pages; measure the calibration lines before cutting.
* **Printing - Nest pieces on shared sheets** (off by default; remembered): also
  writes `<name>-nested-roll.pdf`, every 1:1 template nested several to a page across the
  full roll width, so far fewer sheets need printing (see *Nested roll sheets* below). The
  one-page-per-piece templates are still written. For a scale model the pieces are
  nested on sheets of its paper instead (see *Nesting a scale model* below).
* **Include**: the documents (all ticked by default). The cutting sheets are always
  written.

The pack is not written while a special shape is being placed or cannot be placed, so
it never leaves a shape out without saying so.

While the pack is written, a progress window says what is being written (each piece's
template, the nesting, each document). **Cancel** stops the export at its next step; the
files already written stay in the folder, but without `cad/index.json` the pack is
incomplete: export it again.

When the pack is written, a message (and the status bar) says what it takes to print:

* the pages (or sheets of paper) of the templates in `print/`, how many pieces they hold
  and, for a scale model, how many pieces are split across several sheets;
* with nesting, the nested file and where it is: in the **pack folder**, next to `print/`,
  not inside it; how many pieces it holds on how many pages; which pieces could not be
  nested and why; and what printing takes with nesting against without, with the
  saving.

On the roll (full size) and on a scale model's *Maximum width only* paper, every page is
as long as it needs to be, so the message gives the **length** of roll or paper as well
as the pages, and the saving in length: four nested pages up to 5 m long are not four
sheets. For example, a 1:3 model on 1067 mm wide paper reads *With nesting: 4 pages,
19.4 m of paper in all, instead of 49 pages, 38.8 m - saves 19.4 m of paper (45 fewer
pages)*. On a fixed paper size (Letter, A4, custom width x height) every page is one
sheet, and the message counts sheets.

For example, a 1:3 model of a 2,600 m³ special shape on US Letter takes 410 sheets: 48 of
its 49 pieces are larger than a sheet and are split across several. Those cannot share a
sheet, so nesting saves nothing, and the message suggests a larger paper or a smaller
scale.

## Scale models on paper

Tick **Scale model** in the export dialog to print a 1:n model of the envelope (and its
special shapes and overlays) at home instead of the full-size pack. Every length is
divided by n, in the patterns **and in every document**, and every piece is printed
whole on **one sheet** of the paper you choose, turned and set portrait or landscape to
fit.

* **Scale**: 1 : n. **Fit to paper** sets n to the largest whole number at which every
  piece fits one sheet (for example 1:20 on Letter). The line under the settings says
  whether every piece fits; when some do not, it names them in red. Such pieces are
  still written, on a page enlarged to hold them and marked in red: choose a larger n,
  or split them across sheets (below).
* **Large pieces**: tick *Split pieces larger than the paper across several sheets* to
  print a larger model on the same paper (ADR-0073). Type the scale you want; the line
  under the settings lists the pieces that are split and into how many sheets. Each
  such piece is printed on sheets of your paper that overlap by 10 mm, turned to use the
  fewest. Every sheet has the piece's header, both calibration lines (check each one
  after printing) and, in its footer, which sheet it is (*sheet 2 of 6, row 1 from the
  bottom, column 2 from the left*); a small map in the top corner shows where it goes.
  Trim one sheet along the dashed join line, lay it on its neighbour with the crosses on
  top of each other and tape it, then cut the piece out.
* **Paper**: US Letter (8.5 x 11 in), US Legal, Tabloid (11 x 17 in), A4, A3,
  **Custom width x height** (type both under *Print size*), or **Maximum width only**
  (for a roll or a strip: type the width and the **longest page** under *Print size*,
  default 5000 mm, up to 100 000 mm; each page is that wide and as long as its piece,
  up to the longest page; a longer piece is printed on several pages along its length).
* **Margin**: the blank border your printer needs on every side (default 12.7 mm,
  0.5 in).
* **Seam allowance**: ticked (*Set at model size*, the default), every piece gets the
  allowance you type (default 5 mm), enough for glue or a seam; unticked, the design's
  allowance is scaled with the piece (an exact 1:n copy, often only a millimetre or two).
* **Model**: the model's volume, height and widest diameter at the scale set (the volume
  is the full-size volume / n³), updated as you change the scale.

**Nesting a scale model.** Tick *Nest pieces on shared sheets* as well to fit several
small pieces on each sheet of your paper: the pack also writes
`<name> model 1-n-nested-paper.pdf` (for example `generic-model-1-20-nested-paper.pdf`).
Print it **instead of** the `print/` folder, then print from `print/` only the pieces
the cover index lists as not nested (those too large to share a sheet).

* Every page is a sheet of your paper, set portrait or landscape (whichever needs fewer
  sheets). With *Maximum width only*, the page is that wide and no longer than the
  paper's longest page.
* Every piece, label and line stays inside your margin, and the pieces are at least
  10 mm apart.
* Each sheet has **one pair of calibration lines** for all its pieces: along the bottom,
  and up the left side. Measure both before you cut anything out: once the pieces are cut
  apart they have no calibration lines of their own.
* The footer names the sheet, the scale and the paper.

For example, a 2,000 m³ sample with two shapes at 1:20 on US Letter prints 10 small
pieces on 4 sheets instead of 10. Only pieces that fit on one sheet can be nested: a
piece split across several sheets (*Large pieces*) prints from `print/`, so at a large
scale on small paper nesting may save nothing (the message after the export says so).

The pack holds the same files as the full-size pack, named `<design> model 1-n` (for
example `generic-model-1-20-panel-A.pdf`), with every document you tick: the build-pack
index and build order, spec summary, layout and planning, sewing schedule, build log,
picture assembly instructions, appendage procedures, parachute and scoop sheets,
combined DXFs and 3D views, all at model size. Only the **lift charts** are left out.
The model's 3D views have every object and Shape of the application's 3D view, scaled:
the inflated preview and CalculiX shapes of the envelope and its special shapes, the
overlays and the rigging. Their analysis colours are left out, since loads and stresses
do not scale, and each inflated Shape's banner says it is the full-size run's shape.
Weights, loads, strengths, lift and factors of safety are printed **n/a (scale model)**:
they depend on the model's material and do not scale with the patterns. Every sheet says
`SCALE MODEL 1:n - not a full-size pattern`, and every page's footer gives the scale and
paper. **Print at 100 % (actual size)** and check the calibration lines with a ruler
before cutting. The settings are remembered for the next export.

A model shows the shape of the patterns as they will be sewn. It is not a structural
test: lift scales with n⁻³ and skin weight with n⁻², and stresses do not scale, so a
model says nothing about the full-size envelope's strength
([Scale models](../theory/scale-models.md)).

## What is in the pack

| File | Use it for |
|---|---|
| `<name>-00-BUILD-PACK-INDEX.pdf` | Start here (three A3 sheets): the key dimensions in metric and English, the features, the shop limits the pack is built to (bolt width, cutting table, largest piece), how to print; the index of every file (`REF` to read, `1:1` to print at actual size, `CAD`); and the build order, each step naming the sheet to work from |
| `<name>-spec-summary.pdf` | The design at a glance, metric and English: size, volume, mouth, parachute hole and overlap, line lengths, lift and lift margin, configuration, rigging factors of safety, and **every value tagged *assumed*** (check these against datasheets before building) |
| `<name>-lift-chart.pdf` / `.csv` | [Lift charts](lift-charts.md): the load the balloon floats at the top-temperature limit, the top temperature a load needs, and the ceiling, over ambient temperature and altitude; points above the limit are shaded and marked |
| `<name>-build-log.pdf` | Sign-off sheets for the floor: panel cutting, each special shape, the turning vents, and the parachute, rigging and final inspection |
| `print/` | **Everything to print, and nothing else**: every 1:1 template below. Send this folder to the printer (or the print shop) |
| `print/<name>-panel-A.pdf`, `print/<name>-panel-B.pdf`, … | Cutting and marking the envelope: one PDF per panel, the whole panel at 1:1 on one page, printed once. Where special shapes, feed holes or overlays sit on a row, their sewing lines, numbered marks and feed holes are drawn on that row's PDF, each labelled with its shape and gore (`EAR - GORE 3`): mark each only on the cut panel of the gore named |
| `print/<name>-panel-C-left-half.pdf`, `print/<name>-panel-C-right-half.pdf`, … | Rows cut as **half gores** (Shape mode, *Panels and print roll*): one PDF per half instead of the panel's; cut each once per gore and sew each pair together along the centre seam first (the sewing schedule lists these seams first) |
| `<name>-assembly-envelope.pdf`, `<name>-assembly-<shape>.pdf` | Building: picture instructions, step by step, for the base envelope and for each special shape |
| `<name>-<shape>-3d.html` | Each special shape in 3D, designed and inflated, with its simulation's metrics |
| `print/<name>-<shape>-G1.pdf`, … | Cutting each special shape: one PDF per distinct skin piece, the whole piece at 1:1. Identical pieces share one (below) |
| `print/<name>-parachute-panel.pdf`, `print/<name>-parachute-centre.pdf` | Cutting the parachute |
| `<name>-nested-roll.pdf` | Only with *Nest pieces on shared sheets*: the same 1:1 templates nested several to a roll-wide page, to print fewer sheets. Print it **instead of** the `print/` folder (it is kept out of that folder so the pieces are not printed twice) |
| `<name>-panels.dxf`, `<name>-panel-templates.dxf`, `<name>-appendage-patterns.dxf` (+ PNG previews) | CAD: the whole envelope developed with its features, the panels on a grid, and the appendage and parachute pieces, in mm |
| `cad/` | One DXF per piece (mm) and `index.json`, for CAD programs and the automatic checks |
| `<name>-layout-diagram.html` | The whole envelope as a gore x row grid in its fabric colours, with every feature located |
| `<name>-panel-map.html` / `.csv` | Which panel of which gore carries which feature |
| `<name>-colour-plan.pdf`, `<name>-colour-cloth.csv` | When you have [coloured the panels](panel-colours.md): every gore side by side in its panel colours and each special shape's pieces, then the cloth per colour (pieces, finished and cut area) for ordering fabric |
| `<name>-gore-layout.pdf` | Every gore drawn to scale with its features, then one page per gore |
| `<name>-panel-dimensions.html` / `.csv` | Finished and cut size of every panel, how it lies on the bolt and the table, the spare, and the fabric totals |
| `<name>-panel-loft.html` / `.csv` | Every panel's width at 0, 25, 50, 75 and 100 % of its height, for checking cut panels |
| `<name>-sewing-schedule.html` | Sewing: seam specifications, the tape schedule (with 10 % waste), the assembly sequence and every seam in order with both edge lengths and a box to tick |
| `<name>-<shape>.pdf`, `<name>-<shape>-build.pdf` | Each special shape: its specification, skin cut list, match marks and feed holes; and its **sewing guide** (below) |
| `<name>-turning-vents.pdf`, `<name>-vent-panels.pdf` | The turning vents (when there are any): placement, opening, thrust and torque, control lines; and the panels that carry them |
| `<name>-parachute.pdf`, `<name>-scoop.pdf` | Making the lines: parachute data and every rigging length; the scoop and the flying wires, each wire's length; factors of safety (**FAILS** when below the requirement) |
| `<name>-3d.html` | Looking at it: open it in any browser, offline |


**Black-and-white printing.** Every template reads without colour (ADR-0074): the cut
line is solid, the sew line dotted, each special shape or overlay marked on a panel has
its own dash pattern and match-mark symbol (cross, x, circle, square, triangle, diamond)
shown next to its label and in the legend, a feed hole's cut circle is solid and its
finished edge patterned, a trim line is heavy dash-dot, and dimension lines have end
ticks. Colours are kept as a second cue on a colour printer.

**Panel colours.** When the design has [panel colours](panel-colours.md), every envelope
panel PDF says under its header how many to cut in each colour and for which gores
(`colours: cut 3 in #c00000 (gores 1, 5, 9), 9 with no colour (gores 2, 3, …)`, with a
swatch per colour), and every special
shape's skin piece names its colour. The DXFs carry the same line under their header and
`cad/index.json` lists the colours of every sheet. The 3D view shows the colours.

**Long pieces.** A piece longer than the roll's longest page is printed on consecutive pages
of its PDF in `print/`, page 1 at the piece's foot. Each page says `<piece> - PAGE k OF n
ALONG THE PIECE` in its footer and has its own pair of calibration lines (across, above
the footer, and up the left margin): measure them on every page. Neighbouring pages
overlap by 10 mm, with a dashed join line and crosses across the overlap. Trim one page
on the dashed line, lay it on the next so the crosses match, and tape. Page breaks are
placed between labels, so no label is cut in half. On a scale model's *Maximum width
only* paper the pieces are split the same way at the paper's longest page (sheet k of
n).

**Nested roll sheets.** With *Nest pieces on shared sheets* ticked, print
`<name>-nested-roll.pdf` **instead of** the PDFs in `print/`. Every page is
exactly the width of your roll and up to its longest page (default 5 m); it holds several templates at 1:1,
each with its own header, marks, colours and UP / warp arrow, at least 10 mm apart.
Each page has **one pair of calibration lines** for all its pieces: along the bottom,
above the footer, and up the left side. Measure both before you cut anything out: once
the pieces are cut apart they have no calibration lines of their own. Tapered pieces are often laid head to tail (a half turn against their
neighbour) and any piece may be turned a quarter: lay each template on the cloth by its
own warp arrow, never by the page. Cut the paper templates apart on their cut lines. A
piece wider than the roll at any turn cannot share a sheet: print it from its own PDF.
The cover index says how many pieces were nested, on how many sheets, the roll they use
against one page each, and how many must be printed from their own PDF;
`cad/index.json` lists them by name under `nested.not_nested`.

**Identical pieces share a template.** Special-shape skin pieces that are the same shape
within 1 mm are printed once: a **mirrored appendage** is cut from its twin's templates
turned over, a shape repeated round the envelope from the first one's, and a symmetric
shape's left and right pieces from one template. The shared page's title says how many
pieces it cuts (`EAR-G2 (4 PIECES)`), its cut count is the total, and its notes list every
piece, marking each one to cut with the template **turned over (printed side down)**: a
mirror image. Every piece's match marks and sewing directions are on the page, at the
same places; where they differ the label gives each piece's in the order the notes state
(`3 / 6`). Mark a turned-over piece through the paper (pin holes or a tracing wheel).
Pieces in different fabrics or panel colours keep their own templates.

**Standardized panels.** With *Standardize panels in the build pack* ticked for a
special shape (Special shapes, *Placement & size*), its rim gores, which differ only
where the rim crosses them, are all cut from **one template**: the deepest gore's, cut
along all their outlines laid together, with the total cut count and, in its notes, which
pieces to cut with the template turned over. Each rim then has a small **rim page**,
`print/<name>-<shape>-G1A-rim-1.pdf`, `-rim-2.pdf`, …, *mark only*: the bottom of the
template with that piece's own rim to sew (dashed red), its trim line (solid red) and
its numbered match marks. Lay the rim page on the cut piece with its sides on the piece's
sides (turned over too for a piece cut turned over, as its notes say), mark the rim and
the marks, and trim along the solid red line. A mirror twin's gore shares the rim page
of its partner when the rim and the numbers are the same. For a pair of 10-gore
antennas (a shape and its mirror twin) this prints one 3 m template and ten rim pages (each about 0.2 x 0.46 m)
instead of ten 3 m templates.

**The sewing guide** (`<name>-<shape>-build.pdf`) of each special shape says which pattern
each piece is cut from and how every piece is sewn to its neighbours:

1. **Verified** line at the top: the steps below were followed virtually on the pieces'
   own edges and sew one skin whose only opening is the rim, every edge sewn once and every
   seam's two sides the same length. If it says **NOT VERIFIED**, it says what is wrong; do
   not sew from it.
2. **Prepare**: print and check, mark the envelope, feed holes.
3. **Cut table**: for every piece, the template it is cut from (a shared one, ADR-0066),
   whether the template is laid **as printed** or **turned over (printed side down)**, and
   its rim page if the shape is standardized. Lay the cloth outside face up: a template
   printed side up shows its piece as seen from outside.
4. **Seam map**: every piece drawn flat as printed, tier A at the bottom and the tip disc
   on the right, with a number on every edge. Two edges with the same number are sewn
   together; RIM edges are sewn to the envelope.
5. **Sew, step by step**: every seam in order, with a box to tick: *Sew the RIGHT edge of
   ear-G1A to the LEFT edge of ear-G2A, outsides together, from the rim ends up to the
   top*, both edge lengths beside it. The rings first (the last seam of each closes it),
   then tier on tier, then the tip disc (each piece's top between the disc's ticks for its
   seams), then the rim onto the footprint line.
6. **On the envelope**: tape the footprint, sew the rim, inspect.

The picture instructions (`<name>-assembly-<shape>.pdf`) give the same seam numbers in
each frame, and the pack's check repeats the verification from the pattern files.

**Before cutting**, print every 1:1 file at 100 % (never *fit to page*) and measure both
calibration lines on every page (across and along): each must measure what its label
says. Solid = cut, dotted = sew (finished), red = feature marks, blue = finished sizes.

**Labels.** Every label sits inside its piece where it can, clear of every line and of
every other label, and is at least 8 pt (about 3 mm) tall. A mark's number that had to
move away from its mark is joined to it by a thin line. When a piece is too small or too
oddly shaped for its text, the header, notes and title (and a calibration line or the
warp arrow if those don't fit either) are printed together in one small block that may
hang over the cut line. Its text has a white backing, and the cut and sew lines are drawn
through it, so cut straight on along the line. A red *CHECK THE DESIGN: match mark N
falls off this piece* means the design puts that mark outside the piece: check the shape
before cutting.

## The 3D view page

`<name>-3d.html` opens in a **realistic look**: the balloon in its fabric colours with
smooth shading, sky and ground, and a basket under the flying wires. It works like the
application's 3D view:

* **Shape** chooses what the balloon is drawn as: **Designed** (the shape as cut and
  sewn), **Inflated (preview)** or **Inflated (CalculiX)**, as far as the project has
  those runs. The page opens on the Shape the application's 3D view showed when you
  exported. An object a run did not solve (a special shape simulated only with the
  preview, say) is drawn as designed, and its row says so.
* **Objects** turns each part of the balloon on and off: the **envelope** (with its seams,
  panel details and gore numbers G1…), each **special shape** (or all of them with the
  *Special shapes* box), each **overlay**, the **rigging** and the **symmetry** axes. The
  inflated envelope and shapes carry their seams, as in the application.
* **Colour by** (for an inflated Shape) gives the application's fields: factor of safety
  (banded against the requirement, everything below it orange and labelled FAIL),
  resultants, wrinkling, displacement and **deviation from design** (drawn on the design
  surface, red outside and blue inside; the design is shown with the result for it).
* The **status banner** is the application's for the chosen Shape: a preview run says it
  is not verified with CalculiX, a stale run is grey and never coloured, an unconverged
  run says its values are not final.

Drag to rotate, shift-drag or right-drag to pan, use the wheel to zoom; **Front**,
**Side**, **Top** and **Isometric** set the view. The page needs WebGL (every current
browser has it) and nothing else: it can be sent by e-mail or opened from a USB stick.

Without a run (or with only the sheets exported from a script) the page offers
*Designed* only: the design, its special shapes and its rigging, with the banner *Design
only*. Each special shape also has its own page (`<name>-<shape>-3d.html`) with the
colour modes of its simulation. **Re-run the preview and the shape simulations before
exporting** when you have changed the design: stale results are drawn grey and never
coloured.

## Checking a pack

`scripts/check_build_pack.py` (run by `scripts/verify.py`) exports a sample pack with
every document and checks it; `envelopelab.export.qa.check_pack(folder)` checks any pack
from its files alone (calibration lines, units, page width, headers, sewn edge lengths,
the index, and the documents).
