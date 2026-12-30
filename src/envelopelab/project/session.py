"""An open project: the current design state, its command history and artifact staleness.

:class:`ProjectSession` is the model behind the desktop application (and usable from
scripts). Every change of the design state goes through the
:class:`~envelopelab.commands.CommandStack` as a :class:`StateCommand`, which stores the
state before and after the edit, so undo and redo restore exact states and the history
can be replayed to any point. Artifact staleness is decided by fingerprints
(:mod:`envelopelab.project.dependencies`), never by the order of edits.
"""

from __future__ import annotations

import pickle
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from envelopelab.commands import Command, CommandStack
from envelopelab.design.model import DesignDocument, sync_taper_anchors
from envelopelab.project.colours import (
    PanelColours,
    overlay_grid,
    pruned,
    renamed,
    shape_grid,
)
from envelopelab.project.dependencies import (
    ArtifactStatus,
    ArtifactTracker,
    canonical_hash,
    changed_groups,
    fingerprints,
    group_hashes,
    input_groups,
)
from envelopelab.project.lift_chart_settings import LiftChartSettings
from envelopelab.project.model import (
    DesignState,
    DesignVersion,
    PatternSet,
    Project,
    ProvenanceEntry,
    RunRecord,
    ShapeRunRecord,
    Snapshot,
    load_project,
    load_result_arrays,
    runs_dir,
    save_project,
    save_result_arrays,
    utc_now,
)
from envelopelab.project.shapes import ShapeSpec

#: Session events passed to listeners.
EVENT_STATE = "state"  # design state changed (edit, undo, redo)
EVENT_ARTIFACTS = "artifacts"  # an artifact was built or forgotten
EVENT_RUNS = "runs"  # a run was added or removed
EVENT_SNAPSHOTS = "snapshots"  # snapshots or versions changed
EVENT_FILE = "file"  # saved, opened or path changed
EVENT_PROVENANCE = "provenance"

Listener = Callable[[str], None]
Mutator = Callable[[dict[str, Any], dict[str, Any]], None]
#: Resolves a fabric id to JSON-ready fabric values (None: not in the library); see
#: :func:`envelopelab.materials.repository.fabric_data`.
FabricLookup = Callable[[str], Mapping[str, Any] | None]


#: Live edits of one value (``ProjectSession.merge_key``) less than this apart are one
#: undo step, s (a held spin box or a scrubbed value; assumed).
LIVE_MERGE_SECONDS = 2.0


class StateCommand(Command):
    """Replace the design state; undo restores the previous one.

    Parameters
    ----------
    session : ProjectSession
        Session to edit.
    before, after : DesignState
        States before and after the edit.
    description : str
        History text.
    provenance : (str, str, str), optional
        ``(action, target, detail)`` logged on execute (and as ``undo <action>`` on undo).
    """

    def __init__(
        self,
        session: ProjectSession,
        before: DesignState,
        after: DesignState,
        description: str,
        provenance: tuple[str, str, str] | None = None,
    ) -> None:
        self._session = session
        self._before = before
        self._after = after
        self._description = description
        self._provenance = provenance

    def absorb(self, previous: Command) -> bool:
        """Take an earlier state command in: undo then restores the state before it."""
        if not isinstance(previous, StateCommand) or previous._session is not self._session:
            return False
        self._before = previous._before
        return True

    @property
    def description(self) -> str:
        return self._description

    def execute(self) -> None:
        self._session._set_state(self._after)
        if self._provenance is not None:
            self._session.log(*self._provenance)

    def undo(self) -> None:
        self._session._set_state(self._before)
        if self._provenance is not None:
            action, target, detail = self._provenance
            self._session.log(f"undo {action}", target, detail)


def _state_data(state: DesignState) -> tuple[dict[str, Any], dict[str, Any]]:
    return (
        state.design.model_dump(by_alias=True, mode="json"),
        state.patterns.model_dump(mode="json"),
    )


def _shapes_data(state: DesignState) -> list[dict[str, Any]]:
    return [s.model_dump(mode="json") for s in state.shapes]


def _copied[Data](data: Data) -> Data:
    """A deep copy of JSON data (several times faster than ``copy.deepcopy`` for the
    thousands of vertices of a mesh shape)."""
    out: Data = pickle.loads(pickle.dumps(data, pickle.HIGHEST_PROTOCOL))
    return out


def _axes_data(state: DesignState) -> list[dict[str, Any]]:
    return [a.model_dump(mode="json") for a in state.symmetry_axes]


def _envelope_frame(design: DesignDocument) -> tuple[int, float] | None:
    """Gore count and load-tape length (m) of a standard-gore design (None otherwise)."""
    if design.gores is None or not design.gores.count:
        return None
    from envelopelab.project.gore_design import design_profile

    try:
        return int(design.gores.count), float(design_profile(design).meridian_length)
    except ValueError:
        return None


def _state_from(
    design: dict[str, Any],
    patterns: dict[str, Any],
    shapes: list[dict[str, Any]],
    axes: list[dict[str, Any]] | None = None,
    colours: PanelColours | None = None,
    overlays: list[dict[str, Any]] | None = None,
    lift_chart: LiftChartSettings | None = None,
) -> DesignState:
    doc = DesignDocument.model_validate(design)
    return DesignState.model_validate(
        {
            "design": doc,
            "patterns": PatternSet.model_validate(patterns),
            "shapes": shapes,
            "symmetry_axes": axes or [],
            "colours": colours if colours is not None else PanelColours(),
            "overlays": overlays or [],
            "lift_chart": lift_chart if lift_chart is not None else LiftChartSettings(),
        }
    )


def _overlays_data(state: DesignState) -> list[dict[str, Any]]:
    return [o.model_dump(mode="json") for o in state.overlays]


def _row_letters(design: dict[str, Any]) -> list[str]:
    return [str(r.get("letter")) for r in (design.get("gores") or {}).get("panel_rows") or []]


def _set_path(data: Any, path: Sequence[str | int], value: Any) -> None:
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value


def _get_path(data: Any, path: Sequence[str | int]) -> Any:
    for key in path:
        data = data[key]
    return data


class ProjectSession:
    """An open project (see module docstring).

    Parameters
    ----------
    project : Project
        Project to edit.
    path : str or Path, optional
        Where it was loaded from / will be saved to.
    fabric_lookup : callable, optional
        Resolves the design's fabric ids in the fabric library, so that the library values
        take part in artifact fingerprints (see :meth:`set_fabric_lookup`).
    """

    def __init__(
        self,
        project: Project,
        path: str | Path | None = None,
        fabric_lookup: FabricLookup | None = None,
    ) -> None:
        self.project = project
        self.path: Path | None = Path(path) if path is not None else None
        self.stack = CommandStack()
        self._listeners: list[Listener] = []
        self._fabric_lookup = fabric_lookup
        self._hashes: dict[str, str] = {}
        self._fingerprints: dict[str, str] = {}
        self._refresh_hashes()
        self.tracker = ArtifactTracker(lambda: self._fingerprints)
        self._saved_hashes = dict(self._hashes)
        self._aux_dirty = False
        self._saved_runs = {r.run_id for r in project.runs}
        self._arrays: dict[str, dict[str, np.ndarray]] = {}
        self._pending_arrays: dict[str, dict[str, np.ndarray]] = {}
        # Listeners hear about a state change only after the stack is updated, so that
        # the history they read includes the command that changed the state.
        self.stack.add_listener(lambda: self._emit(EVENT_STATE))
        #: Set while a live edit is applied (a value scrubbed or spun, ``(key, time)`` of
        #: the last one): edits of the same key within :data:`LIVE_MERGE_SECONDS` of
        #: each other are one undo step.
        self.merge_key: str | None = None
        self._last_live: tuple[str, float, Command] | None = None

    # -- construction -------------------------------------------------------------------

    @classmethod
    def new(
        cls,
        design: DesignDocument,
        fabric_lookup: FabricLookup | None = None,
        shapes: Sequence[ShapeSpec] = (),
    ) -> ProjectSession:
        """Session for a new, unsaved project around ``design`` (and its special shapes)."""
        state = DesignState(design=design, shapes=list(shapes))
        return cls(Project(state=state), fabric_lookup=fabric_lookup)

    @classmethod
    def open(cls, path: str | Path, fabric_lookup: FabricLookup | None = None) -> ProjectSession:
        """Open a project file."""
        return cls(load_project(path), path, fabric_lookup)

    @classmethod
    def from_template(cls, path: str | Path, name: str) -> ProjectSession:
        """New, unsaved project whose design starts as a copy of a saved project's.

        The design state and the constraint locks are copied
        (:func:`envelopelab.project.templates.state_from_template`); the provenance log
        of the new project records the template.
        """
        from envelopelab.project.templates import state_from_template

        template = load_project(path)
        project = Project(
            state=state_from_template(template, name),
            locks=template.locks.model_copy(deep=True),
        )
        session = cls(project)
        session.log(
            "new from template",
            "design",
            f"design state copied from {Path(path).name} ({template.state.design.meta.name}, "
            f"version {template.state.design.meta.version_id})",
        )
        # Like a new project from the wizard: nothing to save until the first edit.
        session._aux_dirty = False
        return session

    # -- listeners ----------------------------------------------------------------------

    def add_listener(self, listener: Listener) -> None:
        """Call ``listener(event)`` after every change (see the ``EVENT_*`` constants)."""
        self._listeners.append(listener)

    def remove_listener(self, listener: Listener) -> None:
        """Stop notifying ``listener``."""
        self._listeners.remove(listener)

    def _emit(self, event: str) -> None:
        for listener in list(self._listeners):
            listener(event)

    # -- state --------------------------------------------------------------------------

    @property
    def state(self) -> DesignState:
        """Current design state."""
        return self.project.state

    @property
    def design(self) -> DesignDocument:
        """Current design document."""
        return self.project.state.design

    @property
    def patterns(self) -> PatternSet:
        """Current pattern annotations."""
        return self.project.state.patterns

    def _refresh_hashes(self) -> None:
        design, patterns = _state_data(self.project.state)
        shapes = _shapes_data(self.project.state)
        colours = self.project.state.colours.to_data()
        overlays = _overlays_data(self.project.state)
        lift = self.project.state.lift_chart.to_data()
        self._hashes = group_hashes(input_groups(design, patterns, shapes, colours, overlays, lift))
        # Library values are not part of the file, so they only enter the fingerprints,
        # never the saved/unsaved comparison of ``_hashes``.
        self._fingerprints = fingerprints({**self._hashes, **self._external_hashes()})

    def _external_hashes(self) -> dict[str, str]:
        if self._fabric_lookup is None:
            return {}
        ids = sorted(set(self.design.zones.values()))
        values = {fabric_id: self._fabric_lookup(fabric_id) for fabric_id in ids}
        return {"fabric_properties": canonical_hash(values)}

    def set_fabric_lookup(self, lookup: FabricLookup | None) -> None:
        """Resolve fabric ids with ``lookup`` from now on (None: ignore library values).

        With a lookup, the values of the fabrics the design uses take part in the
        ``fabric_properties`` input group, so editing a library fabric makes the
        simulations and nesting built from it stale.
        """
        self._fabric_lookup = lookup
        self.refresh_fabrics()

    def refresh_fabrics(self) -> None:
        """Re-read the library values (call after the library changed)."""
        before = self._fingerprints
        self._refresh_hashes()
        if self._fingerprints != before:
            self._emit(EVENT_ARTIFACTS)

    def _set_state(self, state: DesignState) -> None:
        self.project.state = state
        self._refresh_hashes()

    def content_hash(self) -> str:
        """Content hash of the current design document."""
        return self.design.compute_content_hash()

    def group_hashes(self) -> dict[str, str]:
        """Hash of every input group of the current state."""
        return dict(self._hashes)

    def fingerprints(self) -> dict[str, str]:
        """Fingerprint of every artifact for the current state."""
        return dict(self._fingerprints)

    # -- editing ------------------------------------------------------------------------

    def apply_state(
        self,
        state: DesignState,
        description: str,
        provenance: tuple[str, str, str] | None = None,
        stamp: bool = True,
    ) -> bool:
        """Replace the design state as one undoable command.

        Parameters
        ----------
        state : DesignState
            New state.
        description : str
            History text.
        provenance : (str, str, str), optional
            Provenance entry for flagged edits.
        stamp : bool
            Set ``meta.modified`` to now (an edit). False keeps the state's own metadata,
            so that restoring a snapshot or version reproduces its content hash exactly.

        Returns
        -------
        bool
            False (and no history entry) when the new state equals the current one.
        """
        before = self.project.state
        design_b, patterns_b = _state_data(before)
        design_a, patterns_a = _state_data(state)
        if stamp:
            design_b["meta"]["modified"] = design_a["meta"]["modified"] = None
        same_shapes = _shapes_data(before) == _shapes_data(state) and _axes_data(
            before
        ) == _axes_data(state)
        same_colours = before.colours == state.colours
        same_colours &= _overlays_data(before) == _overlays_data(state)
        same_colours &= before.lift_chart == state.lift_chart
        if design_b == design_a and patterns_b == patterns_a and same_shapes and same_colours:
            return False
        after = state.model_copy(deep=True)
        if stamp:
            after.design.meta.modified = utc_now()
        after.design.meta.content_hash = after.design.compute_content_hash()
        key, now = self.merge_key, time.monotonic()
        last = self._last_live
        # Merge only into the live edit just made (not after an undo or another edit).
        merge = (
            key is not None
            and last is not None
            and last[0] == key
            and now - last[1] < LIVE_MERGE_SECONDS
            and self.stack.last is last[2]
        )
        command = StateCommand(self, before, after, description, provenance)
        self.stack.do(command, merge=merge)
        self._last_live = None if key is None else (key, now, command)
        return True

    def edit(
        self,
        description: str,
        mutate: Mutator,
        provenance: tuple[str, str, str] | None = None,
    ) -> bool:
        """Edit JSON copies of the design and pattern data, validate and apply.

        The special shapes are kept as they are (see :meth:`edit_shapes`).

        Parameters
        ----------
        description : str
            History text.
        mutate : callable
            ``mutate(design_data, patterns_data)`` changes the dictionaries in place.
        provenance : (str, str, str), optional
            Provenance entry for flagged edits.

        Returns
        -------
        bool
            Whether the state changed.

        Raises
        ------
        ValueError
            When the edited data is not a valid design (nothing is changed).
        """
        design, patterns = _state_data(self.project.state)
        letters = _row_letters(design)
        design, patterns = _copied(design), _copied(patterns)
        mutate(design, patterns)
        # Row-anchored crest-loft stations follow their rows through every edit.
        sync_taper_anchors(design)
        shapes = _shapes_data(self.project.state)
        axes = _axes_data(self.project.state)
        overlays = _overlays_data(self.project.state)
        gores = design.get("gores") or {}
        old_frame = _envelope_frame(self.project.state.design)
        if old_frame is not None and (shapes or overlays or axes):
            # Shapes, overlays and axes keep their place on the balloon (ADR-0072).
            from envelopelab.project.shape_groups import follow_envelope

            new_frame = _envelope_frame(DesignDocument.model_validate(design))
            if new_frame is not None:
                moved = _copied((shapes, overlays, axes))
                if follow_envelope([*moved[0], *moved[1]], moved[2], old_frame, new_frame):
                    shapes, overlays, axes = moved
        if axes and gores.get("count"):
            # A gore count change moves the axes' azimuths: mirror the twins again.
            from envelopelab.project.symmetry import sync_twins

            shapes = _copied(shapes)
            sync_twins(shapes, shapes, axes, int(gores["count"]))
        # A renamed row keeps its panel colours.
        colours = renamed(self.project.state.colours, letters, _row_letters(design), shapes=False)
        return self.apply_state(
            _state_from(
                design, patterns, shapes, axes, colours, overlays, self.project.state.lift_chart
            ),
            description,
            provenance,
        )

    def edit_shapes(self, description: str, mutate: Callable[[list[dict[str, Any]]], None]) -> bool:
        """Edit a JSON copy of the special shapes, validate and apply (one undo step).

        Parameters
        ----------
        description : str
            History text.
        mutate : callable
            ``mutate(shapes_data)`` changes the list of shape dictionaries in place
            (lengths in m, angles in degrees).

        Returns
        -------
        bool
            Whether the state changed.

        Raises
        ------
        ValueError
            When the edited data is not a valid list of shapes (nothing is changed).
        """
        return self.edit_symmetry(description, lambda shapes, _axes: mutate(shapes))

    def edit_symmetry(
        self,
        description: str,
        mutate: Callable[[list[dict[str, Any]], list[dict[str, Any]]], None],
    ) -> bool:
        """Edit JSON copies of the special shapes and the symmetry axes, keep every
        mirror twin the mirror image of its source
        (:func:`envelopelab.project.symmetry.sync_twins`), validate and apply (one undo
        step).

        Raises
        ------
        ValueError
            When the edited data is not valid (nothing is changed).
        """
        from envelopelab.project.symmetry import sync_twins

        design, patterns = _state_data(self.project.state)
        before = _shapes_data(self.project.state)
        shapes = _copied(before)
        axes = _copied(_axes_data(self.project.state))
        mutate(shapes, axes)
        gores = self.project.state.design.gores
        if gores is not None:
            sync_twins(before, shapes, axes, gores.count)
        # A renamed shape keeps its piece colours.
        colours = renamed(
            self.project.state.colours,
            [str(s.get("name")) for s in before],
            [str(s.get("name")) for s in shapes],
            shapes=True,
        )
        overlays = _overlays_data(self.project.state)
        return self.apply_state(
            _state_from(
                design, patterns, shapes, axes, colours, overlays, self.project.state.lift_chart
            ),
            description,
        )

    def edit_overlays(
        self, description: str, mutate: Callable[[list[dict[str, Any]]], None]
    ) -> bool:
        """Edit a JSON copy of the overlays (appliqués), validate and apply (one undo
        step); a renamed overlay keeps its colour.

        Parameters
        ----------
        description : str
            History text.
        mutate : callable
            ``mutate(overlays_data)`` changes the list of overlay dictionaries in place
            (lengths in m, angles in degrees; :class:`envelopelab.project.overlays.
            OverlaySpec`).

        Raises
        ------
        ValueError
            When the edited data is not valid (nothing is changed).
        """
        state = self.project.state
        design, patterns = _state_data(state)
        before = _overlays_data(state)
        overlays = _copied(before)
        mutate(overlays)
        colours = renamed(
            state.colours,
            [str(o.get("name")) for o in before],
            [str(o.get("name")) for o in overlays],
            shapes=True,
        )
        return self.apply_state(
            _state_from(
                design,
                patterns,
                _shapes_data(state),
                _axes_data(state),
                colours,
                overlays,
                state.lift_chart,
            ),
            description,
        )

    def edit_colours(
        self, description: str, change: Callable[[PanelColours], PanelColours]
    ) -> bool:
        """Change the panel colours (one undo step); colours of panels no longer in the
        design are dropped (:func:`envelopelab.project.colours.pruned`).

        Parameters
        ----------
        description : str
            History text.
        change : callable
            ``change(colours)`` returns the new colours (:mod:`envelopelab.project.colours`).

        Returns
        -------
        bool
            Whether the state changed.
        """
        state = self.project.state
        gores = state.design.gores
        rows = [r.letter for r in gores.panel_rows] if gores is not None else []
        halved = [r.letter for r in gores.panel_rows if r.half_gore] if gores is not None else []
        count = gores.count if gores is not None else 0
        grids = [shape_grid(s) for s in state.shapes]
        grids += [overlay_grid(o.name) for o in state.overlays]
        colours = pruned(change(state.colours), rows, count, grids, halved)
        after = state.model_copy(update={"colours": colours})
        return self.apply_state(after, description)

    def edit_lift_chart(self, description: str, settings: LiftChartSettings) -> bool:
        """Replace the lift-chart settings (one undo step).

        Parameters
        ----------
        description : str
            History text.
        settings : LiftChartSettings
            New settings, SI (m, K, kg).

        Returns
        -------
        bool
            Whether the state changed.
        """
        after = self.project.state.model_copy(update={"lift_chart": settings})
        return self.apply_state(after, description)

    def set_design_value(
        self, path: Sequence[str | int], value: Any, description: str | None = None
    ) -> bool:
        """Set one design field (``path`` into the JSON data, e.g. ``("operating",
        "internal_temperature")``) as an undoable command."""

        def mutate(design: dict[str, Any], _patterns: dict[str, Any]) -> None:
            _set_path(design, path, value)

        label = ".".join(str(p) for p in path)
        return self.edit(description or f"Set {label}", mutate)

    def design_value(self, path: Sequence[str | int]) -> Any:
        """Read one design field from the JSON data."""
        return _get_path(self.design.model_dump(by_alias=True, mode="json"), path)

    def set_row_pattern(
        self,
        letter: str,
        values: Mapping[str, Any],
        description: str | None = None,
        provenance: tuple[str, str, str] | None = None,
    ) -> bool:
        """Update pattern annotations of row ``letter`` as an undoable command."""

        def mutate(_design: dict[str, Any], patterns: dict[str, Any]) -> None:
            row = patterns["rows"].setdefault(letter, {})
            row.update(values)

        keys = ", ".join(values)
        return self.edit(description or f"Row {letter}: set {keys}", mutate, provenance)

    def undo(self) -> bool:
        """Undo the last edit."""
        return self.stack.undo()

    def redo(self) -> bool:
        """Redo the last undone edit."""
        return self.stack.redo()

    # -- dirty state --------------------------------------------------------------------

    @property
    def is_dirty(self) -> bool:
        """Unsaved changes (edits, runs, snapshots or versions)."""
        return self._aux_dirty or self._hashes != self._saved_hashes or not self.stack.is_clean

    def unsaved_runs(self) -> list[str]:
        """Ids of runs added or removed since the last save."""
        ids = {r.run_id for r in self.project.runs}
        return sorted(ids ^ self._saved_runs)

    def mark_aux_dirty(self) -> None:
        """Record an unsaved change outside the design state (locks, settings)."""
        self._aux_dirty = True
        self._emit(EVENT_FILE)

    def unsaved_groups(self) -> set[str]:
        """Input groups that differ from the saved file."""
        return changed_groups(self._saved_hashes, self._hashes)

    # -- artifacts ----------------------------------------------------------------------

    def artifact_status(self, name: str) -> ArtifactStatus:
        """``current``, ``stale`` or ``not built``."""
        return self.tracker.status(name)

    def mark_built(self, name: str, fingerprint: str | None = None) -> None:
        """Record that ``name`` was built from the current state (or ``fingerprint``)."""
        self.tracker.mark_built(name, fingerprint)
        self._emit(EVENT_ARTIFACTS)

    # -- provenance ---------------------------------------------------------------------

    def log(self, action: str, target: str, detail: str) -> None:
        """Append to the provenance log."""
        self.project.provenance.append(
            ProvenanceEntry(timestamp=utc_now(), action=action, target=target, detail=detail)
        )
        self._aux_dirty = True
        self._emit(EVENT_PROVENANCE)

    # -- snapshots and versions ---------------------------------------------------------

    def create_snapshot(self, name: str) -> Snapshot:
        """Save the current state under ``name`` (replacing a snapshot of that name)."""
        snap = Snapshot(
            name=name,
            created=utc_now(),
            state=self.state.model_copy(deep=True),
            content_hash=self.content_hash(),
        )
        self.project.snapshots = [s for s in self.project.snapshots if s.name != name]
        self.project.snapshots.append(snap)
        self._aux_dirty = True
        self._emit(EVENT_SNAPSHOTS)
        return snap

    def restore_snapshot(self, name: str) -> bool:
        """Make snapshot ``name`` the current state (undoable)."""
        snap = next((s for s in self.project.snapshots if s.name == name), None)
        if snap is None:
            raise KeyError(f"no snapshot {name!r}")
        return self.apply_state(
            snap.state.model_copy(deep=True), f"Restore snapshot {name}", stamp=False
        )

    def delete_snapshot(self, name: str) -> None:
        """Remove snapshot ``name``."""
        self.project.snapshots = [s for s in self.project.snapshots if s.name != name]
        self._aux_dirty = True
        self._emit(EVENT_SNAPSHOTS)

    def commit_version(self, message: str) -> DesignVersion:
        """Start a new design version: ``meta.version_id`` gets a new id whose parent is
        the current one, and a copy of the state is recorded."""
        parent = self.design.meta.version_id
        new_id = f"v{len(self.project.versions) + 2}-{uuid.uuid4().hex[:8]}"

        def mutate(design: dict[str, Any], _patterns: dict[str, Any]) -> None:
            design["meta"]["version_id"] = new_id
            design["meta"]["parent_id"] = parent

        self.edit(f"Commit version {new_id}", mutate)
        version = DesignVersion(
            version_id=new_id,
            parent_id=parent,
            created=utc_now(),
            message=message,
            content_hash=self.content_hash(),
            state=self.state.model_copy(deep=True),
        )
        self.project.versions.append(version)
        self._aux_dirty = True
        self._emit(EVENT_SNAPSHOTS)
        return version

    def delete_version(self, version_id: str) -> DesignVersion:
        """Remove committed version ``version_id`` from the project (not undoable; the
        removal is logged in the provenance). The current state is not changed, and a
        version committed from it keeps its ``parent_id`` (the lineage still names it).

        Returns
        -------
        DesignVersion
            The version removed.

        Raises
        ------
        KeyError
            For an unknown version.
        """
        version = next((v for v in self.project.versions if v.version_id == version_id), None)
        if version is None:
            raise KeyError(f"no version {version_id!r}")
        self.project.versions = [v for v in self.project.versions if v is not version]
        self.log("delete version", version_id, version.message)
        self._aux_dirty = True
        self._emit(EVENT_SNAPSHOTS)
        return version

    def checkout_version(self, version_id: str) -> bool:
        """Make a recorded version the current state (undoable)."""
        version = next((v for v in self.project.versions if v.version_id == version_id), None)
        if version is None:
            raise KeyError(f"no version {version_id!r}")
        return self.apply_state(
            version.state.model_copy(deep=True), f"Check out {version_id}", stamp=False
        )

    # -- runs ---------------------------------------------------------------------------

    def add_run(self, record: RunRecord, arrays: dict[str, np.ndarray] | None = None) -> None:
        """Keep a run record (and its result arrays, written with the project)."""
        self.project.runs.append(record)
        if arrays is not None:
            self._arrays[record.run_id] = arrays
            self._pending_arrays[record.run_id] = arrays
        self._aux_dirty = True
        self._emit(EVENT_RUNS)

    def remove_run(self, run_id: str) -> None:
        """Forget a run."""
        self.project.runs = [r for r in self.project.runs if r.run_id != run_id]
        self._arrays.pop(run_id, None)
        self._pending_arrays.pop(run_id, None)
        self._aux_dirty = True
        self._emit(EVENT_RUNS)

    def add_shape_run(
        self, record: ShapeRunRecord, arrays: dict[str, np.ndarray] | None = None
    ) -> None:
        """Keep a special-shape simulation (the latest per shape replaces older ones) and
        its display arrays, written with the project."""
        for old in [r for r in self.project.shape_runs if r.shape == record.shape]:
            self._arrays.pop(old.run_id, None)
            self._pending_arrays.pop(old.run_id, None)
        self.project.shape_runs = [r for r in self.project.shape_runs if r.shape != record.shape]
        self.project.shape_runs.append(record)
        if arrays is not None:
            self._arrays[record.run_id] = arrays
            self._pending_arrays[record.run_id] = arrays
        self._aux_dirty = True
        self._emit(EVENT_RUNS)

    def shape_run(self, shape: str) -> ShapeRunRecord | None:
        """The kept simulation of special shape ``shape`` (None: never solved)."""
        return next((r for r in self.project.shape_runs if r.shape == shape), None)

    def run_status(self, record: RunRecord) -> ArtifactStatus:
        """``current`` when the run's inputs equal the current design's, else ``stale``."""
        return (
            "current" if record.input_fingerprint == self._fingerprints["simulation"] else ("stale")
        )

    def run_arrays(self, run_id: str) -> dict[str, np.ndarray] | None:
        """Result arrays of a run (loaded from the project's run directory on demand)."""
        if run_id in self._arrays:
            return self._arrays[run_id]
        records: list[RunRecord | ShapeRunRecord] = [*self.project.runs, *self.project.shape_runs]
        record = next((r for r in records if r.run_id == run_id), None)
        if record is None or record.result_file is None or self.path is None:
            return None
        file = self.path.parent / record.result_file
        if not file.is_file():
            return None
        self._arrays[run_id] = load_result_arrays(file)
        return self._arrays[run_id]

    # -- files --------------------------------------------------------------------------

    def save(self, path: str | Path | None = None) -> Path:
        """Write the project (and new result arrays) and mark it clean."""
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ValueError("no file name: use save(path)")
        folder = runs_dir(target)
        moved = self.path is not None and target != self.path
        records: list[RunRecord | ShapeRunRecord] = [*self.project.runs, *self.project.shape_runs]
        for record in records:
            arrays = self._pending_arrays.get(record.run_id)
            if arrays is None and moved:
                arrays = self.run_arrays(record.run_id)
            if arrays is None:
                continue
            file = folder / f"{record.run_id}.npz"
            save_result_arrays(file, arrays)
            record.result_file = str(file.relative_to(target.parent))
        self._pending_arrays.clear()
        save_project(self.project, target)
        self.path = target
        self._saved_hashes = dict(self._hashes)
        self._saved_runs = {r.run_id for r in self.project.runs}
        self._aux_dirty = False
        self.stack.set_clean()
        self._emit(EVENT_FILE)
        return target
