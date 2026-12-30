"""Newton finish of the preview solver (ADR-0090): the tangent is the derivative of the
force, the result is the equilibrium dynamic relaxation finds, and anything else falls back
to relaxation."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest
from test_compiled_iterations import MODELS, _perturbed

import envelopelab.solvers.dynamic_relaxation as dr
from envelopelab.materials.membrane import MaterialValue, MembraneMaterial
from envelopelab.solvers import newton
from envelopelab.solvers.dynamic_relaxation import CancellationToken, solve
from envelopelab.solvers.membrane import SLACK, TAUT, WRINKLED, tension_field
from envelopelab.solvers.model import (
    NodeConstraint,
    OperatingConditions,
    PointLoad,
    SolverModel,
    SolverSettings,
)
from envelopelab.validation.meshes import cylinder, sheet

#: Ripstop-like: soft in shear, so the wrinkle direction is not the trial stress's.
RIPSTOP = replace(
    MembraneMaterial.isotropic("ripstop", 1.0e5, 0.3, areal_mass=0.05),
    stiffness_weft=MaterialValue(8.0e4, "N/m", "assumed"),
    shear_stiffness=MaterialValue(5.0e3, "N/m", "assumed"),
)


def _wrinkled_tube() -> SolverModel:
    """A pressurized ripstop tube, fixed below and pulled sideways: taut and wrinkled.

    The pull stays below the tube's collapse. At three times the pull it folds into one of
    two stable shapes, and round-off decides which, for either method."""
    mesh = cylinder(1.0, 3.0, 24, 10)
    top = mesh.node_sets["top"]
    return SolverModel.uniform(
        mesh.positions,
        mesh.triangles,
        mesh.rest_uv,
        RIPSTOP,
        OperatingConditions(1.2, 1.2, uniform_pressure=50.0, self_weight=False),
        constraints=[NodeConstraint("bottom", mesh.node_sets["bottom"])],
        point_loads=[PointLoad("pull", top, np.array([2.0, 0.0, 6.0]))],
    )


def test_material_tangent_is_the_derivative_of_the_stress() -> None:
    rng = np.random.default_rng(5)
    m = 300
    c = np.broadcast_to(RIPSTOP.plane_stress_matrix(), (m, 3, 3)).copy()
    ci = np.asarray(np.linalg.inv(c), dtype=np.float64)
    e = rng.normal(scale=0.01, size=(m, 3))

    def stress(e: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        strain = np.empty((m, 2, 2))
        strain[:, 0, 0], strain[:, 1, 1] = e[:, 0], e[:, 1]
        strain[:, 0, 1] = strain[:, 1, 0] = 0.5 * e[:, 2]
        s, state, _ = tension_field(strain, c, ci, 1e-3, True)
        return np.stack([s[:, 0, 0], s[:, 1, 1], s[:, 0, 1]], axis=1), state

    strain = np.empty((m, 2, 2))
    strain[:, 0, 0], strain[:, 1, 1] = e[:, 0], e[:, 1]
    strain[:, 0, 1] = strain[:, 1, 0] = 0.5 * e[:, 2]
    _, state = stress(e)
    assert {TAUT, WRINKLED, SLACK} <= set(state.tolist())
    d = newton.material_tangent(strain, np.asarray(state, dtype=np.int64), c, ci, 1e-3)
    np.testing.assert_allclose(d, d.transpose(0, 2, 1), atol=1e-6 * 1e5)
    # The direction search stops where the energy is flat to round-off, about 1e-8 rad from
    # the maximum: a much smaller step would only measure that.
    h = 1e-5
    for k in range(3):
        step = np.zeros(3)
        step[k] = h
        (hi, s_hi), (lo, s_lo) = stress(e + step), stress(e - step)
        same = (s_hi == state) & (s_lo == state)
        assert same.sum() > 0.9 * m
        np.testing.assert_allclose(d[same, :, k], ((hi - lo) / (2 * h))[same], atol=1e-4 * 1e5)


@pytest.mark.parametrize("name", [*sorted(MODELS), "wrinkled_tube"])
def test_tangent_is_the_derivative_of_the_force(name: str) -> None:
    model = _wrinkled_tube() if name == "wrinkled_tube" else MODELS[name]()
    system = dr._System(model, SolverSettings())
    x = _perturbed(model, 1)
    _, _, data = system.forces(x)
    mass = system.masses(x, data)
    tangent = newton.Tangent(system)
    k = tangent.matrix(x, data, mass)
    move = system.project(np.random.default_rng(2).normal(size=x.shape))
    h = 1e-8

    def force(y: np.ndarray) -> np.ndarray:
        """Free force without the closure caps, whose change the tangent leaves out on
        purpose (module docstring)."""
        r = system.forces(y)[0]
        for cap in system.closure_forces(y).values():
            r = r - cap
        return np.asarray(system.project(r))

    expected = -(force(x + h * move) - force(x - h * move)) / (2 * h)
    got = np.empty_like(x)
    got[tangent.order] = (k @ move[tangent.order].ravel()).reshape(-1, 3)
    assert np.linalg.norm(got - expected) < 2e-4 * np.linalg.norm(expected)


def test_dissection_order_is_a_permutation() -> None:
    mesh = cylinder(1.0, 3.0, 24, 10)
    order = newton.dissection_order(mesh.positions, mesh.triangles)
    assert np.array_equal(np.sort(order), np.arange(len(mesh.positions)))
    same = np.zeros((40, 3))  # coincident nodes cannot be divided
    assert len(newton.dissection_order(same, np.array([[0, 1, 2]]))) == 40


def test_newton_reaches_the_equilibrium_of_dynamic_relaxation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = _wrinkled_tube()
    relaxed = solve(model, SolverSettings(newton=False, tolerance=1e-8))
    assert relaxed.convergence.converged and relaxed.convergence.newton_steps == 0
    assert (relaxed.state == WRINKLED).any()
    monkeypatch.setattr(dr, "FIRST_ATTEMPT", 100)
    for no_jit in (False, True):  # the compiled and the reference loop
        if no_jit:
            monkeypatch.setenv("ENVELOPELAB_NO_JIT", "1")
        fast = solve(model, SolverSettings())
        c = fast.convergence
        assert c.converged and c.residual < 1e-6
        assert c.newton_steps > 0 and c.iterations == 100 + c.newton_steps
        assert c.history[-1] == (c.iterations, c.residual)
        assert fast.metadata["convergence"]["newton_steps"] == c.newton_steps
        assert np.abs(fast.positions - relaxed.positions).max() < 2e-6  # m
        assert fast.volume == pytest.approx(relaxed.volume, rel=1e-6)
        assert np.array_equal(fast.state, relaxed.state)


def test_an_unstable_equilibrium_is_not_accepted() -> None:
    """A flat sheet squeezed in its plane balances flat, but any disturbance buckles it."""
    mesh = sheet(1.0, 1.0, 6, 6)
    model = SolverModel.uniform(
        mesh.positions * np.array([0.98, 1.0, 1.0]),
        mesh.triangles,
        mesh.rest_uv,
        MembraneMaterial.isotropic("iso", 1.0e5, 0.3, areal_mass=0.05),
        OperatingConditions(1.2, 1.2, self_weight=False),
        constraints=[
            NodeConstraint(k, mesh.node_sets[k]) for k in ("left", "right", "top", "bottom")
        ],
    )
    system = dr._System(model, SolverSettings(tension_field=False))
    x = system.x_start
    r, _, data = system.forces(x)
    assert np.abs(system.project(r)).max() < 1e-6 * np.abs(r).max()  # it is in balance
    tangent = newton.Tangent(system)
    k = tangent.matrix(x, data, system.masses(x, data))
    assert newton._factorized(k) is None  # but not stable
    assert newton.newton_finish(system, x, 1e-3, lambda _s, _r: False) is None


def test_a_failed_attempt_leaves_dynamic_relaxation_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = MODELS["octant"]()
    ref = solve(model, SolverSettings(newton=False))
    tried: list[int] = []

    def gives_up(system: Any, x: np.ndarray, tolerance: float, report: Any) -> None:
        tried.append(1)
        report(1, 0.5)

    monkeypatch.setattr(dr, "newton_finish", gives_up)
    monkeypatch.setattr(dr, "FIRST_ATTEMPT", 5)
    result = solve(model, SolverSettings())
    c = result.convergence
    assert c.converged and tried and c.newton_steps == len(tried)
    assert c.iterations == ref.convergence.iterations + len(tried)
    assert np.array_equal(result.positions, ref.positions)


def test_newton_steps_can_be_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dr, "FIRST_ATTEMPT", 50)
    token = CancellationToken()
    seen: list[int] = []

    def progress(p: Any) -> None:
        seen.append(p.iteration)
        token.cancel()

    result = solve(_wrinkled_tube(), SolverSettings(), progress, token)
    assert result.convergence.status == "cancelled"
    assert result.convergence.newton_steps == 1 and seen[0] == 51
    assert any(w.code == "not_converged" for w in result.warnings)
