# ADR-0090: The preview solver finishes with Newton steps

- Status: Accepted
- Date: 2026-12-30

## Context
Dynamic relaxation nears the equilibrium in a few hundred iterations, then creeps along the
soft directions of a wrinkled membrane. On a 2,656 m³ special-shape project at the default
mesh, the envelope (5,720 nodes) needed 9,400 iterations and its shapes (3,300–3,400 nodes)
31,000 to 88,000, up to a minute and a half each on one core.

The [solver trial](../dev/solver-trial.md) tried Newton's method and found it stalling on
meshes of 800 mm and finer. Two things have changed or were done differently here. The
tension field is now energy-consistent (ADR-0033), so its exact tangent exists and is
symmetric. And the steps are controlled by the energy, not by the residual: near a
wrinkled equilibrium the residual has to rise before it can fall, and a prototype that
required it to fall stalled as in the trial.

Also tried on the same project: a smaller `mass_factor` of 0.6 (20–25 % fewer iterations,
half-way to the stability limit), viscous damping (slower) and Anderson extrapolation (no
gain on two of the shapes). None is needed with the Newton steps, so the relaxation itself
is unchanged.

## Decision
* A kinetically damped solve tries a Newton finish (`envelopelab.solvers.newton`) after 600
  iterations and, if that does not succeed, again after 3,000, 15,000 and 75,000. Solves
  that converge within 600 iterations are unchanged, bit for bit.
* The tangent is exact, including the turning of the wrinkles and the follower pressure,
  except for the change of the load of closure caps. It is factorized with SciPy's SuperLU
  in a nested-dissection order. No new dependency.
* A result meets the same conditions as before: the same residual from the same
  force evaluation decides convergence, steps only go down the energy, and a state is
  accepted only if its tangent has positive pivots (a stable equilibrium).
* If an attempt fails, dynamic relaxation goes on from the state it had, so nothing that
  converged before stops converging.
* `SolverSettings.newton` (default true) turns it off. The steps are counted in the
  iterations and reported as `newton_steps` in the convergence metadata.

## Consequences
One core per solve, before and after, on the project above:

| Model | Nodes | Iterations | Time |
|---|---|---|---|
| Envelope | 5,720 | 9,422 → 612 | 17.9 → 3.2 s |
| Antenna | 3,336 | 88,030 → 642 | 88 → 3.7 s |
| Eye pod | 3,436 | 31,218 → 654 | 23 → 5.1 s |

Positions agree within 0.011 mm (the relaxed ones were themselves only converged to
\(10^{-6}\)); stresses within 2.5e-5 and tape tensions within 2.4e-6 of their maximum;
the envelope's volume agrees within 1e-8 and every wrinkle state is
the same. Every benchmark and golden value is
unchanged. An envelope mesh of 23,200 nodes (250 mm) converges in 23 s.

A model with several stable equilibria has no single answer, with either method. A test tube
pulled sideways past its collapse has two, 0.53 m apart at the worst node, and relaxation
alone switches between them when its start moves by 1e-12 m. The Newton finish neither
causes nor removes this, and the solver does not detect it. The project above does not
behave like this: starts disturbed by up to 1 mm return to the same shapes within 0.011 mm.

A Newton step costs about as much as 40 to 110 relaxation iterations, and a failed attempt costs
at most 200 of them. A wrong tangent cannot give a wrong result, only a slow or a failed
attempt; `tests/unit/test_newton.py` compares it with finite differences.
