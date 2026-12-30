# ADR-0091: Numba is a required dependency; the relaxation loop stays as it is

- Status: Accepted (supersedes the "optional extra" part of ADR-0019 and ADR-0028)
- Date: 2026-12-30

## Context
ADR-0019 made the compiled solver kernel an optional extra, `fast`. An installation without
it works but relaxes many times slower, and nothing says why. The installation guide's
manual commands (`pip install -e ".[gui]"`) left it out. Python is 3.12 only (ADR-0057), for
which Numba has wheels on every platform of the CI matrix.

Two more ways to speed up the compiled loop were considered at the same time. After
ADR-0090 the loop runs for only about 600 iterations of a solve, 0.5–1.0 s of 3–5 s on a
2,656 m³ special-shape project:

* *Starting each triangle's wrinkle-direction search from its last direction.* An
  idealised version (one candidate, one step, no safeguard) saves 0.15–0.32 s per solve.
* *Several threads per solve.* They could shorten the same 0.5–1.0 s. The application
  already solves shapes side by side, one per core. Where neither TBB nor OpenMP is found,
  Numba's fallback threading layer (*workqueue*) also aborts the process when two threads
  enter parallel code at once.

## Decision
* `numba>=0.60` (BSD-2-Clause) is a normal dependency. The `fast` extra stays, empty, so
  that existing commands keep working.
* The NumPy path stays as the reference the kernels are tested against;
  `ENVELOPELAB_NO_JIT=1` selects it.
* The wrinkle search is not warm-started and a solve stays on one thread: the gain no longer
  pays for state in the physics kernel or for the risk to the application.

## Consequences
Every installation has the fast solver, and the tests of the compiled code always run. The
Numba version is recorded with the other dependencies in every result. Numba
and llvmlite add about 195 MB to an installation without the former extra. Results do not
change.
