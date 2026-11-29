"""Curves made of anchors and tangent handles (cubic Bézier paths, ADR-0076).

One model for every hand-edited curve of EnvelopeLab (the envelope's meridian profile,
revolved special-shape profiles, appliqué and crown outlines): a few anchors through
which the curve passes, each with two tangent handles that shape the curve on either
side, as in vector drawing programs. :mod:`envelopelab.curves.bezier` holds the model,
its evaluation and its edits; :mod:`envelopelab.curves.fit` turns a dense list of points
into a few anchors within a tolerance; :mod:`envelopelab.curves.spec` is the stored
(JSON) form.
"""

from envelopelab.curves.bezier import Anchor, BezierPath, NodeKind
from envelopelab.curves.fit import fit_polyline
from envelopelab.curves.spec import AnchorSpec, CurveSpec

__all__ = ["Anchor", "AnchorSpec", "BezierPath", "CurveSpec", "NodeKind", "fit_polyline"]
