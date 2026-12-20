"""Gmsh is started once, on the main thread, when the window opens.

On macOS, starting Gmsh again on a worker thread (a second simulation) crashed the app
with a segmentation fault inside ``gmsh.initialize``. With Gmsh started on the main
thread and kept running, worker threads only use it.
"""

from __future__ import annotations

import threading

import gmsh
import pytest

from envelopelab.assembly import mesh
from envelopelab.assembly.spec import MeshOptions
from envelopelab_app.main_window import MainWindow


def test_the_window_starts_gmsh_and_meshing_keeps_it_running(
    gore_window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert gmsh.isInitialized()
    calls: list[str] = []
    original = gmsh.initialize

    def spy(*args: object, **kwargs: object) -> None:
        calls.append(threading.current_thread().name)
        original(*args, **kwargs)

    monkeypatch.setattr(gmsh, "initialize", spy)

    def run() -> None:
        with mesh._GmshSession(MeshOptions()):
            pass

    for _ in range(2):  # two runs, as a simulation run twice
        worker = threading.Thread(target=run)
        worker.start()
        worker.join(60)
    assert calls == [] and gmsh.isInitialized()
