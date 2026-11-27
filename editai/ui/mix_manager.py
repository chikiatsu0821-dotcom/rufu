"""Keeps an up-to-date mixed preview sound for the timeline (D-022).

After each change it waits a moment (so a burst of edits renders once), renders the
mix in the background, caches it by what you can hear, and emits ``ready``.
Only one render runs at a time; changes made meanwhile are rendered right after.
"""

from __future__ import annotations

import atexit
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from editai.render.preview_mix import audio_key, build_mix
from editai.timeline.model import Timeline
from editai.ui.workers import run_in_background

CACHE_MAX = 6
CACHE_BYTES = 3 * 1024 ** 3
DEBOUNCE_MS = 700


class MixManager(QObject):
    ready = Signal(str, object)        # key, Path of the mix file
    preparing = Signal(str)            # key being rendered
    failed = Signal(str)               # message

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._dir = Path(tempfile.mkdtemp(prefix="editai_preview_mix_"))
        atexit.register(shutil.rmtree, self._dir, True)
        self._cache: dict[str, Path] = {}
        self._busy = False
        self.latest = ""
        self._rendering = ""
        self._want: tuple[str, Timeline, dict[int, Path], str | None] | None = None
        self.ffmpeg = "ffmpeg"
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self._start)

    def request(self, tl: Timeline, media_paths: dict[int, Path], solo_track_id: str | None = None) -> str:
        """Ask for the mix of this timeline. Returns its key; ``ready`` fires with the same key."""
        key = audio_key(tl, media_paths, solo_track_id)
        self.latest = key
        cached = self._cache.get(key)
        if cached is not None and cached.exists():
            self._want = None
            self._timer.stop()
            self.ready.emit(key, cached)
            return key
        if self._busy and key == self._rendering:     # already on its way
            self._want = None
            self._timer.stop()
            return key
        self._want =(key, tl.model_copy(deep=True), dict(media_paths), solo_track_id)
        self.preparing.emit(key)
        self._timer.start()
        return key

    def _start(self) -> None:
        if self._busy or self._want is None:
            return
        key, tl, paths, solo = self._want
        self._want = None
        if tl.duration <= 0:
            return
        self._busy = True
        self._rendering = key
        out = self._dir / f"{key[:20]}.wav"
        run_in_background(build_mix, tl, paths, out, solo, self.ffmpeg, owner=self,
                          on_done=lambda p, k=key: self._done(k, p),
                          on_error=self._error)

    def _done(self, key: str, path: Path) -> None:
        self._busy = False
        self._cache[key] = Path(path)
        # keep a few recent mixes (undo / solo toggles are then instant), within a disk budget;
        # the newest one always stays
        def size(p: Path) -> int:
            return p.stat().st_size if p.exists() else 0
        while len(self._cache) > 1 and (len(self._cache) > CACHE_MAX or
                                         sum(size(p) for p in self._cache.values()) > CACHE_BYTES):
            old = next(iter(self._cache))
            Path(self._cache.pop(old)).unlink(missing_ok=True)
        if key == self.latest:
            self.ready.emit(key, Path(path))
        if self._want is not None:
            self._start()

    def _error(self, msg: str) -> None:
        self._busy = False
        if self._want is not None:
            self._start()
        else:
            self.failed.emit(msg)
