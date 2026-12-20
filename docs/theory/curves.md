# Curves: anchors and tangent handles

`envelopelab.curves` (ADR-0076) is the one curve model for hand-edited profiles and
outlines: a few **anchors** the curve passes through, each with two **tangent handles**
that shape it on either side, as in vector drawing programs. It replaces editing dense
point lists, where shaping a neck or a ball meant moving dozens of points.

## The curve

A path is a list of anchors \( A_k \) (m), each with an incoming and an outgoing handle
stored relative to it, \( \mathbf{h}^-_k \), \( \mathbf{h}^+_k \) (m). The span from
\( A_k \) to \( A_{k+1} \) (and, for a closed path, from the last back to the first) is
the cubic Bézier curve

\[
B(t) = (1-t)^3 P_0 + 3(1-t)^2 t\,P_1 + 3(1-t)t^2\,P_2 + t^3 P_3, \qquad 0 \le t \le 1,
\]

\[
P_0 = A_k,\quad P_1 = A_k + \mathbf{h}^+_k,\quad P_2 = A_{k+1} + \mathbf{h}^-_{k+1},
\quad P_3 = A_{k+1}.
\]

The curve passes through every anchor and leaves it along its outgoing handle; the longer
the handle, the fuller the curve on that side. A span whose two handles are zero is
straight. An anchor is **smooth** (its handles stay on one line: a continuous tangent,
G1), **symmetric** (on one line and equally long: C1) or a **corner** (independent).

Points are sampled at uniform \( t \) (64 per span); the curvature is exact from the
derivatives, \( \kappa = (x'y'' - y'x'')/(x'^2 + y'^2)^{3/2} \) (1/m, positive turning
anticlockwise). A quarter circle of radius \( R \) by one cubic with handles
\( \tfrac43(\sqrt2 - 1)R \) long stays within 0.027 % of the radius (a test).

## Edits

Every edit returns a new path and keeps each anchor's kind:

* **Move anchors**: the handles move with their anchor. Several anchors move together
  with the soft selection of [profile editing](profile-editing.md) (smooth, linear,
  sharp, sphere or constant falloff), distances measured along the curve.
* **Move a handle**: a smooth anchor's other handle turns to stay opposite, keeping its
  length; a symmetric anchor's also takes the same length; a corner's stays.
* **Insert an anchor** on a span at \( t \) by de Casteljau's construction: the curve
  does not change (a property test checks both halves against the original polynomial).
* **Delete an anchor**: its two spans become one. If they came from one cubic split at
  \( t_0 \), that cubic's handles are the outer ones divided by \( t_0 \) and
  \( 1 - t_0 \); \( t_0 \) is found by golden-section search on the misfit of the spans'
  samples, and a least-squares fit then starts from those parameters, so deleting an
  inserted anchor gives the original curve back and any other pair is fitted closely.
* **Straighten** a span (zero handles) or **curve** it (handles a third of its chord
  along the chords to the neighbouring anchors); **scale** and **rotate** about a pivot,
  the whole path or the selected anchors with their soft neighbours.

## Basic shapes

`envelopelab.curves.shapes` (ADR-0078) builds pieces from exact geometry: a circular arc of
radius \( R \) turning by \( \theta \le 90° \) is one span with handles tangent to the
circle and \( k = \tfrac43 \tan(\theta/4)\,R \) long (radial error at most
\( 2.7\times10^{-4} R \), at 90°, falling as \( \theta^6 \)); a longer arc is split
into equal spans; an elliptical arc is a circular one scaled along the axes (an affine
map of a Bézier curve is the Bézier curve of the mapped control points). For revolved
profiles (`project.shape_profile`):

* a **ball** of radius \( R \) on an opening of radius \( b \) is the arc about
  \( (0, z_c) \), \( z_c = \sqrt{R^2 - b^2} \), from \( (b, 0) \) to the top
  \( (0, z_c + R) \); an **ellipsoid** of half-width \( a \) and total height \( H \)
  over an opening \( b \) has half-height \( c = H / (1 + \sqrt{1 - (b/a)^2}) \);
* a **teardrop** is a ball cut where the tangent from its point \( (0, H) \) touches
  it, at \( \sin\beta = R / (H - z_c) \), then that straight tangent to the point;
* a **cone** and a **cylinder** are straight runs with corner anchors;
* a **top** from an anchor \( (r_0, z_0) \) is the same ball or ellipsoid with its
  opening there, a straight run to a point, or a flat run to the axis;
* a **span arc** of radius \( R \) through two anchors has its centre on the chord's
  perpendicular bisector, \( \sqrt{R^2 - c^2/4} \) from the chord (\( c \) its length) on
  the side away from the bulge.

## Fitting anchors to a dense profile

`fit_polyline` turns a dense list of points (a sampled spline profile, an imported
outline) into few anchors within a tolerance, by Schneider's algorithm [Schneider]:

1. the points are cut at corners (turning by more than 35° at a point) and at points to
   keep; each run is fitted on its own and its ends are corner anchors;
2. each run is parametrised by chord length, and the cubic with given end tangents
   that fits it in least squares is solved for its two handle lengths; the parameters
   are refined by Newton steps on \( (B(u) - p)\cdot B'(u) = 0 \);
3. a run still out of tolerance is halved by length with a common tangent at the cut
   (the slope of a parabola through the cut and its neighbours; the end tangents are the
   end slopes of parabolas fitted to the first and last seven points); a merge pass
   then removes every cut whose two spans one cubic fits within the tolerance.

A half circle sampled at 400 points is fitted with 3 anchors within 1 mm and 5 within
0.1 mm (tests); a special-shape antenna profile of 32 spline points (a stalk, a neck and
a ball, 5.9 m of meridian) takes 10 anchors within 1 mm and 6 within 5 mm. The fit
passes through every corner and kept point exactly; elsewhere it stays within the
tolerance of the input points.

## Envelope profiles

In an anchor profile (`profile_interpolation: anchors`, ADR-0079;
`envelopelab.curves.meridian`) the envelope's control points are the anchors, mouth
first, and each carries its two handles. The profile used by the geometry, the patterns
and the solvers is the path sampled by arc length: every span is evaluated at 1024
uniform \( t \), the cumulative chord length of that dense polyline is the arc length
\( s \), and 2001 even stations, with the anchors added so a corner stays sharp, are
interpolated on it. The chord error of the dense polyline is below \( 10^{-8} \) m
for envelope-sized spans.

**From a spline, exactly.** The spline through the control points
(\( r(u), z(u) \), chord-length parameter \( u \)) is a cubic polynomial in \( u \)
on every span \( [u_i, u_{i+1}] \), \( h_i = u_{i+1} - u_i \). A cubic Bézier span
with the same ends and end derivatives is the same polynomial, so

\[
\mathbf{h}^+_i = \frac{h_i}{3}\,\mathbf{d}(u_i), \qquad
\mathbf{h}^-_{i+1} = -\frac{h_i}{3}\,\mathbf{d}(u_{i+1}),
\]

with \( \mathbf{d} = (r'(u), z'(u)) \). The spline is \( C^2 \), so both handles of
an interior anchor lie on one line (a smooth anchor). Switching a spline profile to
anchors changes the sampled profile by less than 0.01 mm (a test).

**Under the locks.** A lock correction maps the points,
\( \mathbf{p} \mapsto F(\mathbf{p}) \): scaled across (\( r \mapsto k r \)), scaled
up (\( z \mapsto z_0 + k (z - z_0) \)), or fuller
(\( r \mapsto r_{\max} (r / r_{\max})^{1/k} \)). A handle is a short vector at its
anchor, so it is mapped by the Jacobian there,
\( \mathbf{h} \mapsto J_F(\mathbf{p})\,\mathbf{h} \). Both handles of an anchor take the
same matrix, so a smooth anchor stays smooth; for the two linear maps this is exact. For
the fuller map the radial stretch \( \tfrac1k (r/r_{\max})^{1/k - 1} \) is bounded to
0.2–5 so that a handle near the axis stays finite.

**Benchmark.** A cone, a cylinder and a hemispherical cap of radius 3 m, the cap drawn as
two 45° spans, matches the closed-form volume and tape length within 0.1 % (see
[analytic geometry](../validation/analytic-geometry.md)).

## Appliqué and cap outlines

An appliqué or crown-cap outline of kind `curve` (ADR-0080) is the closed path drawn with
24 points per span. For a quarter circle as one span the cubic's radius strays from the
circle by at most 0.027 % and the 24 chords cut at most
\( r\,(1 - \cos(\pi/96)) \approx 0.05\,\% \) of it, so a 1 m patch is drawn within
0.5 mm.

With \( k \) mirror axes the curve is the open run of one slice, from the first axis
(up the tape) to the second (\( 90^\circ + 180^\circ/k \)). Its end anchors are moved
to the nearest point of their axis's ray, \( \mathbf{p} \mapsto
\max(0, \mathbf{p}\cdot\mathbf{d})\,\mathbf{d} \), so the slice and its mirror image
meet; the outline is the slice under the dihedral group \( D_k \) as for a symmetric
polygon.

Converting another outline keeps it: an ellipse of semi-axes \( a, b \) becomes four
quarter arcs with handles \( \tfrac43 \tan(\pi/8) \) of the semi-axis along the
tangent, the standard cubic arc; corners become corner anchors with straight spans; any
other outline is fitted within 1 mm (see [Fitting](#fitting-anchors-to-a-dense-profile)).

## Valid range

Any finite coordinates; the model is 2D. Fitting assumes dense input (a coarse
polyline is fitted at its points, and the curve may stray further between them).

## References

* [Schneider] P. J. Schneider, "An algorithm for automatically fitting digitized
  curves", in A. S. Glassner (ed.), *Graphics Gems*, Academic Press (1990), 612-626.
* G. Farin, *Curves and Surfaces for CAGD: A Practical Guide*, 5th ed., Morgan Kaufmann
  (2002), ch. 4-5.
