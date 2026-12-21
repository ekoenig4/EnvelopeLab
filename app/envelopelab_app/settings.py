"""Application preferences, new-design wizard defaults and recent projects (QSettings)."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

from envelopelab.export.build_pack import DEFAULT_ROLL_LENGTH, DEFAULT_ROLL_WIDTH

MAX_RECENT = 10


@dataclass
class Preferences:
    """User preferences (units noted per field; boundary values, not engineering data).

    Attributes
    ----------
    autosave_minutes : float
        Autosave interval, min (0 disables autosave).
    preview_mesh_mm : float
        Target mesh edge length of preview solves, mm.
    calculix_mesh_mm : float
        Target mesh edge length of CalculiX solves, mm.
    ccx_path : str
        CalculiX executable; empty: ``$ENVELOPELAB_CCX`` or ``PATH``.
    auto_regenerate_patterns : bool
        Regenerate the flat patterns after every edit (default; otherwise they are marked
        stale until *Regenerate* is pressed).
    keep_rows_fitted : bool
        Rescale the panel rows to the meridian after profile edits.
    enable_3d : bool
        Use the PyVista 3D view (needs OpenGL; takes effect at the next start).
    recovery_dir : str
        Directory for autosave files; empty: the platform's application data folder.
    material_library : str
        Fabric library file shared by all designs; empty: ``$ENVELOPELAB_MATERIAL_LIBRARY``
        or ``materials.sqlite`` in the application data folder (takes effect at the next
        start).
    print_roll_width : float
        Width of the roll the 1:1 templates are printed on and the cloth is cut from, m
        (default 60 in). Every piece whose page is wider than it both ways gets a
        warning, and the build-pack export starts from it.
    print_roll_length : float
        Longest page the roll printer takes, m (default 5 m, ADR-0087): a longer piece is
        printed on several pages along its length, and nested sheets are no longer; the
        build-pack export starts from it.
    position_units : str
        How positions on the balloon are shown and typed: ``metres`` (default) or
        ``balloon`` (gore and panel row with fractions;
        :mod:`envelopelab.project.coordinates`). What is saved is the same either way.
    """

    autosave_minutes: float = 2.0
    preview_mesh_mm: float = 800.0
    calculix_mesh_mm: float = 800.0
    ccx_path: str = ""
    auto_regenerate_patterns: bool = True
    keep_rows_fitted: bool = True
    enable_3d: bool = True
    recovery_dir: str = ""
    material_library: str = ""
    print_roll_width: float = DEFAULT_ROLL_WIDTH
    print_roll_length: float = DEFAULT_ROLL_LENGTH
    position_units: str = "metres"

    def resolved_recovery_dir(self) -> Path:
        """Autosave directory."""
        if self.recovery_dir:
            return Path(self.recovery_dir)
        env = os.environ.get("ENVELOPELAB_RECOVERY_DIR")
        if env:
            return Path(env)
        return app_data_dir() / "recovery"

    def resolved_material_library(self) -> Path:
        """Fabric library file shared by all designs."""
        if self.material_library:
            return Path(self.material_library)
        env = os.environ.get("ENVELOPELAB_MATERIAL_LIBRARY")
        if env:
            return Path(env)
        return app_data_dir() / "materials.sqlite"


def app_data_dir() -> Path:
    """The platform's application data folder (``~/.envelopelab`` if Qt knows none)."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    return Path(base or Path.home() / ".envelopelab")


def _to_bool(value: object) -> bool:
    if isinstance(value, str):
        return value.lower() in ("1", "true", "yes")
    return bool(value)


#: Version of the stored preferences. Saving writes every field, so a value stored by an
#: older version is not necessarily a choice: a field whose default changed since is
#: read as its new default once (until the preferences are saved again).
PREFERENCES_VERSION = 2
#: Fields whose stored value is ignored when the stored version is older than the key.
RESET_IN_VERSION = {"auto_regenerate_patterns": 2}


def load_preferences(settings: QSettings) -> Preferences:
    """Preferences stored in ``settings`` (defaults for missing keys, and for the fields
    of :data:`RESET_IN_VERSION` stored by an older version)."""
    prefs = Preferences()
    try:
        stored_version = int(str(settings.value("preferences/version", 1)))
    except ValueError:
        stored_version = 1
    for f in fields(Preferences):
        key = f"preferences/{f.name}"
        if not settings.contains(key):
            continue
        if stored_version < RESET_IN_VERSION.get(f.name, 0):
            continue
        raw = settings.value(key)
        default = getattr(prefs, f.name)
        if isinstance(default, bool):
            setattr(prefs, f.name, _to_bool(raw))
        elif isinstance(default, float):
            setattr(prefs, f.name, float(str(raw)))
        else:
            setattr(prefs, f.name, str(raw))
    return prefs


def save_preferences(settings: QSettings, prefs: Preferences) -> None:
    """Store ``prefs``."""
    for f in fields(Preferences):
        settings.setValue(f"preferences/{f.name}", getattr(prefs, f.name))
    settings.setValue("preferences/version", PREFERENCES_VERSION)
    settings.sync()


@dataclass
class WizardDefaults:
    """Starting values of the new-design wizard (boundary units, as the wizard shows them).

    Attributes
    ----------
    name : str
        Design name.
    volume : float
        Target volume, m^3.
    height, width : float
        Target height (mouth to top opening) and maximum diameter, m.
    gores, rows : int
        Gores N and body panel rows.
    mouth_fraction, top_fraction : float
        Mouth and top-opening diameters as fractions of the width.
    fabric, mouth_fabric : str
        Fabric ids of the body (and parachute) and of the mouth row; ``mouth_fabric`` empty:
        no separate mouth row.
    mouth_height : float
        Mouth row height, m (0: the same as the body rows).
    allowance_mm : float
        Seam allowance, mm.
    internal_c, ambient_c : float
        Internal and ambient temperatures, degC.
    loft_ratio : float
        Constant gore loft, lobe-radius ratio k = ρ/r, dimensionless (1: small bulge, no
        loft stored).
    """

    name: str = "New envelope"
    volume: float = 2200.0
    height: float = 17.0
    width: float = 16.0
    gores: int = 12
    rows: int = 5
    mouth_fraction: float = 0.30
    top_fraction: float = 0.25
    fabric: str = "ripstop_nylon"
    mouth_fabric: str = "nomex"
    mouth_height: float = 0.0
    allowance_mm: float = 25.0
    internal_c: float = 100.0
    ambient_c: float = 15.0
    loft_ratio: float = 1.0


def load_wizard_defaults(settings: QSettings) -> WizardDefaults:
    """The user's wizard defaults (built-in values for missing or unreadable keys)."""
    out = WizardDefaults()
    for f in fields(WizardDefaults):
        key = f"wizard/{f.name}"
        if not settings.contains(key):
            continue
        text = str(settings.value(key))
        default = getattr(out, f.name)
        try:
            if isinstance(default, str):
                setattr(out, f.name, text)
            elif isinstance(default, int):
                setattr(out, f.name, int(float(text)))
            else:
                setattr(out, f.name, float(text))
        except ValueError:
            continue  # a hand-edited or corrupted value: keep the built-in default
    return out


def save_wizard_defaults(settings: QSettings, defaults: WizardDefaults) -> None:
    """Store ``defaults`` as the user's wizard defaults."""
    for f in fields(WizardDefaults):
        settings.setValue(f"wizard/{f.name}", getattr(defaults, f.name))
    settings.sync()


def reset_wizard_defaults(settings: QSettings) -> None:
    """Forget the user's wizard defaults (the built-in values apply again)."""
    settings.remove("wizard")
    settings.sync()


def recent_projects(settings: QSettings) -> list[Path]:
    """Recently opened project files, newest first."""
    raw = settings.value("recent/projects", [])
    if isinstance(raw, str):
        items: list[object] = [raw]
    elif isinstance(raw, (list, tuple)):
        items = list(raw)
    else:
        items = []
    return [Path(str(p)) for p in items if str(p)]


def add_recent_project(settings: QSettings, path: Path) -> list[Path]:
    """Move ``path`` to the top of the recent list."""
    resolved = path.resolve()
    items = [p for p in recent_projects(settings) if p.resolve() != resolved]
    items.insert(0, resolved)
    items = items[:MAX_RECENT]
    settings.setValue("recent/projects", [str(p) for p in items])
    settings.sync()
    return items
