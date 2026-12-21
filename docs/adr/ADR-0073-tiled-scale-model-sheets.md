# ADR-0073: Scale-model pieces split across sheets

- Status: Accepted; on paper with only a width, pieces are also split along their length, superseded in part by ADR-0087
- Date: 2026-11-29

## Context
A scale-model pack prints every piece whole on one sheet of paper (ADR-0062), so the
largest piece sets the scale: on Letter paper a 2000 m³ envelope prints at about 1:20.
Builders wanted a larger model on the same paper, taping sheets together. ADR-0038 keeps
every full-size piece whole on one page, which still holds for roll templates.

## Decision
* A scale model has a `tile` setting (dialog: *Split pieces larger than the paper across
  several sheets*, off by default). With it on, a piece larger than the printable area at
  the scale chosen is printed on several sheets of the paper instead of one enlarged page.
* The piece is turned and the sheets set portrait or landscape to take the fewest sheets
  (then the least area), over the same turns as the single-sheet fit. Sheets cover the
  piece's bounding box in rows and columns of printable areas overlapping by
  `TILE_OVERLAP` = 10 mm (assumed).
* Each sheet prints its window of the whole layout, clipped, with the full header,
  notes, legend and both calibration lines placed inside it, so every sheet can be
  checked on its own. Dashed join lines down the middle of each overlap, with crosses
  every 40 mm, are drawn in the layout's frame so they land on both sheets. The footer
  says which sheet it is (sheet k of n, row and column) and how to join them; a small map
  of the sheets in the top margin fills this one.
* Pack format 7: the index's `scale_model` has `tile` and `tile_overlap_mm`; a tiled
  page's record has `tile`, `tiles`, `tile_row` and `tile_column`, and its content a
  `%TILE k n row column` comment. The QA accepts a sheet on several pages only as numbered
  tiles 1 to n, each of the paper's size and naming its sheet.
* *Fit to paper* still finds the largest scale at which every piece fits whole; with
  tiling on, the builder types a larger scale and the dialog lists the pieces split and
  their sheet counts.

## Consequences
* A model can be printed at any scale on home paper; a piece's sheets must be trimmed and
  taped accurately, and the calibration line on each sheet checks its print scale.
* The piece's own title and dimension texts may fall across a join; the header on every
  sheet names the piece.
* Full-size roll templates are unchanged (one page per piece).
