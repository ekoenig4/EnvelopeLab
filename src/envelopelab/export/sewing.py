r"""How a special shape's skin is sewn, step by step, and a check that the steps work.

:func:`sewing_plan` lists every seam of a placed shape's skin in the order it is sewn
(ADR-0068), from the same pieces the patterns are cut from:

1. each tier's pieces side by side into a ring: piece *k*'s right edge to piece
   *k + 1*'s left edge, the last seam closing the ring;
2. each piece's top to the bottom of the piece above it (tier on tier);
3. the top tier's tops to the tip disc, each between the disc's ticks for its seams;
4. the rim onto the footprint line marked on the envelope, matching the numbered marks.

Every step names both edges and the end each one starts from (``bottom``, ``top``,
``left``, ``right`` in the piece's own frame, or ``tick k`` on a tip disc). A pattern
printed side up shows its piece **as seen from outside** (piece *k + 1* lies to the right
of piece *k* seen from outside), so the steps say to sew with the outsides together.

:func:`verify_sewing` follows the steps on the pieces' own edges and nothing else: it
builds the virtual-sewing assembly (:mod:`envelopelab.assembly`), one part per piece with
its named edges, one seam per step, aligned by the ends the step names, and the rim as the
only declared opening, then audits it and sews it into one mesh
(:func:`envelopelab.assembly.mesh.sew`, :func:`~envelopelab.assembly.mesh.validate_mesh`).
The steps work when:

* every edge of every piece is sewn exactly once (or is the rim);
* every seam's two sides agree in length within the tolerance (3 mm);
* the sewn skin is one connected, manifold, consistently oriented surface - so every step
  starts from the right ends - whose only boundary is the rim, with Euler characteristic
  :math:`\chi = V - E + F = 1` (a disc: a closed surface with one opening);
* the rim's length agrees with the footprint line it is sewn to, less the planned
  attachment ease.

Assumptions: pieces are drawn counter-clockwise with their edges in order rim (or
bottom), right, top, left; a tip disc's edges are its outline split at its seam ticks
(``t1`` from tick 1 to tick 2, ...). The check proves the skin closes up as the steps say;
the shape it takes when inflated is the shape simulation's, made from the same pieces.

References
----------
.. [Massey] W. S. Massey, *A Basic Course in Algebraic Topology*, Springer (1991), ch. 1:
   surfaces from polygons with edges identified in pairs; orientability and Euler
   characteristic.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt

from envelopelab.solvers.membrane import FloatArray

if TYPE_CHECKING:
    from envelopelab.features.primitives import PrimitiveDesign

#: Largest length difference between the two sides of a seam, m (AGENTS.md §6.6 default).
SEAM_TOLERANCE = 0.003
#: Tier letters of split shapes (``A`` at the rim).
TIERS = "ABCDEFGH"


@dataclass(frozen=True)
class SewSide:
    """One edge of one piece in a sewing step.

    Attributes
    ----------
    piece : str
        Piece label (``ear-G2A``).
    edge : str
        Edge name on the piece's sheet: ``rim``, ``bottom``, ``right``, ``top``, ``left``,
        or ``t1`` ... on a tip disc.
    start : str
        The end the seam starts from: ``bottom``, ``top``, ``left``, ``right`` (in the
        piece's frame, as printed) or ``tick k`` (a tip disc edge's start).
    """

    piece: str
    edge: str
    start: str


@dataclass(frozen=True)
class SewStep:
    """One seam in sewing order.

    Attributes
    ----------
    number : int
        Step number, from 1.
    stage : str
        What it builds (``ring A``, ``A to B``, ``tip``, ``rim``).
    a, b : tuple of SewSide
        The two sides (side ``b`` empty for the rim, which is sewn to the envelope).
    text : str
        The step in words.
    length_a, length_b : float
        Finished length of each side, m (``length_b``: the footprint line for the rim).
    """

    number: int
    stage: str
    a: tuple[SewSide, ...]
    b: tuple[SewSide, ...]
    text: str
    length_a: float = 0.0
    length_b: float = 0.0


@dataclass
class SewingPlan:
    """Every seam of a special shape's skin, in sewing order.

    Attributes
    ----------
    shape : str
        Shape name.
    steps : list of SewStep
        The seams in order (the rim last).
    edges : dict of str to dict of str to ndarray
        Every piece's edges (m, its own frame), in outline order: what is sewn.
    footprint : float
        Length of the footprint line the rim is sewn to, m.
    rim_ease : float
        Planned rim length minus footprint length, m (worked in between the marks).
    """

    shape: str
    steps: list[SewStep] = field(default_factory=list)
    edges: dict[str, dict[str, FloatArray]] = field(default_factory=dict)
    footprint: float = 0.0
    rim_ease: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        """JSON data of the steps (the build-pack index's ``sewing``)."""
        return {
            "footprint_mm": round(self.footprint * 1000.0, 3),
            "rim_ease_mm": round(self.rim_ease * 1000.0, 3),
            "steps": [
                {
                    "step": s.number,
                    "stage": s.stage,
                    "a": [vars(x) for x in s.a],
                    "b": [vars(x) for x in s.b],
                    "text": s.text,
                }
                for s in self.steps
            ],
        }


def _length(points: npt.ArrayLike) -> float:
    pts = np.asarray(points, dtype=np.float64)
    return float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) if len(pts) > 1 else 0.0


def tip_edges(
    outline: npt.ArrayLike, seam_points: Sequence[tuple[float, float]]
) -> dict[str, FloatArray]:
    """A tip disc's outline split at its seam ticks: ``t1`` from tick 1 to tick 2, ...,
    ``tn`` from tick n back to tick 1, counter-clockwise (m). Edge ``tk`` is sewn to the
    top of the top-tier piece *k*."""
    ring = np.asarray(outline, dtype=np.float64)
    closed = np.vstack([ring, ring[:1]])
    seg = np.diff(closed, axis=0)
    lengths = np.linalg.norm(seg, axis=1)
    arc = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(arc[-1])

    def param(q: FloatArray) -> float:
        rel = q - closed[:-1]
        t = np.clip(np.einsum("ij,ij->i", rel, seg) / np.maximum(lengths**2, 1e-30), 0.0, 1.0)
        d = np.linalg.norm(closed[:-1] + t[:, None] * seg - q, axis=1)
        k = int(np.argmin(d))
        return float(arc[k] + t[k] * lengths[k])

    def at(s: float) -> FloatArray:
        return np.array([np.interp(s % total, arc, closed[:, c]) for c in (0, 1)])

    ticks = [param(np.asarray(q, dtype=np.float64)) for q in seam_points]
    out: dict[str, FloatArray] = {}
    for k, a in enumerate(ticks):
        b = ticks[(k + 1) % len(ticks)]
        span = (b - a) % total or total
        # Outline points strictly between the ticks (one on a tick would be a repeat).
        eps = 1e-9 * total
        inner = [s for s in arc[1:-1] if eps < (s - a) % total < span - eps]
        inner.sort(key=lambda s: (s - a) % total)
        out[f"t{k + 1}"] = np.vstack([at(a), *[at(s) for s in inner], at(a + span)])
    return out


def piece_edges(design: PrimitiveDesign) -> dict[str, dict[str, FloatArray]]:
    """Every skin piece's sewn edges in outline order (m): a gore or panel's rim (or
    bottom), right, top and left (a top of zero length, an apex, left out); a tip disc's
    :func:`tip_edges`."""
    out: dict[str, dict[str, FloatArray]] = {}
    for p in design.pieces:
        if p.role == "tip":
            out[p.label] = tip_edges(p.finished, p.seam_points)
            continue
        edges = {"rim": p.rim} if p.rim is not None else {"bottom": p.edges["bottom"]}
        for name in ("right", "top", "left"):
            if name in p.edges and _length(p.edges[name]) > 1e-6:
                edges[name] = np.asarray(p.edges[name], dtype=np.float64)
        out[p.label] = in_order(edges)
    return out


def _short(label: str, shape: str) -> str:
    return label[len(shape) + 1 :] if label.startswith(shape + "-") else label


def plan_from_dict(shape: str, data: Mapping[str, Any]) -> SewingPlan:
    """The plan written by :meth:`SewingPlan.as_dict` (the index's ``sewing``), without
    the pieces' edges (read them from the pack's DXFs)."""
    steps = [
        SewStep(
            int(s["step"]),
            str(s["stage"]),
            tuple(SewSide(**x) for x in s["a"]),
            tuple(SewSide(**x) for x in s["b"]),
            str(s.get("text", "")),
        )
        for s in data["steps"]
    ]
    return SewingPlan(
        shape,
        steps,
        footprint=float(data["footprint_mm"]) / 1000.0,
        rim_ease=float(data["rim_ease_mm"]) / 1000.0,
    )


def sewing_plan(design: PrimitiveDesign) -> SewingPlan:
    """The seams of a placed shape's skin in sewing order (module docstring).

    Parameters
    ----------
    design : PrimitiveDesign
        Placed shape (:func:`~envelopelab.features.primitives.design_primitive`).

    Returns
    -------
    SewingPlan
        Steps naming both edges of every seam and where each starts, with the pieces'
        edges (m).
    """
    name = design.primitive.name
    m = design.primitive.pieces
    by = {(p.tier, p.index): p for p in design.pieces if p.role == "panel"}
    tiers = len(by) // m
    tip = next((p for p in design.pieces if p.role == "tip"), None)
    edges = piece_edges(design)
    plan = SewingPlan(name, edges=edges)
    steps = plan.steps

    def add(
        stage: str, a: list[SewSide], b: list[SewSide], text: str, la: float, lb: float
    ) -> None:
        steps.append(SewStep(len(steps) + 1, stage, tuple(a), tuple(b), text, la, lb))

    for i in range(tiers):
        tier = TIERS[i] if tiers > 1 else ""
        ring = f"ring {tier}".strip() if tiers > 1 else "ring"
        start = "rim" if i == 0 else "bottom"
        for k in range(m):
            left, right = by[(i, k)], by[(i, (k + 1) % m)]
            closes = k == m - 1
            la, lb = _length(edges[left.label]["right"]), _length(edges[right.label]["left"])
            add(
                ring,
                [SewSide(left.label, "right", "bottom")],
                [SewSide(right.label, "left", "bottom")],
                f"Sew the RIGHT edge of {left.label} to the LEFT edge of {right.label}, "
                f"outsides together, from the {start} ends up to the top"
                + (f"; this closes the {ring}" if closes else "")
                + ".",
                la,
                lb,
            )
    for i in range(tiers - 1):
        for k in range(m):
            low, high = by[(i, k)], by[(i + 1, k)]
            add(
                f"{TIERS[i]} to {TIERS[i + 1]}",
                [SewSide(low.label, "top", "left")],
                [SewSide(high.label, "bottom", "left")],
                f"Sew the TOP of {low.label} to the BOTTOM of {high.label} (above it), "
                "outsides together, from the left ends (where the side seams meet) to the "
                "right ends.",
                _length(edges[low.label]["top"]),
                _length(edges[high.label]["bottom"]),
            )
    if tip is not None:
        for k in range(m):
            top = by[(tiers - 1, k)]
            if "top" not in edges[top.label]:
                continue
            nxt = k + 2 if k + 2 <= m else 1
            add(
                "tip",
                [SewSide(top.label, "top", "left")],
                [SewSide(tip.label, f"t{k + 1}", f"tick {k + 1}")],
                f"Sew the TOP of {top.label} to the edge of {tip.label} between ticks {k + 1} "
                f"and {nxt} (labelled {_short(top.label, name)}), outsides together, from "
                f"its left end at tick {k + 1}.",
                _length(edges[top.label]["top"]),
                _length(edges[tip.label][f"t{k + 1}"]),
            )
    rim = [by[(0, k)] for k in range(m)]
    rim_length = sum(_length(edges[p.label]["rim"]) for p in rim)
    plan.footprint = float(sum(a.length for a in design.attachment))
    plan.rim_ease = rim_length - plan.footprint
    marks = sorted(mk.number for mk in design.marks)
    add(
        "rim",
        [SewSide(p.label, "rim", "left") for p in rim],
        [],
        f"Sew the RIM of {rim[0].label} ... {rim[-1].label} onto the footprint line marked "
        "on the envelope, outsides out, each piece's rim marks onto the same numbers"
        + (f" (marks {marks[0]}-{marks[-1]})" if marks else "")
        + f"; work the ease ({abs(plan.rim_ease) * 1000:.0f} mm in all) evenly between the "
        "marks.",
        rim_length,
        plan.footprint,
    )
    return plan


@dataclass
class SewingCheck:
    """The result of following a sewing plan virtually (:func:`verify_sewing`).

    Attributes
    ----------
    passed : bool
        Every check passed.
    checks : dict of str to bool
        Each check by name.
    problems : list of str
        What fails, in words.
    seams : int
        Seams sewn.
    worst_mismatch : float
        Largest length difference between the two sides of a seam, m.
    euler : int
        Euler characteristic of the sewn skin (1: a disc).
    boundary_loops : int
        Open boundaries of the sewn skin (1: the rim).
    rim_length, footprint : float
        Length of the sewn rim and of the footprint line, m.
    vertices, triangles : int
        Size of the sewn mesh.
    """

    passed: bool
    checks: dict[str, bool]
    problems: list[str]
    seams: int
    worst_mismatch: float
    euler: int
    boundary_loops: int
    rim_length: float
    footprint: float
    vertices: int = 0
    triangles: int = 0

    def summary(self) -> str:
        """One line for the documents."""
        if self.passed:
            return (
                f"VERIFIED: the {self.seams} seams, followed as written, sew the pieces into "
                f"one skin whose only opening is the rim ({self.rim_length:.3f} m); every edge "
                f"is sewn once, every seam's sides agree within "
                f"{self.worst_mismatch * 1000:.1f} mm"
            )
        return "NOT VERIFIED: " + "; ".join(self.problems)


def in_order(named: Mapping[str, npt.ArrayLike], tolerance: float = 1e-4) -> dict[str, FloatArray]:
    """A piece's edges (m) chained end to start round its outline, leaving out an edge
    that closes on itself (a tip disc's whole outline, kept with its split edges) or has
    no length (an apex); edges read back from a file come in any order."""

    def distinct(v: npt.ArrayLike) -> FloatArray:
        pts = np.asarray(v, dtype=np.float64).reshape(-1, 2)
        if len(pts) < 2:
            return pts
        keep = np.concatenate([[True], np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-9])
        keep[-1] = True  # the end stays where the next edge starts
        kept: FloatArray = pts[keep]
        return kept

    arrays = {k: distinct(v) for k, v in named.items()}
    edges = {k: v for k, v in arrays.items() if len(v) > 1}
    edges = {
        k: v
        for k, v in edges.items()
        if _length(v) > 1e-6 and (len(edges) < 3 or np.linalg.norm(v[0] - v[-1]) > tolerance)
    }
    if not edges:
        return {}
    names = list(edges)
    order = [names.pop(0)]
    while names:
        end = edges[order[-1]][-1]

        def gap(k: str, end: FloatArray = end) -> float:
            return min(
                float(np.linalg.norm(edges[k][0] - end)), float(np.linalg.norm(edges[k][-1] - end))
            )

        nxt = min(names, key=gap)
        if gap(nxt) > tolerance:
            break  # not a chain: left as it is, and the check says so
        if np.linalg.norm(edges[nxt][-1] - end) < np.linalg.norm(edges[nxt][0] - end):
            edges[nxt] = edges[nxt][::-1]  # stored the other way round (a mesh shape's left)
        order.append(nxt)
        names.remove(nxt)
    order += names
    out = {k: edges[k] for k in order}
    # Round the outline counter-clockwise, as every piece is drawn.
    ring = np.vstack([v[:-1] for v in out.values()])
    x, y = ring[:, 0], ring[:, 1]
    if float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) < 0.0:
        out = {k: out[k][::-1] for k in reversed(list(out))}
    return out


def _end(points: FloatArray, start: str) -> bool:
    """True when ``start`` names the edge's first point (it runs from there)."""
    a, b = points[0], points[-1]
    if start == "bottom":
        return bool(a[1] <= b[1])
    if start == "top":
        return bool(a[1] >= b[1])
    if start == "left":
        return bool(a[0] <= b[0])
    if start == "right":
        return bool(a[0] >= b[0])
    if start.startswith("tick"):
        return True  # a tip disc edge runs from its tick
    raise ValueError(f"unknown seam start {start!r}")


def verify_sewing(
    plan: SewingPlan,
    edges: Mapping[str, Mapping[str, npt.ArrayLike]] | None = None,
    tolerance: float = SEAM_TOLERANCE,
) -> SewingCheck:
    """Follow ``plan`` on the pieces' edges and check the skin closes up (module
    docstring).

    Parameters
    ----------
    plan : SewingPlan
        The steps.
    edges : mapping, optional
        Every piece's edges by name in outline order (m), e.g. read back from the
        pack's DXFs; default the plan's own.
    tolerance : float
        Largest length difference allowed between a seam's sides, m.

    Returns
    -------
    SewingCheck
        Every check and what fails.
    """
    from envelopelab.assembly.audit import audit_assembly
    from envelopelab.assembly.mesh import MeshingError, sew, validate_mesh
    from envelopelab.assembly.pieces import FinishedPiece
    from envelopelab.assembly.seam_graph import AssemblyError, Instance, build_assembly
    from envelopelab.assembly.spec import AssemblySpec, EdgeRef, MeshOptions, OpeningSpec, SeamSpec
    from envelopelab.geometry.polygon import OutlineEdge, validate_outline
    from envelopelab.io.pattern_import import Provenance

    source = {k: in_order(v) for k, v in (edges or plan.edges).items()}
    problems: list[str] = []
    instances: dict[str, Instance] = {}
    smallest = np.inf
    for label, named in source.items():
        outline = np.vstack([pts[:-1] for pts in named.values()])
        check = validate_outline(outline, True)
        if not check.valid:
            problems.append(f"{label}: its edges do not close into an outline ({check.issues[0]})")
            continue
        piece = FinishedPiece(
            piece_id=label,
            kind="appendage",
            quantity=1,
            mirrored=False,
            outline=outline,
            cut_outline=outline,
            outline_source="exact",
            holes=[],
            seam_allowance=0.0,
            measured_allowance=None,
            check=check,
            cut_check=check,
            origin=np.zeros(2),
            material_zone="skin",
            grain=None,
            grain_source="none",
            provenance=Provenance(f"{label}.dxf", "SEW", "", "LWPOLYLINE", "sewing"),
            sew_provenance=None,
            entities={},
            corner_angle_deg=30.0,
        )
        instances[label] = Instance(
            instance_id=label,
            piece=piece,
            mirrored=False,
            material_zone="skin",
            mesh=True,
            outline=outline,
            edges={e: OutlineEdge(e, pts) for e, pts in named.items()},
            loops={},
            grain=None,
        )
        span = outline.max(axis=0) - outline.min(axis=0)
        smallest = min(smallest, float(span.min()))
    seams: list[SeamSpec] = []
    openings: list[OpeningSpec] = []
    for step in plan.steps:
        try:
            refs = [
                [
                    EdgeRef(
                        instance=s.piece,
                        edge=s.edge,
                        reverse=not _end(source[s.piece][s.edge], s.start),
                    )
                    for s in side
                ]
                for side in (step.a, step.b)
            ]
        except KeyError as exc:
            problems.append(f"step {step.number}: no edge {exc} to sew")
            continue
        if not step.b:
            openings.append(
                OpeningSpec(
                    name="rim",
                    kind="feature_opening",
                    edges=refs[0],
                    reason="the rim, sewn to the footprint line on the envelope",
                )
            )
            continue
        seams.append(
            SeamSpec(
                name=f"step {step.number}",
                type="appendage",
                a=refs[0],  # type: ignore[arg-type]
                b=refs[1],  # type: ignore[arg-type]
                orientation="same",  # both sides run from the ends the step names
                tolerance_mm=tolerance * 1000.0,
            )
        )
    target = max(min(smallest / 4.0 if np.isfinite(smallest) else 0.1, 0.15), 0.01)
    spec = AssemblySpec(
        kind="special_shape",
        seams=seams,
        openings=openings,
        mesh=MeshOptions(target_edge_length_mm=target * 1000.0),
    )
    rim_length = sum(
        _length(source[s.piece][s.edge]) for step in plan.steps if not step.b for s in step.a
    )
    checks: dict[str, bool] = {"every step names existing edges": not problems}
    worst = 0.0
    euler, loops, nv, nt = 0, 0, 0, 0
    if not problems:
        try:
            assembly = build_assembly(spec, {}, prebuilt=instances)
            audit = audit_assembly(assembly)
            # An edge neither sewn nor the rim, or sewn twice.
            wrong = [f for f in audit.edge_findings if f.severity == "error"]
            checks["every edge sewn once (or the rim)"] = not wrong
            problems += [f"{f.node_id}: {f.message}" for f in wrong]
            for row in audit.rows:
                if row.seam_type == "rim":
                    continue
                worst = max(worst, row.abs_mismatch)
            checks["seam sides agree in length"] = worst <= tolerance
            if worst > tolerance:
                problems.append(f"a seam's sides differ by {worst * 1000:.1f} mm")
            mesh = sew(assembly)
            report = validate_mesh(mesh, assembly)
            nv, nt = mesh.n_nodes, len(mesh.triangles)
            euler = report.euler_characteristic
            loops = len(report.boundary_loops)
            for key, ok in report.checks.items():
                if key.startswith("area") or key.startswith("triangle"):
                    continue  # mesh quality, not the sewing
                checks[key] = ok
                if not ok:
                    problems.append(f"sewn skin: {key} fails")
            checks["a disc: Euler characteristic 1"] = euler == 1
            if euler != 1:
                problems.append(f"sewn skin has Euler characteristic {euler}, not 1")
            checks["the rim is the only opening"] = loops == 1 and report.unintended_holes == 0
            if not checks["the rim is the only opening"]:
                problems.append(f"sewn skin has {loops} open boundaries, not only the rim")
        except (AssemblyError, MeshingError, ValueError) as exc:
            checks["the steps can be sewn"] = False
            problems.append(str(exc))
    rim_ok = abs(rim_length - plan.footprint - plan.rim_ease) <= tolerance
    checks["rim matches the footprint line (with the planned ease)"] = rim_ok
    if not rim_ok:
        problems.append(
            f"rim {rim_length:.3f} m against footprint {plan.footprint:.3f} m "
            f"(planned ease {plan.rim_ease * 1000:.0f} mm)"
        )
    return SewingCheck(
        passed=all(checks.values()) and not problems,
        checks=checks,
        problems=problems,
        seams=len(seams),
        worst_mismatch=worst,
        euler=euler,
        boundary_loops=loops,
        rim_length=rim_length,
        footprint=plan.footprint,
        vertices=nv,
        triangles=nt,
    )
