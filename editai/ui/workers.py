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
        signals = self.signals   # keep a reference for the whole run
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # report, never crash the app
            msg = str(exc) or exc.__class__.__name__
            if isinstance(exc, EXPECTED_ERRORS):
                log.warning("background task failed: %s", msg)
            else:
                log.exception("unexpected error in background task")
            self._emit(signals.failed, msg)
        else:
            self._emit(signals.finished, result)

    @staticmethod
    def _emit(signal, value) -> None:
        # If the app (or a test) has already torn down Qt objects, there is nobody left to
        # receive the result; don't let that surface as an error from the thread pool.
        try:
            signal.emit(value)
        except RuntimeError as exc:
            log.debug("background result dropped: %s", exc)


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


class ProgressBridge(QObject):
    """Thread-safe progress reporting: call .report(fraction) from any thread."""
    progressed = Signal(float)

    def report(self, fraction: float) -> None:
        self.progressed.emit(float(fraction))


def run_with_progress(parent, title: str, fn: Callable[..., Any], *args,
                      on_done: Callable[[Any], None] | None = None,
                      on_error: Callable[[str], None] | None = None, **kwargs) -> Worker:
    """Run fn(*args, progress=cb, cancel=event, **kwargs) with a cancellable progress dialog."""
    import threading

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QProgressDialog

    cancel = threading.Event()
    dlg = QProgressDialog(title, "中止", 0, 1000, parent)
    dlg.setWindowTitle(title)
    dlg.setWindowModality(Qt.WindowModality.WindowModal)
    dlg.setMinimumDuration(300)
    dlg.canceled.connect(cancel.set)
    bridge = ProgressBridge()
    bridge.progressed.connect(lambda f: dlg.setValue(int(f * 1000)))

    def done(result):
        dlg.close()
        bridge.deleteLater()
        if on_done:
            on_done(result)

    def err(msg):
        dlg.close()
        bridge.deleteLater()
        if on_error:
            on_error(msg)

    return run_in_background(fn, *args, owner=parent, on_done=done, on_error=err,
                             progress=bridge.report, cancel=cancel, **kwargs)
