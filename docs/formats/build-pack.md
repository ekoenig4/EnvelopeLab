# Build pack

A build pack is a directory written by `envelopelab.export.build_pack.export_build_pack`
(or `write_pack`). It holds everything needed to cut and mark the cloth at 1:1. From
format 3 (`envelopelab-build-pack/3`, ADR-0037) its top level is laid out as a shop
works, with every file named after the design (`<slug>` = the design name in lower
case, words joined by hyphens), and the machine-readable files are in `cad/`. From
format 5 (`envelopelab-build-pack/5`, ADR-0064) the printable templates are in their own
folder, `print/`, and nothing else is: the files to send for printing are that folder.
From format 6 (`envelopelab-build-pack/6`, ADR-0066) identical special-shape skin pieces
share one template, so fewer files are printed. From format 7 (`envelopelab-build-pack/7`,
ADR-0073) a scale-model piece larger than the paper may be split across several sheets.
From format 8 (`envelopelab-build-pack/8`, ADR-0074) each envelope row is printed once: the
special shapes' and overlays' markings of every gore are drawn on the row's template,
labelled with their shape and gore, and every template reads in black and white (each
marking in its own dash pattern and match-mark symbol, the legend by pattern).
From format 9 (`envelopelab-build-pack/9`, ADR-0087) the print roll, or a scale model's
paper with only a width, may have a **longest page** (`max_page_length_mm` in the index,
the limit used; null: none; a model's paper also records `paper_max_length_mm`): no page
on it is longer, and nested sheets are up to that long. A page longer than 200 in
(5.08 m) either way is written with a larger user unit (ADR-0088): `/UserUnit u` on the
page, its `MediaBox` the size in pt divided by `u`, its stream starting
`1/u 0 0 1/u 0 0 cm`, and the file `%PDF-1.6`; everything in the stream is in pt as on
any other page. A piece whose page would be is
printed on consecutive pages along its length (*Pieces split along their length*,
below).

**1:1 templates** (`envelopelab.export.templates`), in `print/` (format 3 and 4: at the
top level): **one PDF per piece, one page each** (ADR-0038), except that identical
special-shape skin pieces share one (format 6, below):

| File | Content |
|---|---|
| `print/<slug>-panel-<R>.pdf` | Envelope row `R`, clean, cut once per gore |
| `print/<slug>-parachute-panel.pdf`, `print/<slug>-parachute-centre.pdf` | The parachute radial panel and centre panel |
| `print/<slug>-<shape>-<piece>.pdf` | Every skin piece of every special shape (e.g. `print/<slug>-eye-G1.pdf`, `print/<slug>-horn-TIP.pdf`); a template shared by identical pieces is named after the first of them |
| `print/<slug>-<overlay>-overlay.pdf` | Every overlay (appliqué, ADR-0056), cut once; its outline is marked, labelled with its gore, on the template of every row it crosses (`<slug>-panel-<R>.pdf`) |

The page is the piece's cut outline plus 20 mm, so the **whole piece is on one page,
never split** (from format 9, unless it is longer than the longest page, below). From format 4 (ADR-0042) the page is in the print roll's frame: **the page
width runs across the roll** and is never wider than it, **the page height runs along
the roll** and may be any length, so every page prints at 100 % without being rotated.
The piece is turned on its page to fit: a quarter turn first (its height, the row height,
across the roll, as panels are cut across the bolt), then upright, then the narrowest
turn of a piece that fits no other way (rotating calipers over its convex hull). A piece
wider than the roll at any turn stays whole and the page says `LARGER THAN THE … MM ROLL
AT ANY TURN` in red. The bottom margin carries a double arrow across the page,
`ACROSS THE ROLL: <page width> mm of the <roll> mm roll - <turn>`. The UP / warp arrow
turns with the piece: lay the template on the cloth by its grain, not by the page. (Format
3 drew the piece upright when its height fitted the roll, so the page *height* went
across the roll.) A page shows the cut line (solid black), the sewn line (dotted grey),
feature marks (red), the finished widths and height (blue), the panel letter, cut count,
fabric and finished size, the warp (UP) arrow, a legend, the sheet header (as in the DXF)
and two calibration lines, across and along the page, inside the piece. Each page's
stream starts with `%PAGE <sheet> 1 1 <turn> <marking sheets>`; each calibration line is
preceded by `%CAL L T` (across) or `%CALV L T` (along), and its label (`must measure L mm
at 1:1, ticks every T mm`, `along: …`) is generated from the same values.
Every label is placed inside the cut outline, clear of the lines drawn and of every other
label, and no smaller than 8 pt (ADR-0083). When the essentials do not all fit, they go
in one label block, the smallest box that holds them, placed to hang past the cut line as
little as it can (ADR-0084). The block is marked `%LABELS x0 y0 x1 y1` (pt) in the stream;
its text has a white backing and the cut and sewn lines are drawn again over it. The
bottom margin starts with `%FOOTER`. A page record's `origin_mm` is where the DXF cut
outline, turned
`turn_deg`, lies on the page.

**Pieces split along their length** (format 9, ADR-0087): with a longest page set, a
piece whose page would be longer is printed on consecutive pages of its file, page 1 at
the piece's foot. Each page shows a window of the piece's drawing (clipped, `q ... re W
n ... Q` in the stream) above a band with the footer `<piece> - PAGE k OF n ALONG THE
PIECE (page 1 at its foot) - <how it lies on the roll> - pages overlap 10 mm: ...` and
one pair of calibration lines (as a nested sheet's, ADR-0086: across above the footer,
along up the left margin); the piece draws none of its own. Neighbouring windows overlap
by 10 mm, with a dashed join line and crosses every 40 mm down the middle of the overlap
on both pages; no label is cut by a page edge or lies in the overlap where that can be
avoided. Its record has `tile`, `tiles`, `tile_row` (= `tile`) and `tile_column` (1),
`origin_mm` for that page, and `along_roll_mm` no longer than `max_page_length_mm`; its
stream has `%TILE k n k 1`.

**Nested roll sheets** (optional, ADR-0082): with nesting on, the pack also has
`<slug>-nested-roll.pdf`, every template page's piece once more, several to a page. Each
page is **exactly as wide as the roll** and at most `max_length_mm` long (default
5000 mm), the pieces at least `gap_mm` apart (default 10 mm). Pieces are laid by a
skyline bottom-left fill (`envelopelab.export.nesting`), turned by 90°, 270°, 0° or 180°
(a piece that fits only at a slant: that slant or a half turn from it), never mirrored;
a tapered piece often lies a half turn against its neighbour. Each piece is drawn as on
its own template, but without calibration lines: the page has one pair for all its
pieces (ADR-0086). A piece wider than the roll at any turn, or longer than a sheet, is
not nested and is printed from its own template only. The page stream carries `%NEST
<k> <n> <pieces>` and, before each piece, `%PLACE <template> <sheet> <turn> <marking
sheets>`. After the page's `%FOOTER` come the footer `NESTED SHEET k OF n - … print at
100 %` over the arrow across the roll and the page's one pair of calibration lines:
`%CAL` (across, with its label) in a band above the footer, and `%CALV` (along, rising
from the band's left end, 20 mm in from the edge; its label `along: must measure … (the
line up the left side)` is in the band). Nesting keeps the band and the line's strip
clear of pieces, and a page is at least as long as that line.

**Nested sheets of paper** (a scale model with nesting on, ADR-0085): the pack has
`<slug>-nested-paper.pdf` instead, the model's templates nested on sheets of its paper.
A fixed paper size gives pages exactly that size, portrait or landscape (whichever leaves
fewer pieces out, then needs fewer sheets); a print size with only a width gives pages
exactly that wide and at most `max_length_mm` long. Every piece and label block lies
inside the model's margin (`margin_mm`). As on the roll, the pieces have no calibration
lines of their own and the page has one pair after its `%FOOTER` (`%CAL`, `%CALV`), with
the footer `NESTED SHEET k OF n - … - SCALE MODEL 1:n - <paper> - print at 100 %` (no
arrow) at the bottom of the band.

**Shared templates (format 6, ADR-0066).** Special-shape skin pieces whose finished and
cut outlines agree within 1 mm (`share_tolerance_mm`) when moved, turned or turned over
are cut from one template: a mirrored appendage's pieces and its twin's (each the mirror
image of one of the other's, cut with the template turned over), a shape repeated round
the envelope, and the pieces either side of a shape's own plane of symmetry. Only pieces
in the same fabric and panel colours share. The template is the first piece's file (in
the order of the shapes and their pieces); its page title adds `(<n> PIECES)`, its cut
count is the total, its notes list every piece it cuts (`ONE TEMPLATE FOR 4 IDENTICAL
PIECES (within 1 mm): cut ear-G2, ear-G6 (TURN THE TEMPLATE OVER, printed side down),
…`) and the order in which its labels read, and every piece's match marks, ticks and
sewing directions are moved onto its outline: those at the same place are one, labelled
with every piece's in that order (`3 / 6`) unless they all say the same. The page record
lists the other pieces under `markings` (`%PAGE <first> 1 1 <turn> <others>`). Each piece
keeps its own DXF and index entry, so the seam pairs and the documents still name every
piece.

**Standardized panels (format 6, ADR-0067).** For a special shape with `standardize` set
(project format 12) the rim pieces whose top and sides lie along a deeper piece's within
1 mm (unturned, or turned over with the sides swapped) are cut from that piece's
template, whose cut line is the union of all their cut outlines laid on it. Each such
piece's index entry has `trim_to_own_rim: true` with `shares_template_of` and
`turned_over`. Every piece of the group (the deepest included) has a `rim_page`: a *mark
only* template `print/<slug>-<first>-rim-<k>.pdf` (template kind `rim`) showing the
bottom of the template (cut at 0.1 m above the highest rim), that piece's finished rim
(dashed red), its trim line (solid red, its cut outline along the rim) and its numbered
match marks; pieces whose rim lines agree within 1 mm and whose marks are the same
numbers at the same places share one. Its page record lists those pieces under
`markings`.

**`cad/`**:

| File | Content |
|---|---|
| `cad/envelope-row-<R>.dxf` | Envelope row panel `R`, cut once per gore |
| `cad/parachute-panel.dxf` | Parachute radial panel, cut once per radial panel; bottom = the parachute edge |
| `cad/parachute-centre.dxf` | Parachute centre panel (a circle), cut once; only when the parachute has one |
| `cad/<shape>-G<k>.dxf`, `cad/<shape>-P<k>.dxf` | Skin gore or panel `k` of a special shape; with horizontal splits each tier's piece has its letter, `A` at the rim (`cad/<shape>-G<k>A.dxf`, `-G<k>B.dxf`, …) and an upper tier's piece has a `bottom` edge, paired with the `top` of the piece below it in `seam_pairs` |
| `cad/<shape>-TIP.dxf` | Flat tip disc of a tube or revolved shape |
| `cad/<shape>-mark-G<g>-<R>.dxf` | Marking sheet: envelope panel (gore `g`, row `R`) with the shape's footprint line, match marks and feed hole |
| `cad/<overlay>-overlay.dxf` | Overlay piece (kind `overlay`, cut 1): the finished outline (`SEW`, edge `outline`), the hem turned under (`CUT`) and a numbered match mark at every seam it crosses |
| `cad/<overlay>-mark-G<g>-<R>.dxf` | Marking sheet of an overlay: the panel with the part of the overlay's outline on it (`ATTACH`) and the same numbered marks; seam pair: the piece's `outline` against every `attach<k>` line, with the planned ease |
| `cad/index.json` | The index (below); it lists every other file of the pack |

Formats 1 and 2 had the DXFs and `index.json` at the top and `pattern.pdf` (every sheet
on pages exactly as wide as the roll) instead of the templates; the QA still reads them.

A pack can also hold **documents** (since format 2), chosen when it is exported
(**File ▸ Export build pack…**, or `PackExtras` in
`envelopelab.export.build_pack.export_build_pack`); a pack with none has empty
`documents` and `provenance` keys.

| File | Content |
|---|---|
| `<slug>-00-BUILD-PACK-INDEX.pdf` | A3 landscape, three sheets (`envelopelab.export.shop`): the key dimensions in metric and English, the features (special shapes with their gores, rows, pieces and feed holes; turning vents; scoop; parachute; red line; flying wires), the shop limits (bolt width, cutting table, largest cut piece, with a warning when a piece exceeds them), the printing rules; the index of every file, grouped (START HERE, LAYOUT & PLANNING, PANEL TEMPLATES, APPENDAGES, TOP & BOTTOM / CAD) and tagged `REF`, `1:1` or `CAD`; the build order, each step naming its sheet; the airworthiness note and the provenance |
| `<slug>-3d.html` | The 3D view (below), one self-contained page |
| `<slug>-<shape>-3d.html` | Per special shape: the shape as designed and, when simulated, as inflated with every metric (factor of safety, deviation, resultants, wrinkling, displacement) and that simulation's banner; "Not simulated" otherwise |
| `<slug>-assembly-envelope.pdf`, `<slug>-assembly-<shape>.pdf` | Picture assembly instructions (`envelopelab.export.assembly`), A3, numbered frames drawn from the pieces: parts and counts, marking, one gore bottom-up, joining gores, mouth and crown, parachute, where each shape goes, rigging, inspection; per shape: parts, marking, side seams, tip, feed holes, rim to the marked line with the numbered marks, finished |
| `<slug>-spec-summary.pdf` | A4 landscape: key measurements in metric and English (volume, height, width, gore length, mouth, parachute hole and overlap, parachute, lines, red line, gross lift, lift margin), the configuration, the rigging factors of safety, the safety notice and every value tagged `assumed` |
| `<slug>-lift-chart.pdf` | A4 landscape, three pages (`envelopelab.export.lift_chart`): maximum load at the top-temperature limit vs ambient temperature per pressure altitude, with the inputs and their source tags and the safety notice; top temperature needed vs load per altitude and ambient temperature, the region above the limit shaded and the design payload marked; equilibrium altitude vs load per ISA deviation |
| `<slug>-lift-chart.csv` | Every equilibrium point: `solved_for, altitude_m, isa_offset_K, ambient_C, top_C, mean_C, load_kg, gross_lift_N, status` (`ok`, `above_limit`, `no_equilibrium`, `beyond_range`; blank where undefined) |
| `<slug>-build-log.pdf` | A3 landscape sign-off sheets (item, spec, done by, date, checked): panel cutting, one per special shape, the turning vents, parachute / rigging / final |
| `<slug>-layout-diagram.html` | The gore x row grid (face = gore 1), every cell in its fabric zone's colour, every feature located (special shapes, feed holes, turning vents, scoop), with a key (`envelopelab.export.planning`) |
| `<slug>-panel-map.html`, `.csv` | The same grid as a table: what each panel of each gore carries (`EYE`, `EYE HOLE`, `VENT`, `SCOOP`, …), else its zone in capitals; CSV header `row\gore,1,2,…`, top row first |
| `<slug>-gore-layout.pdf` | A3: every gore developed (rows stacked, finished outlines) side by side with the footprint lines and feed holes in red and the vents in orange, then one page per gore with each row's bottom width; scale drawings only |
| `<slug>-panel-dimensions.html`, `.csv` | Every panel, top row first: `panel, width_bottom_mm, width_top_mm, height_mm, cut_width_bottom_mm, cut_width_top_mm, cut_height_mm, across_bolt_mm, along_table_mm, bolt_spare_mm, table_spare_mm, cut, fabric` (the shorter cut side lies across the bolt; a negative spare means the piece does not fit); the HTML adds the fabric totals |
| `<slug>-panel-loft.html`, `.csv` | `panel, width@0%_mm … width@100%_mm`: finished width at 0, 25, 50, 75 and 100 % of the height |
| `<slug>-sewing-schedule.html` | Seam specifications (seam, type, allowance, stitch), the webbing / tape schedule (length with 10 % waste, per gore, shape rims and feed holes), the assembly sequence (the build order) and every sewn seam pair in order with both edge lengths, ease and a check box |
| `<slug>-<shape>.pdf` | Per special shape (`envelopelab.export.appendages`): kind, placement, envelope panels, rim length, the skin cut list (piece, cut, finished size, surface area, sheet), every match mark (number, skin piece, envelope gore and row, position on the panel), the feed holes and the shape's design checks (`FAILS` / `WARNING`) |
| `<slug>-<shape>-build.pdf` | Per special shape: the sewing guide (ADR-0068): the verification result, preparation (print and check, mark the envelope, feed holes), the cut table (each piece's template, as printed or turned over, rim page), the seam map (every piece flat with every edge numbered by its seam), every seam in order naming both edges and the end to start from with both lengths, then the footprint tape, the rim and the inspection, with blank notes lines |
| `<slug>-turning-vents.pdf`, `<slug>-vent-panels.pdf` | When the design has turning vents: each vent's seam, gores, rows, direction, opening, slot, open area, thrust and torque, air and heat loss, control line, the net torque and side force; and every panel that carries a vent |
| `<slug>-parachute.pdf` | Parachute hole, seal overlap, diameter, panels, fabric, crown pressure, line lengths (metric and English), red-line pull, red line, and the lines-and-rings table with factors of safety |
| `<slug>-scoop.pdf` | The scoop, the flying wires (each wire's length and limit tension), the wires and crow's-foot legs with factors of safety |
| `<slug>-panels.dxf` (+ `<slug>-panels-dxf-preview.png`) | The full 2D development in mm (`envelopelab.export.cad`): every gore with its rows stacked as sewn (`CUT`, `SEW`), the special shapes' footprint lines and feed holes on the gores that carry them (`FEATURE`), gore numbers and row letters (`LABEL`) |
| `<slug>-panel-templates.dxf` (+ `-preview.png`) | One of each envelope panel on a grid, `CUT` and `SEW`, labelled with its letter and cut count |
| `<slug>-appendage-patterns.dxf` (+ `-preview.png`) | Every special-shape skin piece and the parachute panels on a grid, with their match marks (`MARKS`) |

CSV files with more than one table separate them by a blank line and a `# title` row.
PDF documents are A4 portrait, Helvetica (Latin-1 text: `>=` for ≥, `!` for ▲).

### <slug>-3d.html

One HTML page with its own small WebGL renderer: no library, no network, nothing fetched
(the QA checks it). The scene is embedded as JSON in
`<script id="scene" type="application/json">` (format `envelopelab-viewer/2`, ADR-0064;
`/1` had no objects or states):

| Key | Content |
|---|---|
| `meshes[]` | `key`, `name`, `group` (Design, Result, Rigging), `role` (`design`, `result`, `other`), `object` (`envelope`, `shape:<name>`, `overlay:<name>`, `rigging`), `state` (`design`, `envelopelab-preview`, `calculix`; `null`: every state), `smooth` (smooth shading; false for the basket), `note` (e.g. `preview`, `stale: …`, `NOT CONVERGED: …`), `visible`, `color` (RGB), `triangles` (count), `positions` (base64 little-endian float32, m, 3 vertices per triangle), optional `base` (uint8 RGB per vertex: the fabric colours), `colorings` |
| `meshes[].colorings` | Per field key (`fos_warp`, `deviation`, …; on a designed part, `<field>@<state>`: that state's field drawn on the design): `rgb` (uint8 RGB per vertex) and `legend` (`title`, `entries`: colour and label, lowest first) |
| `lines[]` | `key`, `name`, `group`, `role`, `object`, `state`, `visible`, `color`, `vertices`, `positions` (segment end points, float32, m) |
| `objects[]` | The *Objects* list: `key` (as `object`), `label`, `group` (`Special shapes`, `Overlays`, or "" for a row of its own); envelope first |
| `states` | The *Shape* choices there are, `[key, label]` in the order Designed, Inflated (preview), Inflated (CalculiX) |
| `state` | The Shape the page opens on: the one the application's 3D view showed, else the first of CalculiX, preview, design that the scene has |
| `statuses` | The banner of each state (as `status`) |
| `labels[]` | `text` (gore numbers `G1`…) and `at` (m) |
| `colorings` | Field key to its title (the *Colour by* list) |
| `initial` | Colouring shown first ("" for layer colours) |
| `status` | `kind` (`ok`, `info`, `stale`, `fail`, `error`), `symbol`, `title`, `message`: the banner when `statuses` has none for the chosen state |

Each ticked object is drawn as the chosen Shape: its parts of that state (and the parts of
every state), else, when that run did not solve it, its designed parts (its row says
so); with the deviation chosen, its designed parts too. This is the application's 3D
view's rule.

The page opens in the **realistic look**: every part in its fabric colours (the
inflated envelope coloured by its zones' fabrics), smooth shading under a sun, sky and
ground light with a soft highlight, a sky-and-ground background, and a basket box under
the burner frame when the design has flying wires (display only, 1.3 x 1.3 x 1.1 m,
assumed). The analysis colourings (factor of safety, deviation, resultants, …) are in the
*Colour by* list. Every colour is computed by EnvelopeLab and stored; the page only draws. A stale or
unconverged result has no colourings and its `note` says why.

## DXF sheets

Units are millimetres (`$INSUNITS` = 4, `$MEASUREMENT` = 1). Pattern coordinates: `x`
across the piece, `y` up the piece (up the tape for envelope panels, from the rim
towards the tip for skin pieces).

| Layer | Content |
|---|---|
| `CUT` | Cut outline, with the seam allowance |
| `SEW` | Finished (sewn-line) outline |
| `EDGE_<NAME>` | Each finished edge on its own: `RIM`, `LEFT`, `RIGHT`, `TOP` (skin), `LEFT`, `RIGHT`, `BOTTOM`, `TOP` (envelope and parachute radial panels), `RIM` (parachute centre panel) |
| `MARKS` | Match marks (crosses) and their numbers; on a marking sheet each number names the skin piece that carries it, e.g. `55 (P15)` |
| `ATTACH` | Footprint line of a shape (marking sheets); in seam pairs the k-th line of a sheet is edge `attach<k>` |
| `ATTACH_SIDE` | Short ticks every 150 mm on the side of the footprint line the shape covers |
| `HOLE` | Feed hole, finished size (marking sheets) |
| `HOLE_CUT` | Feed hole as cut: the finished radius less the hem, by default a double fold over the design's hole tape (twice its width) |
| `NOTES` | Sewing directions placed on the piece: the feed-hole sizes and hem; on a skin piece what each edge is sewn to (`RIM: sew to the envelope, marks a-b`, `sew to P4 (its left side)`, `TOP: sew to the tip disc`, `APEX of …`) |
| `GRAIN` | Warp direction arrow |
| `LABEL` | Header: `piece \| kind \| cut N \| fabric F \| finished W x H mm` (the first `LABEL` text, which the QA reads), then, when the design has panel colours (ADR-0055), the colour line generated from the sheet's colours (`colours: cut 3 in #c00000 (gores 1, 5, 9), 9 with no colour (gores …)` on an envelope row; `colour #7030a0` or `colour: none chosen` on a skin piece; the second `LABEL` text, checked by the QA), then notes: on a marking sheet how to sew the shape there, or that the panel lies under it; on a skin piece where its rim marks lie on the envelope; on an envelope row which gores of that row carry a shape's marking sheet or feed hole |
| `CAL` | Calibration line with ticks and its label `must measure L mm at 1:1, ticks every T mm` |

The header and the calibration label are generated from the values that draw the
geometry. The PDF draws the same content and puts a calibration line at the left of
every page, preceded by a `%CAL L T` comment in the page's content stream.

## index.json

```json
{
  "format": "envelopelab-build-pack/6",
  "title": "design name",
  "units": "mm",
  "roll_width_mm": 1524.0,
  "max_page_length_mm": null,
  "provenance": {"app_version": "0.1.0", "git_commit": "2753321…", "design_hash": "…",
                 "created": "2026-11-03T20:56:43+00:00", "project": "balloon.elproj"},
  "templates": [
    {"file": "print/sample-panel-A.pdf", "description": "panel A, cut 20",
     "pages": [{"sheet": "envelope-row-A", "band": 1, "bands": 1, "turn_deg": 90.0,
                "across_roll_mm": 1440.2, "along_roll_mm": 2693.7,
                "origin_mm": [20.0, 20.0], "markings": []}, "…"]}
  ],
  "nested": {"file": "sample-nested-roll.pdf", "gap_mm": 10.0, "max_length_mm": 5000.0,
             "pages": [{"across_roll_mm": 1524.0, "along_roll_mm": 4836.8,
                        "placements": [{"template": "sample-eye-G4.pdf",
                                        "sheet": "eye-G4", "turn_deg": 0.0,
                                        "origin_mm": [20.0, 20.0], "markings": []}, "…"]}],
             "not_nested": [{"template": "sample-panel-A.pdf",
                             "reason": "wider than the 1524 mm roll at any turn"}],
             "margin_mm": 20.0,
             "nested_along_mm": 22099.5, "templates_along_mm": 42490.5},
  "documents": [
    {"file": "sample-00-BUILD-PACK-INDEX.pdf", "kind": "index", "description": "…"},
    {"file": "sample-3d.html", "kind": "viewer", "description": "interactive 3D model …"}
  ],
  "sheets": [
    {"file": "cad/ear-G1.dxf", "piece": "ear-G1", "kind": "skin piece", "cut_count": 1,
     "fabric": "ripstop red", "finished_width_mm": 392.1, "finished_height_mm": 1855.0,
     "template": "print/sample-ear-G1.pdf",
     "colours": [{"colour": "#7030a0", "count": 1, "numbers": [1]}]},
    {"file": "cad/ear mirror-G1.dxf", "piece": "ear mirror-G1", "kind": "skin piece",
     "cut_count": 1, "fabric": "ripstop red", "finished_width_mm": 392.1,
     "finished_height_mm": 1855.0, "template": "print/sample-ear-G1.pdf",
     "shares_template_of": "cad/ear-G1.dxf", "turned_over": true,
     "colours": [{"colour": "#7030a0", "count": 1, "numbers": [1]}]},
    {"file": "cad/envelope-row-A.dxf", "piece": "row A", "kind": "envelope panel",
     "cut_count": 12, "fabric": "ripstop", "finished_width_mm": 1440.2,
     "finished_height_mm": 2693.7, "template": "print/sample-panel-A.pdf",
     "colours": [{"colour": "#c00000", "count": 3, "numbers": [1, 5, 9]},
                 {"colour": null, "count": 9, "numbers": [2, 3, 4, 6, 7, 8, 10, 11, 12]}]}
  ],
  "shape_groups": {"Head": ["face", "ear", "ear mirror"]},
  "share_tolerance_mm": 1.0,
  "scale_model": null,
  "seam_pairs": [
    {"a": [{"file": "cad/ear-G1.dxf", "edge": "right"}],
     "b": [{"file": "cad/ear-G2.dxf", "edge": "left"}],
     "tolerance_mm": 3.0, "ease_mm": 0.0},
    {"a": [{"file": "cad/ear-G1.dxf", "edge": "rim"}, "…"],
     "b": [{"file": "cad/ear-mark-G3-D.dxf", "edge": "attach1"}],
     "tolerance_mm": 3.0, "ease_mm": -5.677}
  ]
}
```

`colours` (only when the design has panel colours, ADR-0055) lists the pieces a sheet
cuts in each colour: `colour` (`#rrggbb`, or `null` for no colour chosen), `count` and
`numbers`, the gores (envelope rows; both halves of a half-gore row alike) or the piece
number round the shape (skin pieces; a tip or cap is piece 1). Each half of a half-gore
row lists its own half's colours (the half's own colour, else the panel's). Marking and parachute
sheets have none. The planning documents then add
`<slug>-colour-plan.pdf` (the gores and the shapes' pieces in their colours, and the
cloth per colour) and `<slug>-colour-cloth.csv` (`colour`, `pieces`, `finished_area_m2`,
`cut_area_m2`; `no colour chosen` last, the parachute included, so the totals equal the
fabric totals).

`nested` is present only when the pack was exported with nesting (ADR-0082). A
placement puts the piece's DXF outline (its own frame, mm) on the sheet: turned
`turn_deg` counter-clockwise about its origin, then moved by `origin_mm` (sheet origin
at its lower-left corner, x across the roll, y along it). A marking page's placement also
records its `gore`. `not_nested` lists the templates printed from their own page only,
with why; `file` is `null` when nothing could be nested. `margin_mm` is the blank border
round every nested sheet. `nested_along_mm` is the roll the
nested sheets use and `templates_along_mm` the roll the same pieces use one page each.
A scale model's `nested` (ADR-0085) has `paper` (the paper's name) and `template_pages`
(the model's template pages the nested pieces would take one sheet each) instead of the
two lengths, and its pages `page_width_mm` and `page_height_mm` instead of
`across_roll_mm` and `along_roll_mm`.

`scale_model` is `null` for a full-size pack. A **scale-model pack** (ADR-0062,
ADR-0063, `envelopelab.export.scale_model`) is made from the design, row annotations,
special shapes and overlays with every length divided by n, and records:

```json
"scale_model": {"scale": "1:20", "denominator": 20.0, "factor": 0.05,
                "paper": "US Letter (8.5 x 11 in)", "paper_width_mm": 215.9,
                "paper_height_mm": 279.4, "margin_mm": 12.7, "seam_allowance_mm": 5.0,
                "paper_max_length_mm": null,
                "tile": false, "tile_overlap_mm": 10.0}
```

(`seam_allowance_mm` `null`: the design's allowance scaled with the piece;
`paper_height_mm` `null`: a print size limited only in width, `paper` e.g. `max width
300 mm, any length`). Its title is `<design> model 1-<n>`. It may hold every document
but the lift charts, all at model size; values that do not scale geometrically
(weights, loads, strengths, factors of safety, lift) are printed `n/a (scale model)`,
the documents' bolt and table are the paper's printable area, and the 3D views carry a
*Scale model 1:n* banner and no solver result. Each template page is one sheet of the
paper, portrait or landscape, with the piece centred (a width-only size: exactly that
wide, as long as the piece and at least 180 mm); its page record has `page_width_mm`,
`page_height_mm` and `fits_paper` instead of `across_roll_mm` and `along_roll_mm`.
Every sheet's first note is `SCALE MODEL 1:n - not a full-size pattern` and the page
footer `SCALE MODEL 1:n - <paper> - <turn> - print at 100 %`. A piece larger than the
printable area is drawn whole on a page grown to hold it, with `LARGER THAN THE <PAPER>
PRINTABLE AREA AT 1:n` in red (`fits_paper` false), unless `tile` (format 7) is true:
then it is printed on several sheets of the paper, each a page of its own in the same file
with the record's `tile` (1 to `tiles`, row by row from the bottom left), `tiles`,
`tile_row` and `tile_column`, a `%TILE k n row column` comment, its own calibration lines,
and the footer `SCALE MODEL 1:n - <paper> - SHEET k OF n ...`; neighbouring sheets overlap
by `tile_overlap_mm`, with a dashed join line and crosses down the middle of each overlap.
On a width-only size with a longest page (format 9, ADR-0087) a piece longer than it is
split along its length in the same way, also with `tile` false (then in one column), and
never landscape; the last row of sheets is only as long as what is left of the piece.

`template` (format 6) is the template file a sheet is cut or marked from (the first page
that draws it); `rim_page` and `trim_to_own_rim` are those of a standardized piece
(above). A skin piece cut from another identical piece's template also has
`shares_template_of` (that piece's DXF) and `turned_over` (true: a mirror image, cut with
the template turned over); `share_tolerance_mm` is the largest difference allowed
between the pieces' outlines.

`sewing` (format 6, ADR-0068) holds every special shape's sewing steps by shape name:
`footprint_mm` and `rim_ease_mm`, and `steps`, each with `step`, `stage` (`ring A`, `A to
B`, `tip`, `rim`), `a` and `b` (each a list of `{piece, edge, start}`: the piece's sheet,
its edge name - `rim`, `bottom`, `right`, `top`, `left`, or `t1`... of a tip disc split at
its ticks, written as `EDGE_T1`... in its DXF - and the end it starts from: `bottom`,
`top`, `left`, `right` or `tick k`; `b` is empty for the rim) and `text`.

`shape_groups` lists the special shapes of every group (one object made of several
shapes, ADR-0041) by name; it is empty when no shape is grouped, and each grouped shape's
skin sheets name the object.

`kind` is `envelope panel`, `parachute panel`, `skin piece`, `overlay` or `marking` (cut
count 0). A
seam pair lists the finished edges sewn together, with lengths summed on each side (all
of a tube's panel tops against its tip disc, or the `top` of the parachute radial panel
once per radial panel against the centre panel's `rim`, for example). `ease_mm` is the planned length of side `a`
minus side `b`: 0 for edges cut to the same length, and for a shape's rim against the
footprint lines on its marking sheets the attachment ease worked in between match
marks (checked per mark interval when the shape is designed).

## Output QA

`envelopelab.export.qa.check_pack` checks a pack from its files alone (AGENTS.md §6.6):
the index and the directory list the same files; every DXF is in mm; every calibration
line, in every DXF and on every template page (across and along), measures what its
label says; formats 5 and 6: every template is in `print/` and `print/` holds nothing
else; format 6: every special shape's sewing steps, followed on the pieces' edges read
from their DXFs, sew one connected, manifold, consistently oriented skin whose only
opening is the rim (Euler characteristic 1), every edge sewn once and every seam's sides
within 3 mm (`envelopelab.export.sewing.verify_sewing`); a skin piece cut from another piece's template is that piece moved and
turned (turned over when `turned_over`) within `share_tolerance_mm`, measured from both
DXFs' sewn and cut outlines, and is on the same template file;
every piece is on one page of its own file (format 6: or of the identical piece whose
template it shares), never split (format 9: unless longer than the longest page, then
on pages 1 to n, each no longer and with its own calibration lines), listed with its
sheet, no wider than the roll across it (format 4: the page width; format 3: one side)
or with the red larger-than-the-roll note
(formats 1 and 2: every `pattern.pdf` page is as wide as the roll; a scale-model pack:
every page is one sheet of its paper, either way up (a width-only size: that wide), or
carries the red larger-than-the-paper note, and states the scale); every sheet is drawn
exactly once (a marking sheet over its row's panel); every header matches the index and the drawn `SEW` outline; a sheet's colours account
for every piece it cuts (counts add up to the cut count, each gore or piece once) and its
DXF label and every template page of it (`%COLOURS <line>` in the page stream) print the
colour line generated from the index; every
document opens (PDFs have pages, HTML pages load nothing from outside themselves, combined
DXFs are in mm, previews are PNG images), the
panel dimensions list every envelope panel with the index's cut count and fabric, and the
3D view loads nothing from outside the page and holds a scene
with a surface and a status banner; and
every sewn edge pair differs by its planned ease within its tolerance. With `nested`: every
template is on exactly one nested sheet or listed as not nested; every nested page is
as wide as the roll and within its length limit; every nested page carries one measured
calibration line each way and no piece on it has its own (ADR-0086); each piece carries
its colour line; and each piece's cut outline, read from its DXF and placed as recorded,
lies on the sheet at least `gap_mm` (less 0.5 mm) from every other. A nested sheet of
paper is instead the paper, portrait or landscape (a width-only size: that wide, within
the limit), states the scale, and keeps every piece and label block inside `margin_mm`.
On every template page with `origin_mm` and every nested page, every text item is at
least 8 pt and overlaps no other text. It either lies inside its piece's cut outline and
crosses no drawn line, or lies in its piece's `%LABELS` block, where the cut and sewn
lines may run through it (footer text: on the page, crossing no line).
`scripts/check_build_pack.py` exports a generic sample pack and checks it;
`scripts/verify.py` runs it.
