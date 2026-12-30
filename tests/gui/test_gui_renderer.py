"""PyVista 3D renderer (needs OpenGL and a display, e.g. ``xvfb-run``).

The other GUI tests run without a renderer. These run when ENVELOPELAB_TEST_3D=1 is set
(CI does so on Linux: ``QT_QPA_PLATFORM=xcb ENVELOPELAB_TEST_3D=1 xvfb-run -a pytest
tests/gui/test_gui_renderer.py``); without it they are skipped with that reason.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PySide6.QtCore import QSettings
from pytestqt.qtbot import QtBot

from envelopelab.project.simulation import build_solver_model
from envelopelab_app.main_window import MainWindow
from envelopelab_app.placement_view import actor_name

from .gui_support import GORE_PROJECT

pytestmark = pytest.mark.skipif(
    not os.environ.get("ENVELOPELAB_TEST_3D"),
    reason="3D renderer tests need a display; run with ENVELOPELAB_TEST_3D=1 under xvfb-run",
)


def test_renderer_draws_layers_and_edits_the_profile_with_the_spline_widget(
    qtbot: QtBot, settings: QSettings, tmp_path: Path
) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None and w.view3d.plotter is not None
    built = build_solver_model(session.design, session.patterns, tmp_path, 1600.0)
    w.controller.store_model(built, session.fingerprints())
    assert set(w.view3d.labels()) == {"design", "rest"}
    w.view3d.section.setChecked(True)
    w.view3d.section.setChecked(False)
    w.view3d.spline.setChecked(True)
    widgets = w.view3d.spline_widgets()
    assert len(widgets) == 1
    x, y, z = widgets[0].GetHandlePosition(2)
    widgets[0].SetHandlePosition(2, x + 0.2, y, z)
    w.view3d._spline_changed(None)
    assert session.stack.history() == ["Edit profile in the 3D view"]
    image = tmp_path / "view.png"
    w.view3d.plotter.screenshot(str(image))
    assert image.stat().st_size > 1000
    for key in ("add_parachute", "add_red_line", "add_flying_wires", "add_vents"):
        w.rigging.buttons[key].click()
    assert "rigging" in w.view3d.labels()
    w.view3d.plotter.screenshot(str(image))
    assert image.stat().st_size > 1000
    w.close()


def _display_xy(plotter: Any, point: Any) -> tuple[int, int]:
    renderer = plotter.renderer
    renderer.SetWorldPoint(float(point[0]), float(point[1]), float(point[2]), 1.0)
    renderer.WorldToDisplay()
    x, y, _ = renderer.GetDisplayPoint()
    return int(round(x)), int(round(y))


def test_mouse_drag_moves_a_special_shape(qtbot: QtBot, settings: QSettings) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None and w.view3d.plotter is not None
    w.shapes.add_shape("dome")
    assert w.controller.shapes.wait(120_000)
    w.show_panel("view3d")
    view, plotter = w.view3d, w.view3d.plotter
    assert "shape:Dome" in plotter.actors
    view.drag_shapes.setChecked(True)
    surface = w.controller.envelope_surface()
    placed = w.shapes.placed("Dome")
    assert surface is not None and placed is not None
    # Look straight at the dome so its apex is the nearest thing under the cursor.
    apex = placed.base_point + 0.8 * placed.designed_height * placed.axis
    plotter.camera.focal_point = tuple(placed.base_point)
    plotter.camera.position = tuple(placed.base_point + 15.0 * placed.axis)
    plotter.render()
    start = session.state.shapes[0].placement
    target = surface.point(np.array([start.tape_position + 1.0]), np.array([surface.theta_at(1)]))
    iren = plotter.iren.interactor
    camera_before = plotter.camera.position
    iren.SetEventInformation(*_display_xy(plotter, apex), 0, 0)
    iren.LeftButtonPressEvent()
    assert view.drag is not None and view.drag.name == "Dome"
    iren.SetEventInformation(*_display_xy(plotter, target[0]), 0, 0)
    iren.MouseMoveEvent()
    assert "shape-drag-outline" in plotter.actors
    iren.LeftButtonReleaseEvent()
    assert view.drag is None and "shape-drag-outline" not in plotter.actors
    assert plotter.camera.position == camera_before  # the drag did not orbit the camera
    moved = session.state.shapes[0].placement
    assert moved.tape_position == pytest.approx(start.tape_position + 1.0, abs=0.05)
    assert moved.gore == 1
    # A press beside the shape still orbits the camera and moves nothing.
    iren.SetEventInformation(5, 5, 0, 0)
    iren.LeftButtonPressEvent()
    assert view.drag is None
    iren.SetEventInformation(60, 40, 0, 0)
    iren.MouseMoveEvent()
    iren.LeftButtonReleaseEvent()
    assert plotter.camera.position != camera_before
    assert session.state.shapes[0].placement == moved
    w.controller.shapes.wait(120_000)
    w.close()


def test_designed_shapes_are_drawn_without_edges(qtbot: QtBot, settings: QSettings) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None and w.view3d.plotter is not None
    w.shapes.add_shape("dome")
    assert w.controller.shapes.wait(120_000)
    actor = w.view3d.plotter.actors["shape:Dome"]
    # The designed skin is a dense display mesh (about 30 000 triangles): with its edges
    # drawn it renders as a black blob instead of in the layer colour.
    assert not actor.GetProperty().GetEdgeVisibility()
    w.close()


def test_flat_chord_design_renders_with_its_crest_and_panel_details(
    qtbot: QtBot, settings: QSettings, tmp_path: Path
) -> None:
    from envelopelab.io.shape_file import load_shape_file

    special = load_shape_file(
        Path(__file__).parents[1] / "fixtures/flat_chord_pattern/special.yaml"
    )
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.new_project(special.design())
    for shape in special.shapes(session.design):
        w.controller.edit("add_shape", shape)
    w.controller.shapes.wait(60_000)
    w.view3d.refresh()
    assert w.view3d.plotter is not None
    assert {"design", "marks", "shape:blister"} <= set(w.view3d.labels())
    image = tmp_path / "flat.png"
    w.view3d.plotter.screenshot(str(image))
    assert image.stat().st_size > 1000
    w.gore_editor.use_crest.click()
    w.view3d.refresh()
    w.view3d.plotter.screenshot(str(image))
    assert image.stat().st_size > 1000
    w.close()


def test_the_launcher_starts_with_the_3d_view_in_a_wayland_session(tmp_path: Path) -> None:
    """The real start-up path, as under WSLg: Wayland and X both present, no platform set."""
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    env.update(
        WAYLAND_DISPLAY="wayland-test",
        ENVELOPELAB_QUIT_AFTER_MS="3000",
        XDG_STATE_HOME=str(tmp_path / "state"),
        HOME=str(tmp_path),
    )
    done = subprocess.run(
        [sys.executable, "-m", "envelopelab_app", str(GORE_PROJECT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    log = tmp_path / "state" / "envelopelab" / "crash.log"
    assert done.returncode == 0, done.stderr + (log.read_text() if log.exists() else "")
    assert "xcb" in done.stderr and log.exists()
    assert "QT_QPA_PLATFORM: xcb" in log.read_text()


def test_a_redraw_renders_once_and_draws_all_tapes_as_one_actor(
    qtbot: QtBot, settings: QSettings, tmp_path: Path
) -> None:
    """Rebuilding the scene renders once (PyVista renders after every added actor
    otherwise: 22 s for the full-size fixture on a software renderer)."""
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None and w.view3d.plotter is not None
    built = build_solver_model(session.design, session.patterns, tmp_path, 1600.0)
    w.controller.store_model(built, session.fingerprints())
    plotter = w.view3d.plotter
    renders: list[bool] = []
    real = plotter.render

    def counted() -> None:
        renders.append(not plotter.suppress_rendering)
        real()

    plotter.render = counted  # PyVista's add_mesh calls it after every actor
    w.view3d.redraw()
    plotter.render = real
    assert sum(renders) == 1
    # 58 tape sets on the rest mesh, one actor for all of them.
    assert len(built.model.cables) > 50
    assert len(plotter.renderer.actors) < 15
    w.close()


def test_the_3d_view_does_not_render_on_a_timer(qtbot: QtBot, settings: QSettings) -> None:
    """pyvistaqt's 5 Hz auto-render is off: an unchanged scene is not redrawn."""
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    plotter = w.view3d.plotter
    assert plotter is not None
    timer = getattr(plotter, "render_timer", None)
    assert timer is None or not timer.isActive()
    w.close()


def test_view_buttons_place_the_camera_and_survive_a_redraw(
    qtbot: QtBot, settings: QSettings
) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None and session.design.gores is not None
    view, plotter = w.view3d, w.view3d.plotter
    assert plotter is not None
    view.view_buttons["top"].click()
    position = np.array(plotter.camera.position)
    focal = np.array(plotter.camera.focal_point)
    assert position[:2] == pytest.approx(focal[:2], abs=1e-6) and position[2] > focal[2]
    view.view_buttons["front"].click()
    front = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
    assert front[1] < 0.0 and abs(front[0]) < 1e-6 and abs(front[2]) < 1e-6
    # One gore: 360 / 8 = 45 deg about the axis.
    view.view_buttons["gore_next"].click()
    turned = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
    angle = np.degrees(np.arctan2(turned[1], turned[0]) - np.arctan2(front[1], front[0]))
    assert angle == pytest.approx(360.0 / session.design.gores.count)
    view.orthographic.setChecked(True)
    assert plotter.camera.parallel_projection
    view.orthographic.setChecked(False)
    assert not plotter.camera.parallel_projection
    # A redraw (any edit, a run arriving) keeps the chosen view.
    before = tuple(plotter.camera.position)
    view.redraw()
    assert tuple(plotter.camera.position) == pytest.approx(before)
    w.close()


def test_view_keys_over_the_3d_view_choose_views(qtbot: QtBot, settings: QSettings) -> None:
    """The number keys reach the view shortcuts, not VTK's own key bindings (VTK's 3
    would turn stereo rendering on)."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    plotter = w.view3d.plotter
    assert plotter is not None
    plotter.setFocus()
    QTest.keyClick(plotter, Qt.Key.Key_7)
    sight = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
    assert abs(sight[0]) < 1e-6 and abs(sight[1]) < 1e-6 and sight[2] > 0.0
    QTest.keyClick(plotter, Qt.Key.Key_3)
    sight = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
    assert sight[0] > 0.0 and abs(sight[2]) < 1e-6
    assert not plotter.ren_win.GetStereoRender()
    QTest.keyClick(plotter, Qt.Key.Key_5)
    assert w.view3d.orthographic.isChecked() and plotter.camera.parallel_projection
    # The numeric keypad works as the number row does (Ctrl+keypad 7: into the mouth).
    QTest.keyClick(
        plotter,
        Qt.Key.Key_7,
        Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.ControlModifier,
    )
    sight = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
    assert abs(sight[0]) < 1e-6 and abs(sight[1]) < 1e-6 and sight[2] < 0.0
    w.close()


def test_face_seams_zoom_to_a_layer_and_keep_saved_views_per_project(
    qtbot: QtBot, settings: QSettings
) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    view, plotter = w.view3d, w.view3d.plotter
    assert plotter is not None

    def azimuth() -> float:
        sight = np.array(plotter.camera.position) - np.array(plotter.camera.focal_point)
        return float(np.degrees(np.arctan2(sight[1], sight[0])) % 360.0)

    view.face_seam(2)  # 8 gores: seam 2 at 90 deg
    assert azimuth() == pytest.approx(90.0)
    view.face_gore(1)
    assert azimuth() == pytest.approx(22.5)
    view.view_buttons["iso"].click()
    far = np.linalg.norm(np.array(plotter.camera.position) - plotter.camera.focal_point)
    view.select_layer("design")
    view.view_buttons["zoom_layer"].click()
    near = np.linalg.norm(np.array(plotter.camera.position) - plotter.camera.focal_point)
    assert near <= far
    # Save, move away, come back.
    view.view_buttons["top"].click()
    top = tuple(plotter.camera.position)
    assert view.save_view("crown")
    view.view_buttons["front"].click()
    assert view.restore_view("crown")
    assert tuple(plotter.camera.position) == pytest.approx(top)
    assert view.saved_views.findText("crown") >= 0
    w.close()
    # A new window on the same project finds it again (kept in the settings).
    w2 = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w2)
    w2.show()
    assert w2.open_project(GORE_PROJECT) is not None
    assert [v["name"] for v in w2.view3d.saved()] == ["crown"]
    assert w2.view3d.delete_view("crown") and w2.view3d.saved() == []
    w2.close()


@pytest.mark.slow
def test_solved_preview_is_drawn_with_its_factor_of_safety_scale(
    qtbot: QtBot, settings: QSettings, tmp_path: Path
) -> None:
    from envelopelab_app.simulation import PREVIEW

    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None and w.view3d.plotter is not None
    assert w.simulation.start(PREVIEW)
    assert w.simulation.wait(600_000)
    qtbot.waitUntil(lambda: len(session.project.runs) == 1, timeout=10_000)
    view = w.view3d
    # The finished run is shown inflated, in Layer colour; its factor of safety, chosen,
    # colours it with the banded scale and the limit.
    qtbot.waitUntil(lambda: view.state() == PREVIEW, timeout=10_000)
    assert view.shown_field() is None
    view.field_choice.setCurrentIndex(view.field_choice.findData("fos_warp"))
    view.field_choice.activated.emit(view.field_choice.currentIndex())
    field = view.shown_field()
    assert field is not None and field.name == "fos_warp"
    view.redraw()
    titles = list(view.plotter.scalar_bars.keys())
    assert any("FoS warp" in t and "limit 5" in t for t in titles), titles
    for mode in range(view.display_mode.count()):
        view.display_mode.setCurrentIndex(mode)
        view.redraw()
    view.field_choice.setCurrentIndex(view.field_choice.findData("displacement"))
    view.redraw()
    assert any("[mm]" in t for t in view.plotter.scalar_bars.keys())
    # Deviation from the design: drawn on the design surface, symmetric scale in mm.
    view.field_choice.setCurrentIndex(view.field_choice.findData("deviation"))
    view.redraw()
    assert any("Deviation" in t for t in view.plotter.scalar_bars.keys())
    values = view._design_deviation(view.layers["design"])
    assert values is not None and len(values) == len(view.layers["design"].points)
    image = tmp_path / "fos.png"
    assert view.save_screenshot(str(image)) and image.stat().st_size > 1000
    w.close()


def test_on_the_balloon_tab_draws_on_the_graphics_card(
    qtbot: QtBot, settings: QSettings, tmp_path: Path
) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1600, 1000)
    w.show()
    w.open_project(GORE_PROJECT)
    w.show_panel("shapes")
    panel = w.shapes
    panel.add_shape("dome")
    assert w.controller.shapes.wait(120_000)
    panel.add_axis("Face centre", 5.5)
    qtbot.waitUntil(lambda: panel.placement.gpu_view is not None, timeout=10_000)
    gpu = panel.placement.gpu_view
    assert gpu is not None and panel.placement.view3d is gpu
    assert not panel.placement.sketch.isVisible()
    assert {"envelope", "seams", "shape:Dome", "axes"} <= set(gpu.plotter.actors)
    # It faces the selected shape.
    cam = gpu.plotter.camera
    shape = gpu.data.shapes[0]
    look = np.asarray(cam.position) - np.asarray(cam.focal_point)
    to_shape = shape.base3d - np.asarray(cam.focal_point)
    cos = float(look @ to_shape / (np.linalg.norm(look) * np.linalg.norm(to_shape)))
    assert cos > 0.999
    image = tmp_path / "balloon.png"
    gpu.plotter.screenshot(str(image))
    assert image.stat().st_size > 1000
    # Nudging updates the shape's actor.
    tape = w.controller.session.state.shapes[0].placement.tape_position  # type: ignore[union-attr]
    panel.placement.nudge_buttons["up"].click()
    assert w.controller.shapes.wait(120_000)
    qtbot.waitUntil(lambda: gpu.data.shapes[0].placement.tape_position > tape, timeout=10_000)
    w.close()


def test_axis_preview_on_the_graphics_card(qtbot: QtBot, settings: QSettings) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1600, 1000)
    w.show()
    w.open_project(GORE_PROJECT)
    w.show_panel("shapes")
    panel = w.shapes
    panel.add_shape("dome")
    assert w.controller.shapes.wait(120_000)
    qtbot.waitUntil(lambda: panel.placement.gpu_view is not None, timeout=10_000)
    gpu = panel.placement.gpu_view
    assert gpu is not None
    panel.begin_mirror()
    assert gpu.axis_mode
    panel.placement.axis_line.setValue(4.0)  # the seam 3|4, typed
    assert {"axis-preview", "axis-ghosts"} <= set(gpu.plotter.actors)
    panel.cancel_axis()
    assert not gpu.axis_mode
    assert "axis-preview" not in gpu.plotter.actors
    w.close()


def test_design_mode_inlays_and_the_3d_mode_highlight_on_the_graphics_card(
    qtbot: QtBot, settings: QSettings
) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1600, 1000)
    w.show()
    w.open_project(GORE_PROJECT)
    w.mode_tabs.setCurrentIndex(0)  # Shape
    inlay = w.gore_editor.inlay
    qtbot.waitUntil(lambda: inlay.gpu_view is not None, timeout=10_000)
    gpu = inlay.gpu_view
    assert gpu is not None
    w.controller.select("row:B")
    inlay.refresh()
    assert {"envelope", "seams", "highlight"} <= set(gpu.plotter.actors)
    # It faces the highlighted panel.
    focus = inlay.data.highlight.focus
    cam = gpu.plotter.camera
    look = np.asarray(cam.position) - np.asarray(cam.focal_point)
    to_focus = focus - np.asarray(cam.focal_point)
    cos = float(look @ to_focus / (np.linalg.norm(look) * np.linalg.norm(to_focus)))
    assert cos > 0.999
    # The 3D / Simulation mode draws the same selection.
    w.show_panel("view3d")
    w.controller.select("row:C")
    assert "selection-highlight" in w.view3d.plotter.actors
    w.view3d.redraw()  # kept when the scene is rebuilt
    assert "selection-highlight" in w.view3d.plotter.actors
    w.controller.select("operating")
    assert "selection-highlight" not in w.view3d.plotter.actors
    w.close()


def test_placement_view_draws_a_shape_by_its_panels(qtbot: QtBot, settings: QSettings) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    w.show_panel("shapes")
    w.shapes.add_shape("dome")
    assert w.controller.shapes.wait(120_000)
    w.shapes.refresh()
    view = w.shapes.placement.view3d
    plotter = view.plotter  # type: ignore[attr-defined]
    assert plotter is not None
    actor = plotter.actors["shape:Dome"]
    colours = np.asarray(actor.mapper.dataset.cell_data["panel"])
    assert len({tuple(c) for c in colours.tolist()}) >= 2  # neighbouring panels differ
    assert "shape:Dome:seams" in plotter.actors
    # Clearing the selection recolours the shape.
    data = w.shapes.placement.data
    data.selected = None
    view.set_data(data)  # type: ignore[attr-defined]
    after = np.asarray(plotter.actors["shape:Dome"].mapper.dataset.cell_data["panel"])
    assert not np.array_equal(colours, after)
    w.close()


def _mouse_drag(
    widget: Any, path: list[tuple[int, int]], button: Any, modifier: Any = None
) -> None:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    mods = modifier if modifier is not None else Qt.KeyboardModifier.NoModifier
    QTest.mousePress(widget, button, mods, QPoint(*path[0]))
    for x, y in path[1:]:
        QTest.mouseMove(widget, QPoint(x, y))
    QTest.mouseRelease(widget, button, mods, QPoint(*path[-1]))


def test_dragging_the_view_turns_it_like_the_build_pack_page(
    qtbot: QtBot, settings: QSettings
) -> None:
    """The mouse turns the camera about the envelope axis (no roll, no drift), pans and
    zooms as on the build pack's 3D page, and the view is drawn once per pass of the event
    loop."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    from envelopelab_app.camera import azimuth_elevation

    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1400, 900)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    view, plotter = w.view3d, w.view3d.plotter
    assert plotter is not None and view.turntable is not None
    view.view_buttons["iso"].click()
    start = view.turntable.pose()
    az0, el0 = azimuth_elevation(start)
    renders: list[int] = []
    real = plotter.render

    def counted() -> None:
        renders.append(1)
        real()

    plotter.render = counted
    cx, cy = plotter.width() // 2, plotter.height() // 2
    path = [(cx + 4 * k, cy) for k in range(11)]
    _mouse_drag(plotter, path, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    pose = view.turntable.pose()
    az, el = azimuth_elevation(pose)
    # 40 px right: the azimuth turns back by 0.4 rad, the elevation stays.
    assert az == pytest.approx(az0 - 0.4, abs=1e-6)
    assert el == pytest.approx(el0, abs=1e-9)
    assert 1 <= len(renders) <= 2  # one draw for the whole drag, not one per move
    # A loop of drags comes back to the starting view, upright.
    loop = [(cx, cy), (cx + 40, cy), (cx + 40, cy + 30), (cx, cy + 30), (cx, cy)]
    for _ in range(5):
        _mouse_drag(plotter, loop, Qt.MouseButton.LeftButton)
    _mouse_drag(plotter, path[::-1], Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    back = view.turntable.pose()
    np.testing.assert_allclose(back.position, start.position, atol=1e-6)
    assert np.cross(back.focal_point - back.position, back.view_up)[2] == pytest.approx(0.0)
    # Right drag pans (the focal point moves, the direction does not); the wheel zooms.
    _mouse_drag(plotter, [(cx, cy), (cx + 50, cy)], Qt.MouseButton.RightButton)
    QApplication.processEvents()
    panned = view.turntable.pose()
    assert np.linalg.norm(panned.focal_point - back.focal_point) > 0.0
    np.testing.assert_allclose(
        panned.position - panned.focal_point, back.position - back.focal_point, atol=1e-9
    )
    d0 = np.linalg.norm(panned.position - panned.focal_point)
    wheel = QWheelEvent(
        QPointF(cx, cy),
        QPointF(plotter.mapToGlobal(QPoint(cx, cy))),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(plotter, wheel)
    QApplication.processEvents()
    zoomed = view.turntable.pose()
    assert np.linalg.norm(zoomed.position - zoomed.focal_point) == pytest.approx(d0 * np.exp(-0.1))
    plotter.render = real
    w.close()


def test_the_turntable_survives_picking_and_lets_the_drag_tool_move_shapes(
    qtbot: QtBot, settings: QSettings
) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1400, 900)
    w.show()
    assert w.open_project(GORE_PROJECT) is not None
    view, plotter = w.view3d, w.view3d.plotter
    assert plotter is not None and view.turntable is not None
    cx, cy = plotter.width() // 2, plotter.height() // 2
    # The Probe tool replaces the interactor style; the turntable moves to the new one.
    view.pick.setChecked(True)
    view.view_buttons["iso"].click()
    before = view.turntable.pose()
    _mouse_drag(plotter, [(cx, cy), (cx + 30, cy)], Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    after = view.turntable.pose()
    assert not np.allclose(after.position, before.position)
    assert np.cross(after.focal_point - after.position, after.view_up)[2] == pytest.approx(0.0)
    view.pick.setChecked(False)
    # The Drag tool: a press on a shape is the hook's; a press on empty space turns the view.
    view.drag_shapes.setChecked(True)
    presses: list[bool] = []

    def take() -> bool:
        presses.append(True)
        return True

    view.turntable.press_hook = take
    moves: list[int] = []
    view.turntable.move_hook = lambda: moves.append(1)
    released: list[int] = []
    view.turntable.release_hook = lambda: released.append(1)
    still = view.turntable.pose()
    _mouse_drag(plotter, [(cx, cy), (cx + 20, cy), (cx + 40, cy)], Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert presses and len(moves) == 2 and released == [1]
    np.testing.assert_allclose(view.turntable.pose().position, still.position)
    view.drag_shapes.setChecked(False)
    assert view.turntable.press_hook is None
    w.close()


def _scene(plotter: Any) -> dict[str, tuple[np.ndarray, Any, Any]]:
    """Every layer's actor: its points (m), its colours and its look."""
    out = {}
    for name, actor in plotter.actors.items():
        data = getattr(getattr(actor, "mapper", None), "dataset", None)
        if data is None or not name.startswith(("design", "shape", "marks", "symmetry", "rigging")):
            continue
        rgb = data.cell_data.get("rgb")
        look = (actor.prop.style, actor.prop.show_edges, actor.prop.color.hex_rgb)
        out[name] = (np.asarray(data.points), None if rgb is None else np.asarray(rgb), look)
    return out


def test_the_scene_is_updated_to_what_a_rebuild_draws(qtbot: QtBot, settings: QSettings) -> None:
    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None
    view, service, plotter = w.view3d, w.controller.shapes, w.view3d.plotter
    w.show_panel("view3d")
    w.shapes.add_shape("dome")
    w.shapes.add_shape("tube")
    assert service.wait(120_000)
    # PyVista takes a name with a hyphen for a part of the name before it.
    assert w.controller.edit("update_shape", session.state.shapes[1].name, {"name": "Dome-2"})
    assert service.wait(120_000)
    dome, tube = (s.name for s in session.state.shapes)
    assert (dome, tube) == ("Dome", "Dome-2")
    plotter.camera.position = (30.0, 5.0, 12.0)

    def check(kept: str | None, changed: str | None) -> None:
        """The updated scene is the rebuilt one, and only what changed was drawn again."""
        plotter.render()
        actors = dict(plotter.actors)
        if kept is not None:
            assert actors[kept] is before[kept]
        if changed is not None:
            assert actors[changed] is not before[changed]
        updated = _scene(plotter)
        view._drawn = None  # build the next one from scratch
        camera = plotter.camera.position
        view.redraw()
        plotter.camera.position = camera
        rebuilt = _scene(plotter)
        assert updated.keys() == rebuilt.keys()
        for name, (points, rgb, look) in updated.items():
            np.testing.assert_array_equal(points, rebuilt[name][0], err_msg=name)
            assert look == rebuilt[name][2]
            assert (rgb is None) == (rebuilt[name][1] is None)
            if rgb is not None:
                np.testing.assert_array_equal(rgb, rebuilt[name][1], err_msg=name)

    before = dict(plotter.actors)
    place = session.state.shapes[0].placement
    camera = plotter.camera.position
    assert w.controller.place_shape(dome, place.model_copy(update={"gore": place.gore + 1}))
    assert plotter.camera.position == camera
    check(actor_name(f"shape:{tube}"), f"shape:{dome}")
    assert service.wait(120_000)
    before = dict(plotter.actors)
    assert w.controller.edit("set_gore_count", 14)
    assert service.wait(120_000)
    check(None, "design")
    before = dict(plotter.actors)
    view.display_mode.setCurrentText("Wireframe")
    view.redraw()
    check(None, "design")
    before = dict(plotter.actors)
    assert w.controller.edit("remove_shape", tube)
    check("design", None)
    assert not any(name.startswith(actor_name(f"shape:{tube}")) for name in plotter.actors)
    assert f"shape:{dome}" in plotter.actors
    # A widget, and back.
    view.section.setChecked(True)
    view.section.setChecked(False)
    before = dict(plotter.actors)
    check(None, None)
    w.close()


def test_a_dragged_shape_and_its_twin_move_with_the_pointer(
    qtbot: QtBot, settings: QSettings
) -> None:
    from envelopelab.project import edits

    w = MainWindow(settings, enable_3d=True, interactive=False)
    qtbot.addWidget(w)
    w.resize(1600, 1000)
    w.show()
    session = w.open_project(GORE_PROJECT)
    assert session is not None
    w.shapes.add_shape("dome")
    assert edits.add_symmetry_axis(session, "Face centre", 5.0)
    twin = edits.mirror_shape(session, "Dome", "Face centre")
    service = w.controller.shapes
    assert service.wait(120_000)
    start = session.state.shapes[0].placement
    surface = w.controller.envelope_surface()
    assert surface is not None
    point = surface.point(np.array([start.tape_position]), np.array([surface.theta_at(3)]))[0]

    def drawn(plotter: Any, name: str) -> np.ndarray:
        actor = plotter.actors[f"shape:{name}"]
        points = np.asarray(actor.mapper.dataset.points)
        return np.asarray(points @ actor.user_matrix[:3, :3].T + actor.user_matrix[:3, 3])

    w.show_panel("view3d")
    view, plotter = w.view3d, w.view3d.plotter
    plotter.render()  # VTK fills the actors' data when they are first drawn
    at_rest = {n: drawn(plotter, n) for n in ("Dome", twin)}
    # Cancelled: everything is back.
    assert view.begin_shape_drag("Dome")
    view.drag_shape_to(point)
    dragged = {n: drawn(plotter, n) for n in ("Dome", twin)}
    assert all(np.abs(dragged[n] - at_rest[n]).max() > 0.5 for n in dragged)
    view.cancel_shape_drag()
    for name, points in at_rest.items():
        np.testing.assert_allclose(drawn(plotter, name), points, atol=1e-9)
    # Released: drawn where it was let go at once, and that is where it is placed.
    assert view.begin_shape_drag("Dome")
    view.drag_shape_to(point)
    assert view.end_shape_drag()
    for name, points in dragged.items():
        np.testing.assert_allclose(drawn(plotter, name), points, atol=1e-6)
    assert service.wait(120_000)
    for name, points in dragged.items():
        np.testing.assert_allclose(drawn(plotter, name), points, atol=1e-6)
    # The same in the On the balloon tab.
    w.show_panel("shapes")
    qtbot.waitUntil(lambda: w.shapes.placement.gpu_view is not None, timeout=10_000)
    gpu = w.shapes.placement.gpu_view
    assert gpu is not None
    back = surface.point(np.array([start.tape_position]), np.array([surface.theta_at(2)]))[0]
    gpu.plotter.render()
    at_rest = {n: drawn(gpu.plotter, n) for n in ("Dome", twin)}
    gpu.drag_to("Dome", back)
    assert "drag-marker" not in gpu.plotter.actors
    dragged = {n: drawn(gpu.plotter, n) for n in ("Dome", twin)}
    assert all(np.abs(dragged[n] - at_rest[n]).max() > 0.5 for n in dragged)
    gpu._release(None, "")
    for name, points in dragged.items():
        np.testing.assert_allclose(drawn(gpu.plotter, name), points, atol=1e-6)
    assert session.state.shapes[0].placement.gore == 2
    assert service.wait(120_000)
    w.close()
