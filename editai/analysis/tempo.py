"""Tempo report: where viewers may get bored, and how a cut plan changes pacing."""

from __future__ import annotations

from dataclasses import dataclass, field

from editai.analysis.cuts import CutCandidate, speech_runs
from editai.analysis.features import Features
from editai.subtitles.model import Cue


@dataclass
class TempoReport:
    duration: float
    speech_ratio: float
    longest_quiet: tuple[float, float] | None
    per_minute: list[float] = field(default_factory=list)    # speech ratio per minute
    slow_parts: list[tuple[float, float]] = field(default_factory=list)
    hook_ok: bool | None = None          # shorts: something happens in the first 3 s
    notes: list[str] = field(default_factory=list)

    def after_cuts(self, cuts: list[CutCandidate]) -> float:
        return self.duration - sum(c.saving for c in cuts)


def analyse_tempo(feats: Features, cues: list[Cue], shorts: bool = False) -> TempoReport:
    dur = feats.duration
    speech = speech_runs(feats, cues)
    talk = sum(b - a for a, b in speech)
    gaps = [(a1, b0) for (_a0, a1), (b0, _b1) in zip([(0, 0)] + speech, speech + [(dur, dur)])]
    longest = max(gaps, key=lambda g: g[1] - g[0], default=None)
    per_min, slow = [], []
    m = 0.0
    while m < dur:
        e = min(dur, m + 60)
        s = sum(max(0.0, min(b, e) - max(a, m)) for a, b in speech) / max(1e-6, e - m)
        per_min.append(round(s, 2))
        if s < 0.25 and e - m > 20:
            slow.append((m, e))
        m += 60
    r = TempoReport(dur, talk / dur if dur else 0.0, longest, per_min, slow)
    if shorts:
        r.hook_ok = any(a < 3.0 for a, _b in speech) or (
            feats.visual_change is not None and float(feats.visual_change[: int(3 * feats.frame_fps)].max(initial=0)) > 0.12)
        if not r.hook_ok:
            r.notes.append("冒頭3秒で何も起きていません。Shortsでは冒頭の引きが重要です。")
        if dur > 60:
            r.notes.append(f"Shortsとしては長めです（{dur:.0f}秒）。")
    if slow:
        r.notes.append(f"会話が少ない時間帯が {len(slow)} か所あります（視聴者が離脱しやすい部分）。")
    if longest and longest[1] - longest[0] > 15:
        r.notes.append(f"最長 {longest[1] - longest[0]:.0f} 秒 誰も話していない部分があります。"
                       "ゲーム画面の見どころがなければ短縮を検討してください。")
    return r
