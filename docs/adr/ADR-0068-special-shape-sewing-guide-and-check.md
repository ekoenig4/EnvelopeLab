# ADR-0068: Special-shape sewing guide, and a check that it closes the skin

- Status: Accepted
- Date: 2026-11-29

## Context
A special shape's build procedure said only "sew the skin pieces side by side into
rings, then ... the tip", and the picture instructions showed pieces with arrows. Neither
said which pattern each piece is cut from (with shared and standardized templates,
ADR-0066/0067, that is no longer one file per piece), which edge of which piece is sewn to
which edge of which other piece, which face is outside, or where each seam starts. The
builder asked for clear instructions and for a way to check that following them gives the
sewn shape. The project already had a virtual-sewing pipeline (`envelopelab.assembly`,
ADR-0003) that sews flat pieces by a seam list and validates the result, used only for the
envelope.

## Decision
* `envelopelab.export.sewing.sewing_plan` lists every skin seam in order from the placed
  shape: each tier into a ring (right edge of piece *k* to left edge of piece *k + 1*),
  tier on tier, tops to the tip disc (split at its seam ticks into edges `t1`...), and
  the rim onto the footprint line. Each step names both edges and the end it starts from.
  Templates printed side up show their pieces from outside (checked on the 3D design:
  piece *k + 1* lies to the right of piece *k* seen from outside), so the steps sew with
  the outsides together.
* `verify_sewing` follows the steps on the pieces' edges alone: it builds an
  `envelopelab.assembly` assembly (pieces as instances with their named edges,
  `build_assembly(..., prebuilt=...)`), one seam per step aligned by the named ends, the rim
  the only opening, audits it and sews it with Gmsh (`sew`, `validate_mesh`). It passes
  when every edge is sewn once or is the rim, the seam sides agree within 3 mm, the sewn
  skin is connected, manifold and consistently oriented with the rim its only boundary
  (Euler characteristic 1), and the rim matches the footprint line with the planned ease.
  Wrong starting ends, a missing seam, a seam to the wrong piece and an unclosed ring are
  each caught (tests).
* `<slug>-<shape>-build.pdf` becomes the sewing guide: verification line, preparation,
  cut table (template, as printed or turned over, rim page), seam map (pieces flat, every
  edge numbered), the numbered seams, the work on the envelope, and the check's details.
  The picture instructions cite the same seam numbers. The index lists every shape's steps
  (`sewing`) and the pack's QA repeats the check on the edges read from the DXFs (a tip
  disc's DXF gains its split edges `EDGE_T1`...).

## Consequences
* A builder can see, for every piece, the file it is cut from and every seam it takes
  part in, in order; a guide whose steps would not close the skin says NOT VERIFIED and
  fails the pack's QA.
* The check proves the topology and seam lengths of the sewn skin, not its inflated shape,
  which remains the shape simulation's (made from the same pieces).
* Exporting a pack sews each shape once more virtually (about a second per shape; the
  QA does it again).
