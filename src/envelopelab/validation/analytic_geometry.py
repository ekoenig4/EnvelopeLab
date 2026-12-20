"""Analytic benchmarks for the atmosphere and gore geometry modules.

The same functions back ``tests/benchmarks/test_analytic_geometry.py`` and the generated
page ``docs/validation/analytic-geometry.md`` (``scripts/generate_validation_docs.py``), so
the published table is always the one the test suite checks.

Only analytic shapes (spheres, cylinders, spherical zones) are used here; reference
designs live in ``tests/fixtures/``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from envelopelab.atmosphere import (
    celsius_to_kelvin,
    gas_density,
    gross_lift,
    isa,
    pressure_gradient,
)
from envelopelab.curves.bezier import BezierPath
from envelopelab.curves.meridian import anchor_points, path_handles
from envelopelab.curves.shapes import arc, join, line
from envelopelab.geometry.gore import (
    CrestLoft,
    GoreLoft,
    GoreWidthModel,
    MeridianProfile,
    flat_chord_rows,
    lofted_area,
    lofted_volume,
    profile_from_gore_widths,
    split_rows,
)
from envelopelab.geometry.profile_segments import Segment, segment_points

ErrorKind = Literal["relative", "absolute"]

# Hand-calculation values, worked in the envelopelab.atmosphere module docstring.
HAND_PRESSURE_GRADIENT = 2.736  # Pa/m, 15 degC ambient, 100 degC internal, sea level
HAND_LIFT_2610 = 7142.0  # N, same conditions, V = 2 610 m^3
# ISO 2533:1975 table values.
ISO_2533_P_1000 = 89874.6  # Pa at 1 000 m
ISO_2533_RHO_1000 = 1.11164  # kg/m^3 at 1 000 m
ISO_2533_P_11000 = 22632.1  # Pa at 11 000 m
ISO_2533_P_20000 = 5474.89  # Pa at 20 000 m


@dataclass(frozen=True)
class BenchmarkResult:
    """One benchmark comparison.

    Attributes
    ----------
    name : str
        Description.
    value : float
        Computed value in ``unit``.
    reference : float
        Analytic or hand value in ``unit``.
    unit : str
        Unit of ``value`` and ``reference``.
    kind : {"relative", "absolute"}
        How the error is measured.
    tolerance : float
        Pass limit on the error (fraction for relative, ``unit`` for absolute).
    """

    name: str
    value: float
    reference: float
    unit: str
    kind: ErrorKind
    tolerance: float

    @property
    def error(self) -> float:
        """Relative (fraction) or absolute (``unit``) error."""
        difference = abs(self.value - self.reference)
        return difference / abs(self.reference) if self.kind == "relative" else difference

    @property
    def passed(self) -> bool:
        """True when the error is within tolerance."""
        return self.error <= self.tolerance


def _sphere(radius: float, lower: float, upper: float, samples: int = 2001) -> MeridianProfile:
    theta = np.linspace(lower, upper, samples)
    return MeridianProfile.from_points(radius * np.cos(theta), radius * np.sin(theta))


def _round_trip(
    profile: MeridianProfile, model: GoreWidthModel, stations: int = 150
) -> tuple[float, float]:
    s = np.linspace(0.0, profile.meridian_length, stations)
    widths = model.full_width(profile.radius_at(s), s / profile.meridian_length)
    result = profile_from_gore_widths(s, widths, model)
    z_ref = profile.height_at(s) - profile.z[0]
    radius_error = float(np.max(np.abs(result.profile.radius_at(s) - profile.radius_at(s))))
    height_error = float(np.max(np.abs(result.profile.height_at(s) - z_ref)))
    return radius_error, height_error


def _loft_benchmarks(sphere: MeridianProfile, radius: float) -> list[BenchmarkResult]:
    r"""Lofted volume and fabric area against closed forms.

    The hand values use the lobe geometry directly: each gore's lobe is an arc of radius
    :math:`\rho` with central angle :math:`2\theta`, :math:`\sin\theta = c/(2\rho)` on the
    tape-to-tape chord :math:`c = 2r\sin(\pi/N)`; the section is the N-gon (area
    :math:`\tfrac{N}{2} r^2 \sin(2\pi/N)`) plus N segments
    :math:`\tfrac{\rho^2}{2}(2\theta - \sin 2\theta)`, and the gore width is the arc
    :math:`2\rho\theta`.
    """
    n = 24
    out: list[BenchmarkResult] = []
    # Flat gores on a sphere: every section is the N-gon inscribed in the circle of r(z).
    flat = GoreWidthModel(n, "chord")
    out.append(
        BenchmarkResult(
            "Sphere R=8 m, 24 flat gores (k = inf): lofted volume",
            lofted_volume(sphere, flat),
            n / 2.0 * math.sin(2.0 * math.pi / n) * 4.0 / 3.0 * radius**3,
            "m^3",
            "relative",
            1e-3,
        )
    )
    # Constant lobe ratio k on a cylinder of radius a and height h: constant section.
    a, h, n_cyl, k = 3.0, 10.0, 12, 1.5
    cylinder = MeridianProfile.from_control_points([a, a], [0.0, h], samples=11)
    rho = k * a
    theta = math.asin(a * math.sin(math.pi / n_cyl) / rho)
    section = n_cyl / 2.0 * a * a * math.sin(2.0 * math.pi / n_cyl) + n_cyl * rho * rho / 2.0 * (
        2.0 * theta - math.sin(2.0 * theta)
    )
    lobed = GoreWidthModel(n_cyl, "chord", loft=GoreLoft.constant(k))
    out += [
        BenchmarkResult(
            "Cylinder R=3 m H=10 m, 12 gores, k = 1.5: lofted volume",
            lofted_volume(cylinder, lobed),
            section * h,
            "m^3",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            "Cylinder R=3 m H=10 m, 12 gores, k = 1.5: fabric area",
            lofted_area(cylinder, lobed),
            n_cyl * 2.0 * rho * theta * h,
            "m^2",
            "relative",
            1e-3,
        ),
    ]
    # Constant k on a sphere: w = k r asin(sin(pi/N)/k) and the integral of r ds is 2R^2.
    k_sphere = 2.0
    g = k_sphere * math.asin(math.sin(math.pi / n) / k_sphere)
    out.append(
        BenchmarkResult(
            "Sphere R=8 m, 24 gores, k = 2: fabric area",
            lofted_area(sphere, GoreWidthModel(n, "chord", loft=GoreLoft.constant(k_sphere))),
            2.0 * n * g * 2.0 * radius**2,
            "m^2",
            "relative",
            1e-3,
        )
    )
    return out


def _flat_chord_benchmarks() -> list[BenchmarkResult]:
    r"""Flat-chord gores with a crest loft against closed forms.

    * A crest offset :math:`\delta = \lambda r = \lambda R\cos\theta` on a spherical zone
      of radius :math:`R` from latitude :math:`\theta_0` to :math:`\theta_1` lengthens the
      crest by :math:`\int \delta\kappa\,ds = \int \delta\,d\theta =
      \lambda R(\sin\theta_1 - \sin\theta_0)`, so the row bows add up to that excess.
    * On a cylinder the tape does not turn: no excess, straight seams.
    * A bowed row is the trapezoid plus two parabolic segments,
      :math:`A = \tfrac{1}{2}(c_0 + c_1) h + \tfrac{2}{3}(c_0 b_0 + c_1 b_1)`, with
      :math:`c` the corner widths, :math:`h` the corner height and :math:`b` the bows.
    """
    out: list[BenchmarkResult] = []
    radius, n, fraction = 8.0, 24, 0.02
    lower, upper = -math.radians(50.0), math.radians(70.0)
    zone = _sphere(radius, lower, upper, samples=4001)
    crest = CrestLoft(fraction)
    rows = flat_chord_rows(zone, n, [zone.meridian_length / 8.0] * 8, crest=crest)
    excess = sum(row.bottom_bow + row.top_bow for row in rows)
    out.append(
        BenchmarkResult(
            "Sphere R=8 m zone -50..70 deg, crest 2 % of r: total crest excess",
            excess,
            fraction * radius * (math.sin(upper) - math.sin(lower)),
            "m",
            "relative",
            1e-3,
        )
    )
    cylinder = MeridianProfile.from_control_points([3.0, 3.0], [0.0, 10.0], samples=11)
    straight = flat_chord_rows(cylinder, 12, [5.0, 5.0], crest=crest)
    out.append(
        BenchmarkResult(
            "Cylinder R=3 m, 12 flat-chord gores, crest 2 %: seam bows",
            max(abs(r.bottom_bow) + abs(r.top_bow) for r in straight),
            0.0,
            "m",
            "absolute",
            1e-9,
        )
    )
    cone = MeridianProfile.from_control_points([1.0, 2.0], [0.0, 3.0], interpolation="linear")
    b0, b1 = 0.010, 0.025
    (row,) = flat_chord_rows(cone, 20, [cone.meridian_length], bows=[(b0, b1)])
    c0, c1 = row.bottom_width, row.top_width
    out.append(
        BenchmarkResult(
            "Cone row, 20 flat-chord gores, bows 10/25 mm: finished area",
            row.finished_area,
            0.5 * (c0 + c1) * row.corner_height + 2.0 / 3.0 * (c0 * b0 + c1 * b1),
            "m^2",
            "relative",
            1e-3,
        )
    )
    return out


def _segment_benchmarks() -> list[BenchmarkResult]:
    """Segment profile: cone (r 1 -> 3 m over 2 m), cylinder (R 3 m, 4 m), and a cap arc
    made tangent to the cylinder, which closes it as a hemisphere."""
    r = np.array([1.0, 3.0, 3.0, 0.0])
    z = np.array([0.0, 2.0, 6.0, 9.0])
    line = Segment("line", 0.0, False)
    segments = [line, line, Segment("arc", 0.0, True)]
    profile = MeridianProfile.from_points(*segment_points(r, z, segments))
    radius, slant = 3.0, math.hypot(2.0, 2.0)
    cone_v = math.pi * 2.0 / 3.0 * (1.0 + radius + radius**2)
    cone_a = math.pi * (1.0 + radius) * slant
    name = "Segment profile cone + cylinder + tangent arc cap (R=3 m)"
    return [
        BenchmarkResult(
            f"{name}: volume",
            profile.volume,
            cone_v + math.pi * radius**2 * 4.0 + 2.0 / 3.0 * math.pi * radius**3,
            "m^3",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            f"{name}: area",
            profile.area,
            cone_a + 2.0 * math.pi * radius * 4.0 + 2.0 * math.pi * radius**2,
            "m^2",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            f"{name}: meridian length",
            profile.meridian_length,
            slant + 4.0 + math.pi * radius / 2.0,
            "m",
            "relative",
            1e-3,
        ),
    ]


def _anchor_benchmarks() -> list[BenchmarkResult]:
    """Anchor profile (ADR-0079): the same cone, cylinder and hemispherical cap as the
    segment benchmark, drawn as Bézier spans: two straight spans without handles and the
    cap as two 45-degree spans with handles 4/3 tan(11.25 deg) R long."""
    radius = 3.0
    anchors = join(
        line([(1.0, 0.0), (radius, 2.0), (radius, 6.0)]),
        arc((0.0, 6.0), radius, 0.0, 45.0),
        arc((0.0, 6.0), radius, 45.0, 90.0),
    )
    r, z, handles = path_handles(BezierPath(tuple(anchors)))
    profile = MeridianProfile.from_points(*anchor_points(r, z, handles, 2001))
    slant = math.hypot(2.0, 2.0)
    name = "Anchor profile cone + cylinder + two-span cap (R=3 m)"
    return [
        BenchmarkResult(
            f"{name}: volume",
            profile.volume,
            math.pi * 2.0 / 3.0 * (1.0 + radius + radius**2)
            + math.pi * radius**2 * 4.0
            + 2.0 / 3.0 * math.pi * radius**3,
            "m^3",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            f"{name}: meridian length",
            profile.meridian_length,
            slant + 4.0 + math.pi * radius / 2.0,
            "m",
            "relative",
            1e-3,
        ),
    ]


def run_benchmarks() -> list[BenchmarkResult]:
    """Run every analytic benchmark.

    Returns
    -------
    list of BenchmarkResult
        Results in display order.
    """
    results: list[BenchmarkResult] = []
    radius = 8.0
    sphere = _sphere(radius, -math.pi / 2.0, math.pi / 2.0)
    results += [
        BenchmarkResult(
            "Sphere R=8 m volume",
            sphere.volume,
            4.0 / 3.0 * math.pi * radius**3,
            "m^3",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            "Sphere R=8 m area", sphere.area, 4.0 * math.pi * radius**2, "m^2", "relative", 1e-3
        ),
        BenchmarkResult(
            "Sphere R=8 m meridian length",
            sphere.meridian_length,
            math.pi * radius,
            "m",
            "relative",
            1e-3,
        ),
    ]
    cylinder = MeridianProfile.from_control_points([3.0, 3.0], [0.0, 10.0], samples=11)
    results += [
        BenchmarkResult(
            "Cylinder R=3 m H=10 m volume",
            cylinder.volume,
            math.pi * 9.0 * 10.0,
            "m^3",
            "relative",
            1e-3,
        ),
        BenchmarkResult(
            "Cylinder R=3 m H=10 m area",
            cylinder.area,
            2.0 * math.pi * 3.0 * 10.0,
            "m^2",
            "relative",
            1e-3,
        ),
    ]
    model = GoreWidthModel(24)
    length = sphere.meridian_length
    rows = split_rows(sphere, model, [length / 8.0] * 8)
    results.append(
        BenchmarkResult(
            "Sphere, 24 small-bulge gores x 8 rows: N x flat area",
            24 * sum(row.finished_area for row in rows),
            4.0 * math.pi * radius**2,
            "m^2",
            "relative",
            1e-3,
        )
    )
    results += _loft_benchmarks(sphere, radius)
    results += _flat_chord_benchmarks()
    results += _segment_benchmarks()
    results += _anchor_benchmarks()
    zone = _sphere(radius, -math.radians(60.0), math.radians(80.0))
    varying_loft = GoreLoft(stations=(0.0, 1.0), ratios=(1.5, 0.8))
    for label, width_model in (
        ("small bulge", model),
        ("chord, flat", GoreWidthModel(24, "chord")),
        ("chord, bulge radius 4 m", GoreWidthModel(24, "chord", bulge_radius=0.5 * radius)),
        ("loft k 1.5 to 0.8", GoreWidthModel(24, "chord", loft=varying_loft)),
    ):
        radius_error, height_error = _round_trip(zone, width_model)
        results += [
            BenchmarkResult(
                f"Round trip r(s), spherical zone, N=24, {label}",
                radius_error,
                0.0,
                "m",
                "absolute",
                1e-3,
            ),
            BenchmarkResult(
                f"Round trip z(s), spherical zone, N=24, {label}",
                height_error,
                0.0,
                "m",
                "absolute",
                1e-3,
            ),
        ]
    ambient = gas_density(101325.0, celsius_to_kelvin(15.0))
    internal = gas_density(101325.0, celsius_to_kelvin(100.0))
    results += [
        BenchmarkResult(
            "dp gradient, 15 degC / 100 degC, sea level",
            pressure_gradient(ambient, internal),
            HAND_PRESSURE_GRADIENT,
            "Pa/m",
            "relative",
            1e-2,
        ),
        BenchmarkResult(
            "Gross lift, 2 610 m^3, 15 degC / 100 degC, sea level",
            gross_lift(2610.0, ambient, internal),
            HAND_LIFT_2610,
            "N",
            "relative",
            1e-2,
        ),
        BenchmarkResult(
            "ISA pressure at 1 000 m",
            isa(1000.0).pressure,
            ISO_2533_P_1000,
            "Pa",
            "relative",
            1e-4,
        ),
        BenchmarkResult(
            "ISA density at 1 000 m",
            isa(1000.0).density,
            ISO_2533_RHO_1000,
            "kg/m^3",
            "relative",
            1e-4,
        ),
        BenchmarkResult(
            "ISA pressure at 11 000 m",
            isa(11000.0).pressure,
            ISO_2533_P_11000,
            "Pa",
            "relative",
            1e-4,
        ),
        BenchmarkResult(
            "ISA pressure at 20 000 m",
            isa(20000.0).pressure,
            ISO_2533_P_20000,
            "Pa",
            "relative",
            1e-4,
        ),
    ]
    return results


def _fmt(value: float) -> str:
    return f"{value:.6g}"


def _fmt_error(result: BenchmarkResult) -> str:
    # Errors below 1e-6 (relative) or 1 um (absolute) are shown as bounds: their exact
    # digits depend on the platform's floating-point libraries and would make the
    # generated page differ between CI runners.
    if result.kind == "relative":
        return "< 1e-06" if result.error < 1e-6 else f"{result.error:.2g}"
    if result.error < 1e-6:
        return f"< 1e-06 {result.unit}"
    return f"{result.error * 1000:.3f} mm" if result.unit == "m" else f"{result.error:.2g}"


def _fmt_tolerance(result: BenchmarkResult) -> str:
    if result.kind == "relative":
        return f"{result.tolerance:g}"
    return f"{result.tolerance * 1000:g} mm" if result.unit == "m" else f"{result.tolerance:g}"


def render_markdown(results: list[BenchmarkResult]) -> str:
    """Render benchmark results as the Markdown validation page.

    Parameters
    ----------
    results : list of BenchmarkResult
        Output of :func:`run_benchmarks`.

    Returns
    -------
    str
        Page content.
    """
    lines = [
        "# Analytic geometry and atmosphere benchmarks",
        "",
        "_Auto-generated by `python scripts/generate_validation_docs.py` from "
        "`envelopelab.validation.analytic_geometry`. Do not edit by hand; "
        "`tests/benchmarks/test_analytic_geometry.py` fails if this page is stale._",
        "",
        "Relative errors are fractions (0.001 = 0.1 %); absolute errors are in the unit",
        "shown.",
        "",
        "| Benchmark | Computed | Reference | Unit | Error | Tolerance | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for result in results:
        value = _fmt(result.value) if result.kind == "relative" else "-"
        reference = _fmt(result.reference) if result.kind == "relative" else "-"
        status = "pass" if result.passed else "**FAIL**"
        lines.append(
            f"| {result.name} | {value} | {reference} | {result.unit} | "
            f"{_fmt_error(result)} | {_fmt_tolerance(result)} | {status} |"
        )
    lines += [
        "",
        "Round-trip rows sample the profile at 150 stations, convert radius to flat gore",
        "width, then recover r(s) and z(s) with "
        "`profile_from_gore_widths` (GCV smoothing spline); the error is the maximum over",
        "the stations. The spherical zone spans -60 deg to +80 deg latitude, so the slope",
        "at the top reaches |dr/ds| = 0.98.",
        "",
        "Pending: the panel-row check against the reference fixture's panel C",
        "(bottom 1480 mm, top 1782 mm, height 1328 mm) runs once that fixture profile",
        "is added to `tests/fixtures/`.",
        "",
    ]
    return "\n".join(lines)
