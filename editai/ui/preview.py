"""Timeline preview using QtMultimedia.

Plays the top visible video clip at the playhead by seeking the source file.
Audio preview plays the clip's own audio track only; an exact mix of all tracks
is produced by "プレビュー書き出し" (FFmpeg render, editai.render).
"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget

from editai.timeline.model import Clip, Timeline


class PreviewController(QObject):
    position_changed = Signal(float)   # timeline seconds
    playing_changed = Signal(bool)

    def __init__(self, video_widget: QVideoWidget | None = None):
        super().__init__()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        if video_widget is not None:
            self.player.setVideoOutput(video_widget)
        self.timeline = Timeline()
        self.media_paths: dict[int, Path] = {}
        self.position = 0.0
        self.playing = False
        self._clip: Clip | None = None
        self._source: Path | None = None
        self._last_tick = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    def set_timeline(self, tl: Timeline, media_paths: dict[int, Path]) -> None:
        self.timeline = tl
        self.media_paths = media_paths
        self._clip = None
        self.seek(min(self.position, tl.duration))

    # ------------------------------------------------------------------
    def _load_for(self, t: float) -> Clip | None:
        clip = self.timeline.video_clip_at(t)
        if clip is None:
            # audio-only timeline segment: play first enabled audio clip
            for tr in self.timeline.tracks_of("audio"):
                if tr.muted:
                    continue
                c = self.timeline.clip_at(tr.id, t)
                if c and c.enabled:
                    clip = c
                    break
        if clip is None:
            self._clip = None
            if self.player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
                self.player.pause()
            return None
        path = self.media_paths.get(clip.media_id)
        if path is None or not path.exists():
            self._clip = None
            return None
        if self._source != path:
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self._source = path
        if clip.audio_stream is not None:
            self.player.setActiveAudioTrack(clip.audio_stream)
        tr = self.timeline.track(clip.track_id)
        self.audio.setVolume(max(0.0, min(1.0, clip.volume * tr.volume)))
        self.audio.setMuted(tr.muted or not clip.enabled)
        self.player.setPosition(int(clip.source_time(t) * 1000))
        self._clip = clip
        return clip

    def seek(self, t: float) -> None:
        self.position = max(0.0, min(t, max(self.timeline.duration, 0.0)))
        self._load_for(self.position)
        if self.playing and self._clip is not None:
            self.player.play()
        self.position_changed.emit(self.position)

    def play(self) -> None:
        if self.timeline.duration <= 0:
            return
        if self.position >= self.timeline.duration - 0.05:
            self.seek(0.0)
        self.playing = True
        self._last_tick = time.monotonic()
        if self._load_for(self.position):
            self.player.play()
        self._timer.start()
        self.playing_changed.emit(True)

    def pause(self) -> None:
        self.playing = False
        self._timer.stop()
        self.player.pause()
        self.playing_changed.emit(False)

    def toggle(self) -> None:
        self.pause() if self.playing else self.play()

    def _tick(self) -> None:
        now = time.monotonic()
        dt, self._last_tick = now - self._last_tick, now
        c = self._clip
        expected = self.position + dt
        t = expected
        if c is not None and self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            from_player = c.start + (self.player.position() / 1000.0 - c.in_point)
            # follow the player for A/V sync, but ignore stale positions right after a seek
            if abs(from_player - expected) < 0.2:
                t = from_player
        if t >= self.timeline.duration:
            self.position = self.timeline.duration
            self.pause()
            self.position_changed.emit(self.position)
            return
        if c is None or not c.contains(t):
            self.position = t
            self._load_for(t)
            if self._clip is not None:
                self.player.play()
        else:
            self.position = t
        self.position_changed.emit(self.position)

    def step_frames(self, n: int) -> None:
        self.seek(self.position + n / max(1.0, self.timeline.fps))
