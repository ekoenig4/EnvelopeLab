# ADR-0066: Shared templates for identical special-shape pieces (pack format 6)

- Status: Accepted
- Date: 2026-11-28
- Supersedes: the "one PDF per piece" rule of ADR-0038 for special-shape skin pieces;
  amends AGENTS.md §6.6

## Context
ADR-0038 gave every piece its own 1:1 PDF. A design with special shapes then prints many
copies of the same pattern: a mirrored appendage (ADR-0043) has every piece the mirror
image of one of its twin's, a shape repeated round the envelope has identical pieces
(the envelope is a surface of revolution), and a shape's pieces either side of its own
plane of symmetry are mirror images. The builder asked for the identical patterns to be
printed once, mirrored appendages included, and chose a tolerance of 1 mm (the project's
geometry tolerance, AGENTS.md §6.4): measured, the mirror pairs agree within about
0.02 mm, while other gores of one shape differ by several mm along the rim because the
envelope curves differently under them.

## Decision
* **Pack format 6** (`envelopelab-build-pack/6`). Special-shape skin pieces whose
  finished and cut outlines agree within 1 mm (`SHARE_TOLERANCE`, symmetric Hausdorff
  distance) when moved, turned or turned over share one template, in the same fabric and
  panel colours (`envelopelab.export.build_pack.share_templates`, using
  `envelopelab.geometry.congruence.match_outline`). The template is the first piece's
  file; a piece that is the mirror image is cut with the template **turned over**
  (printed side down), which the page says for each such piece.
* The shared page (`shared_sheet`) gives the total cut count, lists every piece, and
  carries every piece's match marks, ticks and sewing directions moved onto the first
  piece's outline; those at the same place are one label, every piece's in a stated
  order (`3 / 6`) unless they all say the same. Among the motions that fit the outlines
  (a round tip disc fits at any turn) the one that lines up the pieces' marks and ticks
  is used.
* Every piece keeps its own DXF and index entry (seam pairs, headers, colours and the
  documents are unchanged); the entry names its `template`, and a shared piece
  `shares_template_of` and `turned_over`. The index records `share_tolerance_mm`.
* The QA re-measures every shared piece against its template piece from the two DXFs
  (sewn and cut outlines, turned over as recorded) and checks they are on the same
  template file. Envelope panels, parachute pieces and overlays are not changed: they
  already have one template per distinct piece.

## Consequences
* A mirrored appendage needs no templates of its own; a symmetric shape about half its
  gores'. The 6-gore ear of the tests and its mirror twin print 7 templates instead of 14.
* A template may cut pieces whose outlines differ by up to 1 mm. The QA's sewn-edge check
  still runs on each piece's own DXF.
* Sharing costs about a second per few dozen skin pieces at export (most pairs are
  rejected by their areas and diameters).
* Formats 1 to 5 are still read by the QA.
