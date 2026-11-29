# ADR-0070: Split lines: circle, footprint or a height at every seam

- Status: Accepted
- Date: 2026-11-29

## Context
Horizontal splits (ADR-0040 for the parametric shapes, ADR-0069 for mesh shapes) were
always circles round the shape's axis (planes square to a mesh shape's axis). On a
leaning shape the footprint climbs up one side, so the lowest split had to lie above the
footprint's highest point: the rim tier was tall on one side and thin on the other, and a
low split was refused. Builders also wanted to place a split freely, for a colour line or
to fit the roll where the shape is widest.

## Decision
* Every split has a **line** (`SplitLine` / `SplitLineSpec`, project field
  `split_lines`, one per split, left out of the data while all are circles):
  * `circle`: as before, bit for bit;
  * `footprint`: at the split's fraction of every seam's length from the rim,
    \(u(\phi) = u_0(\phi) + f\,(u_{top}(\phi) - u_0(\phi))\) on a revolved skin
    (\(u_{top}\) the cap's edge under a moved cap, else the tip), and at that fraction of
    the height above the rim at every angle round a mesh shape's seam line;
  * `custom`: the same with a fraction \(f_j\) at every seam \(j\) (at the seam's angle
    on the rim), joined by a periodic cubic spline in the angle; the split's own fraction
    is the mean of the seam heights.
* A revolved tier is a band between two path-position functions of the angle; a gore
  whose top or bottom rises more than `FOOTPRINT_SLANT` (1 mm) across it is developed
  between its lowest and highest parallels and cut along the slanted edges
  (`_ClippedGore`), its seams and slanted edges at their true 3D lengths. In such a tier
  the widenings grow towards each edge along the tier's own parameter and a keystone term
  is added (one more unknown than lengths, least-norm Gauss-Newton), so a thin tier
  between two slanted edges flattens.
* A mesh shape is cut along each split's level function by bisection on the triangle
  edges (exact linear cuts stay for circle splits); tiers are assigned by the signs of the
  level functions.
* The checks run all round: each split above the footprint (or the split below) and
  below the top by 2 % of the profile (1 % of the height for a mesh shape); a custom
  line needs a height at every seam within 3 % and 97 %.
* Mirror twins take the heights in mirrored seam order (seam \(j\) from seam
  \(1 - j\)); adding gores resamples a custom line round the shape; splitting a panel
  puts the new seam at its neighbours' mean.
* Project format 13. Version 12 and older files read with circle splits.

## Consequences
* A split that follows the footprint keeps the rim tier the same share of every seam, so
  a leaning shape can be split low down (a 20° dome at 10 % of its profile, refused as a
  circle).
* Shapes that use only circles are unchanged (same pieces, same data, same keys).
* A gore under a non-circle split is laid out by warping a gore developed between
  parallels; its flattening strain is reported by the area distortion check like any
  other gore.
* The seam heights are taken at each seam's angle on the rim: on a shape whose seams turn
  towards the crown (ADR-0049) a custom height applies along that angle, not along the
  turned seam.
