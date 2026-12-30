r"""Newton finish of the preview solver: exact tangent stiffness and energy descent.

Dynamic relaxation finds the neighbourhood of the equilibrium quickly but creeps along the
soft directions of a wrinkled membrane: a special shape spends tens of thousands of
iterations on its last centimetres. With the energy-consistent tension field (ADR-0033) the
internal force is the gradient of an energy, so its derivative can be written down and
Newton's method finishes the solve in a few dozen steps (ADR-0090).

Each step solves

.. math::
    (K + \mu M)\, \delta = P R(x), \qquad x \leftarrow x + \alpha\,\delta, \qquad
    K = -\frac{\partial (P R)}{\partial x},

with the residual :math:`R = F^{ext} - F^{int}`, the constraint projector :math:`P`, the
fictitious masses :math:`M` of dynamic relaxation and a shift :math:`\mu` that is reduced
while full steps succeed.

Tangent
-------
Per triangle, with :math:`B_a = \partial E / \partial x_a` (Voigt) and
:math:`D = \partial S / \partial E`,

.. math::
    K_{ab} = A_0 \left( B_a^\mathsf{T} D B_b + (\nabla N_a \cdot S \nabla N_b)\, I \right)
             - \frac{\partial f^p_a}{\partial x_b}.

:math:`D = \mathbb{C}` when taut and :math:`\kappa \mathbb{C}` when slack. A wrinkled
triangle has :math:`S = (1 - \kappa)\,\partial W^\ast / \partial E + \kappa\,\mathbb{C}:E`
with :math:`W^\ast = \max_\theta W(\theta, E)`,
:math:`W = \varepsilon_n^2 / 2q`; differentiating at the maximiser gives

.. math::
    \frac{\partial^2 W^\ast}{\partial E^2} = \frac{v v^\mathsf{T}}{q}
    - \frac{W_{E\theta} W_{E\theta}^\mathsf{T}}{W_{\theta\theta}}, \qquad
    W_{E\theta} = \Bigl(\frac{\varepsilon_n'}{q} - \frac{\varepsilon_n q'}{q^2}\Bigr) v
    + \frac{\varepsilon_n}{q} v',

where :math:`W_{\theta\theta} < 0` (it is a maximum), so the second term adds stiffness.
The pressure term contains the turning and stretching of the surface and the hydrostatic
gradient. Tapes add :math:`(EA/L_0)\,uu^\mathsf{T} + (T/L)(I - uu^\mathsf{T})` while taut.
The change of the load that a closure cap hands to its ring is left out: it affects only
how fast the steps converge, never the residual that decides convergence.

Why the result is an equilibrium of the same kind
-------------------------------------------------
* Convergence is decided by the same relative residual, from the same force evaluation, as
  dynamic relaxation.
* Steps go down the energy: a factorization with a non-positive pivot (an indefinite
  tangent) is discarded and :math:`\mu` raised, so :math:`\delta \cdot PR > 0`, and
  :math:`\alpha` is reduced until the force along the step has not clearly reversed.
* A converged state is accepted only if its own tangent has positive pivots, that is, if
  it is a stable equilibrium (a minimum), the only kind dynamic relaxation settles in.
  The pivot test is exact for a symmetric tangent; the pressure and gravity loads here
  have a potential, so the assembled tangent is symmetric up to the closure caps and the
  edge of an open mouth.

Where a model has one stable equilibrium near the start, both methods find it. A model
loaded past collapse (a folded tube) can have several. Which one a solve reaches then
depends on the path, down to round-off, with these steps as with relaxation alone; one
converged result does not show that it is the only shape.

Anything else (no convergence in :data:`MAX_STEPS`, an unstable state) returns None, and
dynamic relaxation continues from where it was.

References
----------
.. [Pipkin] A. C. Pipkin, "The relaxed energy density for isotropic elastic membranes",
   IMA J. Appl. Math. 36 (1986) 85-99.
.. [Nocedal] J. Nocedal and S. J. Wright, *Numerical Optimization*, 2nd ed., Springer
   (2006), ch. 3 (Newton's method with Hessian modification).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import splu

from envelopelab.solvers.membrane import (
    SLACK,
    WRINKLED,
    FloatArray,
    IntArray,
    wrinkle_principal,
)

if TYPE_CHECKING:
    from envelopelab.solvers.dynamic_relaxation import _System

#: Dynamic-relaxation iterations before the first attempt, and the factor between attempts.
FIRST_ATTEMPT = 600
ATTEMPT_GROWTH = 5
#: Newton steps of one attempt.
MAX_STEPS = 200
#: First shift, relative to the fictitious masses.
FIRST_SHIFT = 1e-3
#: Shift below which it is dropped, and the one the stability test allows for round-off.
LEAST_SHIFT = 1e-10
STABILITY_SHIFT = 1e-9
#: Largest shift tried before the attempt is given up.
LARGEST_SHIFT = 1e3


@dataclass
class NewtonResult:
    """A converged Newton finish.

    Attributes
    ----------
    positions : ndarray, shape (n, 3)
        Equilibrium node positions, m.
    residual : float
        Relative residual, dimensionless.
    r, external : ndarray, shape (n, 3)
        Residual before projection and external force, N.
    data : dict
        Intermediate data of the force evaluation (``_System.forces``).
    """

    positions: FloatArray
    residual: float
    r: FloatArray
    external: FloatArray
    data: dict[str, Any]


def material_tangent(
    strain: FloatArray,
    state: IntArray,
    stiffness: FloatArray,
    compliance: FloatArray,
    slack_stiffness_ratio: float,
) -> FloatArray:
    r"""Derivative :math:`\partial S / \partial E` of the tension-field law (module docstring).

    Parameters
    ----------
    strain : ndarray, shape (m, 2, 2)
        Green-Lagrange strain in fabric axes, dimensionless.
    state : ndarray of int, shape (m,)
        ``TAUT``, ``WRINKLED`` or ``SLACK`` of each triangle.
    stiffness, compliance : ndarray, shape (m, 3, 3)
        Plane-stress resultant matrix (N/m) and its inverse (m/N).
    slack_stiffness_ratio : float
        :math:`\kappa`, dimensionless.

    Returns
    -------
    ndarray, shape (m, 3, 3)
        Tangent in Voigt form (engineering shear strain), N/m.
    """
    kappa = slack_stiffness_ratio
    out: FloatArray = np.array(stiffness, dtype=np.float64)
    out[state == SLACK] *= kappa
    w = np.flatnonzero(state == WRINKLED)
    if not len(w):
        return out
    d = compliance[w]
    _s1, _s2, direction, _eps = wrinkle_principal(strain[w], stiffness[w], d)
    c, s = direction[:, 0], direction[:, 1]
    c2, s2 = c * c - s * s, 2.0 * c * s
    e = np.stack([strain[w, 0, 0], strain[w, 1, 1], 2.0 * strain[w, 0, 1]], axis=1)
    v = np.stack([c * c, s * s, c * s], axis=1)
    v1 = np.stack([-s2, s2, c2], axis=1)  # dv/dtheta
    v2 = np.stack([-2.0 * c2, 2.0 * c2, -2.0 * s2], axis=1)
    dv = np.einsum("kij,kj->ki", d, v)
    q = (v * dv).sum(axis=1)
    q1 = 2.0 * (v1 * dv).sum(axis=1)
    q2 = 2.0 * (v2 * dv).sum(axis=1) + 2.0 * np.einsum("ki,kij,kj->k", v1, d, v1)
    eps, eps1, eps2 = (v * e).sum(axis=1), (v1 * e).sum(axis=1), (v2 * e).sum(axis=1)
    curvature = (
        (eps1 * eps1 + eps * eps2) / q
        - 2.0 * eps * eps1 * q1 / q**2
        - 0.5 * eps * eps * q2 / q**2
        + eps * eps * q1 * q1 / q**3
    )
    # At the maximiser the curvature is negative; the bound only guards a flat maximum.
    curvature = np.minimum(curvature, -1e-9 * eps * eps / q)
    mixed = (eps1 / q - eps * q1 / q**2)[:, None] * v + (eps / q)[:, None] * v1
    hessian = v[:, :, None] * v[:, None, :] / q[:, None, None]
    hessian -= mixed[:, :, None] * mixed[:, None, :] / curvature[:, None, None]
    out[w] = (1.0 - kappa) * hessian + kappa * stiffness[w]
    return out


def _skew(u: FloatArray) -> FloatArray:
    """Matrices ``[u]x`` with ``[u]x w = u x w``, shape (m, 3, 3)."""
    out = np.zeros((len(u), 3, 3))
    out[:, 0, 1], out[:, 0, 2], out[:, 1, 2] = -u[:, 2], u[:, 1], -u[:, 0]
    out[:, 1, 0], out[:, 2, 0], out[:, 2, 1] = u[:, 2], -u[:, 1], u[:, 0]
    return out


def dissection_order(positions: FloatArray, triangles: IntArray, leaf: int = 16) -> IntArray:
    """Elimination order of the nodes by nested dissection of the surface.

    The mesh is halved across its longest extent again and again; the nodes of one half that
    touch the other are eliminated last. The factors of a surface mesh of ``n`` nodes then
    have about ``n log n`` entries, against several times as many with SuperLU's
    minimum-degree order on fine meshes.

    Parameters
    ----------
    positions : ndarray, shape (n, 3)
        Node positions, m.
    triangles : ndarray of int, shape (m, 3)
        Node indices.
    leaf : int
        Parts of at most this many nodes are not divided further.

    Returns
    -------
    ndarray of int, shape (n,)
        The nodes in elimination order (a permutation; it changes only the work, not the
        solution).
    """
    n = len(positions)
    a, b = triangles.ravel(), triangles[:, [1, 2, 0]].ravel()
    graph = sp.csr_matrix(
        (np.ones(2 * len(a)), (np.concatenate([a, b]), np.concatenate([b, a]))), shape=(n, n)
    )
    other = np.zeros(n)
    parts: list[IntArray] = []

    def divide(nodes: IntArray) -> None:
        """Append the order of ``nodes`` to ``parts``."""
        if len(nodes) <= leaf:
            parts.append(nodes)
            return
        p = positions[nodes] - positions[nodes].mean(axis=0)
        _, axes = np.linalg.eigh(p.T @ p)
        t = p @ axes[:, -1]
        low = t <= np.median(t)
        first, second = nodes[low], nodes[~low]
        if not len(second):  # coincident nodes
            parts.append(nodes)
            return
        other[second] = 1.0
        border = np.asarray(graph[first] @ other) > 0.0
        other[second] = 0.0
        divide(first[~border])
        divide(second)
        parts.append(first[border])

    divide(np.arange(n))
    return np.concatenate(parts)


class Tangent:
    """Assembles the constrained tangent of one model; its sparsity pattern is found once.

    Parameters
    ----------
    system : _System
        Precomputed model of :mod:`envelopelab.solvers.dynamic_relaxation`.
    """

    def __init__(self, system: _System) -> None:
        self.system = system
        n = system.n
        self.projector = np.broadcast_to(np.eye(3), (n, 3, 3)).copy()
        self.projector[system.constrained] = system.proj
        held = np.zeros(n, dtype=bool)
        held[system.constrained] = True
        #: Triangles and tapes with a constrained node: only these need projecting.
        self.held_tri = np.flatnonzero(held[system.tri].any(axis=1))
        #: Elimination order: the matrix rows are the nodes in this order.
        self.order = dissection_order(system.x_start, system.tri)
        place = np.empty(n, dtype=np.int64)
        place[self.order] = np.arange(n)
        rows, cols = [], []
        for nodes in (system.tri, system.cable_edges, np.arange(n)[:, None]):
            k = 3 * nodes.shape[1]
            dof = (3 * place[nodes][:, :, None] + np.arange(3)).reshape(len(nodes), k)
            rows.append(np.repeat(dof, k, axis=1).ravel())
            cols.append(np.tile(dof, (1, k)).ravel())
        size = 3 * n
        keys, self._slot = np.unique(
            np.concatenate(cols) * size + np.concatenate(rows), return_inverse=True
        )
        self._rows = (keys % size).astype(np.int32)
        starts = np.searchsorted(keys // size, np.arange(size + 1))
        self._starts = starts.astype(np.int32)
        self._shape = (size, size)
        self._diagonal = np.flatnonzero(keys % size == keys // size)

    def blocks(self, x: FloatArray, data: dict[str, Any]) -> tuple[FloatArray, FloatArray]:
        """Unconstrained element stiffnesses at ``x``.

        Parameters
        ----------
        x : ndarray, shape (n, 3)
            Node positions, m.
        data : dict
            Intermediate data of ``_System.forces`` at ``x``.

        Returns
        -------
        triangles : ndarray, shape (m, 3, 3, 3, 3)
            ``-d f_ai / d x_bj`` of each triangle (corner a, axis i, corner b, axis j), N/m.
        tapes : ndarray, shape (k, 2, 3, 2, 3)
            The same for each tape segment, N/m.
        """
        s = self.system
        m = len(s.tri)
        f, stress, g, area = data["f"], data["stress"], s.rest.grad_n, s.rest.area
        d = material_tangent(
            data["strain"], data["state"], s.c, s.c_inv, s.settings.slack_stiffness_ratio
        )
        b = np.empty((m, 3, 3, 3))  # Voigt component, corner, axis
        b[:, 0] = g[:, :, 0, None] * f[:, None, :, 0]
        b[:, 1] = g[:, :, 1, None] * f[:, None, :, 1]
        b[:, 2] = g[:, :, 1, None] * f[:, None, :, 0] + g[:, :, 0, None] * f[:, None, :, 1]
        bv = b.reshape(m, 3, 9)
        k = np.matmul(bv.transpose(0, 2, 1), np.matmul(area[:, None, None] * d, bv))
        k = k.reshape(m, 3, 3, 3, 3)
        geometric = area[:, None, None] * np.matmul(np.matmul(g, stress), g.transpose(0, 2, 1))
        for i in range(3):
            k[:, :, i, :, i] += geometric
        # Pressure: f_a = w_a n with n the area vector and w_a the corner's pressure share.
        xe, p = data["xe"], data["p_corner"]
        e1, e2 = xe[:, 1] - xe[:, 0], xe[:, 2] - xe[:, 0]
        normal = 0.5 * np.cross(e1, e2)
        turn1, turn2 = -0.5 * _skew(e2), 0.5 * _skew(e1)
        turn = np.stack([-turn1 - turn2, turn1, turn2], axis=2)  # triangle, axis i, corner b, j
        share = (p + p.sum(axis=1, keepdims=True)) / 12.0
        k -= share[:, :, None, None, None] * turn[:, None]
        z = x[s.tri, 2]
        h = 1e-3  # m; the pressure is linear in z, so the difference is exact
        gradient = (s.triangle_pressure(z + h) - s.triangle_pressure(z - h)) / (2.0 * h)
        weights = (np.eye(3) + 1.0) / 12.0
        k[:, :, :, :, 2] -= (
            weights[None, :, None, :] * gradient[:, None, None, :] * normal[:, None, :, None]
        )
        count = len(s.cable_edges)
        tapes = np.empty((count, 2, 3, 2, 3))
        if count:
            tension, _strain, u, length = s.cables(x)
            along = u[:, :, None] * u[:, None, :]
            axial = np.where(tension > 0.0, s.cable_ea / s.cable_l0, 0.0)
            kc = axial[:, None, None] * along
            kc += (tension / np.maximum(length, 1e-300))[:, None, None] * (np.eye(3) - along)
            tapes[:, 0, :, 0], tapes[:, 1, :, 1] = kc, kc
            tapes[:, 0, :, 1], tapes[:, 1, :, 0] = -kc, -kc
        return k, tapes

    def matrix(self, x: FloatArray, data: dict[str, Any], mass: FloatArray) -> sp.csc_matrix:
        """Constrained tangent :math:`P K P + (I - P) M`, N/m, shape (3n, 3n), its rows and
        columns in the elimination order (:meth:`solve`)."""
        s, proj = self.system, self.projector
        k, tapes = self.blocks(x, data)
        h = self.held_tri
        if len(h):
            pe = proj[s.tri[h]]
            k[h] = np.einsum("tapi,taibj,tbjq->tapbq", pe, k[h], pe, optimize=True)
        if len(tapes):
            pc = proj[s.cable_edges]
            tapes = np.einsum("tapi,taibj,tbjq->tapbq", pc, tapes, pc, optimize=True)
        fixed = mass[:, None, None] * (np.eye(3) - proj)
        values = np.concatenate([k.ravel(), tapes.ravel(), fixed.ravel()])
        summed = np.bincount(self._slot, weights=values, minlength=len(self._rows))
        return sp.csc_matrix((summed, self._rows, self._starts), shape=self._shape)

    def shifted(self, k: sp.csc_matrix, shift: float, mass: FloatArray) -> sp.csc_matrix:
        """``k`` plus ``shift`` times the masses on the diagonal, N/m."""
        out = k.copy()
        out.data[self._diagonal] += shift * np.repeat(mass[self.order], 3)
        return out

    def solve(self, factors: Any, force: FloatArray) -> FloatArray:
        """Displacements (m, shape (n, 3)) under ``force`` (N, shape (n, 3)) with the LU
        factors of a matrix of this class."""
        out = np.empty_like(force)
        out[self.order] = np.asarray(factors.solve(force[self.order].ravel())).reshape(-1, 3)
        return out


def _factorized(k: sp.csc_matrix) -> Any:
    """LU factors of ``k`` without row exchanges, or None unless every pivot is positive
    (for a symmetric matrix: unless it is positive definite)."""
    try:
        lu = splu(
            k,
            permc_spec="NATURAL",
            diag_pivot_thresh=0.0,
            options={"SymmetricMode": True},
        )
    except RuntimeError:  # exactly singular
        return None
    pivots = lu.U.diagonal()
    return lu if bool(np.all(pivots > 0.0)) else None


def newton_finish(
    system: _System,
    x: FloatArray,
    tolerance: float,
    report: Callable[[int, float], bool],
) -> NewtonResult | None:
    r"""Solve for the equilibrium near ``x`` by Newton steps down the energy.

    Parameters
    ----------
    system : _System
        Precomputed model.
    x : ndarray, shape (n, 3)
        Start (a partly relaxed shape; constrained nodes where they are held), m. Not
        changed.
    tolerance : float
        Converged when :math:`\|PR\| / \|F_{ext}\|` falls below this, dimensionless.
    report : callable
        Called after every step with the steps done and the relative residual; returning
        True stops the attempt.

    Returns
    -------
    NewtonResult or None
        The stable equilibrium, or None when the attempt did not reach one (module
        docstring).
    """
    tangent = Tangent(system)
    r, ext, data = system.forces(x)
    free = system.project(r)
    mass = system.masses(x, data)
    shift = FIRST_SHIFT
    for step in range(1, MAX_STEPS + 1):
        k = tangent.matrix(x, data, mass)
        while (lu := _factorized(tangent.shifted(k, shift, mass))) is None:
            shift = max(4.0 * shift, 1e-7)
            if shift > LARGEST_SHIFT:
                return None
        delta = tangent.solve(lu, free)
        slope = float((free * delta).sum())
        if not np.isfinite(slope) or slope <= 0.0:
            return None
        alpha = 1.0
        for _ in range(8):
            trial = x + alpha * delta
            r, ext, data = system.forces(trial)
            free = system.project(r)
            # The energy still falls along the step while this is positive; a small
            # overshoot is accepted.
            along = float((free * delta).sum())
            if along >= -0.3 * slope:
                break
            # (A trial that is not finite is cut to a tenth.)
            cut = slope / (slope - along) if np.isfinite(along) else 0.0
            alpha *= min(max(cut, 0.1), 0.7)
        if alpha == 1.0:
            shift *= 0.25 if along < 0.5 * slope else 0.1
            if shift < LEAST_SHIFT:
                shift = 0.0
        elif alpha < 0.3:
            shift = max(4.0 * shift, STABILITY_SHIFT)
        x = trial
        scale = float(np.linalg.norm(ext))
        norm = float(np.linalg.norm(free))
        residual = norm / scale if scale > 0.0 else norm
        if not np.isfinite(residual):
            return None
        stop = report(step, residual)
        if residual < tolerance:
            k = tangent.matrix(x, data, mass)
            stable = _factorized(tangent.shifted(k, STABILITY_SHIFT, mass)) is not None
            return NewtonResult(x, residual, r, ext, data) if stable else None
        if stop:
            return None
    return None
