"""Generated documentation of the project-file format (``docs/formats/project-file.md``)."""

from __future__ import annotations

import json

from envelopelab.project.model import (
    PROJECT_FORMAT,
    PROJECT_FORMAT_VERSION,
    PROJECT_SUFFIX,
    Project,
)
from envelopelab.project.recovery import AUTOSAVE_FORMAT, AUTOSAVE_SUFFIX

KEYS: tuple[tuple[str, str], ...] = (
    ("`state.design`", "The design document (SI units: m, K, Pa, kg)."),
    (
        "`state.patterns.rows.<letter>`",
        "Pattern annotations of one panel row: printed label, grain angle (degrees from the "
        "panel x axis), fabric zone, seam-allowance override (m), notches, tape paths and "
        "feature locations (panel coordinates, m), and an optional **manual outline "
        "override** (m) with the time, reason and the geometry hash it was drawn over; "
        "from version 17 optionally its `side`, the right side as an open anchor curve "
        "(`anchors`, panel coordinates m; the points are drawn from it, the left side "
        "mirrored; written only when set; ADR-0081).",
    ),
    (
        "`locks`",
        "Constraint locks of the gore editor (height m, volume m³, maximum diameter m, gore "
        "count).",
    ),
    (
        "`profile_target`",
        "Optional; written only while the gore profile is compensated for the solved "
        "shape. The intended inflated tape line: control points (radius, height, m), "
        "interpolation, start time and the largest deviation (m) before each compensation "
        "step. The drawn control points are then the cut line.",
    ),
    (
        "`state.shapes`",
        "Special shapes placed on the envelope (version 2): `kind` (`dome`, `tube`, "
        "`revolved` or `mesh`), unique `name`, `placement` (gore from 1, tape position m, "
        "fraction across the gore, lean and lean direction in degrees), the shape's sizes "
        "(m) or revolved profile (m) or mesh vertices (m) and triangles, panel or gore "
        "count, match marks per piece, feed-hole radius (m, optional), seam allowance (m) "
        "and skin fabric id (optional), and from version 4 the panel layout: "
        "`seam_offset_deg` (turn of the seams round the axis, degrees), `panel_widths` "
        "(relative width of every gore or panel; empty: equal) and `splits` (horizontal "
        "splits as fractions of the profile from the base circle; a mesh shape's as "
        "fractions of the height of its top above the base point, ADR-0069) "
        "`group` (optional name of the object the shape belongs to, ADR-0041) and "
        "`mirror` (a mirror twin's source shape `of` and symmetry `axis`, ADR-0043), and "
        "from version 5 where the panels meet at the crown (ADR-0049): "
        "`crown_seam_offset_deg` (the seam turn at the cap or tip, degrees; null: as at the "
        "rim), `crown_panel_widths` (relative widths there; empty: as at the rim), "
        "`cap_shift` (m the cap is moved off the tip) and `cap_direction_deg` (towards "
        "which direction round the axis), and from version 6 `cap_across` and `cap_up` "
        "(where the panels meet seen from above, fractions of the shape's widest radius "
        "across the gores and up the tape; 0, 0: the tip; ADR-0052), and from version 7 "
        "`crown_shape` (the cap's outline seen from above: `kind` footprint, ellipse, "
        "polygon or outline, with `width`, `length`, `turn_deg`, `points`, `smooth` and "
        "`source`; null: a circle; ADR-0054), from version 16 also `curve` (a closed "
        "anchor curve, `anchors` of `point`, `handle_in`, `handle_out` and `kind`, m "
        "from where the panels meet; written only for that kind; ADR-0080). "
        "Version 1 files read as having no shapes; versions 1 to 3 as having equal, "
        "unturned and unsplit pieces; versions 1 to 4 with the seams meeting the crown as "
        "they leave the rim and the cap centred; versions 1 to 5 without relative meeting "
        "points; versions 1 to 6 with round caps.",
    ),
    (
        "`state.symmetry_axes`",
        "Named symmetry axes (version 4, ADR-0043): `name` and `line`, the gore position "
        "of the meridian plane (gore widths from the first seam; gore n's centreline is "
        "n - 0.5). Mirror twins are mirrored across them. Older files read as having none.",
    ),
    (
        "`state.colours`",
        "Panel colours (version 8, ADR-0055; a visual layer that no result reads): "
        "`envelope` maps a row letter to gore numbers (from 1) to sRGB `#rrggbb` colours, "
        "`shapes` maps a special shape's name to its tier letter (`A` at the rim) or "
        "`cap` to piece numbers (from 1) to colours, and `halves` maps a row cut as half "
        "gores to gore numbers to `left` (towards the previous gore) or `right` to a "
        "half's own colour, over the panel's. Written only when some panel is "
        "coloured; older files read as uncoloured.",
    ),
    (
        "`state.overlays`",
        "Overlays: appliqués sewn on top of the envelope (version 8, ADR-0056): unique "
        "`name`, `placement` (gore from 1, tape position m, fraction across the gore), "
        "`outline` (`circle`, `ellipse`, `rectangle`, `polygon`, `outline` or `curve`), "
        "`width` and "
        "`height` (m), `turn_deg`, `points` (polygon corners in m about the centre, or an "
        "imported outline in its own units), `smooth`, `source` (imported file name), "
        "`hem` (m turned under), `fabric` (null: as the panel under its centre) and "
        "`symmetry` (a polygon's mirror axes through its centre, 0: none; with k axes "
        "`points` are the corners of one slice between the first two axes), and from "
        "version 16 `curve` for the outline `curve` (anchors and handles in m about the "
        "centre, unturned: closed, or with mirror axes the open run of one slice from the "
        "first axis to the second; written only for that kind; ADR-0080). Written "
        "only when there are any; older files read as having none.",
    ),
    (
        "`state.lift_chart`",
        "Lift-chart settings (version 9, ADR-0059; read only by the build-pack lift "
        "charts), SI: `altitudes` (m, 1 to 4 pressure altitudes), `ambient_temperatures` "
        "(K, 1 to 6), `isa_offsets` (K, 1 to 6 ISA deviations of the ceiling curves), "
        "`max_load` (kg end of the load axis; null: the most the balloon lifts), "
        "`lowest_top_temperature` (K) and `top_to_mean` (K, with `source` "
        "`datasheet | measured | assumed` and `note`; the offset with `fixed_offset`, its "
        "floor with `envelope_shape`), and from version 10 (ADR-0060) `mean_model` "
        "(`envelope_shape`, the default: the mean gas temperature from the envelope's shape "
        "and a linear temperature profile; or `fixed_offset`) and `mouth_excess` (the "
        "mouth temperature rise as a fraction of the crown's rise above ambient, 0 to 1, "
        "with `source` and `note`), and from version 11 (ADR-0061) `top_limit` (the crown "
        "temperature limit, K, with `source` and `note`; null, the default: the lowest "
        "service temperature of the design's fabrics). Written only when they differ from "
        "the defaults; older files read with the defaults.",
    ),
    ("`snapshots`", "Named copies of `state` with their design content hash."),
    ("`versions`", "Committed design versions (`version_id`, `parent_id`, message, state)."),
    ("`provenance`", "Append-only log of flagged edits (manual overrides and their undo)."),
    (
        "`runs`",
        "Run records: solver (`envelopelab-preview` or `calculix`), status, convergence, "
        "final residual and what it measures, iterations, run time, mesh size, material "
        "sources, load case, design content hash, the **input fingerprint** that decides "
        "whether the run is still current, summary values and the run manifest.",
    ),
    (
        "`shape_runs`",
        "The latest simulation of every special shape (version 3): shape name, the "
        "**simulation key** of its inputs (shape, envelope, load case, materials, tapes) "
        "that decides whether it is still current, solver and version, status, "
        "convergence, final residual and what it measures, iterations, run time, mesh "
        "size, material sources, load case, design content hash, number of pieces, "
        "metrics (heights m, chamber pressure Pa, wrinkled fraction, rim tape tension N), "
        "factor of safety per region, findings and the run manifest. Version 1 and 2 "
        "files read as having none.",
    ),
)


def render_project_docs() -> str:
    """Text of ``docs/formats/project-file.md`` (the project-file format page)."""
    schema = json.dumps(Project.model_json_schema(), indent=2, sort_keys=True)
    table = "\n".join(f"| {key} | {text} |" for key, text in KEYS)
    return f"""# Project file

_This page is generated by `scripts/generate_project_schema_docs.py` from
`envelopelab.project.model.Project`; do not edit it by hand._

An EnvelopeLab project (`*{PROJECT_SUFFIX}`) is a UTF-8 JSON file with
`"format": "{PROJECT_FORMAT}"` and `"format_version": {PROJECT_FORMAT_VERSION}`. It wraps one
design document, unchanged and in the [design schema](design-schema.md) (its
`meta.content_hash` is checked on load), with everything the desktop application edits
around it:

| Key | Content |
|---|---|
{table}

Result arrays of each run (positions, initial positions and triangles in m, principal
resultants in N/m, wrinkle state, and for preview runs the warp, weft and shear
resultants in N/m, `fabric_resultants`, optional: older runs and CalculiX runs have
none) are stored next to the project in
`<name>{PROJECT_SUFFIX}.runs/<run_id>.npz` (NumPy archive, no pickled objects);
`runs[].result_file` gives the relative path. A shape run's file holds the skin as solved
in the envelope frame (m): `points`, `triangles`, the cut `piece` of every triangle and
the number of `pieces`, the seams (`seam_points`, one seam after the other, and
`seam_offsets` where each starts) and the `rim`, and from this version on the skin's
results per triangle in the same order (`skin_principal` and `skin_fabric_resultants` in
N/m, `skin_strength` of each triangle's material in N/m, `skin_wrinkle_state`) and its
as-sewn start (`skin_initial_points`, m), all optional; `shape_runs[].result_file` gives
its path.

Files are written atomically (a temporary file is renamed over the target). While a
project has unsaved changes the application also writes autosave files
(`"format": "{AUTOSAVE_FORMAT}"`, `*{AUTOSAVE_SUFFIX}`: the project data plus the path of
the project file it belongs to) to a recovery folder; they are removed on save and on a
clean exit, and offered for recovery at the next start otherwise.

## Schema

```json
{schema}
```
"""
