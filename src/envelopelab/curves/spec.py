"""The stored (JSON) form of a Bézier path, shared by every file that keeps one."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from envelopelab.curves.bezier import Anchor, BezierPath


class AnchorSpec(BaseModel):
    """One anchor (:class:`envelopelab.curves.bezier.Anchor`).

    Attributes
    ----------
    point : (float, float)
        Where the curve passes, m.
    handle_in, handle_out : (float, float)
        The handles relative to the point, m ((0, 0): none).
    kind : {"smooth", "symmetric", "corner"}
        How the two handles are tied.
    """

    model_config = ConfigDict(extra="forbid")

    point: tuple[float, float]
    handle_in: tuple[float, float] = (0.0, 0.0)
    handle_out: tuple[float, float] = (0.0, 0.0)
    kind: Literal["smooth", "symmetric", "corner"] = "smooth"


class CurveSpec(BaseModel):
    """A Bézier path: its anchors and whether it closes on itself (ADR-0076)."""

    model_config = ConfigDict(extra="forbid")

    anchors: list[AnchorSpec] = Field(min_length=2)
    closed: bool = False

    def path(self) -> BezierPath:
        """The path these anchors describe.

        Raises
        ------
        ValueError
            For too few anchors or values that are not finite numbers.
        """
        return BezierPath(
            tuple(Anchor(a.point, a.handle_in, a.handle_out, a.kind) for a in self.anchors),
            self.closed,
        )

    @classmethod
    def of(cls, path: BezierPath, digits: int = 6) -> CurveSpec:
        """The stored form of ``path``, coordinates rounded to ``digits`` decimals (m;
        6: 1 um)."""

        def r(p: tuple[float, float]) -> tuple[float, float]:
            return (round(p[0], digits), round(p[1], digits))

        return cls(
            anchors=[
                AnchorSpec(
                    point=r(a.point),
                    handle_in=r(a.handle_in),
                    handle_out=r(a.handle_out),
                    kind=a.kind,
                )
                for a in path.anchors
            ],
            closed=path.closed,
        )
