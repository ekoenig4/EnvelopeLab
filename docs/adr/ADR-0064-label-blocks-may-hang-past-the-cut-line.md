# ADR-0064: Label blocks may hang past the cut line

- Status: Accepted
- Date: 2026-12-20
- Supersedes: ADR-0063 in part (the label band under the piece)

## Context
ADR-0063 places every label inside the piece's cut outline and stacks what does not fit
in a band under the piece. The program has to lay out text on any shape a builder
designs: thin gores, discs, special-shape panels. On those the essentials (header,
notes, title, both calibration lines, warp arrow) often do not all fit, and then the
band split them. Part sat inside, part sat under the piece, and the band was a strip as
wide as the piece. Builders asked for one smallest box of text that may hang outside the
panel when it does not fit inside.

## Decision
* Placement inside the piece (ADR-0063) is tried first, unchanged. If any essential does
  not fit, that pass is undone. The calibration lines and the warp arrow are tried inside
  again first, then the feature labels (match-mark numbers, sewing notes, dimension
  values). Everything else essential goes in one **label block**:
  * the header, colour line and notes at 8 to 10 pt;
  * the title at 16 pt;
  * whichever calibration line or arrow still did not fit inside, beside each other;
  * any feature label that found no place.
* The block is the smallest box that holds them: text one line to a row, wrapped to a
  block width of 100, 150, 220 or 300 mm (no wider than the roll).
* The block is placed by `envelopelab.export.page_layout.straddle_spot` on a raster round
  the piece (about 400 cells across). A spot costs:
  * the block's area outside the cut outline;
  * plus its area outside the outline's bounding box again, as the page grows by that;
  * plus three times the feature lines it would cover.

  A spot that comes within the clearance of a placed label is not allowed. Ties go to the
  spot nearest the top of the piece. The width whose best spot costs least is used. A
  block that fits inside costs nothing, so it goes inside.
* The block may cross the cut and sewn lines. Every line of text in it has a white
  backing, and the cut and sewn outlines are drawn again over the block, so they run on
  unbroken through it.
* The page stream still marks the block `%LABELS x0 y0 x1 y1`. The output QA accepts text
  in the block that crosses a drawn line, but it must still be at least 8 pt and overlap
  no other text. Text outside the block is checked as before (ADR-0063).
* Nesting keeps the block clear of other pieces like the outline. The nesting skyline now
  measures a piece's outline columns from a frame that starts a whole number of columns
  left of the outline. Before, a block left of the outline slid the outline's profile
  sideways, so neighbours could be placed on the piece.

## Consequences
* On small and odd-shaped pieces the essentials stay together in one compact box, often
  partly on the piece, instead of a full-width strip under it. The page (and its nested
  footprint) grows only by the part that hangs out.
* A cut line may run through block text; the white backing keeps the text legible, and
  the line is drawn over the backing so it can be cut along.
* Pieces whose essentials fit inside are unchanged. Pattern geometry, DXFs, seam lengths
  and calibration values are unchanged.
