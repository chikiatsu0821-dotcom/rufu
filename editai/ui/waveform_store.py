"""Loads waveform peaks in the background, one stream at a time, for the timeline."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from editai.audio.waveform import load_or_compute
from editai.ui.workers import run_in_background


class WaveformStore(QObject):
    updated = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.cache_dir: Path | None = None
        self.paths: dict[int, Path] = {}
        self.ffmpeg: str | None = None
        self._peaks: dict[tuple[int, int], np.ndarray] = {}
        self._failed: set[tuple[int, int]] = set()
        self._queue: list[tuple[int, int]] = []
        self._busy: tuple[int, int] | None = None

    def reset(self, cache_dir: Path | None = None, paths: dict[int, Path] | None = None) -> None:
        self.cache_dir = cache_dir
        self.paths = dict(paths or {})
        self._peaks.clear()
        self._failed.clear()
        self._queue.clear()

    def set_paths(self, paths: dict[int, Path]) -> None:
        self.paths = dict(paths)

    def get(self, media_id: int, stream: int) -> np.ndarray | None:
        """Peaks if ready; otherwise queue them (``updated`` fires when they arrive)."""
        key = (media_id, stream)
        p = self._peaks.get(key)
        if p is not None or key in self._failed:
            return p
        if key != self._busy and key not in self._queue and media_id in self.paths:
            self._queue.append(key)
            self._next()
        return None

    def _next(self) -> None:
        if self._busy is not None or not self._queue:
            return
        key = self._queue.pop(0)
        path = self.paths.get(key[0])
        if path is None or not Path(path).exists():
            self._failed.add(key)
            self._next()
            return
        self._busy = key
        run_in_background(load_or_compute, self.cache_dir, Path(path), key[1], self.ffmpeg,
                          owner=self, on_done=lambda p, k=key: self._done(k, p),
                          on_error=lambda _m, k=key: self._done(k, None))

    def _done(self, key: tuple[int, int], peaks) -> None:
        self._busy = None
        if peaks is None:
            self._failed.add(key)
        else:
            self._peaks[key] = peaks
            self.updated.emit()
        self._next()
