"""Build-pack output QA (AGENTS.md §6.6), measured from the exported files.

:func:`check_pack` reads a pack written by :mod:`envelopelab.export.build_pack` and checks:

* every file in ``index.json`` exists and every file in the directory is listed;
* format 5: every template is in ``print/`` and ``print/`` holds nothing else;
* format 3: every piece is on one page of its own file (never split), listed with its
  sheet; the page has one side no longer than the roll, or says in red that the piece
  is larger than the roll both ways; it carries both calibration lines (across and
  along), each measuring what its label says; every sheet is drawn exactly once;
* every DXF declares millimetres (``$INSUNITS`` = 4);
* every calibration line (DXF layer ``CAL`` and every PDF page) measures what its label
  says, measured from the drawn geometry, and the label was generated from the same
  value (its numbers match);
* every PDF page is as wide as the roll;
* a scale-model pack (``scale_model`` in the index): every template page is one sheet of
  its paper (either way up) or says in red that its piece is larger than the paper, and
  states the scale;
* every sheet header (piece, cut count, fabric, finished size) matches the index, and the
  finished size matches the ``SEW`` outline drawn in the DXF;
* panel colours (ADR-0055): a sheet's colours account for every piece it cuts (their
  counts add up to the cut count, each gore or piece once, the counts match the numbers
  listed), and the DXF label and every template page of the sheet print the colour line
  generated from the index entry (``%COLOURS`` comment; a page drawn for one gore: that
  gore's colour);
* format 7 (ADR-0073): a scale-model piece split across sheets is on numbered tiles 1 to
  n, each naming its sheet (``%TILE`` comment), one sheet of the paper with its own
  calibration lines;
* format 9 (ADR-0087): with a longest page (``max_page_length_mm``), every template page
  on the roll or on a model's paper with only a width is no longer (a model page that
  says in red that its piece is larger than the paper aside); a 1:1 piece split along
  its length is on numbered pages 1 to n (``%TILE``), each with its own pair of
  calibration lines, and its labels are checked against what each page prints (lines
  drawn in a clipped window count only inside it);
* format 6 (ADR-0066): a skin piece cut from another piece's template is that piece
  moved and turned (or turned over, as the index says) within the pack's tolerance,
  measured from both DXFs, and is on the same template file;
* every sewn edge pair differs by its planned ease (``ease_mm``, 0 for edges cut to the
  same length) within its tolerance (default 3 mm), measured from the ``EDGE_*``
  polylines and, for a shape's footprint lines, the ``ATTACH`` polylines;
* legible labels (ADR-0083, ADR-0084; template pages that record ``origin_mm``, and
  nested sheets): every line of text, measured from the page stream with the font's
  advance widths, is at least 8 pt, overlaps no other text, and either lies inside its
  own piece's cut outline crossing no drawn line, or lies in its piece's label block
  (``%LABELS``), where the cut and sewn lines run on over the text's white backing (the
  footer: inside the page, crossing no line);
* nested sheets (ADR-0082, when the index has ``nested``): every template is on exactly
  one nested sheet or listed as not nested; every sheet is exactly as wide as the roll and
  no longer than its limit; every sheet carries one calibration line each way for all its
  pieces, each measuring what its label says, and no piece on it has one of its own
  (ADR-0086); each piece carries its colour line; every piece's cut outline, read from
  its DXF and turned and placed as the index says, lies on the sheet and keeps at least
  the nesting gap from every other piece; a scale model's nested sheet of paper
  (ADR-0085) is instead the paper, portrait or landscape (a width-only size: that wide,
  within the limit), states the scale, and every piece and label block lies inside the
  printer margin;
* the documents: every PDF opens and has pages, the panel dimensions list every envelope
  panel with the index's cut count and fabric, and the 3D view is self-contained (no
  file or address outside the page) with a readable scene.

The index entries are the design data of the export; a pack is consistent when the
drawn geometry agrees with them.
"""

from __future__ import annotations

import json
import re
import zlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from envelopelab.export.build_pack import CAD_DIR, INDEX, PT_PER_M
from envelopelab.solvers.membrane import FloatArray

HEADER = re.compile(
    r"^(?P<piece>.+?) \| (?P<kind>.+?) \| cut (?P<cut>\d+) \| fabric (?P<fabric>.+?) \| "
    r"finished (?P<w>\d+) x (?P<h>\d+) mm$"
)
CAL_LABEL = re.compile(
    r"(?<!along: )must measure (?P<len>\d+) mm at 1:1, ticks every (?P<tick>\d+) mm"
)
SIZE_TOLERANCE_MM = 1.0  # header sizes are rounded to whole mm
CAL_TOLERANCE_MM = 0.1


@dataclass(frozen=True)
class QAFinding:
    """A failed check: the file it concerns and what is wrong."""

    file: str
    check: str
    message: str


def _polyline_length(points: list[tuple[float, float]]) -> float:
    p = np.asarray(points, dtype=np.float64)
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) if len(p) > 1 else 0.0


def _read_dxf(path: Path) -> dict[str, Any]:
    from ezdxf.entities.lwpolyline import LWPolyline
    from ezdxf.filemanagement import readfile

    doc = readfile(path)
    msp = doc.modelspace()
    out: dict[str, Any] = {
        "units": doc.header.get("$INSUNITS", 0),
        "edges": {},
        "sew": None,
        "cut": None,
        "cal_lines": [],
        "cal_text": [],
        "label": [],
    }
    attach = 0
    for e in msp:
        layer = e.dxf.layer
        kind = e.dxftype()
        if isinstance(e, LWPolyline):
            pts = [(float(x), float(y)) for x, y, *_ in e.get_points()]
            if e.closed:
                pts.append(pts[0])
            if layer == "SEW":
                out["sew"] = np.asarray(pts)
            elif layer == "CUT" and out["cut"] is None:
                out["cut"] = np.asarray(pts)
            elif layer.startswith("EDGE_"):
                out["edges"][layer[5:].lower()] = pts
            elif layer == "ATTACH":
                # Footprint lines are sewn edges too, named in drawing order.
                attach += 1
                out["edges"][f"attach{attach}"] = pts
        elif kind == "LINE" and layer == "CAL":
            s, t = e.dxf.start, e.dxf.end
            out["cal_lines"].append(((s.x, s.y), (t.x, t.y)))
        elif kind == "TEXT" and layer == "CAL":
            out["cal_text"].append(e.dxf.text)
        elif kind == "TEXT" and layer == "LABEL":
            out["label"].append(e.dxf.text)
    return out


def _pdf_pages(path: Path) -> list[tuple[float, str]]:
    """(page width in pt, decompressed content stream) of every page, in order."""
    data = path.read_bytes()
    objects = {
        int(m.group(1)): m.group(2)
        for m in re.finditer(rb"(\d+) 0 obj\n(.*?)\nendobj\n", data, re.S)
    }
    pages = []
    for body in objects.values():
        if b"/Type /Page " not in body:
            continue
        width = float(re.search(rb"/MediaBox \[0 0 ([\d.]+) [\d.]+\]", body).group(1))  # type: ignore[union-attr]
        width *= _user_unit(body)
        content = int(re.search(rb"/Contents (\d+) 0 R", body).group(1))  # type: ignore[union-attr]
        raw = re.search(rb"stream\n(.*)\nendstream", objects[content], re.S).group(1)  # type: ignore[union-attr]
        pages.append((width, zlib.decompress(raw).decode("latin-1")))
    return pages


def _check_cal_dxf(name: str, dxf: dict[str, Any]) -> list[QAFinding]:
    if not dxf["cal_lines"] or not dxf["cal_text"]:
        return [QAFinding(name, "calibration", "no calibration line or label")]
    m = CAL_LABEL.search(dxf["cal_text"][0])
    if m is None:
        return [QAFinding(name, "calibration", f"unreadable label {dxf['cal_text'][0]!r}")]
    lines = dxf["cal_lines"]
    main = max(lines, key=lambda ln: abs(ln[1][0] - ln[0][0]))
    measured = abs(main[1][0] - main[0][0])
    ticks = sorted(ln[0][0] for ln in lines if ln is not main)
    out = []
    if abs(measured - float(m["len"])) > CAL_TOLERANCE_MM:
        out.append(
            QAFinding(name, "calibration", f"line measures {measured:.2f} mm, label {m['len']} mm")
        )
    if len(ticks) > 1 and abs(float(np.diff(ticks).max()) - float(m["tick"])) > CAL_TOLERANCE_MM:
        out.append(QAFinding(name, "calibration", "tick spacing differs from its label"))
    return out


def _check_cal_pdf(name: str, page: int, content: str) -> list[QAFinding]:
    m = re.search(r"%CAL (\d+) (\d+)\n[^\n]*?([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S", content)
    if m is None:
        return [QAFinding(name, "calibration", f"page {page}: no calibration line")]
    drawn = (float(m.group(5)) - float(m.group(3))) / PT_PER_M * 1000.0
    label = CAL_LABEL.search(content)
    out = []
    if abs(drawn - float(m.group(1))) > 0.05 * 1000.0 / PT_PER_M * 2 + CAL_TOLERANCE_MM:
        out.append(
            QAFinding(name, "calibration", f"page {page}: line {drawn:.2f} mm, label {m.group(1)}")
        )
    if label is None or label["len"] != m.group(1) or label["tick"] != m.group(2):
        out.append(QAFinding(name, "calibration", f"page {page}: label differs from the line"))
    return out


def check_pack(out_dir: str | Path) -> list[QAFinding]:
    """Check an exported build pack (module docstring).

    Parameters
    ----------
    out_dir : str or Path
        Pack directory.

    Returns
    -------
    list of QAFinding
        Empty when the pack passes.
    """
    root = Path(out_dir)
    findings: list[QAFinding] = []
    index_path = root / CAD_DIR / INDEX
    if not index_path.is_file():
        index_path = root / INDEX  # formats 1 and 2
    if not index_path.is_file():
        return [QAFinding(INDEX, "index", "index.json is missing")]
    index = json.loads(index_path.read_text(encoding="utf-8"))
    documents = index.get("documents", [])
    templates = index.get("templates", [])
    listed = {s["file"] for s in index["sheets"]} | ({index["pdf"]} if "pdf" in index else set())
    listed |= {d["file"] for d in documents} | {t["file"] for t in templates}
    nested = index.get("nested")
    if nested and nested.get("file"):
        listed.add(nested["file"])
    own = index_path.relative_to(root).as_posix()
    present = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} - {own}
    findings += [QAFinding(f, "index", "listed but missing") for f in sorted(listed - present)]
    findings += [QAFinding(f, "index", "present but not listed") for f in sorted(present - listed)]

    dxfs: dict[str, dict[str, Any]] = {}
    for entry in index["sheets"]:
        name = entry["file"]
        if name not in present:
            continue
        dxf = _read_dxf(root / name)
        dxfs[name] = dxf
        if dxf["units"] != 4:
            findings.append(QAFinding(name, "units", f"$INSUNITS is {dxf['units']}, not 4 (mm)"))
        findings += _check_cal_dxf(name, dxf)
        header = HEADER.match(dxf["label"][0]) if dxf["label"] else None
        if header is None:
            findings.append(QAFinding(name, "header", "no readable sheet header"))
            continue
        expected = {
            "piece": entry["piece"],
            "kind": entry["kind"],
            "cut": str(entry["cut_count"]),
            "fabric": entry["fabric"],
        }
        for key, value in expected.items():
            if header[key] != value:
                findings.append(
                    QAFinding(name, "header", f"{key} {header[key]!r} != index {value!r}")
                )
        findings += _check_colours(name, entry, dxf["label"])
        sew = dxf["sew"]
        drawn = (sew.max(axis=0) - sew.min(axis=0)) if sew is not None else np.zeros(2)
        for k, key in enumerate(("w", "h")):
            idx = entry["finished_width_mm" if key == "w" else "finished_height_mm"]
            if abs(float(header[key]) - idx) > SIZE_TOLERANCE_MM:
                findings.append(QAFinding(name, "header", f"{key} {header[key]} != index {idx}"))
            if abs(float(drawn[k]) - idx) > SIZE_TOLERANCE_MM:
                findings.append(
                    QAFinding(name, "header", f"drawn {key} {drawn[k]:.1f} != index {idx}")
                )

    for pair in index.get("seam_pairs", []):
        sides = []
        for side in (pair["a"], pair["b"]):
            total = 0.0
            for ref in side:
                edge = dxfs.get(ref["file"], {}).get("edges", {}).get(ref["edge"])
                if edge is None:
                    findings.append(QAFinding(ref["file"], "seam", f"no edge {ref['edge']!r}"))
                    total = float("nan")
                    break
                total += _polyline_length(edge)
            sides.append(total)
        a, b = sides
        ease = float(pair.get("ease_mm", 0.0))
        if np.isfinite(a) and np.isfinite(b) and abs(a - b - ease) > pair["tolerance_mm"]:
            names = " + ".join(f"{r['file']}:{r['edge']}" for r in pair["a"])
            other = " + ".join(f"{r['file']}:{r['edge']}" for r in pair["b"])
            planned = f" (planned ease {ease:+.1f} mm)" if ease else ""
            findings.append(
                QAFinding(names, "seam", f"{a:.1f} mm against {other} {b:.1f} mm{planned}")
            )

    findings += _check_templates(root, index, present)
    findings += _check_nested(root, index, present, dxfs)
    findings += _check_shared(index, dxfs)
    findings += _check_sewing(index, dxfs)
    pdf = root / index.get("pdf", "")
    if "pdf" in index and pdf.is_file():
        roll_pt = index["roll_width_mm"] / 1000.0 * PT_PER_M
        pages = _pdf_pages(pdf)
        expected_pages = sum(int(s["pdf_pages"]) for s in index["sheets"])
        if len(pages) != expected_pages:
            findings.append(
                QAFinding(index["pdf"], "pdf", f"{len(pages)} pages, index lists {expected_pages}")
            )
        for k, (width, content) in enumerate(pages, start=1):
            if abs(width - roll_pt) > 1.0:
                findings.append(
                    QAFinding(
                        index["pdf"],
                        "page size",
                        f"page {k}: {width:.0f} pt, roll {roll_pt:.0f} pt",
                    )
                )
            findings += _check_cal_pdf(index["pdf"], k, content)
    findings += _check_documents(root, index, present)
    return findings


def _entry_colours(entry: dict[str, Any]) -> list[tuple[str | None, list[int]]]:
    return [(c.get("colour"), [int(n) for n in c.get("numbers", [])]) for c in entry["colours"]]


def _check_colours(name: str, entry: dict[str, Any], labels: list[str]) -> list[QAFinding]:
    """A sheet's panel colours (module docstring): counts and the DXF colour line."""
    from envelopelab.export.build_pack import colour_line

    if "colours" not in entry:
        return []
    findings = []
    numbers = [n for c in entry["colours"] for n in c.get("numbers", [])]
    if sum(int(c["count"]) for c in entry["colours"]) != int(entry["cut_count"]):
        findings.append(QAFinding(name, "colours", "colour counts do not add up to the cut"))
    if len(set(numbers)) != len(numbers):
        findings.append(QAFinding(name, "colours", "a gore or piece has two colours"))
    if any(int(c["count"]) != len(c.get("numbers", [])) for c in entry["colours"]):
        findings.append(QAFinding(name, "colours", "a count differs from the numbers listed"))
    line = colour_line(_entry_colours(entry), entry["kind"])
    if line not in labels[1:2]:
        findings.append(QAFinding(name, "colours", f"DXF label lacks {line!r}"))
    return findings


def _page_colours(entry: dict[str, Any], page: dict[str, Any], content: str) -> list[QAFinding]:
    """The colour line on a template page (the page's ``%COLOURS`` comment)."""
    from envelopelab.export.build_pack import colour_line

    colours = _entry_colours(entry)
    gore = page.get("gore")
    if gore is not None:
        mine = [c for c, where in colours if int(gore) in where]
        line = f"colour of this panel (gore {gore}): {(mine[0] if mine else None) or 'none chosen'}"
    else:
        line = colour_line(colours, entry["kind"])
    if f"%COLOURS {line}\n" in content or content.rstrip().endswith(f"%COLOURS {line}"):
        return []
    return [QAFinding(page["sheet"], "colours", f"template page lacks {line!r}")]


def _page_boxes(path: Path) -> list[tuple[float, float, str]]:
    """(width, height in pt, content stream) of every page of a PDF, in order."""
    data = path.read_bytes()
    objects = {
        int(m.group(1)): m.group(2)
        for m in re.finditer(rb"(\d+) 0 obj\n(.*?)\nendobj\n", data, re.S)
    }
    pages = []
    for body in objects.values():
        if b"/Type /Page " not in body:
            continue
        box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", body)
        content = re.search(rb"/Contents (\d+) 0 R", body)
        if box is None or content is None:
            continue
        raw = re.search(rb"stream\n(.*)\nendstream", objects[int(content.group(1))], re.S)
        text = zlib.decompress(raw.group(1)).decode("latin-1") if raw else ""
        unit = _user_unit(body)
        pages.append((float(box.group(1)) * unit, float(box.group(2)) * unit, text))
    return pages


def _user_unit(page: bytes) -> float:
    """A page object's user unit, in multiples of 1/72 in (1 when it sets none; ADR-0088):
    its media box times this is its size in pt."""
    m = re.search(rb"/UserUnit ([\d.]+)", page)
    return 1.0 if m is None else float(m.group(1))


CALV = re.compile(r"%CALV (\d+) (\d+)\n[^\n]*?([\d.]+) ([\d.]+) m ([\d.]+) ([\d.]+) l S")
CALV_LABEL = re.compile(r"along: must measure (\d+) mm at 1:1, ticks every (\d+) mm")


def _check_cal_vertical(name: str, page: int, content: str) -> list[QAFinding]:
    m = CALV.search(content)
    if m is None:
        return [QAFinding(name, "calibration", f"page {page}: no calibration line along")]
    drawn = (float(m.group(6)) - float(m.group(4))) / PT_PER_M * 1000.0
    if abs(drawn - float(m.group(1))) > 0.05 * 1000.0 / PT_PER_M * 2 + CAL_TOLERANCE_MM:
        return [
            QAFinding(name, "calibration", f"page {page}: along {drawn:.2f} mm, label {m.group(1)}")
        ]
    label = CALV_LABEL.search(content)
    if label is None or label.group(1) != m.group(1) or label.group(2) != m.group(2):
        return [QAFinding(name, "calibration", f"page {page}: along label differs from the line")]
    return []


def _outline(points: Any) -> FloatArray:
    """A closed DXF polyline (mm, first point repeated) as an outline in m."""
    pts = np.asarray(points, dtype=np.float64) / 1000.0
    return pts[:-1] if len(pts) > 1 and np.allclose(pts[0], pts[-1]) else pts


def _check_shared(index: dict[str, Any], dxfs: dict[str, dict[str, Any]]) -> list[QAFinding]:
    """Format 6 (ADR-0066): a piece cut from another piece's template is that piece moved
    and turned (turned over when the index says so) within the pack's tolerance, measured
    from both DXFs' sewn and cut outlines, and both are on the same template."""
    from envelopelab.geometry.congruence import hausdorff, match_outline

    findings: list[QAFinding] = []
    tolerance = float(index.get("share_tolerance_mm", 1.0)) / 1000.0
    by_file = {e["file"]: e for e in index["sheets"]}
    for entry in index["sheets"]:
        first = entry.get("shares_template_of")
        if not first:
            continue
        name = entry["file"]
        other = by_file.get(first)
        if other is None:
            findings.append(QAFinding(name, "shared template", f"{first} is not a sheet"))
            continue
        if other.get("template") != entry.get("template"):
            findings.append(QAFinding(name, "shared template", f"not on {first}'s template file"))
        mine, theirs = dxfs.get(name), dxfs.get(first)
        if not mine or not theirs or mine["sew"] is None or theirs["sew"] is None:
            continue
        if entry.get("trim_to_own_rim"):
            # Standardized (ADR-0067): its top and sides lie along the deeper piece's.
            findings += _check_trimmed(name, first, entry, mine, theirs, tolerance)
            continue
        flip = np.diag([-1.0, 1.0])
        sew = _outline(mine["sew"])
        cut = _outline(mine["cut"]) if mine["cut"] is not None else None
        if entry.get("turned_over"):
            sew = (sew @ flip)[::-1]
            cut = None if cut is None else (cut @ flip)[::-1]
        motion = match_outline(_outline(theirs["sew"]), sew, tolerance, allow_mirror=False)
        how = "turned over" if entry.get("turned_over") else "moved and turned"
        if motion is None:
            findings.append(
                QAFinding(name, "shared template", f"not {first} {how} within tolerance")
            )
            continue
        if cut is not None and theirs["cut"] is not None:
            gap = hausdorff(_outline(theirs["cut"]), motion.apply(cut), tolerance / 4.0)
            if gap > tolerance:
                findings.append(
                    QAFinding(name, "shared template", f"cut outline {gap * 1000:.1f} mm off")
                )
    return findings


def _check_sewing(index: dict[str, Any], dxfs: dict[str, dict[str, Any]]) -> list[QAFinding]:
    """Format 6 (ADR-0068): every special shape's sewing steps, followed on the pieces'
    edges read from their DXFs, sew one skin whose only opening is the rim
    (:func:`envelopelab.export.sewing.verify_sewing`)."""
    from envelopelab.export.sewing import plan_from_dict, verify_sewing

    findings: list[QAFinding] = []
    for shape, data in (index.get("sewing") or {}).items():
        plan = plan_from_dict(shape, data)
        pieces = {s.piece for step in plan.steps for s in (*step.a, *step.b)}
        edges = {}
        for piece in sorted(pieces):
            dxf = dxfs.get(f"{CAD_DIR}/{piece}.dxf")
            if dxf is None:
                findings.append(QAFinding(f"{CAD_DIR}/{piece}.dxf", "sewing", f"{shape}: no sheet"))
                continue
            edges[piece] = {
                k: np.asarray(v, dtype=np.float64) / 1000.0 for k, v in dxf["edges"].items()
            }
        if len(edges) != len(pieces):
            continue
        check = verify_sewing(plan, edges)
        if not check.passed:
            findings += [QAFinding(shape, "sewing", problem) for problem in check.problems]
    return findings


def _check_trimmed(
    name: str,
    first: str,
    entry: dict[str, Any],
    mine: dict[str, Any],
    theirs: dict[str, Any],
    tolerance: float,
) -> list[QAFinding]:
    """A standardized piece (ADR-0067): its top and sides, from its DXF's edges, lie along
    the template piece's within the tolerance, turned over as the index says."""
    from envelopelab.export.build_pack import TRIM_EDGES, fit_trimmed

    edges_m, edges_t = mine["edges"], theirs["edges"]
    if not all(k in edges_m and k in edges_t for k in TRIM_EDGES):
        return [QAFinding(name, "shared template", "standardized piece without its edges")]
    data = [
        {k: np.asarray(e[k], dtype=np.float64) / 1000.0 for k in TRIM_EDGES}  # mm to m
        for e in (edges_t, edges_m)
    ]
    motion = fit_trimmed(data[0], data[1], tolerance, bool(entry.get("turned_over")))
    if motion is None:
        how = "turned over" if entry.get("turned_over") else "as it is"
        return [QAFinding(name, "shared template", f"top and sides not along {first}'s ({how})")]
    return []


def _check_templates(root: Path, index: dict[str, Any], present: set[str]) -> list[QAFinding]:
    """Template files (formats 3 and 4): one page per piece, listed, no wider than the
    roll (format 4: the page width runs across the roll; format 3: one side within it)
    or marked as larger than the roll, both calibration lines measured, every sheet drawn
    once."""
    from envelopelab.export.templates import PRINT_DIR

    findings: list[QAFinding] = []
    templates = index.get("templates", [])
    if not templates:
        return findings
    roll_pt = index["roll_width_mm"] / 1000.0 * PT_PER_M
    model = index.get("scale_model") or {}
    # Format 9 (ADR-0087): the longest page on stock of any length (the roll, or a
    # model's paper with only a width).
    longest = index.get("max_page_length_mm")
    if model and model.get("paper_height_mm") is not None:
        longest = None
    longest_pt = None if longest is None else float(longest) / 1000.0 * PT_PER_M
    drawn: set[str] = set()
    tiles: dict[str, list[int]] = {}
    by_sheet = {Path(e["file"]).stem: e for e in index["sheets"]}
    for t in templates:
        name = t["file"]
        if name not in present:
            continue
        pages = _page_boxes(root / name)
        if len(pages) != len(t["pages"]):
            findings.append(
                QAFinding(name, "template", f"{len(pages)} pages, index lists {len(t['pages'])}")
            )
        for k, ((w, h, content), entry) in enumerate(zip(pages, t["pages"], strict=False), 1):
            want = f"%PAGE {entry['sheet']} {entry['band']} {entry['bands']} "
            if want not in content:
                findings.append(QAFinding(name, "template", f"page {k}: not {entry['sheet']}"))
            marked = bool(entry.get("markings"))
            tile = entry.get("tile")
            if tile is not None:
                # A scale-model piece split across sheets (format 7, ADR-0073): every
                # sheet says which it is, and the sheets are numbered 1 to n in order.
                if f"%TILE {tile} {entry['tiles']} " not in content:
                    findings.append(QAFinding(name, "template", f"page {k}: not sheet {tile}"))
                tiles.setdefault(str(entry["sheet"]), []).append(int(tile))
            elif not marked and entry["sheet"] in drawn:
                findings.append(QAFinding(name, "template", f"{entry['sheet']} on more pages"))
            drawn.add(entry["sheet"])
            drawn.update(entry.get("markings", []))
            if int(entry.get("bands", 1)) != 1:
                findings.append(QAFinding(name, "template", f"page {k}: piece split over pages"))
            # A piece larger than the roll stays whole on its page, which must then say so;
            # any other page is no wider than the roll (format 4: its width runs across
            # the roll; format 3: one side within it).
            if model:
                findings += _check_paper_page(name, k, w, h, content, model)
            elif (
                w if index.get("format") in ROLL_FRAME_FORMATS else min(w, h)
            ) > roll_pt + 1.0 and "LARGER THAN THE" not in content:
                findings.append(
                    QAFinding(
                        name, "page size", f"page {k}: {w:.0f} x {h:.0f} pt, roll {roll_pt:.0f} pt"
                    )
                )
            if longest_pt is not None and h > longest_pt + 1.0 and "LARGER THAN THE" not in content:
                findings.append(
                    QAFinding(
                        name, "page size", f"page {k}: {h:.0f} pt long, longest {longest_pt:.0f} pt"
                    )
                )
            findings += _check_cal_pdf(name, k, content)
            findings += _check_cal_vertical(name, k, content)
            sheet_entry = by_sheet.get(str(entry["sheet"]))
            if sheet_entry is not None and "colours" in sheet_entry:
                findings += _page_colours(sheet_entry, entry, content)
            if "origin_mm" in entry:
                own = _placed_outline(root, entry)
                findings += _check_text(f"{name} page {k}", content, (w, h), [own])
    for sheet, got in tiles.items():
        if got != list(range(1, len(got) + 1)):
            findings.append(QAFinding(sheet, "template", f"sheets {got} are not 1 to {len(got)}"))
    for entry in index["sheets"]:
        if Path(entry["file"]).stem not in drawn:
            findings.append(QAFinding(entry["file"], "template", "on no template page"))
    if index.get("format") in PRINT_FOLDER_FORMATS:
        # Formats 5 and 6: the print folder is the templates, all of them and nothing else.
        listed = {t["file"] for t in templates}
        for name in sorted(listed):
            if not name.startswith(f"{PRINT_DIR}/"):
                findings.append(QAFinding(name, "print folder", f"not in {PRINT_DIR}/"))
        for name in sorted(present):
            if name.startswith(f"{PRINT_DIR}/") and name not in listed:
                findings.append(QAFinding(name, "print folder", "not a template"))
    return findings


#: Measuring tolerance of a nested piece's position and clearance, mm (the index rounds
#: positions to 0.001 mm; the DXF outlines are the same vertices as the drawn ones).
NEST_TOLERANCE_MM = 0.5


def _check_nested(
    root: Path, index: dict[str, Any], present: set[str], dxfs: dict[str, dict[str, Any]]
) -> list[QAFinding]:
    """Nested sheets (module docstring); none to check when the index has no ``nested``."""
    from envelopelab.export.build_pack import CAD_DIR
    from envelopelab.export.nesting import clearances
    from envelopelab.export.templates import turn_points

    nested = index.get("nested")
    if not nested:
        return []
    findings: list[QAFinding] = []
    name = nested.get("file") or "nested"
    roll_mm = float(index["roll_width_mm"])
    gap_mm = float(nested["gap_mm"])
    limit_mm = float(nested["max_length_mm"])
    seen: dict[str, int] = {}
    for p in nested["pages"]:
        for placed in p["placements"]:
            seen[placed["template"]] = seen.get(placed["template"], 0) + 1
    left = {n["template"] for n in nested["not_nested"]}
    for t in index.get("templates", []):
        times = seen.get(t["file"], 0)
        if times + (t["file"] in left) != 1:
            findings.append(
                QAFinding(
                    t["file"],
                    "nesting",
                    f"on {times} nested sheets, not nested: {t['file'] in left}",
                )
            )
    known = {t["file"] for t in index.get("templates", [])}
    findings += [
        QAFinding(n, "nesting", "nested but not a template") for n in sorted(set(seen) - known)
    ]
    if not nested.get("file"):
        if nested["pages"]:
            findings.append(QAFinding(name, "nesting", "pages listed without a file"))
        return findings
    if nested["file"] not in present:
        return findings
    pages = _page_boxes(root / nested["file"])
    if len(pages) != len(nested["pages"]):
        findings.append(
            QAFinding(name, "nesting", f"{len(pages)} pages, index lists {len(nested['pages'])}")
        )
    by_sheet = {Path(e["file"]).stem: e for e in index["sheets"]}
    model = index.get("scale_model")
    # On a scale model's paper (ADR-0085) every piece keeps inside the printer's margin.
    inset = float(nested.get("margin_mm", 0.0)) if model else 0.0
    for k, ((w, h, content), entry) in enumerate(zip(pages, nested["pages"], strict=False), 1):
        across, along = w / PT_PER_M * 1000.0, h / PT_PER_M * 1000.0
        # One pair of calibration lines per page, for all its pieces (ADR-0086).
        pieces_text, _f, sheet_text = content.partition("%FOOTER")
        findings += _check_cal_pdf(name, k, sheet_text)
        findings += _check_cal_vertical(name, k, sheet_text)
        if sheet_text.count("%CAL ") != 1 or sheet_text.count("%CALV ") != 1:
            findings.append(
                QAFinding(name, "calibration", f"sheet {k}: not one calibration line each way")
            )
        if "%CAL" in pieces_text:
            findings.append(
                QAFinding(name, "calibration", f"sheet {k}: a piece has its own calibration line")
            )
        if model:
            findings += _nested_paper_size(name, k, across, along, entry, model, limit_mm)
            if f"SCALE MODEL {model['scale']}" not in sheet_text:
                findings.append(QAFinding(name, "scale", f"sheet {k}: does not state the scale"))
        else:
            if abs(across - roll_mm) > 1.0 or abs(float(entry["across_roll_mm"]) - roll_mm) > 1.0:
                findings.append(
                    QAFinding(
                        name, "page size", f"sheet {k}: {across:.0f} mm across, roll {roll_mm:.0f}"
                    )
                )
            if along > limit_mm + 1.0 or abs(along - float(entry["along_roll_mm"])) > 1.0:
                findings.append(
                    QAFinding(
                        name, "page size", f"sheet {k}: {along:.0f} mm along, limit {limit_mm:.0f}"
                    )
                )
        chunks = content.partition("%FOOTER")[0].split("%PLACE ")[1:]
        if len(chunks) != len(entry["placements"]):
            findings.append(
                QAFinding(
                    name,
                    "nesting",
                    f"sheet {k}: {len(chunks)} pieces drawn, index "
                    f"lists {len(entry['placements'])}",
                )
            )
        outlines = []
        for chunk, placed in zip(chunks, entry["placements"], strict=False):
            where = f"{name} sheet {k} ({placed['template']})"
            if not chunk.startswith(f"{placed['template']} {placed['sheet']} "):
                findings.append(QAFinding(where, "nesting", "drawn piece is not the one listed"))
            band = LABELS.search(chunk)
            if band is not None and inset:
                bx = [float(band[i]) / PT_PER_M * 1000.0 for i in range(1, 5)]
                if not _within(bx[:2], bx[2:], across, along, inset):
                    findings.append(QAFinding(where, "nesting", "label block in the margin"))
            sheet_entry = by_sheet.get(str(placed["sheet"]))
            if sheet_entry is not None and "colours" in sheet_entry:
                findings += _page_colours(sheet_entry, placed, chunk)
            cut = dxfs.get(f"{CAD_DIR}/{placed['sheet']}.dxf", {}).get("cut")
            if cut is None:
                findings.append(QAFinding(where, "nesting", "no cut outline in its DXF"))
                continue
            ring = np.asarray(cut, dtype=np.float64)
            if len(ring) > 1 and np.allclose(ring[0], ring[-1]):
                ring = ring[:-1]
            out = turn_points(ring, float(placed["turn_deg"])) + np.asarray(placed["origin_mm"])
            lo, hi = out.min(axis=0), out.max(axis=0)
            if not _within(lo, hi, across, along, inset):
                where_off = "into the margin" if inset else "off the sheet"
                findings.append(QAFinding(where, "nesting", f"piece runs {where_off}"))
            outlines.append(out)
        if len(outlines) == len(entry["placements"]):
            findings += _check_text(
                f"{name} sheet {k}", content, (w, h), [o / 1000.0 * PT_PER_M for o in outlines]
            )
        for i, j, gap in clearances([o / 1000.0 for o in outlines]):
            if gap * 1000.0 < gap_mm - NEST_TOLERANCE_MM:
                a = entry["placements"][i]["template"]
                b = entry["placements"][j]["template"]
                findings.append(
                    QAFinding(
                        f"{name} sheet {k}",
                        "nesting",
                        f"{a} and {b} are {gap * 1000:.1f} mm apart, gap {gap_mm:.0f} mm",
                    )
                )
    return findings


def _within(
    lo: Sequence[float] | FloatArray,
    hi: Sequence[float] | FloatArray,
    across: float,
    along: float,
    inset: float,
) -> bool:
    """Whether the box ``lo``-``hi`` (mm) lies on a sheet ``across`` x ``along`` mm,
    ``inset`` mm in from every edge (within :data:`NEST_TOLERANCE_MM`)."""
    tol = NEST_TOLERANCE_MM
    return bool(
        lo[0] >= inset - tol
        and lo[1] >= inset - tol
        and hi[0] <= across - inset + tol
        and hi[1] <= along - inset + tol
    )


def _nested_paper_size(
    name: str,
    k: int,
    across: float,
    along: float,
    entry: dict[str, Any],
    model: dict[str, Any],
    limit_mm: float,
) -> list[QAFinding]:
    """A scale model's nested sheet (mm) is one sheet of its paper, portrait or landscape;
    with only a width set, exactly that wide and no longer than the nesting limit."""
    pw, ph = float(model["paper_width_mm"]), model.get("paper_height_mm")
    if ph is None:
        ok = abs(across - pw) <= 1.0 and along <= limit_mm + 1.0
    else:
        ph = float(ph)
        ok = (abs(across - pw) <= 1.0 and abs(along - ph) <= 1.0) or (
            abs(across - ph) <= 1.0 and abs(along - pw) <= 1.0
        )
    listed = (float(entry.get("page_width_mm", -1e9)), float(entry.get("page_height_mm", -1e9)))
    if not ok or abs(listed[0] - across) > 1.0 or abs(listed[1] - along) > 1.0:
        paper = f"{pw:.0f} x {'any' if ph is None else f'{ph:.0f}'}"
        return [
            QAFinding(
                name, "page size", f"sheet {k}: {across:.0f} x {along:.0f} mm, paper {paper} mm"
            )
        ]
    return []


#: A line of text in a page stream (as :class:`envelopelab.report.pdf.PdfCanvas` writes it).
TEXT_OP = re.compile(
    r"BT [\d.]+ [\d.]+ [\d.]+ rg /F(\d) (-?[\d.]+) Tf (-?[\d.]+) (-?[\d.]+) Td "
    r"\(((?:\\.|[^\\)])*)\) Tj ET"
)
#: A stroked or filled path: a move and its line segments, closed by ``h`` or not.
PATH_OP = re.compile(r"(-?[\d.]+) (-?[\d.]+) m((?: -?[\d.]+ -?[\d.]+ l)+)( h)?")
LABELS = re.compile(r"%LABELS (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)")
#: Measuring slack of a text box, pt (positions are written to 0.01 pt).
TEXT_SLACK = 0.25


def _placed_outline(root: Path, entry: dict[str, Any]) -> FloatArray | None:
    """A template page's piece outline on its page, pt (None: no DXF to read)."""
    from envelopelab.export.templates import turn_points

    path = root / CAD_DIR / f"{entry['sheet']}.dxf"
    if not path.is_file():
        return None
    cut = _read_dxf(path)["cut"]
    if cut is None:
        return None
    ring = np.asarray(cut, dtype=np.float64)
    if len(ring) > 1 and np.allclose(ring[0], ring[-1]):
        ring = ring[:-1]
    out: FloatArray = (
        (turn_points(ring, float(entry["turn_deg"])) + np.asarray(entry["origin_mm"]))
        / 1000.0
        * PT_PER_M
    )
    return out


def _text_items(content: str) -> list[tuple[tuple[float, float, float, float], float, str]]:
    """Every line of text in a page stream: its box (pt), size (pt) and text."""
    from envelopelab.export.page_layout import text_box

    out = []
    for m in TEXT_OP.finditer(content):
        text = re.sub(r"\\(.)", r"\1", m[5])
        size = float(m[2])
        out.append((text_box(float(m[3]), float(m[4]), text, size, m[1] == "2"), size, text))
    return out


#: A clipped window of a page stream (:meth:`envelopelab.report.pdf.PdfCanvas.begin_window`):
#: its rectangle (x, y, width, height) and the shift of what is drawn in it, pt.
WINDOW = re.compile(
    r"q (-?[\d.]+) (-?[\d.]+) ([\d.]+) ([\d.]+) re W n 1 0 0 1 (-?[\d.]+) (-?[\d.]+) cm\n"
    r"(.*?)\nQ(?:\n|$)",
    re.S,
)
#: No clip: the whole plane.
_NO_CLIP = (-np.inf, -np.inf, np.inf, np.inf)


def _stroke_segments(content: str) -> tuple[FloatArray, FloatArray]:
    """Every line segment drawn in a page stream, shape (n, 2, 2), pt, and the rectangle
    each is clipped to, shape (n, 4) (x0, y0, x1, y1; infinite when it is not): a page of
    a piece split along its length (ADR-0087) draws the whole piece clipped to the part
    it prints."""
    segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    clips: list[tuple[float, float, float, float]] = []

    def add(text: str, clip: tuple[float, float, float, float], dx: float, dy: float) -> None:
        for m in PATH_OP.finditer(text):
            pts = [(float(m[1]) + dx, float(m[2]) + dy)]
            nums = [float(v) for v in m[3].replace(" l", "").split()]
            pts += [(x + dx, y + dy) for x, y in zip(nums[0::2], nums[1::2], strict=True)]
            if m[4]:
                pts.append(pts[0])
            for a, b in zip(pts[:-1], pts[1:], strict=True):
                segs.append((a, b))
                clips.append(clip)

    end = 0
    for w in WINDOW.finditer(content):
        add(content[end : w.start()], _NO_CLIP, 0.0, 0.0)
        x, y, width, height = (float(w[k]) for k in range(1, 5))
        add(w[7], (x, y, x + width, y + height), float(w[5]), float(w[6]))
        end = w.end()
    add(content[end:], _NO_CLIP, 0.0, 0.0)
    out: FloatArray = np.asarray(segs, dtype=np.float64).reshape(-1, 2, 2)
    box: FloatArray = np.asarray(clips, dtype=np.float64).reshape(-1, 4)
    return out, box


def _by_clip(segs: FloatArray, clips: FloatArray) -> list[tuple[FloatArray, FloatArray]]:
    """The segments grouped by the rectangle they are clipped to: (rectangle, segments)."""
    return [(clip, segs[np.all(clips == clip, axis=1)]) for clip in np.unique(clips, axis=0)]


def _hits(groups: Sequence[tuple[FloatArray, FloatArray]], box: tuple[float, ...]) -> bool:
    """Whether a segment passes through ``box`` (pt) within the window it is clipped to
    (``groups``: :func:`_by_clip`)."""
    from envelopelab.export.page_layout import segments_hit_box

    for clip, segs in groups:
        inner = (
            max(box[0], float(clip[0])),
            max(box[1], float(clip[1])),
            min(box[2], float(clip[2])),
            min(box[3], float(clip[3])),
        )
        if inner[0] >= inner[2] or inner[1] >= inner[3]:
            continue
        if segments_hit_box(segs, inner).any():
            return True
    return False


def _check_text(
    where: str,
    content: str,
    size: tuple[float, float],
    outlines: Sequence[FloatArray | None],
) -> list[QAFinding]:
    """The legibility of every label on one page (module docstring): ``outlines`` are the
    pieces' cut outlines on the page (pt), in the order the stream draws them (after each
    ``%PLACE``, or the page's one piece)."""
    from envelopelab.export.nesting import _inside
    from envelopelab.export.page_layout import MIN_TEXT_PT, boxes_overlap

    findings: list[QAFinding] = []
    body, _sep, footer = content.partition("%FOOTER")
    chunks = body.split("%PLACE ")
    chunks = chunks[1:] if len(chunks) > 1 else chunks
    items: list[tuple[tuple[float, float, float, float], float, str, int | None]] = []
    bands: list[tuple[float, float, float, float] | None] = []
    for k, chunk in enumerate(chunks):
        m = LABELS.search(chunk)
        bands.append(None if m is None else (float(m[1]), float(m[2]), float(m[3]), float(m[4])))
        items += [(b, sz, t, k) for b, sz, t in _text_items(chunk)]
    items += [(b, sz, t, None) for b, sz, t in _text_items(footer)]
    groups = _by_clip(*_stroke_segments(content))
    e = TEXT_SLACK
    boxes = [(b[0] + e, b[1] + e, b[2] - e, b[3] - e) for b, _s, _t, _k in items]
    for n, ((_b, sz, text, owner), box) in enumerate(zip(items, boxes, strict=True)):
        label = f"{where}: {text[:40]!r}"
        if sz < MIN_TEXT_PT - 0.01:
            findings.append(QAFinding(label, "text", f"{sz:.1f} pt, below {MIN_TEXT_PT:g} pt"))
        hit = next(
            (other for other in range(n + 1, len(items)) if boxes_overlap(box, boxes[other])), None
        )
        if hit is not None:
            findings.append(QAFinding(label, "text", f"overlaps {items[hit][2][:40]!r}"))
        band = None if owner is None else bands[owner]
        in_band = band is not None and (
            band[0] - e <= box[0]
            and box[2] <= band[2] + e
            and band[1] - e <= box[1]
            and box[3] <= band[3] + e
        )
        # In a label block the cut and sewn lines run on over the text's white backing.
        if not in_band and _hits(groups, box):
            findings.append(QAFinding(label, "text", "crosses a drawn line"))
        if owner is None or owner >= len(outlines):
            if box[0] < 0 or box[1] < 0 or box[2] > size[0] or box[3] > size[1]:
                findings.append(QAFinding(label, "text", "runs off the page"))
            continue
        poly = outlines[owner]
        if poly is None:
            # No DXF of this outline in the pack (a half-gore row's whole panel under its
            # markings): the size, overlap and line checks above still apply.
            continue
        corners = [(box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])]
        in_piece = all(_inside(np.array(c), poly) for c in corners)
        if not (in_band or in_piece):
            findings.append(QAFinding(label, "text", "outside its piece's cut outline"))
    return findings


#: Pack formats whose template pages are drawn in the roll's frame (ADR-0042): the page
#: width runs across the roll.
ROLL_FRAME_FORMATS = (
    "envelopelab-build-pack/4",
    "envelopelab-build-pack/5",
    "envelopelab-build-pack/6",
    "envelopelab-build-pack/7",
    "envelopelab-build-pack/8",
    "envelopelab-build-pack/9",
)
#: Pack formats with every template in the print folder (ADR-0064).
PRINT_FOLDER_FORMATS = (
    "envelopelab-build-pack/5",
    "envelopelab-build-pack/6",
    "envelopelab-build-pack/7",
    "envelopelab-build-pack/8",
    "envelopelab-build-pack/9",
)


def _check_paper_page(
    name: str, page: int, w: float, h: float, content: str, model: dict[str, Any]
) -> list[QAFinding]:
    """A scale-model page (pt) is one sheet of the pack's paper, portrait or landscape (a
    print size with only a width: exactly that wide, any length), or is larger and says
    in red that its piece is larger than the paper; it states the scale it was drawn
    at."""
    pw = model["paper_width_mm"] / 1000.0 * PT_PER_M
    out = []
    if model.get("paper_height_mm") is None:  # only a width: any length
        ph = h
        paper = abs(w - pw) <= 1.0
    else:
        ph = model["paper_height_mm"] / 1000.0 * PT_PER_M
        paper = (abs(w - pw) <= 1.0 and abs(h - ph) <= 1.0) or (
            abs(w - ph) <= 1.0 and abs(h - pw) <= 1.0
        )
    if not paper and "LARGER THAN THE" not in content:
        out.append(
            QAFinding(
                name,
                "page size",
                f"page {page}: {w:.0f} x {h:.0f} pt, paper {pw:.0f} x {ph:.0f} pt",
            )
        )
    if f"SCALE MODEL {model['scale']}" not in content:
        out.append(QAFinding(name, "scale", f"page {page}: does not state {model['scale']}"))
    return out


#: A reference to a file or address outside the page (the 3D view must be self-contained).
EXTERNAL = re.compile(
    r"""(?:src|href)\s*=\s*["']?(?:https?:|//|file:)|@import|url\(\s*["']?https?:""", re.I
)


def _check_documents(root: Path, index: dict[str, Any], present: set[str]) -> list[QAFinding]:
    """The document checks of the module docstring."""
    import csv

    findings: list[QAFinding] = []
    for doc in index.get("documents", []):
        name = doc["file"]
        if name not in present:
            continue
        path = root / name
        if name.endswith(".pdf"):
            try:
                pages = _pdf_pages(path)
            except (ValueError, zlib.error, IndexError) as exc:
                findings.append(QAFinding(name, "document", f"PDF does not open: {exc}"))
                continue
            if not pages:
                findings.append(QAFinding(name, "document", "PDF has no pages"))
        elif name.endswith(".dxf"):
            from ezdxf.filemanagement import readfile

            units = readfile(path).header.get("$INSUNITS", 0)
            if units != 4:
                findings.append(QAFinding(name, "units", f"$INSUNITS is {units}, not 4 (mm)"))
        elif name.endswith(".png"):
            if not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                findings.append(QAFinding(name, "document", "not a PNG image"))
        elif name.endswith(".html"):
            from envelopelab.export.viewer import read_scene

            text = path.read_text(encoding="utf-8")
            if EXTERNAL.search(text):
                findings.append(QAFinding(name, "html", "page loads an external file"))
            if doc.get("kind") != "viewer":
                continue
            try:
                scene = read_scene(path)
            except (ValueError, KeyError) as exc:
                findings.append(QAFinding(name, "viewer", f"no readable scene: {exc}"))
                continue
            if not scene.get("meshes"):
                findings.append(QAFinding(name, "viewer", "scene has no surface"))
            if scene.get("status", {}).get("kind") not in ("ok", "info", "stale", "fail", "error"):
                findings.append(QAFinding(name, "viewer", "scene has no status banner"))
        elif name.endswith("panel-dimensions.csv"):
            rows = list(csv.reader(path.read_text(encoding="utf-8").splitlines()))
            if not rows or rows[0][:1] != ["panel"]:
                findings.append(QAFinding(name, "dimensions", "no panel table"))
                continue
            header = rows[0]
            listed = {r[0]: (r[header.index("cut")], r[header.index("fabric")]) for r in rows[1:]}
            for entry in index["sheets"]:
                if entry["kind"] != "envelope panel":
                    continue
                # A half gore ("row C left half") is listed under its row.
                letter = entry["piece"].removeprefix("row ").split(" ")[0]
                got = listed.get(letter)
                want = (str(entry["cut_count"]), entry["fabric"])
                if got is None:
                    findings.append(QAFinding(name, "dimensions", f"panel {letter} not listed"))
                elif got != want:
                    findings.append(
                        QAFinding(name, "dimensions", f"panel {letter}: {got} != index {want}")
                    )
    return findings
