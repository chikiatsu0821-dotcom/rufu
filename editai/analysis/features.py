"""Time-series features of the edited timeline (all in TIMELINE time).

- voice activity per speaker (from each person's own audio tracks)
- game / other audio level
- visual change per frame (low-res grayscale, no OpenCV needed: FFmpeg + numpy)
Everything is computed at low resolution to keep memory and CPU low.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from editai.audio.extract import cached_decode, to_db
from editai.multicam import ops as mops
from editai.render.ffmpeg_render import video_segments
from editai.subtitles.speakers import HOP, track_envelope
from editai.timeline.model import Timeline

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
AUDIO_SR = 4000
FRAME_FPS = 2.0
FRAME_W, FRAME_H = 64, 36
ABS_FLOOR_DB = -45.0   # quieter than this is never treated as speech (dBFS RMS)


@dataclass
class Features:
    duration: float
    hop: float = HOP
    voice: dict[str, np.ndarray] = field(default_factory=dict)   # speaker -> RMS env
    other_audio: np.ndarray | None = None                        # game / music level
    frame_fps: float = FRAME_FPS
    frames: np.ndarray | None = None                             # (n, H, W) uint8 gray
    visual_change: np.ndarray | None = None                      # per frame mean abs diff (0..1)

    def voice_total(self) -> np.ndarray:
        n = int(self.duration / self.hop) + 1
        if not self.voice:
            return np.zeros(n, np.float32)
        return np.max(np.stack([v[:n] for v in self.voice.values()]), axis=0)

    def idx(self, t: float) -> int:
        return int(max(0.0, t) / self.hop)


def speaker_tracks(tl: Timeline) -> tuple[dict[str, list[str]], list[str]]:
    """(speaker -> voice track ids, other track ids). Uses roles when assigned."""
    mv = mops.get_mv(tl)
    names = {m.id: m.name for m in mv.members}
    audio = [t for t in tl.tracks_of("audio") if not t.muted]
    has_roles = any(t.role in ("mic", "discord") for t in audio)
    voice: dict[str, list[str]] = {}
    other: list[str] = []
    for t in audio:
        if has_roles:
            if t.role == "mic":
                voice.setdefault(names.get(t.member_id, t.name), []).append(t.id)
            elif t.role == "discord" and not any(x.role == "mic" for x in audio):
                voice.setdefault(names.get(t.member_id, t.name), []).append(t.id)
            elif t.role in ("game", "other"):
                other.append(t.id)
        else:
            voice.setdefault("音声", []).append(t.id)
    return voice, other


def compute_audio(tl: Timeline, media_paths: dict[int, Path], cache_dir: Path | None,
                  ffmpeg: str | None = None, progress=None) -> Features:
    feats = Features(duration=tl.duration)
    voice, other = speaker_tracks(tl)

    def dec(path, stream, sr, start, dur):
        return cached_decode(cache_dir, path, stream, sr, start or None, dur, ffmpeg)

    total = sum(len(v) for v in voice.values()) + len(other)
    k = 0
    for sp, tids in voice.items():
        envs = [track_envelope(tl, tid, media_paths, dec, AUDIO_SR) for tid in tids]
        feats.voice[sp] = np.max(np.stack(envs), axis=0)
        k += len(tids)
        if progress:
            progress(k / max(1, total))
    if other:
        envs = [track_envelope(tl, tid, media_paths, dec, AUDIO_SR) for tid in other]
        feats.other_audio = np.max(np.stack(envs), axis=0)
    return feats


def decode_frames(path: Path, start: float, dur: float, fps: float = FRAME_FPS,
                  ffmpeg: str | None = None) -> np.ndarray:
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe:
        return np.zeros((0, FRAME_H, FRAME_W), np.uint8)
    cmd = [exe, "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(path),
           "-an", "-vf", f"fps={fps},scale={FRAME_W}:{FRAME_H},format=gray", "-f", "rawvideo", "-"]
    out = subprocess.run(cmd, capture_output=True, timeout=1800, creationflags=_CREATE_NO_WINDOW)
    data = np.frombuffer(out.stdout, np.uint8)
    n = len(data) // (FRAME_W * FRAME_H)
    return data[: n * FRAME_W * FRAME_H].reshape(n, FRAME_H, FRAME_W)


def compute_visual(tl: Timeline, media_paths: dict[int, Path], feats: Features,
                   ffmpeg: str | None = None, progress=None) -> Features:
    n = int(tl.duration * FRAME_FPS) + 1
    frames = np.zeros((n, FRAME_H, FRAME_W), np.uint8)
    segs = video_segments(tl, 0.0, tl.duration)
    for i, s in enumerate(segs):
        if s.media_id is None or s.media_id not in media_paths:
            continue
        f = decode_frames(media_paths[s.media_id], s.src_in, s.t1 - s.t0, FRAME_FPS, ffmpeg)
        a = int(round(s.t0 * FRAME_FPS))
        b = min(n, a + len(f))
        frames[a:b] = f[: b - a]
        if progress:
            progress((i + 1) / len(segs))
    feats.frames = frames
    diff = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2)) / 255.0
    feats.visual_change = np.concatenate([[0.0], diff]).astype(np.float32)
    return feats


def frame_at(feats: Features, t: float) -> np.ndarray | None:
    if feats.frames is None or len(feats.frames) == 0:
        return None
    i = int(round(t * feats.frame_fps))
    return feats.frames[max(0, min(len(feats.frames) - 1, i))]


def frame_similarity(a: np.ndarray | None, b: np.ndarray | None) -> float | None:
    """0..1 (1 = identical). Combines pixel difference and histogram overlap."""
    if a is None or b is None:
        return None
    pix = 1.0 - float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()) / 255.0
    ha = np.histogram(a, bins=16, range=(0, 255))[0].astype(np.float64)
    hb = np.histogram(b, bins=16, range=(0, 255))[0].astype(np.float64)
    hist = float(np.minimum(ha / ha.sum(), hb / hb.sum()).sum()) if ha.sum() and hb.sum() else 0.0
    return 0.5 * pix + 0.5 * hist


def scene_changes(feats: Features, threshold: float = 0.18) -> list[float]:
    if feats.visual_change is None:
        return []
    idx = np.where(feats.visual_change > threshold)[0]
    out, last = [], -10.0
    for i in idx:
        t = i / feats.frame_fps
        if t - last > 1.0:
            out.append(t)
            last = t
    return out


def activity_threshold(env: np.ndarray) -> float:
    """Adaptive speech threshold: noise floor + margin (robust to mic gain)."""
    if len(env) == 0:
        return 1e-3
    db = to_db(env)
    floor = np.percentile(db, 15)
    loud = np.percentile(db, 90)
    peak = np.percentile(db, 99.5)
    if peak - floor < 10.0:            # no dynamic range: continuous speech or only noise
        if floor > -30.0:
            return float(10 ** (ABS_FLOOR_DB / 20))      # loud throughout -> active
        return float(10 ** ((peak + 3.0) / 20))          # quiet throughout -> no speech
    thr_db = max(floor + max(6.0, 0.35 * (loud - floor)), ABS_FLOOR_DB)
    return float(10 ** (thr_db / 20))


def active_mask(env: np.ndarray, min_gap: float = 0.25, hop: float = HOP,
                min_speech: float = 0.12) -> np.ndarray:
    """Boolean speech mask: short gaps (breaths) closed, tiny blips (clicks, noise) removed."""
    m = env > activity_threshold(env)
    min_len = max(1, int(round(min_speech / hop)))
    i, n = 0, len(m)
    while i < n:                      # drop isolated blips first
        if m[i]:
            j = i
            while j < n and m[j]:
                j += 1
            if j - i < min_len:
                m[i:j] = False
            i = j
        else:
            i += 1
    gap = int(min_gap / hop)
    i = 0
    while i < n:
        if not m[i]:
            j = i
            while j < n and not m[j]:
                j += 1
            if 0 < i and j < n and j - i <= gap:
                m[i:j] = True
            i = j
        else:
            i += 1
    return m


def runs(mask: np.ndarray, hop: float = HOP) -> list[tuple[float, float]]:
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            out.append((i * hop, j * hop))
            i = j
        else:
            i += 1
    return out
