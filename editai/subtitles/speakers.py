"""Speaker identification using each member's own mic track.

Discord audio mixes everyone, so we do not rely on it: for each subtitle cue the
mic energies of all members are compared. A clear winner becomes the speaker;
an unclear result leaves the speaker empty with low confidence (user fixes it).
"""

from __future__ import annotations

from difflib import SequenceMatcher

import numpy as np

from editai.subtitles.model import Cue

HOP = 0.05   # seconds per envelope frame


def energy_in(env: np.ndarray, start: float, end: float, offset: float = 0.0) -> float:
    a = int(max(0.0, start - offset) / HOP)
    b = int(max(0.0, end - offset) / HOP)
    seg = env[a:max(a + 1, b)]
    return float(np.mean(seg ** 2)) if len(seg) else 0.0


def assign_speakers(cues: list[Cue], envelopes: dict[str, tuple[np.ndarray, float]],
                    dominance: float = 2.0) -> list[Cue]:
    """envelopes: speaker name -> (RMS envelope at HOP, timeline offset of envelope t=0)."""
    out = []
    for c in cues:
        scores = {name: energy_in(env, c.start, c.end, off) for name, (env, off) in envelopes.items()}
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        if not ranked or ranked[0][1] <= 1e-8:
            out.append(c.model_copy(update={"speaker_confidence": 0.0}))
            continue
        best, e1 = ranked[0]
        e2 = ranked[1][1] if len(ranked) > 1 else 0.0
        ratio = e1 / max(e2, 1e-12)
        conf = float(np.clip((ratio - 1.0) / (dominance * 2 - 1.0), 0.0, 1.0))
        out.append(c.model_copy(update={
            "speaker": best if ratio >= dominance else (c.speaker or ""),
            "speaker_confidence": conf}))
    return out


def dedupe_bleed(cues: list[Cue], min_overlap: float = 0.5, min_similarity: float = 0.6) -> list[Cue]:
    """When transcribing every member's mic, one voice can be picked up by two mics.
    Overlapping cues with similar text are merged into the one with higher confidence."""
    cues = sorted(cues, key=lambda c: c.start)
    drop: set[str] = set()
    for i, a in enumerate(cues):
        if a.id in drop:
            continue
        for b in cues[i + 1:]:
            if b.start >= a.end:
                break
            if b.id in drop or a.speaker == b.speaker:
                continue
            ov = min(a.end, b.end) - max(a.start, b.start)
            if ov < min_overlap * min(a.duration, b.duration):
                continue
            if SequenceMatcher(None, a.text, b.text).ratio() >= min_similarity:
                loser = b if (a.speaker_confidence or 0) >= (b.speaker_confidence or 0) else a
                drop.add(loser.id)
    return [c for c in cues if c.id not in drop]


def track_envelope(tl, track_id: str, media_paths: dict, decode, sr: int = 8000) -> np.ndarray:
    """RMS envelope (HOP) of one audio track laid out in TIMELINE time."""
    from editai.audio.extract import rms_envelope

    n = int(tl.duration / HOP) + 1
    env = np.zeros(n, np.float32)
    for c in tl.clips_on(track_id):
        if not c.enabled or c.media_id not in media_paths:
            continue
        x = decode(media_paths[c.media_id], c.audio_stream or 0, sr, c.in_point, c.duration)
        e = rms_envelope(x, sr, HOP) * c.volume
        a = int(c.start / HOP)
        b = min(n, a + len(e))
        env[a:b] = np.maximum(env[a:b], e[: b - a])
    return env
