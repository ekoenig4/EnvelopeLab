# Special-shape primitives

A *primitive* is a parametric shape added to a standard-gore envelope: a **dome**
(blister, lobe, ear) or a **tube** (horn, nose, mast) closed by a flat tip disc.
`envelopelab.features.primitives` derives everything a builder needs from the placement
alone: the footprint, where it crosses every host panel, numbered match marks, the
cutting pattern of the skin and checks on it. It also builds a sub-model whose skin rests
in the cut pieces, so the solvers predict how the sewn feature takes shape under pressure.
The module docstrings carry the same equations.

## Envelope surface

The host is the surface of revolution of the design's load-tape meridian
\( (r(s), z(s)) \), with \(s\) the tape arc length from the mouth:

\[
\mathbf{X}(s, \theta) = (r\cos\theta,\ r\sin\theta,\ z), \qquad
\mathbf{n} = (z'\cos\theta,\ z'\sin\theta,\ -r').
\]

Gore \(k\) (numbered from 1) spans \( \theta \in [(k-1), k)\,2\pi/N \). A point at
fraction \( \tau \in [-\tfrac12, \tfrac12] \) across gore \(k\) sits at

\[
x = 2\tau\,w(s), \qquad y = s - s_{row}
\]

in the flat pattern of that gore's row, with \(w(s)\) the flat half-width of the design's
width model. This is exact on the centreline and on the load tapes; across the lobe of a
lofted gore a mark is placed in proportion to the flat width (the lobe bulge between the
tapes is not part of the host surface here).

**Flat-chord rows** ([flat-chord gores](gore-geometry.md#flat-chord-gores-and-the-crest-loft-flat_chord_rows-crestloft))
are trapezoids with straight sides and bowed seams. The point a fraction
\(f = (s - s_{row})/L_{row}\) up the row's tape and \(\tau\) across the gore sits on the
straight line between the sides at \(f\), blended between the two bowed seams:

\[
x = 2\tau\,w(f), \qquad y = (1-f)(-b_b\,q) + f\,(h + b_t\,q), \qquad q = 1 - (2\tau)^2,
\]

with \(w(f)\) the corner half-width interpolated along the side, \(h\) the corner height
and \(b_b, b_t\) the seam bows. A point on a row seam therefore lands on the seam as cut,
and a hole a distance up the panel centreline is where the builder measures it.

## Skin

The axis passes through the base point \( \mathbf{P}_0 = \mathbf{X}(s_0, \theta_0) \)
along the outward normal tilted by the lean \( \lambda \) towards the azimuth \( \psi \)
of the tangent plane (\( \psi = 0 \): up the tape, \( 90^\circ \): towards the next gore):

\[
\mathbf{a} = \cos\lambda\,\mathbf{n} + \sin\lambda\,(\cos\psi\,\mathbf{e}_s +
\sin\psi\,\mathbf{e}_\theta).
\]

The skin revolves a meridian \( (\rho(\sigma), \zeta(\sigma)) \) about it, with \( \sigma \)
the arc length from the base circle to the tip:

\[
\mathbf{S}(\sigma, \phi) = \mathbf{P}_0 + \rho(\sigma)(\cos\phi\,\mathbf{b}_1 +
\sin\phi\,\mathbf{b}_2) + \zeta(\sigma)\,\mathbf{a},
\]

with \( \mathbf{b}_1 \) the up-tape direction made normal to the axis and
\( \mathbf{b}_2 = \mathbf{a}\times\mathbf{b}_1 \). A dome is a half spheroid
\( \rho = a\cos\omega,\ \zeta = h\sin\omega \); a tube is a straight frustum from radius
\(r_b\) to \(r_t\) over the axial length \(L\). A *revolved* shape takes any meridian
given as points \( (\rho_i, \zeta_i) \) from the base circle to the tip, joined by a cubic
spline or by straight segments. It ends in an apex when its last point is on the axis and
in a flat tip disc otherwise.

**Footprint.** Below the base circle every skin meridian continues along its base
tangent: a dome's wall drops straight down the axis, a tube's generator continues. A
profile that flares outward at its base (an onion or a ball) would run into the axis if
continued backwards, so its wall drops straight down the axis instead. The
footprint point on meridian \( \phi \) is the last crossing of that line from inside to
outside the envelope. It is found by sampling the signed distance to the meridian curve
at 241 points along the path (about 1 % of its length apart), which brackets the
crossing, and bisecting to \(10^{-7}\) m. So the skin always reaches the envelope,
including where a leaned base circle dips below it. The path below the base is long (twice
the skin's length), so for a long or leaning shape near the crown it can pass through the
balloon and leave it again on the far side; only the stretch inside the envelope that ends
at the footprint counts, and crossings below it are not the shape's. A meridian that crosses the envelope
more than once (the skin touching the envelope again) is rejected; a second crossing
closer than the sample spacing is not detected.

### Drawing preview

`preview_primitive` builds the same skin (base frame, profile, seams, splits, cap) with
`PREVIEW_SAMPLES` = 96 footprint samples instead of 720 and stops there: no piece is
flattened, no allowance offset, no mark, attachment line or check. Its skin differs from
the designed one only through the footprint interpolation (under 0.1 mm for the fixture
shapes, `tests/unit/test_shape_preview.py`). It is a drawing aid while a value is
edited (ADR-0051), flagged `preview`, and never used as a result. A free-form mesh is
clipped and cut into its panels exactly as for its placement; only the flattening is left
out, so its preview is the designed skin itself (ADR-0089).

### Drawing a moved shape

From the moment a shape is moved until its preview arrives, the views draw its last skin
carried to the new place as a rigid body (`project.shapes.display_motion`, ADR-0089). With
\(F = [\mathbf{b}_1\ \mathbf{b}_2\ \mathbf{a}]\) the shape's frame and \(\mathbf{p}\)
its base point on the drawn envelope, before (0) and after (1) the move, a drawn point goes
to

\[
\mathbf{x}' = R\,(\mathbf{x} - \mathbf{p}_0) + \mathbf{p}_1, \qquad R = F_1 F_0^T .
\]

Round the axis of the envelope this is exact, since the envelope is a surface of
revolution. Up the tape the curvature changes, so the footprint of the old place does not
lie exactly on the envelope at the new one.

## Cutting pattern

The skin is cut into \(M\) pieces between the meridians
\( \phi_j = 2\pi j/M - \pi/M \), so piece 1 is centred on the top of the feature. Each
meridian runs from its footprint point (\(t = 0\)) to the tip (\(t = 1\)).

### Concave parts of a profile

Along the skin meridian of a revolved shape, parametrised by arc length \( s \), the
tangent turns at the rate

\[
\kappa(s) = \frac{d\theta}{ds}, \qquad \theta = \operatorname{atan2}(\zeta', \rho'),
\]

positive where the meridian turns towards the axis (convex: a ball) and negative where it
turns away from it (concave: the neck between a stalk and a ball, where the surface is
saddle-shaped). `concave_parts` (ADR-0075) resamples the meridian evenly (2001 points),
smooths \( \theta \) over 1 % of the length \( S \) (the drawn curve's second
derivative is noisy) and reports every run with \( \kappa < -1/S \) that turns at least
5° in all: its start, its sharpest point (least \( \kappa \), with radius of curvature
\( -1/\kappa \)) and its end, each as a split fraction \( s/S \) with its radius and
height. A straight cone and a convex dome have none (tests); for a stalk narrowing to a
neck then a ball the one part found lies in the neck. A split can then be put at one of
these points exactly (`snap_split_fraction`).

### Panel layout: seam turn, panel widths and horizontal splits

The layout of the pieces is the builder's choice (`seam_angles`, `split_heights`):

* **Seam turn** \( \phi_{off} \) turns every seam round the axis.
* **Panel widths** \( w_k > 0 \), one per piece, set how much of the turn each piece
  spans: \( \Delta_k = 2\pi w_k / \sum w \). Piece 1 stays centred on the seam turn, so
  \[
  \phi_0 = \phi_{off} - \tfrac{1}{2}\Delta_0, \qquad
  \phi_j = \phi_0 + \sum_{k<j} \Delta_k .
  \]
  With equal widths and no turn this is the layout above, to the last bit.

  **Splitting a piece** (`split_piece`) replaces \( w_k \) by two widths \( w_k/2 \) and
  adds one piece. The seams after \( \phi_0 \) are partial sums, so all old seams stay and
  one appears at \( \phi_k + \Delta_k/2 \); only \( \phi_0 \) depends on the turn, so
  splitting piece 1 sets \( \phi_{off}' = \phi_{off} - \Delta_0/4 \), which keeps
  \( \phi_0 \). The crown's widths and turn are split the same way
  (`tests/unit/test_split_piece.py`: every old seam kept to 10\(^{-9}\) rad).
* **Horizontal splits** \( 0 < f_1 < \dots < f_n < 1 \) cut every piece across at the
  meridian arc lengths \( u_i = f_i\,\ell \) from the base circle, where \( \ell \) is the
  meridian's length to the tip (or the cap's edge). On a surface of revolution a split is
  a circle round the axis. Tier 0 runs from the footprint to \(u_1\), tier \(i\) from
  \(u_i\) to \(u_{i+1}\), and the last one to the tip. Each tier is a band with its own
  parameter \(t\) from 0 (lower edge) to 1 (upper edge), developed like a whole skin:
  exactly for a frustum, as a classic gore with true-length seams otherwise. Every split
  must lie above the footprint all round (\( u_1 > \max u_0(\phi) + 0.02\,\ell \)), and
  splits lie at least 2 % of the profile apart and from its ends (assumed).

The top edge of a lower piece and the bottom edge of the piece above it both lie at the
parallel \(u_i\): each is laid straight with the circle's true arc length, so the two match
exactly (check *split seam match*). The shear and stretch of a dome gore are found tier
by tier, so a split moves the flattening strain: each tier is equalised to its own seam
lengths. For a 12-gore half-spheroid dome of radius 0.8 m and height 0.6 m, one split at
45 % takes the flat-to-designed area of the whole skin from 98.0 % to 98.4 %, and puts
−3.1 % in the top tier instead of −2.0 % along the whole gore; the preview simulation
then predicts a slightly lower dome (0.568 m against 0.592 m, mesh 70 mm). The area
distortion check reports the worst piece and the simulation shows the shape that follows.

#### Split lines

A split need not be a circle (ADR-0070, `split_curve`, `split_shares`). A split that
**follows the footprint** lies at its fraction \(f\) of every meridian's length from the
rim,

\[
u_i(\phi) = u_0(\phi) + f_i\,\bigl(u_{top}(\phi) - u_0(\phi)\bigr),
\]

with \(u_0(\phi)\) the footprint and \(u_{top}(\phi)\) the cap's edge under a moved cap
(else the tip), so it runs parallel to the rim near it and becomes a circle towards the
top. A **custom** split has its own fraction \(f_{ij}\) at every seam \(\phi_j\) (on the
rim), and \(f_i(\phi)\) is the periodic cubic spline through them in the angle. A tier is
then a band between two such functions; a gore whose top or bottom rises more than 1 mm
across it is developed between its lowest and highest parallels and cut along the
slanted edges, and its seams and both edges are laid at their true lengths by the warp

\[
x' = x\,\bigl(1 + \beta t^2 + \delta (1 - t)^2\bigr) + \kappa y, \qquad
y' = \bigl(1 + \alpha + \gamma x/X\bigr)\,y,
\]

with \(t\) the tier's own parameter (0 on its lower edge, 1 on its upper), solved by
least-norm Gauss-Newton steps (five unknowns, four lengths). Each split must lie 2 % of
the profile above the footprint (or the split below) and below the top all round; a
custom height lies within 3 % and 97 %. Circle splits are unchanged.
Unequal widths make the wide gores more distorted (the distortion of a gore grows with
its width squared, see below); the narrowest piece sets the automatic cap diameter
\( d = w_{top} \sum w / (\pi \min w) \).

Mesh shapes take the seam turn and panel widths (the cut half-planes move with them), and
horizontal splits by planes square to their axis ([below](#horizontal-splits-of-a-mesh-shape),
ADR-0069).

### Crown layout: seam angles at the crown and a moved cap

Where the pieces meet at the top is set separately from where they leave the rim
(`crown_seam_angles`, `twisted`, `cap_moved`; ADR-0049).

**Seam angles at the crown.** The crown has its own seam turn and widths, which give crown
angles \( \phi^c_j \) by the formula above (each defaulting to the rim's; on the branch
with \( \phi^c_0 - \phi_0 \in (-\pi, \pi] \)). Piece edges keep a *seam coordinate*
\( \psi \), equal to the rim angle, and the skin point of \( (u, \psi) \) lies at the angle

\[
\phi(u, \psi) = \psi + \delta(\psi)\,g(u), \qquad
\delta(\psi_j) = \phi^c_j - \phi_j, \qquad
g = f^2 (3 - 2f), \quad f = \operatorname{clip}\!\left(\frac{u - u_s}{u_e - u_s}, 0, 1\right),
\]

with \( \delta \) linear between the seams, \( u_s \) the highest footprint point and
\( u_e \) the lowest top of the skin. So the rim, the footprint, the marks and the
attachment lines are exactly those of the plain shape (\( g = 0 \) below \( u_s \)), every
seam turns smoothly to its crown angle and runs straight up from \( u_e \).
\( \partial\phi/\partial\psi = (1-g) + g\,\Delta^c_k/\Delta_k > 0 \): the pieces never fold.
At least 10 % of the profile must lie between \( u_s \) and \( u_e \) (assumed), or the
shape is refused. A frustum with turned seams is no longer developed exactly (its seams
are helices); it is laid out as a classic gore like the others.

**Where the panels meet, as plan fractions (ADR-0052).** The meeting point (the cap's
centre) can instead be given seen from above the shape, as fractions \( (a, u) \) of its
widest radius \( R = \max \rho \) of the pointed meridian: \( a \) across the gores
(towards the next gore, which is \( -\mathbf{b}_2 \): the frame's angles turn from up the
tape towards the previous gore),
\( u \) up the tape, \( a^2 + u^2 \le 1 \) (`cap_across`, `cap_up`). They give the move
below through `meeting_point_shift`:

\[
\phi_P = \operatorname{atan2}(-a, u), \qquad
e = s_{tip}\!\left(\rho = R\sqrt{a^2 + u^2}\right),
\]

with \( s_{tip}(\rho) \) the arc length from the apex at which the meridian first reaches
radius \( \rho \) (its running maximum from the apex to the widest point, linearly
interpolated). On a hemisphere \( e = R \arcsin\sqrt{a^2 + u^2} \)
(`tests/unit/test_meeting_point.py`, within 1 µm); the skin point found lies at
\( R\,(a, u) \) in the base frame within 0.1 % of \( R \). The fractions scale with the
shape, so the point keeps its place when the shape is resized; `meeting_point_plan` is the
inverse, used to show a `cap_shift` as fractions.

**A moved cap.** A cap can be moved off the tip by \( e \) (`cap_shift`) along the meridian
\( \phi_P \) (`cap_direction`). Its centre is \( \mathbf{P} = \mathbf{S}(\ell_{full} - e,
\phi_P) \) on the whole, pointed skin (\( \ell_{full} \) the meridian's length to the
apex), and its plane is square to the skin's normal \( \mathbf{n} \) there, a depth
\( d \) below it:

\[
(\mathbf{x} - \mathbf{P})\cdot\mathbf{n} = -d,
\]

with \( d \) the centred cap's depth (from the apex to its plane along the axis), so a cap
moved round a sphere keeps its size. On every meridian the top of the skin \( u_T(\phi) \)
is the plane's crossing nearest the tip (bisection to `ROOT_TOLERANCE`), and the last tier
runs from its lower edge to \( u_T \). The cap is the plane's section of the skin: exactly
flat, cut as drawn. The cap must still cover the apex (its edge must go round the axis),
it must stay clear of the footprint, and the highest split must lie below its edge (with
the 2 % gap); otherwise the shape is refused.

The gores of the top tier then end on a slanted edge. Laying their rows straight across,
as below, would misplace the cloth near the cap, so each of those gores is developed on
the parallels up to the highest point of its cap edge and the edge is drawn on it where it
lies. The seam equalisation then fits three lengths, both seams up to the cap and the cap
edge itself:

\[
x' = x\,(1 + \beta\,(y/Y)^2) + \kappa\,y, \qquad y' = (1 + \alpha + \gamma\,x/X)\,y,
\]

(\(X, Y\) the developed half width and height; Gauss-Newton with least-norm steps), so
the gores' tops are as long as the flat cap's edge (check *cap seam match*, within
0.02 mm in the tests). The term in \( \gamma \) lengthens one side more than the other: it
is also used for any gore whose two seams do not close in on each other (a band below a
split whose seams turn towards the crown), where the shear alone lengthens both alike.

On the generic 8-gore fixture envelope, an 8-gore dome of radius 0.8 m and height 0.9 m
with a 0.3 m cap has 3.2 % area distortion as designed. With its seams turned 20° at the
crown it has 1.6 %; with unequal rim widths (2, 1, ..., 1) made equal at the crown, 6.3 %;
with the cap moved 80 mm, 3.2 %; with a 15° crown turn, the cap moved 80 mm and a split at
40 %, 9.4 %. Every seam, split and cap edge matches within the 3 mm tolerance, and the
*area distortion* warning reports the worst piece; more gores reduce it and the
simulation shows the shape that follows.

### Tube panels: exact developments

This applies to tubes and to revolved profiles of a single straight segment.

A cone of half-angle \( \gamma \), with \( \sin\gamma = (r_b - r_t)/\ell \), unrolls about
its apex. The polar radius is the slant distance from the apex and the polar angle is
\( \alpha = \phi\sin\gamma \); a cylinder unrolls to \( x = r_b\phi \) [Struik]. Every
length and angle is kept, the footprint edge included.

### Dome gores: classic gores with true-length seams

This applies to domes and to every other revolved profile.

The centreline of the gore is laid straight with its true length \(y(t)\). Every parallel
\(t\) = const is laid straight across it with its true arc length from the centreline,
\(x(t, \phi)\) [Pagon]. A doubly curved gore cannot be flattened without strain: in this
layout the flat seam edges come out longer than the 3D seams (by about 3 % for an
8-gore hemisphere). They also differ between the two sides of a seam when the footprint
is not symmetric. The gore is therefore sheared and stretched along its length,

\[
x' = x + \kappa\,y, \qquad y' = (1 + \alpha)\,y,
\]

with \( \alpha \) and \( \kappa \) found by Newton iteration so that both seam edges get
their true 3D length. The two sides of every seam then match exactly, the rim stays on
\(y = 0\) and the apex stays one point. The shear lengthens one seam edge and shortens the
other without changing the area, and the stretch changes both. The distortion that remains
is reported as the *area distortion* (flat area against designed area). For a
hemispherical dome it falls as about \(1/M^2\): 3.7 %, 0.9 % and 0.2 % for 8, 16 and 32
gores (see [Special-shape primitives](../validation/special-shape-primitives.md)).

**A slanted footprint.** On a leaning shape the footprint rises across a gore of the bottom
tier: its lower edge is not one parallel. Laying the band's own rows (which end on the
footprint) straight across would put the footprint on \(y = 0\) and lose the cloth between
its lowest and highest point; the loss grows with the lean (about 6 %, 17 % in total for a
5 m stalk-and-ball at 20°, 35°). Where the footprint rises more than 1 mm (assumed; a scale
model scales the threshold with the shape, so its pieces stay the full-size ones scaled)
across a gore, the gore is therefore developed like one under a moved cap: classic, on the
parallels \(u\) = const from the footprint's lowest point in the gore, and cut along the
footprint where it lies. It is then stretched and sheared as above and widened towards the
footprint, \(x' = x\,(1 + \delta\,(1 - y/Y)^2) + \kappa y,\ y' = (1 + \alpha)\,y\), with
\(\alpha, \kappa, \delta\) solved so that both seams and the footprint edge (sewn to the
line marked on the envelope) have their true 3D lengths. The top stays a straight row, so
a top on a parallel keeps its true length (it is sewn to the next tier or a cap). A leaning shape then gets
as much cloth as the same shape upright (`tests/unit/test_leaned_gores.py`); gores whose
footprint rises less, such as every upright shape, are developed as before, bit for bit.

### Checks

| Check | Measure | Limit (source) |
|---|---|---|
| footprint between mouth and crown | tape clearance, m | > 0 |
| rim length | sum of rim edges − footprint length, m | 3 mm (assumed, AGENTS.md sewn edges) |
| attachment ease | largest \(|e_j|\): rim minus marked line between two match marks, m | 3 mm (assumed, AGENTS.md sewn edges) |
| skin seam match | largest length difference of the two sides of a seam (every tier), m | 3 mm (assumed) |
| split seam match | largest length difference of a piece's top and the bottom of the piece above it, m | 3 mm (assumed) |
| seam flattening | largest relative difference of a flat seam edge from its 3D seam | 2 % (assumed) |
| area distortion | largest relative difference of a piece's flat and designed area | 1 % (assumed) |
| cap seam match | panel tops summed − the cap's edge, m (mesh shapes; a parametric tip disc is a circle of the tops' radius) | 3 mm (assumed) |
| feed hole inside footprint | — | inside (every hole: the centred one and each extra one) |
| feed hole clear of seams | distance from the hole's finished edge to the nearest finished seam of its panel (both gore seams, both row seams), m | \(w_{hole\,tape} + \max a_{row}\): the hem band beside the fell (assumed rule, design values; 50 mm without a design) |

A hole that fails the last check can be moved by `clear_feed_hole`: centres on a 10 mm grid
over the hole's panel (tape position and fraction across the gore) are kept where the
hole clears every seam by the required distance, and the nearest of them in the panel
pattern whose hole lies wholly inside the footprint is taken. The hole under the base
point moves only with the shape.

### Attachment ease

The rim is sewn to the footprint line marked on the **flat** envelope panels, not to
the designed surface. A panel's pattern coordinates are
\(x = 2\,a\,w(s)\), \(y = s - s_\text{row}\) (fraction \(a\) of the flat gore
width \(2w(s)\) from the centreline, tape position \(s\)), and the flat gore is wider
than the hoop arc \(r\,\Delta\theta\) of the load-tape surface because it carries the
lobe's bulge. So the marked line differs from the rim by an *ease* that the builder
works in between match marks. With \(R(\phi)\) the rim length on the flat skin pieces and
\(H(\phi)\) the marked-line length in the panels' pattern coordinates from \(\phi = 0\)
(\(\phi\) round the shape's axis; 48 steps per mark interval plus the vertices of a
free-form rim; a step crossing a piece or panel boundary uses its 3D length), the rim
marks sit at \(\phi_j = 2\pi j/n\) and the envelope marks at \(\psi_j\) with

\[
H(\psi_j) = R(\phi_j)\,\frac{H(2\pi)}{R(2\pi)} ,
\]

so the marks divide the marked line in the proportions in which they divide the rim, and
every interval eases the same fraction of its length:

\[
e_j = \bigl(R(\phi_{j+1}) - R(\phi_j)\bigr)\Bigl(1 - \frac{H(2\pi)}{R(2\pi)}\Bigr).
\]

The flat panel is longer than the surface across a gore and shorter along it, so the
local difference changes sign round the rim. With the envelope marks at the same angles as
the rim marks (\(\psi_j = \phi_j\)), one interval could take several times the average: on
an 8-gore envelope a 0.5 m radius dome low on the envelope eased 4.7 mm into one 10 cm
interval (−9 mm in total), above the 3 mm limit. With even marks every interval of that
dome eases the same fraction of the total, under the limit. The envelope marks move along
the footprint by a small fraction of a mark interval (on a full-size eye pod at most
0.46°, an antenna 1.5°). More match marks per piece shorten the intervals further. The
build pack lists the rim and the marked lines as a sewn pair with the total ease, so the
output QA checks the files against it.

## Free-form shapes from a mesh

A `FreeformShape` is a closed triangle mesh in its own frame: \(z\) along the axis,
\(x\) up the tape, origin at the base point. It is placed with the same axis frame as
the parametric shapes and **clipped at the envelope**. Every edge whose ends lie on either
side of the envelope is cut where the signed distance is zero (bisection to
\(10^{-7}\) m), and the part inside is dropped. The cut edge is the footprint; it must be
one loop turning once round the axis. The point where the axis leaves the mesh (the
*pole*) is inserted as a vertex. The skin is then cut along the half-planes
\( \phi_j = 2\pi j/M - \pi/M \), so every panel is a disc bounded by the footprint, two seams
and the pole (or the cap's edge, see [Caps](#caps)).

### Horizontal splits of a mesh shape

A mesh shape has no meridian, so its splits are heights along its axis (ADR-0069): split
\( i \) at fraction \( f_i \) is the plane

\[
(\mathbf{x} - \mathbf{P}_0)\cdot\mathbf{a} = h_i = f_i\,H, \qquad
H = (\mathbf{x}_{pole} - \mathbf{P}_0)\cdot\mathbf{a},
\]

square to the axis \( \mathbf{a} \) through the base point \( \mathbf{P}_0 \), with
\( H \) the height of the pole (where the seam line leaves the mesh). The clipped and
seam-cut skin is cut along every plane (the same edge cut as the seams, both sides kept),
each triangle goes to the tier of its centre's height, and each tier's panel is checked to
be a disc bounded by its bottom (the footprint at the rim tier, else the split below), its
two seams and its top (the split above, or at the top tier the cap's edge or the pole) and
flattened as above, so both sides of every split keep their 3D length. A split must lie
above the footprint all round (\( h_i > \max z_{rim} + 0.01H \); a leaning shape's
footprint climbs up one side) and below the cap (\( h_i < \min z_{cap} - 0.01H \));
otherwise the shape says between which percentages it may lie. The sub-model shares the
nodes of every split between the pieces above and below it (seams `split 1`, ...), as for
the parametric shapes. Splitting changes no designed surface: the pieces' 3D areas add
up to the unsplit skin's (a test).

A split that follows the footprint or is set per seam (ADR-0070) is the level set

\[
g_i(\mathbf{x}) = z(\mathbf{x}) - \Bigl(z_{rim}(\phi) + f_i(\phi)\,\bigl(H - z_{rim}(\phi)\bigr)\Bigr) = 0,
\]

with \(z\) the height along the axis, \(\phi\) the angle round the seam line and
\(z_{rim}(\phi)\) the footprint's height there (interpolated round the rim). The skin is
cut along it by bisection on each crossed edge, triangles go to the tier given by the
signs of all \(g_i\), and the split must stay 1 % of \(H\) above the footprint (or the
split below) and below the cap all round. A 35° leaning test ellipsoid, whose footprint
climbs to 63 % of its height, takes a footprint split at 30 %.

**Moved meeting point (ADR-0053).** With plan fractions \( (a, u) \) the seam line is moved
off the axis to \( \mathbf{c} = \mathbf{P}_0 + R\,(u\,\mathbf{b}_1 - a\,\mathbf{b}_2) \),
parallel to it, \( R \) the mesh's widest distance from the axis seen from above
(`FreeformShape.widest_radius`, `seam_centre`). The pole, the half-planes, the cap's
cylinder and every angle round the shape are taken about that line, so the panels meet
where it leaves the mesh, at \( R\,(a, u) \) seen from above
(`tests/unit/test_meeting_point.py`, to 10\(^{-9}\)). The footprint must still turn once
round the line, and every panel stay a disc, or the shape says so; on the line through
the base point (0, 0) the panels are bit-identical to before.

**Flattening** [Levy, Liu]. Each panel is mapped by least-squares conformal maps, then
by as-rigid-as-possible iterations that fit every triangle's best rotation and solve the
cotangent-weighted Laplace system

\[
\min_{\mathbf{u}} \sum_t \sum_{(i,j)\in t} c_{ij}
\lVert (\mathbf{u}_i - \mathbf{u}_j) - R_t(\mathbf{x}_i - \mathbf{x}_j) \rVert^2,
\]

with the seam and footprint edges weighted up. In 2D the best rotation of each triangle has
a closed form: for its weighted covariance
\( C = \sum c_{ij}\,\Delta\mathbf{u}\,\Delta\mathbf{x}^T \),
\( \theta = \operatorname{atan2}(C_{10} - C_{01},\ C_{00} + C_{11}) \), the rotation an SVD
of \(C\) gives once its reflection is removed. The starting conformal map is solved
directly from its normal equations (sparse LU). The boundary is then rebuilt with
every edge at its exact 3D length. Its edge directions come from that solution, and the
closure gap is removed by the least-norm change of the edge angles, which changes no
length. The interior is relaxed again with the boundary held. Footprint and seams
keep their true lengths and both sides of every seam match exactly. The strain of
flattening a doubly curved panel goes into its interior and is reported as *area
distortion* and *edge strain* (largest relative change of a triangle side, limit 2 %,
assumed).

The sub-model meshes every flat panel round the footprint nodes like the parametric
shapes. Its interior nodes start on the mesh (barycentric in the flat panel), and every
triangle rests in its flat panel. No faceting correction is applied: the mesh is taken as
the designed surface.

## Caps

**Shaped caps (ADR-0054).** A cap may have another outline than a circle, seen from above
round the point where the panels meet (`envelopelab.features.crown`): the footprint or an
imported outline (centred on its area centroid, widest width the cap diameter), an
ellipse or a polygon. As one closed star-shaped polygon \( \mathbf{v}_i \) its radius in
plan direction \( \theta \) is the exact ray-edge intersection

\[
r(\theta) = \frac{\mathbf{v}_i \times (\mathbf{v}_{i+1} - \mathbf{v}_i)}
{\mathbf{d}(\theta) \times (\mathbf{v}_{i+1} - \mathbf{v}_i)}, \qquad
\mathbf{d} = (\cos\theta, \sin\theta),
\]

and a point is inside the cap when \( |\mathbf{q}| < r(\theta) \), \( \mathbf{q} \) its
plan position from the meeting point. The cap is the skin inside that prism along the
axis: each meridian of a dome or revolved shape ends where it leaves it (the crossing
nearest the tip, bisected to `ROOT_TOLERANCE`; within 10 µm of the outline,
`tests/unit/test_crown_cap.py`), and the patch above is meshed (96 edge points plus every
seam's top and every corner of the outline, 12 rings) and flattened like a mesh cap, so
its edge keeps the gores' top lengths. A mesh shape's cap is cut by the prism instead of
the cylinder below. The designed skin is unchanged; only where the cap is cut changes.
A doubly curved cap cannot lie flat: with its edge at true length its flat area is less
than its designed area (about \( 7\,\% \) for a spherical cap of half-angle
\( 30^\circ \)), which the area distortion check reports.

Pieces that meet in a point are hard to sew: \(M\) seams and \(M\) seam allowances pile
up in one spot. Balloon practice sews their tops round a circle of measurable diameter
instead, closed by a round *cap*. A shape that would otherwise come to a point (a dome, a
revolved profile ending on the axis, a pointed tube, a mesh) can therefore be closed by a
cap of radius \(r_c\) (`cap_radius`; 0 keeps the point).

**Parametric shapes.** The meridian stops where it last comes in to \( \rho = r_c \), and a
flat disc of radius \(r_c\) closes it (the tip disc of a tube). A dome stops at
\( \omega_c = \arccos(r_c/a) \), at height

\[
\zeta_c = h\sqrt{1 - (r_c/a)^2};
\]

a pointed tube becomes the frustum to \( r_t = r_c \) over \( L(1 - r_c/r_b) \). The disc is
flat, so the cap takes the point off the designed shape: the designed height drops by
\( h - \zeta_c \) and the inflated top is as flat as the disc's strain allows.

**Mesh shapes.** The part of the mesh round the pole inside the cylinder \( \rho = r_c \)
about the axis is cut off (crossings found by bisection along each edge, where
\( \rho \) is convex, to \(10^{-7}\) m relative to the cap). Only the part joined to the
pole is cut, so a narrower neck lower down stays whole. The cap is flattened like a panel,
its edge at its true 3D length; the panels end on that edge and the *cap seam match*
check compares the tops with it. The designed surface is unchanged (the cap is the mesh's
own top), but a doubly curved top cannot be flattened exactly: held at its edge's true
length, the flat cap is smaller in area than the top it stands for (*area distortion*
check), so it flattens the inflated top as above.

**Automatic diameter (projects).** A project shape's `cap_diameter` is None (automatic),
0 (a point) or a chosen diameter. The automatic one gives each of the \(M\) pieces a top
at least \( w_{top} = 100 \) mm wide (assumed: a top that can still be sewn and taped),

\[
d = \frac{M\,w_{top}}{\pi},
\]

at most half the base diameter (assumed): 637 mm for 20 panels, 509 mm for 16.

**Sub-model.** The panels share the nodes of the cap's edge with the cap, which is meshed
as one more piece and sewn round by the `tip seam`. A parametric cap rests in its flat
disc but its nodes start on the pointed shape it replaced, so the solve starts taut near
the inflated shape instead of from a slack flat disc; a mesh cap starts on the mesh.

**What to expect.** A flat cap on a curved top cannot take the curvature without
stretching. At envelope pressures the cloth hardly stretches, so the top flattens and the
cloth round the cap's edge wrinkles. The preview solver converges more slowly there, and
not at all for some caps and mesh sizes (measured: a 16-gore dome of
\(a = 0.8\), \(h = 0.6\) m converged with \(r_c = 0.25\) m at 0.15 m elements, but not with
\(r_c = 0.4\) m; the flat tube tip disc behaves the same). An unconverged solve is
reported as such, never as a result. A free-form test shape (16 panels, 1.10 m high)
converged 6 mm (0.6 %) lower than designed with \(r_c = 0.10\) m and 14 mm (1.2 %) lower
with \(r_c = 0.15\) m, within its cap's sagitta. How many iterations a slow case needs can
depend on rounding: the 0.15 m cap took 111,000 or 283,000 iterations when a handful of
nodes were numbered differently.

## Sub-model with an as-cut skin

`primitive_appendage` builds an `AppendageSpec` with `skin_mode="designed"`. The skin
factory triangulates every cut piece **in its own flat coordinates** around the footprint
nodes of the host mesh. Seam, rim, split, tip and apex nodes are shared between the
pieces that meet there, and interior nodes start on the designed shape through the
inverse of the piece's development. Every triangle therefore rests in the cut cloth and
the seams are mesh lines. A node on a horizontal split keeps its meridian arc length
\(u\) and angle \(\phi\), so the tier below (\(t = 1\)) and the tier above (\(t = 0\)) share
it; each split is a seam of its own (`<name>:split <i>`). Unequal pieces get nodes on the
cap's edge and on each split in proportion to their widths.

**Faceting correction.** A flat triangle stands in for a patch of curved cloth: its sides
are chords of the designed surface, but the cut cloth between its corners follows the
surface. Rest lengths taken straight from the pattern would leave an excess of about
\( (\kappa h)^2/24 \) (0.2 % for 0.2 m elements on a 1 m dome). That is far more than the
fabric strain under envelope pressure (about \(10^{-4}\)), and the solver would report it
as slack cloth. Each flat side length is therefore scaled by chord / arc of the same path
on the designed surface. This keeps the pattern's own strain, removes the faceting excess,
and tends to 1 as the mesh is refined.

**Host.** The host patch is the true envelope (`EnvelopeHost`) in the chart
\( u = r(s)\,\Delta\theta,\ v = s - s_0 \) (true hoop and meridian arcs). The skin's rim
and the host footprint therefore have the same length. The load tapes on the gore seams,
and optionally the row seams, cross the patch. The far-field prestress of the patch uses
the local radii at the base point (\(R_1\) from the meridian's curvature over
\( \pm 0.25 \) m, \( R_2 = r/\cos\beta \)) in the membrane theory of shells of revolution.
Where the meridian is straight over that window (a turn below \(10^{-9}\) per m, assumed;
for example between the control points of a profile of straight segments) the envelope
is locally a cone and \(R_1 = \infty\): the prestress is then the exact membrane state
of a pressurised cone, \(N_\theta = p R_2\), \(N_m = p R_2/2\) (benchmarked on a conical
flank in [the validation page](../validation/special-shape-primitives.md)). Only an
envelope that curves inward round the base point is refused.

**Footprint nodes on the designed footprint.** The skin rim and the host footprint share
their nodes, and every rim node rests on its piece's flat rim at the point of the designed
footprint it stands for. The host mesh adds footprint nodes of its own where a host tape
crosses the footprint. On the straight segment between two sampled nodes such a node would
lie up to the segment's sagitta \( L^2/(8\rho) \) inside a curved footprint (\(L\): segment
length, \(\rho\): footprint radius of curvature; up to 10 mm, measured, on a 9 m long
teardrop pod at 0.25 m mesh size), and the skin next to it would rest up to 20 % longer
or shorter than it sits before any pressure is applied. `primitive_appendage` therefore
passes the designed footprint, sampled densely
(`AppendageSpec.footprint_curve`, `FOOTPRINT_CURVE_SAMPLES` per piece), and the nodes where
the skin seams end (`footprint_fixed`). The builder moves every crossing onto the curve
together with the tape vertex it shares, keeps every footprint segment one element, and
lets a crossing within \(0.3\,h\) of a seam end meet the footprint at the seam end. The
tape then meets the rim up to \(0.3\,h\) from its true crossing (\(h\): mesh size), a
small error in the host's load path in exchange for an unstrained skin. Imported pods
(build packs) give no curve: their footprint polyline is the marked line itself.

**Feed holes.** A shape is fed through a hole under its base point
(`feed_hole_radius`) and any number of extra holes anywhere inside the footprint
(`feed_holes`, each given by its tape position, azimuth and radius). Every hole is a hemmed
opening of the host patch at its chart position and feeds the chamber. A fed shape needs
at least one hole.

**Assumptions.** Seam allowances, stitching and tape widths are not modelled as material.
The patch edge is held on the designed envelope (keep the margin at least half the
footprint size). The tip disc of a tube, and every cap, is flat as cut.

## What the solver shows

At hot-air envelope pressures (tens of Pa) fabric strains are of order \(10^{-4}\). Any
difference of a cut pattern from its designed shape larger than that leaves cloth the
pressure cannot take up. The preview solver reports it as wrinkled (uniaxially tensioned)
skin and as a shape that differs from the design. In the
[mesh study](../validation/special-shape-primitives.md), a 16-gore dome stands under 1 %
taller than designed, and taller than the same model with its skin resting in the designed
shape. Read the projected height and the inflated shape as the prediction. The wrinkled
fraction depends on the mesh and is an indicator only.

## Shape groups

Several shapes can form one object (`group`, `envelopelab.project.shape_groups`). A
member's base point is at gore position \( g = n - \tfrac12 + a \) (gore number \(n\),
fraction \(a\) across from the centreline) and tape position \(s\). Moving the group maps
\( g' = (g + \Delta g) \bmod N \), \( s' = s + \Delta s \) for every base point and feed
hole. A turn \( \Delta g \) is a rotation about the envelope's axis, a symmetry of the
surface of revolution, so a whole-gore turn leaves every pattern unchanged (tested). A
shift along the tape keeps each shape but not the arc between members, which scales
about as \( r(s')/r(s) \).

Mirroring in the meridian plane at \( g_m \) maps \( g' = 2g_m - g \) and reverses every
direction round the shape's own axis: lean direction \( \psi' = -\psi \), seam turn
\( \phi'_{off} = -\phi_{off} \), panel widths \( w_1, w_M, \dots, w_2 \) (piece 1 stays
centred on the seam turn), and a mesh's \( y' = -y \) with every triangle turned over. The
mirrored shape's pattern is the mirror image of the original's (equal piece areas and
footprint length, tested). Groups have no pattern, check or simulation of their own;
members that touch are not joined or checked against each other.

**Symmetry axes and mirror twins** (`envelopelab.project.symmetry`, ADR-0043). A named
axis stores \( g_m \). A twin is stored in full as the mirror image of its source across
its axis, so its pattern, checks and simulation are those of an ordinary shape. After
every edit of the shapes or axes the link is restored: an edit that changed a twin but
not its source is first carried to the source (the mirror of the edited twin), then
every twin is made the mirror image of its source again. Mirroring twice gives the
shape back to within the stored rounding (\(10^{-6}\) of a gore width; tested over random
placements, lean directions and panel layouts). Moving a group by \( \Delta g \) also
moves the axes of its twins by \( \Delta g \), which keeps the pair a rigid copy of itself.

## Gore map

The Special shapes panel draws where every shape sits on a **gore map**
(`envelopelab.project.placement_map`): the gores side by side as cut, gore \(k\) the column
centred on \( x_k = (k + \tfrac12) W \) with \( W = 2 w_{max}(1 + 0.06) \), its outline
\( x_k \pm w(s) \) up the tape \( y = s \). A point at gore position \(g\) and tape position
\(s\) is drawn at \( x = x_k + 2(g - k - \tfrac12)\,w(s) \), \( y = s \) with
\( k = \lfloor g \rfloor \bmod N \): the panel's own \(x\) for lobe gores, the same fraction
across the gore's half width for flat-chord rows (their seam bows are not drawn).
Dragging on the map inverts this (`map_to_placement`, tested as a round trip). A
footprint that crosses a seam is drawn in each gore it covers, broken at the seam; the
gaps between columns are only for display. A feed hole is drawn as a circle in the
tangent plane, its hoop extent divided by \(2w(s)\) at each height.

## Valid range

The footprint must stay on a part of the envelope that curves outward or is straight (a
cone) between the mouth and the crown, and be star-shaped about the base point. Bases larger than about a quarter of the
local envelope radius, and leans that make the skin touch the envelope again, are
rejected. Leans are limited to 75°.

## References

- [Levy] B. Lévy, S. Petitjean, N. Ray and J. Maillot, "Least squares conformal maps for
  automatic texture atlas generation", ACM Trans. Graph. 21(3) (2002) 362-371.
- [Liu] L. Liu, L. Zhang, Y. Xu, C. Gotsman and S. J. Gortler, "A local/global approach to
  mesh parameterization", Comput. Graph. Forum 27(5) (2008) 1495-1504.

- [Struik] D. J. Struik, *Lectures on Classical Differential Geometry*, 2nd ed., Dover
  (1988), sec. 2-1 and 2-8 (surfaces of revolution; developable cones and cylinders).
- [Pagon] W. W. Pagon, "Gore patterns for balloons and airship envelopes", in
  *Scientific Ballooning Handbook*, NCAR TN-99 (1975), sec. 7.
- S. P. Timoshenko and S. Woinowsky-Krieger, *Theory of Plates and Shells*, 2nd ed.,
  McGraw-Hill (1959), sec. 105 (membrane resultants of shells of revolution).
