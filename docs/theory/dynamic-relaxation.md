# Dynamic-relaxation preview solver

Modules: `envelopelab.solvers.model` (input), `envelopelab.solvers.membrane` (element),
`envelopelab.solvers.dynamic_relaxation` (solver), `envelopelab.solvers.results`
(post-processing), `envelopelab.materials.membrane` (fabric and tape properties). All
quantities are SI: m, N, Pa, kg, K; stress resultants in N/m, tape forces in N.

The preview solver predicts the **inflated equilibrium** of an envelope *as sewn*: the
flat (as-cut) shape of every triangle comes from the patterns, and the 3D shape, membrane
forces, tape forces and wrinkle zones follow from equilibrium with the internal pressure,
weight and applied loads. It is an interactive preview, not the final high-fidelity
verification solver (see [ADR-0004](../adr/ADR-0004-preview-solver-dynamic-relaxation.md)).

## Input model

| Item | Meaning | Unit |
|---|---|---|
| Triangles with rest coordinates \(X_a\) | flat as-cut geometry (from the rest model) | m |
| Grain direction per triangle | warp axis in the flat frame (the pattern's grain arrow) | – |
| Material zone per triangle | `MembraneMaterial` (warp/weft stiffness, strength, mass) | N/m, kg/m² |
| Cable sets (tapes) | tension-only bars on mesh edges, rest length = flat seam length | N, m |
| Seam lines | mesh edges checked for seam factor of safety | – |
| Node constraints | fixed or prescribed nodes (mouth ring, crown points, supports) | m |
| Symmetry planes | nodes kept on a plane | – |
| Point, line, distributed loads | dead loads (rigging, appendages, coatings) | N, N/m, Pa |
| Pressure closures | openings closed by an unmeshed cap (parachute, end cap) | – |
| Operating conditions | \(\rho_{amb}\), \(\rho_{int}\), mouth height, \(g\), extra uniform \(p_0\) | kg/m³, m, m/s², Pa |

`model_from_rest_model` builds the model from a build pack's rest model: grain and zone per
instance, one cable set per seam that has a `load_tape`, the mouth ring fixed and chosen
openings closed.

## Membrane element

Constant-strain triangles in the fabric axes (1 = warp, 2 = weft). With the rest
coordinates rotated into fabric axes,

\[
F = \sum_a x_a \otimes \nabla N_a, \qquad E = \tfrac12\left(F^\mathsf{T} F - I\right),
\]

the Green–Lagrange strain \(E\), exact for large rotations. The St. Venant–Kirchhoff
orthotropic law in resultant form is

\[
\begin{bmatrix} S_{11} \\ S_{22} \\ S_{12} \end{bmatrix} =
\frac{1}{1-\nu_{12}\nu_{21}}
\begin{bmatrix} E_1 t & \nu_{12} E_2 t & 0 \\ \nu_{12} E_2 t & E_2 t & 0 \\
0 & 0 & (1-\nu_{12}\nu_{21}) G_{12} t \end{bmatrix}
\begin{bmatrix} E_{11} \\ E_{22} \\ 2E_{12} \end{bmatrix},
\qquad \nu_{21} = \nu_{12} E_2 / E_1,
\]

with second Piola–Kirchhoff resultants \(S\) (N/m). Isotropic fabric is the special case
\(E_1 = E_2\), \(G_{12} = E/(2(1+\nu))\) (`MembraneMaterial.isotropic`). Nodal internal
forces are the energy gradient \(f_a = A_0\, F S\, \nabla N_a\); reported stresses are the
true (Cauchy) resultants \(\sigma = J^{-1} F S F^\mathsf{T}\), \(J = A/A_0\).

### Tension field (wrinkling)

Fabric carries tension but no compression. With the trial stress \(S^\ast = \mathbb{C}:E\)
and its principal values \(s_1 \ge s_2\), each triangle is

| State | Condition | Stress |
|---|---|---|
| taut | \(s_2 > 0\) | \(S = S^\ast\) |
| wrinkled | \(s_2 \le 0\), \(\varepsilon_{max} > 0\) | \(S = E_n\varepsilon_n\, n\otimes n + \kappa(S^\ast - E_n\varepsilon_n\, n\otimes n)\) |
| slack | \(s_2 \le 0\), \(\varepsilon_{max} \le 0\) | \(S = \kappa S^\ast\) |

with \(\varepsilon_{max}\) the largest principal strain, \(\varepsilon_n = n^\mathsf{T}En\)
and \(E_n = (v^\mathsf{T}\mathbb{C}^{-1}v)^{-1}\), \(v = (n_1^2, n_2^2, n_1 n_2)\), the
uniaxial stiffness along \(n\) with free lateral contraction.

The tension direction \(n\) of a wrinkled triangle maximises the uniaxial energy:

\[
n = \arg\max_{\varepsilon_n > 0} \tfrac12 E_n \varepsilon_n^2,
\qquad W^\ast(E) = \max_{\varepsilon_n > 0} \tfrac12 E_n \varepsilon_n^2 .
\]

\(W^\ast\) is the relaxed (tension-field) energy of Pipkin and Steigmann: the least energy
of the fabric over all wrinkling strains. By the envelope theorem its gradient is exactly
the uniaxial stress above, so the wrinkled law is the gradient of an energy. For isotropic
fabric \(E_n\) does not depend on \(n\) and the maximiser is the major direction of the
trial stress, so the law is the mixed stress–strain criterion of Kang and Im. For
orthotropic fabric the trial-stress direction is not the maximiser, and the stress it gives
is not the gradient of any energy. With the soft shear of coated nylon (shear stiffness
about 1/20 of the warp stiffness) that mismatch made dynamic relaxation cycle without
converging on wrinkled caps and domes; see
[ADR-0033](../adr/ADR-0033-energy-consistent-wrinkle-direction.md).

The maximiser is found per triangle (`envelopelab.solvers.membrane.wrinkle_direction`):
the best of the trial-stress direction, the major strain direction and 4 evenly spaced
angles, refined by Newton steps on \(\ln(\varepsilon_n^2/q)\), \(q = v^\mathsf{T}\mathbb{C}^{-1}v\),
with analytic derivatives (up to 8 steps, stopping below \(10^{-12}\) rad). The stress
depends on \(n\) to first order, so the angle is converged to round-off.

The stress is continuous across both state changes: at \(s_2 = 0\) the trial stress is
uniaxial along its major direction, which then maximises the uniaxial energy; at
\(\varepsilon_{max} = 0\) the uniaxial stress is zero. \(\kappa\)
(`slack_stiffness_ratio`, default \(10^{-3}\)) keeps a small stiffness in released
directions so slack fabric has no zero-energy modes; the residual compression it leaves is
at most \(\kappa|s_2^\ast|\) and is reported (`compression_residual` warning above
`wrinkle_tolerance`, default 1 % of the largest tension). Triangles in the wrinkled or
slack state are the **probable wrinkle zones**; the released compression
\(\max(-s_2^\ast, 0)\) is available as a field.

## Loads

Differential pressure (internal minus ambient) at height \(z\):

\[
\Delta p(z) = p_0 + (\rho_{amb} - \rho_{int})\, g\, \max(z - z_{mouth}, 0).
\]

It acts normal to the *current* surface (follower load). On a triangle with nodal
pressures \(p_a\), area \(A\) and unit normal \(n\) the consistent nodal forces are
\(f_a = (2p_a + p_b + p_c)\, A\, n / 12\) (exact for linear \(\Delta p\)). An opening in
`closures` is closed by a flat fan cap from the loop centroid; its pressure resultant is
transferred to the ring nodes in proportion to their tributary length. Fabric weight
\(m_A A_0 g\) and tape weight \(m_L L_0 g\) use rest area and rest length (dead loads).
Point loads (N), line loads (N/m of initial length) and distributed tractions (Pa of rest
area) are dead loads.

For an open envelope \(\oint \Delta p\, n\, dA = (\rho_{amb}-\rho_{int})\,g\,V\,\hat z\) (the
cap over the mouth carries zero pressure), so the pressure resultant equals the gross lift
\(L = V(\rho_{amb}-\rho_{int})g\); both are reported and compared.

## Tapes and cables

Tension-only bars: \(T = EA\,\max(L/L_0 - 1, 0)\) with \(EA\) in N. Tapes from a build pack
use the flat seam length as \(L_0\) (averaged over both sides), so a tape is exactly as
long as the fabric edge it is sewn to. The exception is a design whose vertical load tapes
are cut to the tape line (`tapes.vertical_length: tape_line`). There each vertical tape edge
gets its length along the gore axis, \(L_0 = |\Delta y|\), and every row's tape totals
the row's tape length within 1 mm. The longer gore edge is fabric eased onto the tape
([gore geometry](gore-geometry.md#vertical-tape-length)).

## Boundary conditions and reactions

Each node has a projector \(P_i\) onto its free directions: \(P_i = 0\) for a fixed node,
\(P_i = I - \hat m\hat m^\mathsf{T}\) for a node on a symmetry plane with normal \(\hat m\),
or the free axes of a partially constrained node. Prescribed positions are applied before
the first step. Reactions are the removed residual components,
\(r_i = -(I - P_i)R_i\), grouped by constraint name (a symmetry plane gets the component
along its normal).

## Dynamic relaxation

With fictitious time step \(\Delta t = 1\) and nodal masses \(m_i\):

\[
R = F^{ext}(x) - F^{int}(x),\qquad
v_i^{t+\frac12} = v_i^{t-\frac12} + \frac{P_i R_i^t}{m_i},\qquad
x^{t+1} = x^t + v^{t+\frac12}.
\]

**Masses.** \(m_i = \lambda \sum_j |K_{ij}| / 2\), the Gershgorin bound of the tangent
stiffness with the full (taut) material matrix, the geometric stiffness of the current
stress and an estimate of the pressure load stiffness (\(\lambda\) = `mass_factor`,
default 1). This is twice the explicit stability limit \(m_i \ge \sum_j|K_{ij}|/4\); the
tension field only lowers the true stiffness, so the bound holds in every state. Masses
are recomputed at each kinetic-energy reset.

**Kinetic damping** (default). The kinetic energy \(KE = \sum \tfrac12 m_i|v_i|^2\) is
tracked; when it decreases the peak has passed, the positions are moved back to the
estimated peak \(x^\ast = x^t - \tfrac12 v^{t-\frac12}\), velocities are set to zero and
the next step uses half an acceleration step. **Viscous damping** (`damping="viscous"`)
uses \(v^{t+\frac12} = [(1 - c/2)v^{t-\frac12} + R/m]/(1 + c/2)\).

**Warm starts.** `solve(..., initial_positions=previous.positions)` restarts from an
earlier equilibrium (constrained nodes keep their prescribed positions), which is how the
GUI updates the preview after a small design change.

**Starts from another mesh.** `envelopelab.solvers.multilevel.prolongate` carries a solved
shape onto a finer (or coarser) mesh of the same panels. Each fine node is located in a
coarse rest triangle of its own panel in the flat (as-cut) frame and takes the
barycentric interpolation of that triangle's solved positions,
\(x = \sum_k \lambda_k(u, v)\, x_k\). Interpolating in the flat frame keeps the fine rest
geometry consistent with the coarse strains; matching nearest points on the two 3D shapes
does not (their faceting differs, and on the generic fixture the start was 230 times the
load out of balance against 8 times with the flat-frame map). Fine nodes outside the
coarse panel outline take its nearest boundary point. Whether such a start shortens the
fine solve is measured in the [solver trial](../dev/solver-trial.md).

### Newton finish

Dynamic relaxation nears the equilibrium in a few hundred iterations but then creeps along
the soft directions of a wrinkled membrane for tens of thousands more. After 600
iterations (and again at 3,000, 15,000, …) `envelopelab.solvers.newton` therefore tries to
finish a kinetically damped solve with Newton steps (ADR-0090):

\[
(K + \mu M)\,\delta = P R(x),\qquad x \leftarrow x + \alpha\,\delta,\qquad
K = -\frac{\partial (P R)}{\partial x}.
\]

**Tangent.** Per triangle, with \(B_a = \partial E/\partial x_a\) and
\(D = \partial S/\partial E\),

\[
K_{ab} = A_0\left(B_a^\mathsf{T} D B_b + (\nabla N_a \cdot S\,\nabla N_b)\,I\right)
 - \frac{\partial f^p_a}{\partial x_b}.
\]

\(D = \mathbb{C}\) when taut and \(\kappa\mathbb{C}\) when slack. The wrinkled stress is the
gradient of \(W^\ast(E) = \max_\theta W(\theta, E)\), so its derivative at the maximising
direction is

\[
\frac{\partial^2 W^\ast}{\partial E^2} = \frac{v v^\mathsf{T}}{q}
 - \frac{W_{E\theta} W_{E\theta}^\mathsf{T}}{W_{\theta\theta}},\qquad
W_{E\theta} = \Bigl(\frac{\varepsilon_n'}{q} - \frac{\varepsilon_n q'}{q^2}\Bigr) v
 + \frac{\varepsilon_n}{q}\,v',
\]

times \(1 - \kappa\), plus \(\kappa\mathbb{C}\). The second term is the turning of the
wrinkles (\(W_{\theta\theta} < 0\) at a maximum). The pressure term holds the turning and
stretching of the surface and the hydrostatic gradient; taut tapes add
\((EA/L_0)\,uu^\mathsf{T} + (T/L)(I - uu^\mathsf{T})\). The change of the load a closure cap
hands to its ring is left out, which affects the speed of the steps, not the result.

**Steps.** The shift \(\mu\) of the fictitious masses \(M\) starts at \(10^{-3}\) and falls
to zero as full steps succeed. A factorization with a non-positive pivot is discarded and
\(\mu\) raised, so each step goes down the energy; \(\alpha\) is cut while the force along
the step has clearly reversed. The matrix is factorized in a nested-dissection order of
the nodes, which keeps fine meshes affordable.

**Accepted states.** The convergence criterion below is applied to the same force
evaluation as in dynamic relaxation. A converged state is accepted only if its own tangent
has positive pivots, that is, if the equilibrium is stable. Where there is one stable
equilibrium near the start, both methods find it. A model loaded past collapse, such as a
folded tube, can have several; which one a solve reaches then depends on the path, down to
round-off, with or without Newton steps. If the steps do not get there,
dynamic relaxation goes on from where it was. `SolverSettings(newton=False)` relaxes to the
end. The steps are counted in `iterations` and reported as `newton_steps`.

### Implementation of the element evaluation

Each iteration evaluates every triangle's deformation gradient, strain, tension-field
stress, internal corner forces and consistent pressure loads, and sums them onto the
nodes (`envelopelab.solvers.kernels.element_forces`). This runs as one
loop compiled by Numba (ADR-0019, ADR-0091). The vectorized NumPy functions of
`envelopelab.solvers.membrane` are the reference, used with `ENVELOPELAB_NO_JIT=1`. The two give the same forces to
round-off (relative 1e-12, `tests/unit/test_solver_kernels.py`), so the choice changes
only run time.

The whole iteration also runs compiled (ADR-0028). That includes the step,
kinetic-energy resets with their new masses, tapes, closures, the projection and the
residual. It returns to Python every `progress_interval` iterations for the progress
report, cancellation and time limit. The Python loop is the reference. Forces and masses
agree to 1e-12 relative and short runs follow the same trajectory
(`tests/unit/test_compiled_iterations.py`). Over a long solve, round-off can change the
iteration count by a few percent, but not the equilibrium.

## Convergence criteria

| Status | Meaning |
|---|---|
| `converged` | \(\lVert P R\rVert_2 / \lVert F^{ext}\rVert_2 <\) `tolerance` (default \(10^{-6}\), AGENTS.md) |
| `max_iterations` | iteration limit reached |
| `time_limit` | wall-time limit reached |
| `cancelled` | the `CancellationToken` was set (checked every `progress_interval` iterations and after every Newton step) |
| `diverged` | NaN or relative residual above \(10^8\) |

Every status other than `converged` adds an **error**-level `not_converged` warning and the
result metadata says "NOT CONVERGED – not a valid result"; factors of safety from such a
result report `not converged` instead of pass/fail. The residual history is sampled every
`progress_interval` iterations.

Other findings: `unconstrained` (error, no constraint or symmetry plane),
`temperature_exceedance` (error, internal temperature above a fabric's service limit),
`large_strain` (warning, major strain above 10 %), `compression_residual` (warning),
`wrinkles` and `tape_slack` (info).

## GUI integration

`SolverJob(model, settings, progress).start()` runs the solve on a worker thread;
`cancel()` sets the token, `done()` polls, `result(timeout)` waits. Progress callbacks run
on the worker thread (a Qt GUI forwards them with a queued signal). The solver itself holds
no global state and never blocks the caller's thread.

## Post-processing

`envelopelab.solvers.results` provides fields for heat maps (displacement from the initial
guess, pressure, principal and warp/weft/shear resultants, strains, area ratio, wrinkle
state, released compression, tape tension), the deformed mesh (OBJ export), the global
force-balance table, factors of safety and a JSON export (`envelopelab.preview-result`
v1) with units and metadata.

Factors of safety: fabric zone \(N_{ult}/\max N\) along warp and weft separately; seam
\(\eta\min(N_{ult,warp}, N_{ult,weft}) / \max N_{nn}\) with \(N_{nn}\) the resultant normal
to the seam edge and \(\eta\) the seam efficiency; tape \(T_{ult}/\max T\). The required
factor defaults to 5 (tagged *assumed*: take it from the applicable airworthiness code).

The 3D view colours a run by the same fabric factor per triangle,
\[ \mathrm{FoS}_{warp,i} = \frac{N_{ult,warp}(z_i)}{N_{warp,i}}, \qquad
   \mathrm{FoS}_{weft,i} = \frac{N_{ult,weft}(z_i)}{N_{weft,i}} \]
with \(z_i\) the material zone of triangle \(i\)
(`envelopelab.solvers.results.triangle_factors_of_safety`); a yarn direction with no
tension gets \(\infty\). The smallest value over a zone's triangles is that zone's factor
above, so the colours and the factor-of-safety table always agree. Valid for the same
assumptions (uniaxial strength per yarn direction, no biaxial or shear failure
criterion); seams and tapes are not coloured. Check: on a pressurized sphere
\(N = pr/2\) in every direction, so \(\mathrm{FoS} = 2N_{ult}/(pr)\) (unit test
`test_triangle_fos_of_a_pressurized_sphere_matches_hand_calculation`, within 2 %). It
needs the warp/weft resultants, which only the preview solver reports and which runs
store from this version on (ADR-0035).

## Assumptions

- Membrane only: no bending stiffness; fabric folds and wrinkles are represented by the
  tension-field state, not resolved geometrically.
- Linear elastic, small strain (< 10 %) fabric; no creep, hysteresis, temperature-
  dependent stiffness or porosity.
- Constant strain per triangle; stresses are element averages.
- Static gas with uniform internal and ambient densities; no dynamic (wind, burner) pressure.
- Seam allowances are folded away; seams do not add stiffness or mass except through tapes.
- Tapes are straight bars between nodes, tension only, attached at every node they pass.
- Closures (parachute, end caps) are flat rigid caps that pass their pressure to the ring.

## Limitations

- The position of wrinkled fabric between tapes, and of the tapes crossing it, is only
  weakly determined by equilibrium. Maximum displacements there are **not** mesh-converged:
  on the generic spherical envelope a 425 mm mesh moved them by 9–12 % against 600 mm,
  while volume and crown rise changed by 0.15 % and 1.3 % (see
  [preview solver benchmarks](../validation/preview-solver-benchmarks.md)).
- Fine meshes with large wrinkled regions converge slowly: the 425 mm mesh (5 028 nodes)
  needed about 90 000 iterations (25 min) against about 10 000 at 600 mm.
- Fabric eased onto tapes cut to the tape line is slack along the tape. Where it is also
  without hoop tension and nearly without pressure, just above the mouth, it has no
  determinate position. The 8-gore generic fixture (up to 4.5 % ease there) does not
  converge at 800 mm with such tapes. The 20-gore full-size fixture (0.7 %) converges at
  800 and 1600 mm.
- Explicit iterations grow roughly linearly with the number of elements across the
  envelope; very fine meshes are slow in pure NumPy.
- No contact (fabric self-contact, basket, ground), no dynamic response, no deflation.
- Cross-checked against the CalculiX verification solver on the generic envelope (see
  [verification solver](verification-solver.md) and
  [preview vs CalculiX](../validation/preview-vs-calculix.md)).

## Valid range

Envelopes and scale models from about 0.3 m to 40 m, internal overpressures up to a few kPa,
fabric strains below 10 %, meshes with well-shaped triangles (quality \(\ge 0.3\)).

## References

- M. R. Barnes, "Form finding and analysis of tension structures by dynamic relaxation",
  *Int. J. Space Struct.* 14 (1999) 89–104.
- B. H. V. Topping and P. Iványi, *Computer Aided Design of Cable Membrane Structures*,
  Saxe-Coburg (2007), ch. 3.
- P. Underwood, "Dynamic relaxation", in *Computational Methods for Transient Analysis*,
  North-Holland (1983) 245–265.
- S. Kang and S. Im, "Finite element analysis of wrinkling membranes", *J. Appl. Mech.* 64
  (1997) 263–269.
- R. K. Miller and J. M. Hedgepeth, "An algorithm for finite element analysis of partly
  wrinkled membranes", *AIAA J.* 20 (1982) 1761–1763.
- A. C. Pipkin, "The relaxed energy density for isotropic elastic membranes", *IMA J. Appl.
  Math.* 36 (1986) 85–99.
- D. J. Steigmann, "Tension-field theory", *Proc. R. Soc. Lond. A* 429 (1990) 141–173.
- J. Bonet and R. D. Wood, *Nonlinear Continuum Mechanics for Finite Element Analysis*,
  2nd ed., Cambridge University Press (2008).
- R. M. Jones, *Mechanics of Composite Materials*, 2nd ed., Taylor & Francis (1999).
- H. M. Irvine, *Cable Structures*, MIT Press (1981).
- E. H. Mansfield, *The Bending and Stretching of Plates*, 2nd ed., Cambridge University
  Press (1989), ch. 10.
