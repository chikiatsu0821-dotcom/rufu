"""Interesting-moment (見どころ) detection.

A moment is scored from several independent clues; loudness alone can never make
a strong highlight (its contribution is capped and labelled "音量のみ").
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from editai.analysis.cuts import REACTION_WORDS, _rolling_median
from editai.analysis.features import Features, active_mask
from editai.audio.extract import to_db
from editai.subtitles.model import Cue

WINDOW = 8.0
STEP = 2.0


@dataclass
class Highlight:
    start: float
    end: float
    score: float
    summary: str
    reasons: list[str] = field(default_factory=list)
    players: list[str] = field(default_factory=list)
    suggested_view: str | None = None     # member whose view to show (reaction / event)


def find_highlights(feats: Features, cues: list[Cue], top: int = 10,
                    min_score: float = 0.35) -> list[Highlight]:
    dur = feats.duration
    if dur <= 0:
        return []
    total = feats.voice_total()
    db = to_db(total) if len(total) else np.zeros(0)
    base = _rolling_median(db, int(20 / feats.hop)) if len(db) else db
    masks = {sp: active_mask(v) for sp, v in feats.voice.items()}
    out: list[Highlight] = []
    t = 0.0
    while t < dur:
        a, b = t, min(dur, t + WINDOW)
        ia, ib = feats.idx(a), feats.idx(b)
        reasons, clues = [], 0
        loud = 0.0
        if len(db) > ia:
            excess = float(np.max(db[ia:ib] - base[ia:ib])) if ib > ia else 0.0
            loud = float(np.clip((excess - 6) / 18, 0, 1))
            if loud > 0.3:
                reasons.append(f"声が急に大きくなっています（+{excess:.0f}dB）")
        words = [c for c in cues if c.start < b and c.end > a and REACTION_WORDS.search(c.text)]
        word_s = min(1.0, 0.5 * len(words))
        if words:
            clues += 1
            reasons.append("リアクションの言葉: " + "、".join(f"「{c.text[:12]}」" for c in words[:3]))
        overlap = 0.0
        if len(masks) >= 2:
            stack = np.stack([m[ia:ib] for m in masks.values() if len(m) >= ib])
            if stack.size:
                overlap = float(np.mean(stack.sum(axis=0) >= 2))
                if overlap > 0.2:
                    clues += 1
                    reasons.append(f"複数人が同時に話しています（{overlap * 100:.0f}%）")
        density = 0.0
        in_win = [c for c in cues if c.start < b and c.end > a]
        if in_win:
            chars = sum(len(c.text) for c in in_win)
            density = min(1.0, chars / (WINDOW * 8))
            if density > 0.6:
                clues += 1
                reasons.append("会話が盛り上がっています（発言量が多い）")
        vis = 0.0
        if feats.visual_change is not None:
            va, vb = int(a * feats.frame_fps), int(b * feats.frame_fps)
            seg = feats.visual_change[va:vb]
            if len(seg):
                vis = float(np.clip((np.max(seg) - 0.1) / 0.3, 0, 1))
                if vis > 0.3:
                    clues += 1
                    reasons.append("画面で大きな変化がありました（ゲーム内の出来事の可能性）")
        if loud > 0.3:
            clues += 1
        score = 0.25 * loud + 0.3 * word_s + 0.2 * overlap + 0.1 * density + 0.15 * vis
        if clues <= 1:
            score = min(score, 0.3)     # one clue (e.g. volume only) is never a strong highlight
            if loud > 0.3 and not words and overlap <= 0.2:
                reasons.append("（音量のみの根拠のため参考程度）")
        if score >= min_score:
            energies = {sp: float(np.mean(v[ia:ib] ** 2)) for sp, v in feats.voice.items() if len(v) > ia}
            ranked = sorted(energies, key=energies.get, reverse=True)
            speaker = next((c.speaker for c in words if c.speaker), ranked[0] if ranked else None)
            # who was actually talking in the window (not "who was loudest")
            players = [p for p in ranked if p in masks and len(masks[p]) > ia
                       and float(np.mean(masks[p][ia:ib])) > 0.1][:4] or ranked[:1]
            # show a reacting listener when someone else is the main speaker
            view = speaker
            if words and len(ranked) >= 2 and words[0].speaker and words[0].speaker != ranked[0]:
                view = words[0].speaker
            summary = (words[0].text[:30] if words else (in_win[0].text[:30] if in_win else "盛り上がり"))
            out.append(Highlight(a, b, float(min(1.0, score)), summary, reasons, players, view))
        t += STEP
    # merge overlapping windows, keep best
    out.sort(key=lambda h: -h.score)
    chosen: list[Highlight] = []
    for h in out:
        if all(h.end <= o.start - 1 or h.start >= o.end + 1 for o in chosen):
            chosen.append(h)
        if len(chosen) >= top:
            break
    return sorted(chosen, key=lambda h: h.start)
