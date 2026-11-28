# Identical pieces (shared templates)

Special-shape skin pieces that are the same shape share one printed template in a build
pack (pack format 6, ADR-0066). Two pieces are the same when one outline is the other
moved in the plane, turned and possibly turned over (a mirror image, cut with the paper
template turned over),

\[
\mathbf{x} \mapsto R\,S\,\mathbf{x} + \mathbf{t}, \qquad
R = \begin{pmatrix}\cos\theta & -\sin\theta\\ \sin\theta & \cos\theta\end{pmatrix},\quad
S \in \left\{ I,\ \begin{pmatrix}-1 & 0\\ 0 & 1\end{pmatrix} \right\},
\]

to within a tolerance \( \varepsilon \) (1 mm), measured as the symmetric Hausdorff distance
between the outlines,

\[
d_H(A, B) = \max\Big(\sup_{a \in A} \inf_{b \in B} \lVert a - b \rVert,\;
                     \sup_{b \in B} \inf_{a \in A} \lVert a - b \rVert\Big),
\]

so no point of a piece cut from the shared template is more than \( \varepsilon \) from
its own outline (`envelopelab.geometry.congruence`). Both the finished (sewn) and the cut
outline must agree.

## Finding the motion

1. **Quick rejection.** A Hausdorff distance \( \le \varepsilon \) bounds the difference of
   the diameters by \( 2\varepsilon \) and of the areas by
   \( \varepsilon (P_A + P_B) + \pi\varepsilon^2 \) (the symmetric difference lies in the
   \( \varepsilon \)-bands of the boundaries), so most pairs are rejected at once.
2. **Coarse alignment.** Both outlines are resampled at \( N = 128 \) points equally spaced
   in arc length. For every cyclic shift (and for the reflected outline, taken in reverse
   order so it keeps its direction) the best rotation is the orthogonal Procrustes
   (Kabsch) solution; the shifts with the smallest RMS distance are kept.
3. **Refinement.** Point-to-line iterative closest points: each point is paired with the
   nearest point of the other outline and the motion minimising the squared distances
   across the outline (along its normal \( \mathbf{n}_i \)),

   \[
   \min_{\delta\theta,\, \delta\mathbf{t}} \sum_i
   \big( (\mathbf{p}_i + \delta\theta\, \mathbf{p}_i^{\perp} + \delta\mathbf{t} - \mathbf{q}_i)
   \cdot \mathbf{n}_i \big)^2 ,
   \]

   is solved and applied until it settles. The outlines slide along each other freely, so
   the error of the coarse pairing (up to half a sample spacing, about 15 mm on a 4 m
   outline) is removed in a few iterations.

## The verdict is measured

Both moved outlines are sampled at most \( h = \varepsilon / 4 \) apart. Every point of
an outline lies within \( h/2 \) of one of its samples, and a sample's distance to the
nearest sample of the other outline is at least its distance to that outline, so

\[
d_H(A, B) \le \max_i \min_j \lVert a_i - b_j \rVert \ (\text{both ways}) + \tfrac{h}{2},
\]

and the pieces share a template only when this upper bound is within \( \varepsilon \).
The build pack's QA repeats the measurement from the two pieces' DXF files.

When several motions fit (a round tip disc fits at any turn; a symmetric gore fits both
unturned and turned over), the one that lines up the pieces' match marks and ticks is
used, and among equally good ones the template is not turned over.

## Standardized pieces

A special shape on the curved envelope has gores that are the same but where the rim
crosses them: the footprint, where the shape meets the envelope, is not in one plane
square to the shape's axis, so the rim lies higher up on some gores than on others
(ADR-0067). Above the rim every gore is the same piece of the shape's development. With
*standardize* the rim pieces are therefore cut from one template:

1. **Fit.** A piece is laid on a deeper one by its top and sides only
   (`envelopelab.export.build_pack.fit_trimmed`, `fit_edges`): the fit starts from
   points at equal distances down both sides from the top (corresponding one to one in
   the two pieces) and is refined by point-to-line closest points over the top and the
   sides. It is accepted when every point of the piece's top and sides lies within
   \( \varepsilon \) (1 mm) of the deeper piece's (the same upper bound as above).
   Turned over, the sides swap. When both ways fit (a symmetric gore), the way that puts
   the piece's rim on a rim already in the group is taken.
2. **Template.** The template's cut line is the union of all the group's cut outlines
   laid on the deepest piece (`polygon_union`: Greiner–Hormann clipping, checked to
   contain both outlines with an area between the larger of theirs and their sum,
   retried with the outlines swapped and nudged by at most 0.01 mm where edges almost
   coincide; a piece whose union cannot be checked keeps its own template). At the rim
   corners each piece's cut line runs square to its own rim, so it can stand a few mm
   outside the deepest piece's.
3. **Rim pages.** Each piece's own rim (its finished rim) and trim line (the part of its
   cut outline nearer its rim than its other edges) are drawn, in the template's frame,
   on a page that shows the template below 0.1 m above the highest rim (a half-plane
   clip). Rims within \( \varepsilon \) of each other with the same numbered marks share
   a page.

Measured on a pair of full-size antennas (10 gores each, split across, lean 0), every rim gore lies
along the deepest within 0.44 mm, and their rims differ by up to 35 mm.

## Assumptions and valid range

* Outlines are simple closed polylines in the pattern plane, in m.
* Pieces share only in the same fabric and panel colours; envelope panels, parachute
  pieces and overlays already have one template per distinct piece.
* Standardizing applies to rim pieces (with a rim, a top and two sides) of the shapes it
  is set for; the extra cloth below a piece's own rim (up to the deepest piece's) is
  trimmed off after marking.
* A tolerance of 1 mm (source: assumed; the project's geometry tolerance, AGENTS.md §6.4).
  Measured on the test shapes, mirror twins and the mirror pairs of a symmetric shape agree
  within about 0.02 mm; other gores of one shape differ by several mm along the rim and
  keep their own templates.

## References

* W. Kabsch, "A solution for the best rotation to relate two sets of vectors",
  *Acta Cryst.* A32, 922–923 (1976).
* P. J. Besl and N. D. McKay, "A method for registration of 3-D shapes", *IEEE Trans.
  PAMI* 14(2), 239–256 (1992).
* Y. Chen and G. Medioni, "Object modelling by registration of multiple range images",
  *Image Vision Comput.* 10(3), 145–155 (1992).
* H. Alt and L. J. Guibas, "Discrete geometric shapes: matching, interpolation, and
  approximation", in *Handbook of Computational Geometry*, Elsevier (2000).
