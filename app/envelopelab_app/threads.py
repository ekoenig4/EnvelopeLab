"""Background worker threads of the app.

A thread that Qt starts gets the platform's default stack: 512 KB on macOS, where
Python's own threads get 16 MB. Gmsh's mesher and the solvers need more than 512 KB, and
overflowing it crashes the whole app (a segmentation fault or bus error inside
``gmsh.initialize`` or mesh generation). Every worker therefore asks for
:data:`WORKER_STACK_BYTES`.
"""

from __future__ import annotations

from PySide6.QtCore import QThread

#: Stack of every worker thread, bytes (source: assumed; twice Python's own 16 MB on
#: macOS). Address space only: pages are used as the stack grows.
WORKER_STACK_BYTES = 32 * 1024 * 1024


class WorkerThread(QThread):
    """A :class:`QThread` with a :data:`WORKER_STACK_BYTES` stack."""

    def __init__(self) -> None:
        super().__init__()
        self.setStackSize(WORKER_STACK_BYTES)
