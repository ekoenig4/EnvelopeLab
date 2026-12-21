# ADR-0082: Nested roll sheets alongside the per-piece templates

- Status: Accepted; the calibration lines on each nested piece are superseded by ADR-0086
- Date: 2026-12-19
- Amends: ADR-0038 (adds a file to the pack; one PDF per piece stays)

## Context
Every piece has its own one-page 1:1 PDF (ADR-0038), each page only as wide as its piece
(ADR-0042). A pack therefore prints as many sheets as it has pieces, and the roll beside
a narrow piece (a special shape's gore, a parachute panel, a tip disc) is wasted. Builders
asked for an option that nests patterns on the same roll so fewer sheets need printing.

## Decision
* Nesting is **optional and off by default** (`export_build_pack(..., nest=NestSettings())`,
  the export dialog's *Nest pieces on shared roll sheets*). With it on, the pack **also**
  writes `<slug>-nested-roll.pdf`; the per-piece templates are written as before, so the
  AGENTS.md §6.6 rule (every piece has its own 1:1 PDF) still holds and the builder prints
  whichever set they want.
* Every template page's piece is placed once on a nested sheet: pages exactly as wide as
  the roll and at most `max_length` long (default 5.0 m, under the 200 in page limit of
  PDF readers), pieces at least `gap` apart (default 10 mm, *assumed*). Each piece is
  drawn as on its own template: header, marks, colours, warp arrow and both calibration
  lines.
* Layout (`envelopelab.export.nesting`): a greedy skyline bottom-left fill over 5 mm
  columns, exact within a column and conservative across it, largest piece first,
  first sheet with room. Turns keep the grain square to the page (90°, 270°, 0°, 180°;
  a piece that fits only at a slant keeps that slant or a half turn from it); never
  mirrored. A piece's blue dimension lines that lie outside its cut outline are kept
  clear like the outline.
* A piece wider than the roll at any turn, or longer than a sheet, is **not nested** and
  is listed with the reason (index `nested.not_nested`, the cover index); it is printed
  from its own template.
* `index.json` gains an optional `nested` record (file, gap, length limit, pages with each
  placement's template, sheet, turn and origin, the pieces not nested, roll used nested
  and one page each). The pack format stays `envelopelab-build-pack/4`: the key is
  additive and older readers ignore it. The QA checks it when present: every template on
  exactly one sheet or listed as not nested, page width = roll, page length within the
  limit, calibration and colour lines per piece, and each piece's cut outline, read from
  its DXF and placed as recorded, on the sheet and at least the gap from every other.

## Consequences
* Fewer, longer sheets: on the generic test design's special-shape and parachute pieces,
  23 one-piece pages (42.5 m of roll) become 5 sheets (22.1 m). Envelope panels nearly as
  wide as the roll gain little (one 300 m³ test design: 10 pages, 16.2 m, become 4
  sheets, 15.5 m).
* The skyline keeps no holes under overhangs and the fill is greedy, so the layout is
  good, not optimal.
* An older QA (before this ADR) reports the nested file as present but not listed.
* Pattern geometry, DXFs, the per-piece templates and seam lengths are unchanged.
