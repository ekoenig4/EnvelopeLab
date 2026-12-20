# Design editing: live outputs, constraint locks and staleness

Modules: `envelopelab.project.gore_design`, `envelopelab.project.dependencies`,
`envelopelab.project.edits`. All quantities are SI (m, m², m³, K, Pa, kg, N).

## Live outputs

The profile is the parametric cubic spline through the control points
\((r_i, z_i)\), sampled at 2001 points ([gore geometry](gore-geometry.md)). From it:

\[ V = \sum_i \frac{\pi}{3}(r_i^2 + r_i r_{i+1} + r_{i+1}^2)(z_{i+1} - z_i), \qquad
   A = \sum_i \pi (r_i + r_{i+1})\, \Delta s_i \]

and the gross lift with dry-air densities \( \rho = p / (R T) \)
([atmosphere](atmosphere.md)) at the design's ambient pressure and ambient and internal
temperatures:

\[ L = V (\rho_{amb} - \rho_{int})\, g . \]

The envelope mass is `envelopelab.mass_estimate.estimate_mass` of the cut panel rows
(finished rows plus seam allowances, times \(N\)), with fabric areal mass from the fabric
library (stored in g/m², converted to kg/m², source tag kept), and generic `assumed` tape
(0.02 kg/m) and thread (30 tex, 2.75 m per m of seam per stitch row, two rows) values. The
lift margin is \( L/g - m_{env} - m_{payload} \).

**Validated by** `tests/unit/test_gore_design.py`: a two-point (conical frustum) profile
gives \( V = \pi h (r_0^2 + r_0 r_1 + r_1^2)/3 \) and \( A = \pi (r_0 + r_1) \ell \) to
1e-9, and \(L\) equals the hand calculation (21.991 m³ × 0.2790 kg/m³ × 9.80665 m/s² =
60.17 N at 15 °C / 100 °C).

## Equator and seam positions

The *equator* is the widest point of the profile, \(\arg\max_s r(s)\) on the dense
profile. A parabola through the widest sample and its two neighbours refines its tape
position \(s\) between samples. Where the widest radius is a straight vertical stretch
(a cylinder), the equator is the middle of that stretch. It is reported as \(r\), its
height above the mouth \(z - z_0\), \(s\) and \(s/L\)
(`envelopelab.project.gore_design.profile_equator`; validated on a spherical zone, where
it is \(z = 0\), and on a cylinder).

The row seams on the profile canvas sit at the fractions \(\sum_{i<k} h_i / \sum_i h_i\)
of the tape length \(L\) (`seam_fractions`), from the rows' finished heights \(h_i\).

## Constraint locks

A lock holds the value its quantity had when it was switched on. After each profile edit
the control points are corrected:

| Locked | Correction |
|---|---|
| height \(H\) | \( z' = z_0 + k (z - z_0) \), \(k\) iterated until \(|H - H_0| \le 0.1\) mm |
| maximum diameter \(D\) | \( r' = k r \), iterated likewise |
| volume \(V\), diameter free | \( r' = k r \), \(k\) by Brent's method |
| volume, height free | \( z' = z_0 + k(z - z_0) \), \(k\) by Brent's method |
| volume, height and diameter | fullness \( r' = r_{max}(r/r_{max})^{1/k} \): keeps \(r_{max}\), moves the other radii (the mouth too) |
| mouth or top-hole diameter \(d\) | the end control point's radius is set to \(d/2\) after every other correction step |
| gore count \(N\) | edits of \(N\) are refused |

The maximum-diameter correction scales the end radii too, so it alternates with pinning
the locked ends until both hold (the maximum lies inside the profile, so pinning the ends
does not move it). Iteration is needed because the spline through scaled points is not the scaled spline (the
chord parameterisation changes). After correction every lock is checked (lengths 1 mm,
volume 0.1 %); an edit that cannot meet them raises `LockError` and changes nothing.

Every quantity above is measured on the design's own profile: a spline, or straight tape
segments for `profile_interpolation: linear`. Changing the interpolation is itself an edit
(`set_profile_interpolation`): the locks are re-applied to the new profile and the rows
refitted to its tape length in the same command.

A typed lock target (`set_lock_target`) is the same correction with the new value in place
of the held one: the control points are corrected for every lock at once, so the result
meets the target and keeps the other locked quantities, or the edit is refused.

## Wizard profile

The new-design wizard uses a truncated superellipse of revolution
\( |r/R|^n + |(z - z_c)/b|^n = 1 \), \( R = D/2 \), cut at the mouth and top-opening radii;
\(b\) makes the cut height \(H\) and the exponent \(n \in [1.2, 12]\) (fullness; 2 is an
ellipse) is found by Brent's method so that \(V\) is the target. Eleven control points are
placed on it (the equator is one) and the height and diameter corrections above are
applied inside the root search. Valid range: targets whose volume lies between the
\(n = 1.2\) and \(n = 12\) shapes; outside it the wizard reports the achievable range.

## Staleness of derived artifacts

The design state is split into input groups (geometry, seam allowance, seam construction,
manual outlines, labels, grain, row zones, tape paths, feature locations, tapes, materials,
operating conditions, features, meta, rigging, scale variants, parachute, turning vents,
vent openings, scoop). Row zones include both the design rows' zones and the pattern
annotations; a row's zone is not part of the geometry group. `materials` is the design's
zone-to-fabric-id map; the values of those fabrics live in the fabric library shared by all
designs, outside the file, and form the external group *fabric properties* (supplied by the
application's library, left out when no library is attached). Each artifact reads some
groups and some upstream artifacts:

| Artifact | Reads | Upstream |
|---|---|---|
| profile | geometry | |
| patterns | geometry, seam allowance, manual outlines, labels, grain, row zones, tape paths, feature locations, parachute, scoop | |
| assembly | geometry, manual outlines, tape paths, feature locations, features, tapes, vent openings | |
| rest mesh | grain, row zones | assembly |
| simulation | operating, materials, fabric properties, tapes, seam construction | rest mesh |
| flattening | geometry, manual outlines | |
| nesting | materials, fabric properties | patterns |
| export | meta, rigging, turning vents, scale variants | nesting |

The fingerprint of an artifact is the SHA-256 of its input groups (canonical JSON) and its
upstream fingerprints. An artifact or run is *current* when it was built from the current
fingerprint and *stale* otherwise. The seam allowance is read only by the patterns branch
(the rest mesh is built from finished outlines), so changing it leaves the rest mesh and
simulations current. Editing a library fabric changes only the fabric properties group, so
it makes the simulations and nesting built from it stale without marking the project file
as modified. `tests/unit/test_project_dependencies.py` checks the table.

## Manual outline overrides and seam matching

An override replaces a row's finished outline by an edited polygon (right side up, left
side down, \(2k\) points). Seams are compared by length: each row's left and right sides
(the vertical seam between neighbouring gores) and each row's top with the next row's
bottom; a difference above 3 mm (AGENTS.md default) is an error. The build pack uses the
override as the sewn outline (cut outline = mitred offset by the allowance), so the seam
audit of the [pattern import](virtual-sewing.md) sees the same mismatch.

An override shaped by its side (ADR-0081) stores the right side as an open anchor curve
(see [anchor curves](curves.md)) from the bottom-right corner to the top-right corner.
Its polygon is the curve drawn with 24 points per span, \( (x_i, y_i) \), followed by
\( (-x_i, y_i) \) in reverse, so the left side's length equals the right side's and the
vertical seam cannot mismatch; the top and bottom edges are \( 2x \) of the top and
bottom anchors. A generated side becomes anchors by fitting `row.right_edge` within
0.5 mm (the corners are kept exactly).

## Where a number acts

`envelopelab.project.highlight.hint_highlight(design, key)` maps a hint key to lines on
the displayed envelope (m), with a focus point the views turn to. A key is
`field:<dotted path>` into the design data, `equator` (the ring at the widest radius,
sampled at 2001 tape positions) or a selection key. Mouth and top values are the rings at
tape position 0 and at the meridian length \( L \); the seal overlap is the band between
\( L - o \) and \( L \); a row's fields are its band and one panel; a control point's
fields are its ring; the gore count and vertical tapes are every gore seam; horizontal
tapes the row seams; operating conditions, seam types, zones and scale variants the whole
envelope. A value with no place on the balloon (a name, a version) has no hint. The lines
are drawing aids only and enter no calculation.

## References

* R. P. Brent, *Algorithms for Minimization without Derivatives*, Prentice-Hall (1973).
* D. J. Struik, *Lectures on Classical Differential Geometry*, 2nd ed., Dover (1988).
