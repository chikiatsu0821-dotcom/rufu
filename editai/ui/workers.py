"""Background execution so the UI thread never blocks on I/O or analysis."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import shiboken6
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

log = logging.getLogger(__name__)

# Errors that are "expected" (bad file, missing tool, ...) - logged without a traceback.
EXPECTED_ERRORS = (RuntimeError, ValueError, OSError)


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:  # executed in a pool thread
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # report, never crash the app
            msg = str(exc) or exc.__class__.__name__
            if isinstance(exc, EXPECTED_ERRORS):
                log.warning("background task failed: %s", msg)
            else:
                log.exception("unexpected error in background task")
            self.signals.failed.emit(msg)
        else:
            self.signals.finished.emit(result)


_keep_alive: set[Worker] = set()


def run_in_background(fn: Callable[..., Any], *args, owner: QObject | None = None,
                      on_done: Callable[[Any], None] | None = None,
                      on_error: Callable[[str], None] | None = None, **kwargs) -> Worker:
    """Run ``fn`` in the global thread pool.

    Callbacks run on the UI thread. If ``owner`` (usually the calling widget) has
    been destroyed by the time the work finishes, the callbacks are skipped.
    """
    w = Worker(fn, *args, **kwargs)
    w.setAutoDelete(False)
    _keep_alive.add(w)

    def alive() -> bool:
        return owner is None or shiboken6.isValid(owner)

    def _done(result):
        _keep_alive.discard(w)
        if on_done and alive():
            on_done(result)

    def _err(msg):
        _keep_alive.discard(w)
        if on_error and alive():
            on_error(msg)

    w.signals.finished.connect(_done)
    w.signals.failed.connect(_err)
    QThreadPool.globalInstance().start(w)
    return w
