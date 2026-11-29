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

## Valid range

Any finite coordinates; the model is 2D. Fitting assumes dense input (a coarse
polyline is fitted at its points, and the curve may stray further between them).

## References

* [Schneider] P. J. Schneider, "An algorithm for automatically fitting digitized
  curves", in A. S. Glassner (ed.), *Graphics Gems*, Academic Press (1990), 612-626.
* G. Farin, *Curves and Surfaces for CAGD: A Practical Guide*, 5th ed., Morgan Kaufmann
  (2002), ch. 4-5.
