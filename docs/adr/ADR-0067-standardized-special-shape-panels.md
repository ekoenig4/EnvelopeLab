# ADR-0067: Standardized special-shape panels (project format 12)

- Status: Accepted
- Date: 2026-11-28

## Context
A special shape on the curved envelope, even centred in its gore with no lean, has
gores that are the same piece of the shape's development except where the rim crosses
them: the envelope curves away under some of them, so the footprint is not in a plane
square to the shape's axis. On a pair of full-size antennas (a revolved shape of 10 gores split
across, and its mirror twin) the upper tier's gores are identical, but the rim tier's ten differ by up to
35 mm at the rim while their tops and sides agree within 0.44 mm. Shared templates
(ADR-0066) reduce them only to their mirror pairs. The builder asked for a way to make
the cutting patterns the same. The gores cannot all be made identical in the design while
the rim is sewn on the curved envelope; they can be cut alike and trimmed.

## Decision
* A shape has `standardize` (project format 12; older files read without it; left out of
  the data while off, so files, shape keys and fingerprints of shapes that do not use it
  are unchanged). It is a build-pack setting: the shape's simulation key leaves it out,
  so ticking it neither places the shape again nor makes its simulation stale. A mirror
  twin copies it from its shape.
* In the build pack (`envelopelab.export.build_pack.standardize_pieces`), every rim piece
  of the standardized shapes is laid on the deepest piece whose top and sides it lies
  along within 1 mm (unturned or turned over), in the same fabric and panel colours. The
  group is cut from one template whose cut line is the union of the group's cut
  outlines; every piece is then trimmed to its own rim.
* Each piece's own rim, trim line and numbered match marks are drawn on a small *mark
  only* **rim page** (`print/<slug>-<first>-rim-<k>.pdf`), the bottom of the template
  only; pieces with the same rim (within 1 mm) and the same numbered marks share one.
  The index records `trim_to_own_rim` and `rim_page`; the QA re-measures the top and sides
  of every standardized piece against its template piece from the two DXFs.
* A template page now shows up to eight note lines (was three), the legend below them, so
  that a shared page's instructions and lists of pieces are printed.

## Consequences
* Such a pair of antennas prints as one 3 m template for all 20 rim gores, one for
  the 20 upper gores, one for the two tip discs, and ten rim pages of about 0.2 x 0.46 m,
  instead of ten 3 m rim templates and their mirror twins'.
* Each standardized piece costs up to the deepest piece's extra length of cloth below its
  rim (35 mm on the antennas) and a marking and trimming step.
* A piece whose union with the group cannot be clipped and checked keeps its own template
  (never a wrong outline).
