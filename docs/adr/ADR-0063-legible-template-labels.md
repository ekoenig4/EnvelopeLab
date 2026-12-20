# ADR-0063: Legible template labels

- Status: Accepted
- Date: 2026-12-19
- Amends: ADR-0042 (page size), ADR-0062 (what a nested piece keeps clear)

## Context
Template text was drawn at fixed positions relative to the piece's bounding box. On a
tapered or small piece labels ran outside the cut outline, over other labels (a tip disc's
name over its own title, a match-mark number over a panel title) and over the blue
dimension lines; on a small piece the text shrank to about 3 pt. Outside the outline, a
label on a nested sheet can land on the neighbouring piece. Builders asked that the text
never overlap and stay legible.

## Decision
* Every label on a template is **placed, not positioned**
  (`envelopelab.export.page_layout.Placer`): it goes in a free place inside the piece's
  cut outline, clear of every drawn line (cut, sewn, feature, dimension, calibration and
  arrow lines) and every other label by `TEXT_CLEARANCE` (2 pt, *assumed*), more round a
  big block (`BLOCK_CLEARANCE`, 15 % of its height). Text is measured with the Helvetica
  AFM advance widths (`envelopelab.report.pdf.text_width`, *datasheet*).
* Order of placement: feature labels (match-mark numbers, overlay names, sewing notes,
  dimension values) near their feature, with a leader line when moved away from it; then
  the header, colour line and notes near the top; the title; both calibration lines and
  the warp arrow; then the legend and other optional text if there is room.
* No text is smaller than `MIN_TEXT_PT` = 8 pt (2.8 mm, *assumed*). A label that does not
  fit is wrapped, then made smaller down to 8 pt; an essential one that still does not fit
  (header, colour line, notes, title, calibration lines, warp arrow) goes into a **label
  band** under the piece, so the page is longer by that band. Optional text (legend) is
  left out rather than crowded in.
* The blue dimension lines are drawn inside the sewn outline (edge lines 40 mm in, the
  height line where it is inside at every height, else omitted), so a nested piece only
  keeps its outline and its label band clear of its neighbours.
* A match mark that lies off its piece is not drawn (it would be off the page); the page
  says in red `CHECK THE DESIGN: match mark N falls off this piece`.
* The page streams mark the band (`%LABELS x0 y0 x1 y1`, pt) and the bottom margin
  (`%FOOTER`). Template page records in `index.json` gain `origin_mm` (where the turned
  DXF cut outline lies on the page), so the QA can read every label's place from the files.
* The output QA checks every text item on every template and nested page: at least 8 pt,
  overlapping no other text, crossing no drawn line, and inside its piece's cut outline or
  its label band; footer text stays on the page.

## Consequences
* The text on a template moves; pattern geometry, DXFs, seam lengths and calibration
  values are unchanged. Pages of pieces too small for their text are longer by a label
  band; the pack format stays `envelopelab-build-pack/4` (the new keys and comments are
  additive).
* Placement is a greedy band scan, so labels sit in a good place, not the best one.
* A pack written before this ADR has no `origin_mm`; the QA skips its text checks.
