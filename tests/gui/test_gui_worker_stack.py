"""Worker threads get a stack large enough for Gmsh and the solvers.

On macOS a thread Qt starts gets 512 KB of stack unless told otherwise (Python's own
threads get 16 MB). Gmsh's mesher overflowed it there: the simulation crashed with a
segmentation fault or a bus error inside ``gmsh.initialize`` or ``generate``.
"""

from __future__ import annotations

from envelopelab_app.shapes_service import _DesignWorker, _SolveWorker
from envelopelab_app.simulation import SolveWorker
from envelopelab_app.threads import WORKER_STACK_BYTES, WorkerThread


def test_every_worker_thread_asks_for_a_large_stack() -> None:
    assert WORKER_STACK_BYTES >= 16 * 1024 * 1024
    for cls in (SolveWorker, _DesignWorker, _SolveWorker):
        assert issubclass(cls, WorkerThread), cls


def test_a_worker_thread_runs_with_that_stack(qtbot: object) -> None:
    seen: list[int] = []

    class Probe(WorkerThread):
        def run(self) -> None:
            seen.append(int(self.stackSize()))

    probe = Probe()
    assert probe.stackSize() == WORKER_STACK_BYTES
    probe.start()
    assert probe.wait(10_000)
    assert seen == [WORKER_STACK_BYTES]
