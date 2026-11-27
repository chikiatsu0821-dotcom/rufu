"""Run the full analysis in a worker thread and turn results into proposals."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from editai.ai.plan import CutRange, Highlight as HighlightAction, Proposal
from editai.analysis.cuts import PROFILES, CutCandidate, find_cuts
from editai.analysis.features import compute_audio, compute_visual, scene_changes
from editai.analysis.highlights import Highlight, find_highlights
from editai.analysis.tempo import TempoReport, analyse_tempo
from editai.subtitles.model import get_subs
from editai.timeline.model import Timeline

KIND_JA = {"silence": "無音", "waiting": "待ち時間", "travel": "移動時間", "restatement": "言い直し",
           "repetition": "繰り返し", "filler": "つなぎ言葉"}


@dataclass
class AnalysisResult:
    basis: str
    mode: str
    cuts: list[CutCandidate]
    highlights: list[Highlight]
    tempo: TempoReport
    scenes: list[float]

    def summary_state(self) -> dict:
        return {
            "basis": self.basis, "mode": self.mode,
            "silences": [{"start": c.start, "end": c.end, "label": KIND_JA.get(c.kind, c.kind)}
                         for c in self.cuts],
            "highlights": [{"start": h.start, "end": h.end, "label": h.summary} for h in self.highlights],
            "events": [{"start": t, "end": t + 0.5, "label": "画面の変化"} for t in self.scenes[:200]],
            "tempo": {"speech_ratio": self.tempo.speech_ratio, "notes": self.tempo.notes,
                      "per_minute": self.tempo.per_minute},
        }


def run_analysis(tl: Timeline, media_paths: dict[int, Path], cache_dir: Path | None,
                 ffmpeg: str | None = None, mode: str = "long", visual: bool = True,
                 progress=None, cancel: threading.Event | None = None) -> AnalysisResult:
    def stage(a, b):
        return (lambda f: progress(a + (b - a) * f)) if progress else None

    feats = compute_audio(tl, media_paths, cache_dir, ffmpeg, stage(0.0, 0.6))
    if cancel is not None and cancel.is_set():
        raise RuntimeError("分析を中止しました。")
    if visual and tl.tracks_of("video"):
        compute_visual(tl, media_paths, feats, ffmpeg, stage(0.6, 0.95))
    cues = get_subs(tl).cues
    from editai.templates.apply import cut_profile_for
    profile = cut_profile_for(tl) or PROFILES.get(mode, PROFILES["long"])
    cuts = find_cuts(feats, cues, profile)
    highlights = find_highlights(feats, cues)
    tempo = analyse_tempo(feats, cues, shorts=(mode == "shorts"))
    if progress:
        progress(1.0)
    return AnalysisResult(tl.fingerprint(), mode, cuts, highlights, tempo, scene_changes(feats))


def to_proposals(res: AnalysisResult) -> list[Proposal]:
    out = []
    for c in res.cuts:
        reason = f"【{KIND_JA.get(c.kind, c.kind)}】{c.reason}"
        out.append(Proposal(source="analysis",
                            action=CutRange(start=c.start, end=c.end, reason=reason[:400],
                                            confidence=round(c.recommendation, 3)),
                            naturalness=round(c.naturalness, 3), warnings=c.warnings,
                            context=c.context, basis=res.basis))
    for h in res.highlights:
        reason = " / ".join(h.reasons)
        if h.players:
            reason += f"（{', '.join(h.players)}）"
        if h.suggested_view:
            reason += f" おすすめの視点: {h.suggested_view}"
        out.append(Proposal(source="analysis",
                            action=HighlightAction(start=h.start, end=h.end, title=h.summary[:120],
                                                   reason=reason[:400], confidence=round(h.score, 3)),
                            basis=res.basis))
    return out
