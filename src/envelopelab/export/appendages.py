"""Appendage and top-and-bottom documents of a build pack (ADR-0037).

Generated from the placed special shapes, the design and its rigging outputs:

* per special shape ``<slug>-<shape>.pdf`` (REF): the specification (kind, placement,
  rim and footprint, fabric, checks), the cut list of its skin pieces, the match marks
  (number, skin piece, envelope gore and row, position on the panel) and its feed holes;
* per special shape ``<slug>-<shape>-build.pdf`` (REF): the sewing guide (ADR-0068):
  preparation, a cut table (each piece's template, as printed or turned over, and rim
  page), a seam map (the pieces laid flat, every edge labelled with its seam number),
  every seam in sewing order naming both edges and where to start, the work on the
  envelope, and the result of following those seams virtually
  (:mod:`envelopelab.export.sewing`), with blank *notes* lines for the shop's detail;
* ``<slug>-turning-vents.pdf`` and ``<slug>-vent-panels.pdf`` when the design has
  turning vents: placement, opening, jet thrust and torque, air and heat loss, control
  lines; and which panels of which gores carry a vent;
* ``<slug>-parachute.pdf``: parachute pattern data and every rigging length (shroud and
  centralising lines, crown and centre rings, red-line pull) with factors of safety;
* ``<slug>-scoop.pdf``: the scoop, the flying wires (each wire's length), the crow's-foot
  legs and the red line, with factors of safety.

A factor of safety below the requirement is printed ``FAILS``; one that is not assessed
says so.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from envelopelab.export.documents import rigging_table
from envelopelab.export.shop import (
    A3_LANDSCAPE,
    PackContext,
    Pages,
    _range,
    _slug,
    both,
    ft_in,
    mm,
    shape_rows,
)

if TYPE_CHECKING:
    from envelopelab.features.primitives import CutPiece, PrimitiveDesign

NOTE_LINES = 3  # blank builder-notes lines per build step


def shape_files(ctx: PackContext, p: PrimitiveDesign) -> tuple[str, str, str]:
    """(spec, build) file names of a special shape, and its skin-piece sheets in words."""
    stem = _slug(p.primitive.name)
    return (
        ctx.file(f"{stem}.pdf"),
        ctx.file(f"{stem}-build.pdf"),
        ctx.shape_pieces(p.primitive.name),
    )


def write_shape_spec(ctx: PackContext, p: PrimitiveDesign, path: Path) -> Path:
    """``<slug>-<shape>.pdf``: spec, skin cut list, match marks, feed holes, checks."""
    prim = p.primitive
    gores, rows = shape_rows(p)
    doc = Pages(A3_LANDSCAPE, f"{ctx.design.meta.name} - special shape {prim.name}")
    doc.title(
        f"{prim.name.upper()} - SPECIFICATION",
        type(prim).__name__.upper(),
        f"gores {_range(gores)}, rows {_range(rows)} - {len(p.pieces)} skin pieces - "
        f"{len(p.marks)} match marks",
    )
    place = prim.placement
    rim = sum(a.length for a in p.attachment)
    spec = [
        ("Kind", type(prim).__name__),
        (
            "Placement",
            f"gore {place.gore}, {place.tape_position:.3f} m up the load tape, across "
            f"{place.across:.2f}, lean {place.lean_deg:g} deg",
        ),
        ("Envelope panels", f"gores {_range(gores)}, rows {_range(rows)}"),
        ("Rim / footprint line", f"{both(rim)} marked on {len(p.attachment)} panel runs"),
        ("Skin pieces", f"{len(p.pieces)} (cut list below)"),
        ("Feed holes", f"{len(p.feed_holes)} (envelope panels, below)"),
    ]
    doc.kv(spec)
    doc.heading("SKIN CUT LIST", x=doc.margin)
    doc.table(
        ["Piece", "Cut", "Finished W x H (mm)", "Surface area (m2)", "Sheet"],
        [
            [
                c.label,
                str(c.cut_count),
                f"{c.size[0] * 1000:.0f} x {c.size[1] * 1000:.0f}",
                f"{c.surface_area:.3f}",
                ctx.template_for(c.label),
            ]
            for c in p.pieces
        ],
        [2, 1, 2, 2, 4],
    )
    doc.heading("MATCH MARKS", x=doc.margin)
    doc.table(
        ["Mark", "Skin piece", "Envelope gore", "Row", "Position on the panel (mm)"],
        [
            [
                str(m.number),
                m.piece,
                str(m.gore),
                m.row,
                f"x {m.host_xy[0] * 1000:+.0f}, y {m.host_xy[1] * 1000:.0f}",
            ]
            for m in p.marks
        ],
        [1, 2, 1.5, 1, 3],
        row_height=14,
    )
    if p.feed_holes:
        doc.heading("FEED HOLES (ENVELOPE ONLY)", x=doc.margin)
        doc.table(
            ["Gore", "Row", "Centre on the panel (mm)", "Finished diameter"],
            [
                [
                    str(h.gore),
                    h.row,
                    f"x {h.centre_xy[0] * 1000:+.0f}, y {h.centre_xy[1] * 1000:.0f}",
                    mm(2 * h.radius),
                ]
                for h in p.feed_holes
            ],
            [1, 1, 3, 2],
        )
    if p.checks:
        doc.heading("DESIGN CHECKS", x=doc.margin)
        fails = {k for k, c in enumerate(p.checks) if not c.passed}
        doc.table(
            ["Check", "Value", "Limit", "Result", "Note"],
            [
                [
                    c.name,
                    f"{c.value:.3g} {c.unit}",
                    f"{c.limit:.3g} {c.unit}",
                    "ok" if c.passed else ("FAILS" if c.severity == "error" else "WARNING"),
                    c.message,
                ]
                for c in p.checks
            ],
            [2.5, 1.5, 1.5, 1, 5],
            fails,
        )
    return doc.save(path)


def build_steps(ctx: PackContext, p: PrimitiveDesign) -> list[tuple[str, str]]:
    """The build procedure of a special shape: (step, what to do, naming its sheet).

    The skin seams themselves are the numbered steps of
    :func:`envelopelab.export.sewing.sewing_plan`, which the
    "SEW THE SKIN" and "SEW THE RIM" steps refer to.
    """
    from envelopelab.export.sewing import sewing_plan

    prim = p.primitive
    spec, _build, _patterns = shape_files(ctx, p)
    gores, rows = shape_rows(p)
    plan = sewing_plan(p)
    last = len(plan.steps)
    marked = sorted(
        {
            t.name
            for t in ctx.templates
            if any(o.source.startswith(f"{prim.name}-mark-") for pg in t.pages for o in pg.overlays)
        }
    )
    templates = sorted({ctx.template_for(c.label) for c in p.pieces} - {""})
    steps = [
        (
            "PRINT & CHECK",
            f"Print the {len(templates)} templates of the cut table (and any rim pages) at "
            "100 % and measure both calibration lines on every page.",
        ),
        (
            "CUT THE SKIN",
            f"Cut the {len(p.pieces)} skin pieces as the cut table says: lay the cloth outside "
            "face up and the template printed side up on it (printed side down where the "
            "table says TURNED OVER); mark each piece with its label, its edge names (LEFT, "
            "RIGHT, TOP, BOTTOM or RIM) and the numbered match marks. A piece with a rim page: "
            "lay the rim page on it, mark its rim and trim along the heavy dash-dot TRIM line.",
        ),
        (
            "MARK THE ENVELOPE",
            f"On the panels of gores {_range(gores)}, rows {_range(rows)}, mark the footprint "
            f"line, the side ticks and the {len(p.marks)} numbered match marks from "
            + (", ".join(marked) if marked else "the marked panel sheets")
            + " before the envelope is assembled.",
        ),
    ]
    if p.feed_holes:
        steps.append(
            (
                "FEED HOLES",
                "Cut and hem the feed holes in the ENVELOPE panels only: "
                + "; ".join(
                    f"gore {h.gore} panel {h.row} O{mm(2 * h.radius)}" for h in p.feed_holes
                )
                + f" (positions on {spec}).",
            )
        )
    steps.append(
        (
            "SEW THE SKIN",
            f"Sew seams 1-{last - 1} below, in order (the seam map shows every edge with its "
            "seam number): the pieces of each tier into a ring, then tier on tier, then the "
            "tip.",
        )
    )
    ease = sum(abs(e) for e in p.mark_ease) if len(p.mark_ease) else 0.0
    steps.append(
        (
            "TAPE THE FOOTPRINT",
            f"Sew the {ctx.design.tapes.hole.tape_class} along the marked footprint line "
            f"({sum(a.length for a in p.attachment):.2f} m), caught into the gore load tapes "
            "where it crosses them.",
        )
    )
    steps.append(
        (
            "SEW THE RIM",
            f"Seam {last}: sew the skin rim onto the footprint line, matching marks "
            f"1-{len(p.marks)}; work the ease ({ease * 1000:.0f} mm in all) evenly between the "
            "marks.",
        )
    )
    steps.append(
        (
            "INSPECT",
            "Check every seam, the mark alignment and the feed holes; sign the shape's sheet "
            f"of {ctx.file('build-log.pdf')}.",
        )
    )
    return steps


def cut_table(ctx: PackContext, p: PrimitiveDesign) -> list[list[str]]:
    """Every skin piece of a shape: its template, how it is cut from it (as printed or
    turned over) and its rim page (a standardized piece, ADR-0067)."""
    sheets = {s.name: s for s in ctx.sheets}
    rows = []
    for c in p.pieces:
        sheet = sheets.get(c.label)
        turned = sheet is not None and sheet.turned_over
        how = "TURNED OVER (printed side down)" if turned else "as printed"
        if sheet is not None and sheet.trimmed:
            how += ", trim to its rim page"
        rows.append(
            [
                c.label,
                ctx.template_for(c.label) or "-",
                how,
                ctx.rim_page_for(c.label) or "-",
                (sheet.fabric if sheet is not None else "-"),
            ]
        )
    return rows


def _seam_map(doc: Pages, p: PrimitiveDesign, plan: object) -> None:
    """The pieces laid out flat, tier above tier and the tip on the right, each edge
    labelled with the number of the seam that sews it."""
    import numpy as np

    from envelopelab.export.sewing import SewingPlan, piece_edges

    assert isinstance(plan, SewingPlan)
    number: dict[tuple[str, str], str] = {}
    for step in plan.steps:
        for side in (*step.a, *step.b):
            number[(side.piece, side.edge)] = "RIM" if not step.b else str(step.number)
    m = p.primitive.pieces
    by = {(c.tier, c.index): c for c in p.pieces if c.role == "panel"}
    tiers = len(by) // m
    tip = next((c for c in p.pieces if c.role == "tip"), None)
    widths = [max(float(np.ptp(by[(i, k)].finished[:, 0])) for i in range(tiers)) for k in range(m)]
    heights = [
        max(float(np.ptp(by[(i, k)].finished[:, 1])) for k in range(m)) for i in range(tiers)
    ]
    gap = 0.15 * max(widths)
    w, h = doc.size
    # The tip disc is drawn in a box of its own on the right.
    box = 0.22 * (w - 2 * doc.margin) if tip is not None else 0.0
    area_w, area_h = w - 2 * doc.margin - box, doc.y - doc.margin - 30
    # Pieces round the axis in order, left to right; a one-tier shape with many pieces
    # wraps onto as many rows as draws it largest (a split shape keeps tier above tier).
    best: tuple[float, int] = (0.0, 1)
    for rows in range(1, (m if tiers == 1 else 1) + 1):
        per = -(-m // rows)
        row_w = max(
            sum(widths[r * per : (r + 1) * per]) + gap * (len(widths[r * per : (r + 1) * per]) - 1)
            for r in range(rows)
        )
        tall = rows * sum(heights) + gap * (rows * tiers - 1)
        best = max(best, (min(area_w / row_w, area_h / tall), rows))
    scale, rows = best
    per = -(-m // rows)
    layout: list[tuple[int, int, float, float]] = []  # tier, index, x, y (m, page frame)
    y = 0.0
    for r in range(rows - 1, -1, -1):  # the first pieces on the top row
        for i in range(tiers):
            x = 0.0
            for k in range(r * per, min((r + 1) * per, m)):
                layout.append((i, k, x, y))
                x += widths[k] + gap
            y += heights[i] + gap
    total_h = y - gap
    total_w = max(x for _i, _k, x, _y in layout) + max(widths)
    x0 = doc.margin + (area_w - total_w * scale) / 2
    y0 = doc.margin + 20
    c = doc.canvas

    edges = piece_edges(p)

    def draw(piece: CutPiece, ox: float, oy: float, zoom: float = 1.0) -> None:
        label = piece.label
        fin = np.asarray(piece.finished, dtype=np.float64)
        lo = fin.min(axis=0)
        k = scale * zoom

        def to(q: Any) -> tuple[float, float]:
            return (ox + (float(q[0]) - lo[0]) * k, oy + (float(q[1]) - lo[1]) * k)

        c.polygon([to(q) for q in fin], stroke=(0, 0, 0), width=0.8)
        centre = fin.mean(axis=0)
        cx, cy = to(centre)
        short = label.rsplit("-", 1)[-1]
        c.text(cx - 2.6 * len(short), cy, short, 9, True)
        for name, pts in edges[label].items():
            # A side's number a third of the way up, clear of the piece's name.
            along = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
            frac = 0.33 if name in ("left", "right") else 0.5
            target = frac * along[-1] if pts[0][1] <= pts[-1][1] else (1 - frac) * along[-1]
            mid = np.array([np.interp(target, along, pts[:, c]) for c in (0, 1)])
            inward = centre - mid
            norm = float(np.linalg.norm(inward)) or 1.0
            at = mid + inward / norm * min(0.25 * norm, 16.0 / k)
            tx, ty = to(at)
            text = number.get((label, name), "?")
            colour = (0.8, 0.1, 0.1) if text == "RIM" else (0.11, 0.37, 0.71)
            c.text(tx - 2.2 * len(text), ty - 3, text, 8, True, colour)

    for i, k, x, y in layout:
        draw(by[(i, k)], x0 + x * scale, y0 + y * scale)
    if tip is not None:
        size = float(max(np.ptp(tip.finished[:, 0]), np.ptp(tip.finished[:, 1])))
        zoom = 0.8 * box / (size * scale)  # fills its box: larger or smaller than the rest
        bx = w - doc.margin - box + 0.1 * box
        tip_y = y0 + max(total_h * scale, 0.8 * box) - size * scale * zoom
        draw(tip, bx, tip_y, zoom)
        if abs(zoom - 1.0) > 0.05:
            c.text(
                bx,
                tip_y - 14,
                f"{tip.label}: drawn at {zoom:.1f} x the scale of the other pieces",
                8,
                color=(0.35, 0.38, 0.42),
            )
    doc.y = doc.margin


def write_shape_build(ctx: PackContext, p: PrimitiveDesign, path: Path) -> Path:
    """``<slug>-<shape>-build.pdf``: the sewing guide of a special shape (ADR-0068).

    Its preparation, a cut table (each piece's template, as printed or turned over, and
    rim page), a seam map (the pieces laid out flat, every edge labelled with its seam
    number), every seam in sewing order naming both edges and where to start
    (:func:`envelopelab.export.sewing.sewing_plan`), and the result of following those
    seams virtually (:func:`envelopelab.export.sewing.verify_sewing`).
    """
    from envelopelab.export.sewing import sewing_plan, verify_sewing
    from envelopelab.export.shop import GREEN, RED, _wrap

    prim = p.primitive
    plan = sewing_plan(p)
    check = verify_sewing(plan)
    doc = Pages(A3_LANDSCAPE, f"{ctx.design.meta.name} - {prim.name} sewing guide")
    doc.title(
        f"{prim.name.upper()} - SEWING GUIDE",
        "",
        "generated from the design - each template printed side up shows its piece as seen "
        "from OUTSIDE - sew with the outsides together",
    )
    for line in _wrap(check.summary(), 170):
        doc.text_centre(doc.y, line, 10, bold=True, color=GREEN if check.passed else RED)
        doc.y -= 15
    doc.y -= 6

    def step_rows(steps: list[tuple[str, str]], first: int) -> None:
        for k, (step, text) in enumerate(steps, start=first):
            lines = _wrap(text, 150)
            doc._need(13 * (len(lines) + 1) + 14)
            doc.canvas.text(doc.margin, doc.y, str(k), 12, True)
            doc.canvas.text(doc.margin + 30, doc.y, step, 11, True)
            for j, line in enumerate(lines):
                doc.canvas.text(doc.margin + 220, doc.y - 13 * j, line, 9)
            doc.y -= 13 * len(lines) + 4
            doc.canvas.text(doc.margin + 220, doc.y, "notes:", 7, color=(0.5, 0.5, 0.5))
            doc.canvas.line(
                doc.margin + 250,
                doc.y - 2,
                doc.size[0] - doc.margin,
                doc.y - 2,
                (0.75, 0.75, 0.75),
                0.4,
            )
            doc.y -= 18

    procedure = build_steps(ctx, p)
    sew_at = next(k for k, (s, _t) in enumerate(procedure) if s == "SEW THE SKIN")
    doc.heading("PREPARE", doc.margin)
    step_rows(procedure[:sew_at], 1)
    doc.heading("CUT TABLE: WHICH TEMPLATE EACH PIECE IS CUT FROM", doc.margin)
    doc.table(
        ["piece", "template (print/)", "how", "rim page (mark only)", "fabric"],
        cut_table(ctx, p),
        [2.4, 4.4, 3.4, 4.4, 1.4],
    )
    doc.new_page()
    doc.heading("SEAM MAP: EVERY EDGE WITH THE NUMBER OF ITS SEAM (RIM: SEWN TO THE ENVELOPE)")
    doc.canvas.text(
        doc.margin,
        doc.y,
        "pieces as printed (seen from outside), tier A at the bottom, the tip disc on the "
        "right; the same number on two edges: sew them together",
        8,
        color=(0.35, 0.38, 0.42),
    )
    doc.y -= 14
    _seam_map(doc, p, plan)
    doc.new_page()
    doc.heading(
        f"SEW: {len(plan.steps) - 1} SKIN SEAMS AND THE RIM, IN ORDER (outsides together)",
        doc.margin,
    )
    for step in plan.steps:
        lines = _wrap(step.text, 135)
        doc._need(13 * len(lines) + 10)
        doc.canvas.rect(doc.margin, doc.y - 2, 9, 9, stroke=(0, 0, 0))
        doc.canvas.text(doc.margin + 16, doc.y, f"{step.number}", 11, True)
        doc.canvas.text(doc.margin + 50, doc.y, step.stage.upper(), 9, True)
        for j, line in enumerate(lines):
            doc.canvas.text(doc.margin + 150, doc.y - 13 * j, line, 9)
        lengths = (
            f"{step.length_a * 1000:.0f} / {step.length_b * 1000:.0f} mm"
            if step.b
            else f"rim {step.length_a * 1000:.0f} / line {step.length_b * 1000:.0f} mm"
        )
        doc.canvas.text(doc.size[0] - doc.margin - 150, doc.y, lengths, 8, color=(0.35, 0.38, 0.42))
        doc.y -= 13 * len(lines) + 6
    doc.heading("ON THE ENVELOPE", doc.margin)
    step_rows(procedure[sew_at + 1 :], sew_at + 2)
    doc.heading("CHECK OF THESE INSTRUCTIONS", doc.margin)
    doc.kv(
        [(name, "pass" if ok else "FAILS") for name, ok in check.checks.items()]
        + [
            ("seams sewn", str(check.seams)),
            ("worst seam length difference", f"{check.worst_mismatch * 1000:.1f} mm"),
            ("open boundaries of the sewn skin", str(check.boundary_loops)),
            ("Euler characteristic (1: a disc)", str(check.euler)),
            ("sewn mesh", f"{check.vertices} nodes, {check.triangles} triangles"),
        ]
    )
    return doc.save(path)


def write_turning_vents(ctx: PackContext, out: Path) -> list[Path]:
    """``<slug>-turning-vents.pdf`` and ``<slug>-vent-panels.pdf``."""
    d = ctx.design
    rig = None if ctx.outputs is None else ctx.outputs.rigging
    results = {v.name: v for v in (rig.turning_vents if rig is not None else [])}
    doc = Pages(A3_LANDSCAPE, f"{d.meta.name} - turning vents")
    doc.title("TURNING VENTS - PLACEMENT AND ASSEMBLY", "", f"{len(d.turning_vents)} vents")
    rows = []
    for v in d.turning_vents:
        r = results.get(v.name)
        gores = f"{v.seam} / {v.seam % ctx.gores + 1}"
        if r is None:
            rows.append(
                [
                    v.name,
                    str(v.seam),
                    gores,
                    ", ".join(v.rows),
                    v.direction,
                    mm(v.opening_width),
                    "-",
                    "-",
                    "-",
                    "-",
                    "-",
                ]
            )
            continue
        rows.append(
            [
                v.name,
                str(v.seam),
                gores,
                ", ".join(v.rows),
                v.direction,
                mm(v.opening_width),
                f"{r.jet.slot_length:.3f} m",
                f"{r.jet.area:.3f} m2",
                ctx.physics(f"{r.jet.thrust:.1f} N / {r.jet.torque:.0f} N m"),
                ctx.physics(f"{r.jet.mass_flow:.2f} kg/s, {r.jet.heat_loss / 1000:.0f} kW"),
                f"{r.control_line.length:.2f} m",
            ]
        )
    doc.table(
        [
            "Vent",
            "Seam",
            "Gores",
            "Rows",
            "Turns",
            "Opening",
            "Slot",
            "Open area",
            "Thrust / torque (open)",
            "Air / heat loss",
            "Control line",
        ],
        rows,
        [1.6, 0.7, 1, 1, 1.6, 1, 1, 1, 2, 2, 1.2],
    )
    if rig is not None and rig.turning_vents:
        doc.kv(
            [
                (
                    "Net turning torque",
                    ctx.physics(f"{rig.net_torque:.0f} N m (all vents fully open)"),
                ),
                ("Net side force", ctx.physics(f"{rig.net_side_force:.1f} N")),
            ]
        )
    first = doc.save(out / ctx.file("turning-vents.pdf"))
    panels = Pages(A3_LANDSCAPE, f"{d.meta.name} - vent panels")
    panels.title(
        "VENT PANELS", "", "the panels that carry a vent: mark the vent on them before assembly"
    )
    prow = []
    for v in d.turning_vents:
        for row in v.rows:
            for g in (v.seam, v.seam % ctx.gores + 1):
                prow.append(
                    [
                        f"gore {g}",
                        f"panel {row}",
                        v.name,
                        f"seam {v.seam}",
                        "left of the seam" if g == v.seam else "right of the seam",
                    ]
                )
    panels.table(["Gore", "Panel", "Vent", "Seam", "Side"], prow, [1, 1, 2, 1, 2])
    return [first, panels.save(out / ctx.file("vent-panels.pdf"))]


def write_parachute(ctx: PackContext, path: Path) -> Path:
    """``<slug>-parachute.pdf``: parachute pattern data and rigging lengths."""
    d = ctx.design
    g = d.gores
    assert g is not None
    rig = None if ctx.outputs is None else ctx.outputs.rigging
    doc = Pages(A3_LANDSCAPE, f"{d.meta.name} - parachute")
    pr = None if rig is None else rig.parachute
    doc.title(
        "PARACHUTE - PATTERN DATA & RIGGING",
        "",
        f"cut from {ctx.template_for('parachute-panel')}"
        + (
            f" and {ctx.template_for('parachute-centre')}"
            if pr is not None and pr.centre_panel
            else ""
        )
        if pr is not None
        else "no parachute",
    )
    rows = [
        (
            "Parachute hole diameter",
            f"{both(g.parachute_hole_diameter)} (radius {mm(g.parachute_hole_diameter / 2)})",
        ),
        ("Seal overlap", f"{both(g.seal_overlap)} (along the fabric, all round)"),
    ]
    if pr is not None:
        geo = pr.geometry
        rows += [
            ("Parachute diameter", both(geo.diameter)),
            ("Radial panels", f"{pr.panel_count}"),
            ("Fabric", f"{geo.meridian_length:.3f} m edge to apex, {geo.area:.2f} m2"),
            ("Crown pressure", ctx.physics(f"{pr.crown_pressure:.1f} Pa")),
            ("Shroud-line load (static)", ctx.physics(f"{pr.force:.0f} N")),
            ("Shroud lines", f"{both(pr.shroud.length)} x{pr.shroud.count}"),
            ("Centralising lines", f"{both(pr.centralizing.length)} x{pr.centralizing.count}"),
        ]
        op = pr.opening
        seal = "NOT REACHABLE" if op.seal_open_travel is None else f"{op.seal_open_travel:.3f} m"
        full = "NOT REACHABLE" if op.full_open_travel is None else f"{op.full_open_travel:.3f} m"
        rows.append(("Red-line pull", f"seal open {seal}, fully open {full}"))
    if rig is not None and rig.red_line is not None:
        rows.append(
            (
                "Red line",
                f"{rig.red_line.line.length:.2f} m / "
                f"{ft_in(rig.red_line.line.length)} (route {rig.red_line.route_length:.2f} m "
                "+ spare)",
            )
        )
    doc.kv(rows)
    table = rigging_table(rig, ctx.scale is not None)
    keep = [k for k, r in enumerate(table.rows) if r[0] in ("parachute", "red line")]
    doc.heading("LINES AND RINGS", x=doc.margin)
    doc.table(
        table.columns,
        [table.rows[k] for k in keep],
        [1.2, 1.6, 0.6, 1.1, 0.9, 1, 1, 0.9, 0.7, 0.8, 1, 0.8],
        {i for i, k in enumerate(keep) if k in table.fails},
    )
    return doc.save(path)


def write_scoop(ctx: PackContext, path: Path) -> Path:
    """``<slug>-scoop.pdf``: scoop, flying wires (each wire), legs and red line."""
    d = ctx.design
    rig = None if ctx.outputs is None else ctx.outputs.rigging
    doc = Pages(A3_LANDSCAPE, f"{d.meta.name} - scoop and mouth rigging")
    doc.title("SCOOP, MOUTH RIGGING & FLYING WIRES")
    sc = None if rig is None else rig.scoop
    if sc is not None:
        last = sc.first_gore + sc.gore_count - 1
        doc.kv(
            [
                ("Scoop", f"gores {sc.first_gore}-{last}, {sc.zone}"),
                ("Slant length", both(sc.slant_length)),
                ("Bottom radius", both(sc.bottom_radius)),
                (
                    "Panel (finished)",
                    f"{mm(sc.panel.top_width)} at the mouth, "
                    f"{mm(sc.panel.bottom_width)} at the bottom",
                ),
                ("Mass", ctx.physics(f"{sc.mass.total_mass:.2f} kg")),
                ("Wind load", ctx.physics("not assessed")),
            ]
        )
    else:
        doc.kv([("Scoop", "none")])
    fw = None if rig is None else rig.flying_wires
    if fw is not None:
        doc.kv(
            [
                ("Flying wires", f"{fw.wires.count}, {fw.geometry.group_size} load tapes each"),
                ("Suspended weight", ctx.physics(f"{fw.suspended_weight:.0f} N")),
                ("Limit weight", ctx.physics(f"{fw.limit_weight:.0f} N")),
            ]
        )
        doc.heading("FLYING-WIRE LENGTHS", x=doc.margin)
        doc.table(
            ["Wire", "Length", "English", "Limit tension"],
            [
                [str(k), f"{length:.3f} m", ft_in(length), ctx.physics(f"{t:.0f} N")]
                for k, (length, t) in enumerate(
                    zip(fw.geometry.wire_lengths, fw.wire_tensions, strict=False), start=1
                )
            ],
            [1, 2, 2, 2],
            row_height=14,
        )
    table = rigging_table(rig, ctx.scale is not None)
    keep = [k for k, r in enumerate(table.rows) if r[0] == "flying wires"]
    if keep:
        doc.heading("WIRES AND LEGS", x=doc.margin)
        doc.table(
            table.columns,
            [table.rows[k] for k in keep],
            [1.2, 1.6, 0.6, 1.1, 0.9, 1, 1, 0.9, 0.7, 0.8, 1, 0.8],
            {i for i, k in enumerate(keep) if k in table.fails},
        )
    if fw is None and sc is None:
        doc.kv([("Flying wires", "none defined: the basket is not attached")])
    return doc.save(path)
