"""Non-destructive timeline model.

A clip references a source media item by id and a [in_point, out_point) range
of the *source* (seconds). The timeline never stores or alters media data.
All times are seconds (float). Comparisons use EPS to avoid float noise.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

EPS = 1e-6

TrackKind = Literal["video", "audio"]
AudioRole = Literal["mic", "discord", "game", "other", "unknown"]


def new_id() -> str:
    return uuid.uuid4().hex[:10]


class Track(BaseModel):
    id: str = Field(default_factory=new_id)
    kind: TrackKind
    name: str
    muted: bool = False          # audio: mute / video: hidden
    locked: bool = False
    volume: float = Field(default=1.0, ge=0.0, le=4.0)
    member_id: str | None = None  # multi-view: which player this track belongs to
    role: AudioRole | None = None
    duck: bool = False            # BGM: lower automatically while people talk (render)


class Clip(BaseModel):
    id: str = Field(default_factory=new_id)
    track_id: str
    media_id: int
    start: float = Field(ge=0.0)          # position on the timeline
    in_point: float = Field(ge=0.0)       # source range start
    out_point: float                       # source range end (exclusive)
    audio_stream: int | None = None       # 0-based audio stream ("a:N") for audio clips
    group_id: str | None = None           # linked clips (video + its audio) move together
    enabled: bool = True
    volume: float = Field(default=1.0, ge=0.0, le=4.0)
    fade_in: float = Field(default=0.0, ge=0.0)
    fade_out: float = Field(default=0.0, ge=0.0)
    label: str = ""

    @property
    def duration(self) -> float:
        return self.out_point - self.in_point

    @property
    def end(self) -> float:
        return self.start + self.duration

    def contains(self, t: float) -> bool:
        return self.start - EPS <= t < self.end - EPS

    def source_time(self, t: float) -> float:
        return self.in_point + (t - self.start)


class Timeline(BaseModel):
    tracks: list[Track] = Field(default_factory=list)
    clips: list[Clip] = Field(default_factory=list)
    fps: float = 30.0
    meta: dict[str, Any] = Field(default_factory=dict)  # e.g. multi-view settings (undoable)

    # --- lookup -----------------------------------------------------------
    def track(self, track_id: str) -> Track:
        for t in self.tracks:
            if t.id == track_id:
                return t
        raise KeyError(track_id)

    def clip(self, clip_id: str) -> Clip:
        for c in self.clips:
            if c.id == clip_id:
                return c
        raise KeyError(clip_id)

    def clips_on(self, track_id: str) -> list[Clip]:
        return sorted((c for c in self.clips if c.track_id == track_id), key=lambda c: c.start)

    def tracks_of(self, kind: TrackKind) -> list[Track]:
        return [t for t in self.tracks if t.kind == kind]

    @property
    def duration(self) -> float:
        return max((c.end for c in self.clips), default=0.0)

    def clip_at(self, track_id: str, t: float) -> Clip | None:
        for c in self.clips_on(track_id):
            if c.contains(t):
                return c
        return None

    def group_members(self, clip_ids: list[str]) -> list[Clip]:
        """Expand a selection to include linked clips."""
        groups = {self.clip(i).group_id for i in clip_ids} - {None}
        ids = set(clip_ids)
        return [c for c in self.clips if c.id in ids or (c.group_id and c.group_id in groups)]

    def video_clip_at(self, t: float) -> Clip | None:
        """Top-most visible video clip at time t (first video track = top)."""
        for tr in self.tracks_of("video"):
            if tr.muted:
                continue
            c = self.clip_at(tr.id, t)
            if c and c.enabled:
                return c
        return None

    def snap_points(self) -> list[float]:
        pts = {0.0}
        for c in self.clips:
            pts.add(round(c.start, 6))
            pts.add(round(c.end, 6))
        return sorted(pts)

    def fingerprint(self) -> str:
        """Identity of the clip layout (what times on the timeline mean)."""
        import hashlib

        key = "|".join(f"{c.track_id},{c.media_id},{c.start:.4f},{c.in_point:.4f},{c.out_point:.4f}"
                       for c in sorted(self.clips, key=lambda c: (c.track_id, c.start)))
        return hashlib.sha1(key.encode()).hexdigest()[:16]

    def frame(self, t: float) -> float:
        """Round a time to the nearest frame boundary."""
        return round(t * self.fps) / self.fps
