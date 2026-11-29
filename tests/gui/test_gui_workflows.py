"""Headless GUI workflow tests (pytest-qt, offscreen Qt platform)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QDialogButtonBox
from pytestqt.qtbot import QtBot

from envelopelab.project.dependencies import invalidated_by
from envelopelab.project.model import RunRecord, utc_now
from envelopelab.project.recovery import find_recoverable
from envelopelab.project.session import ProjectSession
from envelopelab.project.shape_family import QUANTITIES
from envelopelab.project.simulation import build_solver_model
from envelopelab_app.main_window import MainWindow, panel_titles
from envelopelab_app.settings import load_preferences, recent_projects
from envelopelab_app.simulation import CALCULIX, PREVIEW
from envelopelab_app.wizard import NewDesignWizard

from .gui_support import FIXTURES, GORE_PROJECT, make_window

REQUIRED_PANELS = {
    "Design Tree",
    "Properties",
    "Validation / Warnings",
    "Simulation Runs",
    "Materials",
    "3D View",
    "2D Pattern View",
}


def fake_run(session: ProjectSession) -> tuple[RunRecord, dict[str, np.ndarray]]:
    """Bookkeeping-only run record of the current state (no solve)."""
    record = RunRecord(
        run_id="test-preview",
        created=utc_now(),
        solver="envelopelab-preview",
        solver_version="test",
        status="converged",
        converged=True,
        residual=5e-7,
        residual_measure="test",
        iterations=100,
        run_time=1.0,
        n_nodes=3,
        n_elements=1,
        n_tape_elements=0,
        mesh_target_mm=1600.0,
        load_case="test",
        material_sources=["assumed"],
        design_content_hash=session.content_hash(),
        input_fingerprint=session.fingerprints()["simulation"],
        volume=1.0,
        lift=1.0,
        height=1.0,
        max_width=1.0,
    )
    arrays = {
        "positions": np.eye(3),
        "triangles": np.array([[0, 1, 2]]),
    }
    return record, arrays


def table_column(window: MainWindow, column: int) -> list[str]:
    table = window.runs.table
    return [table.item(i, column).text() for i in range(table.rowCount())]  # type: ignore[union-attr]


def test_window_starts_with_every_panel(window: MainWindow) -> None:
    titles = {p.base_title for p in window.panels.values()}
    assert REQUIRED_PANELS <= titles
    menus = [a.text() for a in window.menuBar().actions()]
    assert menus == ["&File", "&Edit", "&Design", "&Simulation", "&View"]
    assert not window.save_action.isEnabled() and not window.undo_action.isEnabled()
    assert not window.preview_action.isEnabled()


def test_create_edit_undo_redo_save_reopen(
    qtbot: QtBot, window: MainWindow, settings: QSettings, tmp_path: Path
) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.name.setText("smoke balloon")
    wizard.volume.setValue(170.0)
    wizard.target_height.setValue(8.2)
    wizard.target_width.setValue(6.4)
    wizard.gores.setValue(8)
    wizard.rows.setValue(4)
    wizard.create_design()
    assert wizard.design is not None, wizard.error.text()
    session = window.new_project(wizard.design)
    window.controller.regenerate_patterns()
    created = session.content_hash()
    volume_before = window.gore_editor.outputs["volume"].text()

    # Exact numeric entry of a profile point in the table (one undoable command).
    item = window.gore_editor.points_table.item(2, 0)
    assert item is not None
    item.setText(f"{float(item.text()) + 0.25:.4f}")
    edited = session.content_hash()
    assert edited != created
    assert session.stack.history() == ["Move control point 3"]
    assert window.gore_editor.outputs["volume"].text() != volume_before  # live outputs
    assert "●" in window.panels["tree"].windowTitle()  # dirty indicator
    # A drag on the profile canvas ends in the same command type.
    window.gore_editor.canvas.pointMoved.emit(1, 2.0, 2.2)
    assert session.stack.history()[-1] == "Move control point 2"
    window.undo_action.trigger()
    assert session.content_hash() == edited
    window.undo_action.trigger()
    assert session.content_hash() == created
    window.redo_action.trigger()
    assert session.content_hash() == edited
    assert window.redo_action.isEnabled()

    path = tmp_path / "smoke.elproj"
    assert window.save_to(path)
    assert not session.is_dirty and "●" not in window.panels["tree"].windowTitle()
    assert recent_projects(settings)[0] == path.resolve()

    other = make_window(qtbot, settings)
    reopened = other.open_project(path)
    assert reopened is not None
    assert reopened.content_hash() == edited == session.content_hash()


def test_seam_allowance_marks_patterns_stale_but_not_the_rest_mesh(
    gore_window: MainWindow, tmp_path: Path
) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    w.patterns.regenerate()
    built = build_solver_model(session.design, session.patterns, tmp_path, 1600.0)
    w.controller.store_model(built, session.fingerprints())
    assert w.controller.artifact_status("rest_mesh") == "current"

    w.patterns.default_allowance.setValue(30.0)  # mm
    w.patterns.default_allowance.editingFinished.emit()
    assert session.design.seam_types[0].allowance == pytest.approx(0.030)

    status = w.controller.artifact_statuses()
    assert status["patterns"] == "stale"
    assert status["rest_mesh"] == "current" and status["assembly"] == "current"
    assert invalidated_by({"seam_allowance"}) == {"patterns", "nesting", "export", "shapes"}
    assert "STALE" in w.patterns.banner.text()
    titles = panel_titles(w)
    assert "[STALE]" in titles["patterns"] and "[STALE]" not in titles["view3d"]
    messages = " ".join(w.validation.messages())
    assert "patterns is stale" in messages and "rest mesh is stale" not in messages
    assert "STALE" not in w.view3d.labels()["rest"]
    w.undo_action.trigger()
    assert w.controller.artifact_status("patterns") == "current"


def test_internal_temperature_marks_simulation_results_stale(gore_window: MainWindow) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    record, arrays = fake_run(session)
    session.add_run(record, arrays)
    assert table_column(w, 1) == ["CURRENT"]
    assert "[STALE]" not in panel_titles(w)["runs"]

    w.controller.select("operating")
    w.properties.set_field(("operating", "internal_temperature"), "383.15")
    assert session.design.operating.internal_temperature == pytest.approx(383.15)
    assert table_column(w, 1) == ["STALE"]
    assert "[STALE]" in panel_titles(w)["runs"]
    assert "[STALE]" in w.view3d.labels()["envelopelab-preview"]
    assert any("STALE" in m for m in w.validation.messages())
    w.undo_action.trigger()
    assert table_column(w, 1) == ["CURRENT"]


def test_run_calculix_is_disabled_without_ccx(
    gore_window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = gore_window
    # No ccx anywhere: a broken preference falls back to $ENVELOPELAB_CCX and PATH.
    monkeypatch.delenv("ENVELOPELAB_CCX", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    prefs = load_preferences(w.settings)
    prefs.ccx_path = str(tmp_path / "no-such-ccx")
    w.apply_preferences(prefs)
    assert not w.simulation.calculix_available
    assert not w.calculix_action.isEnabled()
    assert not w.runs.run_calculix.isEnabled()
    assert w.preview_action.isEnabled() and w.runs.run_preview.isEnabled()
    assert "not found" in w.ccx_label.text()
    w.show_panel("runs")
    assert w.runs.calculix_label.isVisible()
    message = w.runs.calculix_label.text()
    assert "not found" in message and "calculix-installation.md" in message
    # The message says where it looked and why each place failed.
    assert "no-such-ccx" in message and "does not exist" in message
    assert "not found" in w.runs.run_calculix.toolTip()
    assert w.simulation.start(CALCULIX) is False


def test_manual_outline_override_is_flagged(gore_window: MainWindow) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    w.patterns.regenerate()
    w.controller.select("row:B")
    w.patterns.edit_outline.setChecked(True)
    handles = w.patterns.view.handles
    assert len(handles) == 18
    handle = handles[4]
    handle.setPos(handle.pos().x() + 0.06, handle.pos().y())
    w.patterns.view.commit_outline()
    assert session.patterns.row("B").manual_outline is not None
    assert session.project.provenance[-1].action == "manual outline override"
    messages = " ".join(w.validation.messages())
    assert "MANUAL OVERRIDE" in messages
    assert "vertical seam sides differ" in messages
    assert w.controller.artifact_status("patterns") == "stale"
    tree = w.design_tree.tree
    rows = [tree.topLevelItem(0)]
    texts = []
    while rows:
        item = rows.pop()
        if item is None:
            continue
        texts.append(item.text(0))
        rows += [item.child(i) for i in range(item.childCount())]
    assert "Row B: body (ripstop_nylon) (manual override)" in texts
    w.patterns.clear_override.click()
    assert session.patterns.row("B").manual_outline is None


def test_pattern_annotations_are_undoable_edits(gore_window: MainWindow) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    w.patterns.regenerate()
    w.controller.select("row:C")
    p = w.patterns
    p.label_text.setText("PANEL C x8 (orange)")
    p.label_text.editingFinished.emit()
    p.grain.setValue(90.0)
    p.grain.editingFinished.emit()
    p.notch_edge.setCurrentText("right")
    p.notch_pos.setValue(0.25)
    p._add_notch()
    p.tape_y.setValue(0.5)
    p._add_tape()
    row = session.patterns.row("C")
    assert row.label_text == "PANEL C x8 (orange)" and row.grain_angle_deg == 90.0
    assert row.notches[0].edge == "right" and row.notches[0].position == 0.25
    assert len(row.tape_paths) == 1
    assert len(session.stack.history()) == 4
    session.stack.go_to(0)
    assert session.patterns.row("C") == type(row)()


def test_autosave_and_crash_recovery(
    qtbot: QtBot, gore_window: MainWindow, settings: QSettings
) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    session.set_design_value(("operating", "payload_mass"), 150.0)
    autosave = w.autosave()
    assert autosave is not None and autosave.is_file()
    edited = session.content_hash()
    # A second window (the next start after a crash) finds and recovers the work.
    other = make_window(qtbot, settings)
    items = find_recoverable(other.prefs.resolved_recovery_dir(), exclude=other.autosave_path())
    assert [i.autosave_path for i in items] == [autosave]
    recovered = other.recover(autosave)
    assert recovered is not None and recovered.content_hash() == edited
    assert recovered.is_dirty and recovered.path == GORE_PROJECT
    assert not autosave.exists()


def test_snapshots_versions_and_history_jumps(gore_window: MainWindow) -> None:
    w = gore_window
    session = w.controller.session
    assert session is not None
    original = session.content_hash()
    session.create_snapshot("baseline")
    session.set_design_value(("operating", "payload_mass"), 200.0)
    session.set_design_value(("operating", "payload_mass"), 250.0)
    assert w.history.snapshots.count() == 1
    assert w.history.history.count() == 3
    first = w.history.history.item(0)
    assert first is not None
    w.history._jump(first)
    assert session.content_hash() == original
    version = session.commit_version("first flight")
    entry = w.history.versions.item(0)
    assert w.history.versions.count() == 1 and entry is not None
    assert version.version_id in entry.text()
    # Deleting a version: the next one shows its parent as removed.
    later = session.commit_version("second flight")
    w.history.versions.setCurrentRow(0)
    assert w.history._delete_version(confirm=False)
    assert [v.version_id for v in session.project.versions] == [later.version_id]
    entry = w.history.versions.item(0)
    assert w.history.versions.count() == 1 and entry is not None
    assert f"{version.version_id} (removed)" in entry.text()


def test_special_shape_wizard_and_measurements_stub(qtbot: QtBot, window: MainWindow) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.tabs.setCurrentWidget(wizard.measure_tab)
    assert not wizard.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()
    wizard.tabs.setCurrentWidget(wizard.special_tab)
    wizard.mesh_path.setText(str(FIXTURES / "alien" / "reference" / "alien-reference.obj"))
    wizard.create_design()
    assert wizard.design is not None and wizard.design.envelope_type == "special"
    window.new_project(wizard.design)
    assert not window.gore_editor.isEnabled()
    assert not window.preview_action.isEnabled()
    assert any("no panels" in m for m in window.validation.messages())
    wizard.mesh_path.setText(str(FIXTURES / "missing.obj"))
    wizard.design = None
    wizard.create_design()
    assert wizard.design is None and wizard.error.text()


def test_shape_file_wizard_holds_mouth_and_solves_the_rest(
    qtbot: QtBot, window: MainWindow
) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.tabs.setCurrentWidget(wizard.shape_tab)
    tab = wizard.shape_tab
    assert tab.load(str(FIXTURES / "smalley_90k" / "shape.yaml")), tab.status.text()
    assert tab.held_names() == ["mouth_station", "top_station", "nominal_volume"]
    assert tab.gores.value() == 20
    assert "Converged" in tab.status.text()
    names = list(QUANTITIES)
    volume_row, mouth_row = names.index("nominal_volume"), names.index("mouth_diameter")
    # Release the volume, type a 6 m mouth: the gore length (scale) is solved.
    tab.cell(volume_row, 0).setCheckState(Qt.CheckState.Unchecked)
    tab.cell(mouth_row, 2).setText("6")
    assert tab.held_names() == ["mouth_station", "top_station", "mouth_diameter"]
    wizard.create_design()
    assert wizard.design is not None, wizard.error.text()
    assert tab.solution is not None and tab.solution.free == ("gore_length",)
    assert wizard.design.gores is not None
    assert wizard.design.gores.mouth_diameter == pytest.approx(6.0, abs=1e-3)
    assert wizard.design.gores.count == 20
    # Imperial display of the same solution.
    tab.units.setCurrentIndex(1)
    assert float(tab.cell(mouth_row, 2).text()) == pytest.approx(6.0 / 0.3048, rel=1e-5)
    # Four held values cannot be solved; no design is made.
    tab.cell(volume_row, 0).setCheckState(Qt.CheckState.Checked)
    wizard.design = None
    wizard.create_design()
    assert wizard.design is None
    assert "exactly 3" in wizard.error.text()
    # An unreachable target is reported unconverged; no design is made.
    tab.cell(volume_row, 0).setCheckState(Qt.CheckState.Unchecked)
    gore_row = names.index("gore_length")
    tab.cell(names.index("mouth_station"), 0).setCheckState(Qt.CheckState.Unchecked)
    tab.units.setCurrentIndex(0)
    tab.cell(gore_row, 2).setText("10")
    tab.cell(mouth_row, 2).setText("30")
    wizard.create_design()
    assert wizard.design is None
    assert "NOT CONVERGED" in wizard.error.text()


def test_shape_file_wizard_builds_the_whole_pattern_set(qtbot: QtBot, window: MainWindow) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.tabs.setCurrentWidget(wizard.shape_tab)
    tab = wizard.shape_tab
    assert tab.load(str(FIXTURES / "flat_chord_pattern" / "shape.yaml")), tab.status.text()
    # A cut-span file holds its mouth and top stations itself; the tape length sets the size.
    assert tab.held_names() == ["mouth_station", "top_station", "tape_length"]
    # The file's 10 rows and zones are used, so the row count and fabric choices are off.
    assert not tab.rows.isEnabled() and tab.rows.value() == 10
    assert not tab.fabric.isEnabled()
    wizard.create_design()
    design = wizard.design
    assert design is not None, wizard.error.text()
    assert design.gores is not None
    assert design.gores.construction == "flat_chord"
    assert design.gores.panel_rows[0].letter == "SKIRT"
    assert design.gores.panel_rows[0].zone == "mouth"
    assert [v.seam for v in design.turning_vents] == [4, 12]
    window.new_project(design)
    assert window.gore_editor.isEnabled()
    # Loading a version-1 file afterwards gives the choices back.
    assert tab.load(str(FIXTURES / "smalley_90k" / "shape.yaml"))
    assert tab.rows.isEnabled() and tab.fabric.isEnabled()


def test_shape_file_wizard_brings_the_special_shapes(qtbot: QtBot, window: MainWindow) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.tabs.setCurrentWidget(wizard.shape_tab)
    tab = wizard.shape_tab
    assert tab.load(str(FIXTURES / "flat_chord_pattern" / "special.yaml")), tab.status.text()
    wizard.create_design()
    assert wizard.design is not None, wizard.error.text()
    assert [s.name for s in wizard.shapes] == ["dome", "horn", "blister"]
    session = window.new_project(wizard.design, wizard.shapes)
    assert [s.name for s in session.project.state.shapes] == [s.name for s in wizard.shapes]
    assert wizard.design.gores is not None and len(wizard.design.gores.panel_zones) == 2
    # Another tab afterwards makes a design without the file's shapes.
    wizard.tabs.setCurrentIndex(0)
    wizard.create_design()
    assert wizard.shapes == []


def test_refused_edit_is_reported(gore_window: MainWindow) -> None:
    w = gore_window
    w.gore_editor.locks["gore_count"].setChecked(True)
    w.gore_editor.gore_count.setValue(12)
    w.gore_editor.gore_count.editingFinished.emit()
    assert w.controller.design is not None and w.controller.design.gores is not None
    assert w.controller.design.gores.count == 8
    assert "locked" in w.task_label.text()


@pytest.mark.slow
def test_preview_and_calculix_runs_show_distinct_solver_labels(
    qtbot: QtBot, gore_window: MainWindow, ccx: object
) -> None:
    """Run both solvers from the GUI on the generic gore fixture (1600 mm mesh)."""
    w = gore_window
    session = w.controller.session
    assert session is not None
    failures: list[str] = []
    w.simulation.failed.connect(failures.append)

    def run(button: object, count: int, timeout: int) -> None:
        button.click()  # type: ignore[attr-defined]
        # A failed run ends the wait at once (and the test), instead of timing out.
        qtbot.waitUntil(
            lambda: len(session.project.runs) == count or bool(failures), timeout=timeout
        )
        assert not failures, failures
        qtbot.waitUntil(lambda: not w.simulation.running, timeout=60_000)

    run(w.runs.run_preview, 1, 600_000)
    assert w.runs.run_calculix.isEnabled()
    run(w.runs.run_calculix, 2, 1_800_000)

    solvers = table_column(w, 0)
    assert sorted(solvers) == ["CalculiX verification", "Preview (dynamic relaxation)"]
    preview, calculix = sorted(
        session.project.runs, key=lambda r: r.solver != "envelopelab-preview"
    )
    assert preview.solver == "envelopelab-preview" and calculix.solver == "calculix"
    assert preview.converged and preview.residual < 1e-6
    for record in (preview, calculix):
        assert record.run_time > 0 and record.iterations > 0 and np.isfinite(record.residual)
        assert (
            record.n_nodes == preview.n_nodes
            and record.design_content_hash == session.content_hash()
        )
    # Convergence is displayed as reported, never assumed.
    states = dict(zip(solvers, table_column(w, 1), strict=True))
    assert ("NOT CONVERGED" in states["CalculiX verification"]) == (not calculix.converged)
    labels = w.view3d.labels()
    assert labels["envelopelab-preview"].startswith("Preview (dynamic relaxation) result")
    assert labels["calculix"].startswith("CalculiX verification result")
    assert w.view3d.layers["envelopelab-preview"].color != w.view3d.layers["calculix"].color
    assert "rest" in labels and w.controller.artifact_status("rest_mesh") == "current"

    w.controller.select("operating")
    w.properties.set_field(("operating", "internal_temperature"), "383.15")
    assert table_column(w, 1)[0].startswith("STALE") and table_column(w, 1)[1].startswith("STALE")
    assert all(
        "[STALE]" in labels
        for key, labels in w.view3d.labels().items()
        if key in ("envelopelab-preview", "calculix")
    )


def test_layer_list_without_renderer_names_every_source(gore_window: MainWindow) -> None:
    labels = gore_window.view3d.labels()
    assert labels == {
        "design": "Design surface (profile, current): 8 gores x 4 panel rows, seams dark"
    }
    item = gore_window.view3d.layer_item("design")
    assert item is not None and item.checkState(0) == Qt.CheckState.Checked


def test_flat_chord_construction_crest_loft_and_bows(gore_window: MainWindow) -> None:
    w = gore_window
    editor = w.gore_editor
    session = w.controller.session
    assert session is not None
    original = session.design
    assert editor.crest_box.isHidden() and not editor.lobe_box.isHidden()
    assert editor.rows_table.isColumnHidden(3)
    editor.construction.setCurrentIndex(editor.construction.findData("flat_chord"))
    editor.construction.activated.emit(editor.construction.currentIndex())
    gores = session.design.gores
    assert gores is not None and gores.construction == "flat_chord"
    assert editor.lobe_box.isHidden() and not editor.crest_box.isHidden()
    assert editor.crest_table.rowCount() == 3 and editor.crest_fraction.value() == 2.0
    assert "to the gore centreline" in editor.crest_status.text()
    assert not editor.rows_table.isColumnHidden(3)
    bow = editor.rows_table.item(2, 4)
    assert bow is not None and not bow.flags() & Qt.ItemFlag.ItemIsEditable
    # Fraction and taper edits.
    editor.crest_fraction.setValue(3.0)
    editor.crest_fraction.editingFinished.emit()
    taper = editor.crest_table.item(1, 1)
    assert taper is not None
    taper.setText("0.8")
    gores = session.design.gores
    assert gores is not None and gores.crest_loft is not None
    assert gores.crest_loft.fraction == pytest.approx(0.03)
    assert gores.crest_loft.taper[1].taper == 0.8
    editor._add_crest_station()
    gores = session.design.gores
    assert gores is not None and gores.crest_loft is not None
    assert len(gores.crest_loft.taper) == 4
    # Freeze, then edit one measured bow (mm).
    editor.freeze_crest.click()
    gores = session.design.gores
    assert gores is not None and gores.crest_loft is None
    assert gores.panel_rows[2].bow_top is not None
    bow = editor.rows_table.item(2, 4)
    assert bow is not None and bow.flags() & Qt.ItemFlag.ItemIsEditable
    bow.setText("12.5")
    gores = session.design.gores
    assert gores is not None and gores.panel_rows[2].bow_top == pytest.approx(0.0125)
    assert "Measured seam bows" in editor.crest_status.text()
    editor.straight_seams.click()
    gores = session.design.gores
    assert gores is not None and all(r.bow_top is None for r in gores.panel_rows)
    assert "Straight seams" in editor.crest_status.text()
    editor.use_crest.click()
    gores = session.design.gores
    assert gores is not None and gores.crest_loft is not None
    # Straight segments between control points.
    editor.interpolation.setCurrentIndex(editor.interpolation.findData("linear"))
    editor.interpolation.activated.emit(editor.interpolation.currentIndex())
    gores = session.design.gores
    assert gores is not None and gores.profile_interpolation == "linear"
    while session.stack.can_undo:
        session.undo()
    assert session.design == original
    assert editor.crest_box.isHidden()


def test_wizard_makes_a_flat_chord_design(qtbot: QtBot, window: MainWindow) -> None:
    wizard = NewDesignWizard(window.controller.fabrics, window)
    qtbot.addWidget(wizard)
    wizard.construction.setCurrentIndex(wizard.construction.findData("flat_chord"))
    assert not wizard.loft_ratio.isEnabled()
    wizard.interpolation.setCurrentIndex(wizard.interpolation.findData("linear"))
    wizard.create_design()
    design = wizard.design
    assert design is not None, wizard.error.text()
    assert design.gores is not None
    assert design.gores.construction == "flat_chord"
    assert design.gores.profile_interpolation == "linear"
    assert design.gores.crest_loft is not None


def test_gore_loft_table_edits_are_undoable(gore_window: MainWindow) -> None:
    w = gore_window
    editor = w.gore_editor
    design = w.controller.design
    assert design is not None and design.gores is not None and design.gores.loft is None
    volume = w.controller.outputs.volume if w.controller.outputs else None
    assert editor.loft_table.rowCount() == 0 and "small-bulge" in editor.loft_status.text()
    editor._add_loft_station()
    design = w.controller.design
    assert design is not None and design.gores is not None
    assert [(p.station, p.ratio) for p in design.gores.loft or []] == [(0.0, 1.0)]
    assert editor.loft_table.rowCount() == 1
    ratio_item = editor.loft_table.item(0, 1)
    assert ratio_item is not None
    ratio_item.setText("1.5")
    design = w.controller.design
    assert design is not None and design.gores is not None and design.gores.loft is not None
    assert design.gores.loft[0].ratio == 1.5
    extra_item = editor.loft_table.item(0, 2)
    assert extra_item is not None and extra_item.text().endswith("%")
    outputs = w.controller.outputs
    assert outputs is not None and volume is not None and outputs.volume < volume
    ratio_item = editor.loft_table.item(0, 1)
    assert ratio_item is not None
    ratio_item.setText("0.01")  # below sin(pi/N): refused
    design = w.controller.design
    assert design is not None and design.gores is not None and design.gores.loft is not None
    assert design.gores.loft[0].ratio == 1.5
    assert w.controller.session is not None
    w.controller.session.undo()
    w.controller.session.undo()
    design = w.controller.design
    assert design is not None and design.gores is not None and design.gores.loft is None


@pytest.mark.slow
def test_calculix_starts_from_a_preview_it_solves_first(
    gore_window: MainWindow, qtbot: QtBot
) -> None:
    """Without a current preview, a CalculiX run solves one first (kept as its own run)
    and starts from its equilibrium; started that way the verification converges."""
    w = gore_window
    if not w.simulation.calculix_available:
        pytest.skip("CalculiX (ccx) is not installed")
    session = w.controller.session
    assert session is not None
    assert not session.project.runs
    assert w.simulation.start(CALCULIX)
    assert w.simulation.wait(900_000)
    qtbot.waitUntil(lambda: len(session.project.runs) == 2, timeout=10_000)
    preview, ccx = session.project.runs
    assert preview.solver == "envelopelab-preview" and preview.converged
    assert ccx.solver == "calculix"
    assert ccx.converged, [f.message for f in ccx.findings]
    assert ccx.input_fingerprint == preview.input_fingerprint
    assert abs(ccx.height - preview.height) <= 0.05 * preview.height


@pytest.mark.slow
def test_preview_progress_moves_forward_and_tells_the_time(
    gore_window: MainWindow, qtbot: QtBot
) -> None:
    """The bar never goes back and ends full; the text gives elapsed time, and the time
    to the iteration limit once a rate is known."""
    w = gore_window
    session = w.controller.session
    assert session is not None
    reports: list[tuple[str, float]] = []
    w.simulation.progress.connect(lambda message, fraction: reports.append((message, fraction)))
    assert w.simulation.start(PREVIEW)
    assert w.simulation.wait(600_000)
    qtbot.waitUntil(lambda: len(session.project.runs) == 1, timeout=10_000)
    fractions = [f for _, f in reports]
    assert len(fractions) > 3
    assert all(b >= a - 1e-12 for a, b in zip(fractions, fractions[1:], strict=False))
    assert fractions[0] == 0.0 and fractions[-1] == pytest.approx(1.0)
    assert any("elapsed" in m for m, _ in reports)
    assert any("limit in" in m for m, _ in reports)
