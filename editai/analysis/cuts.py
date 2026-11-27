"""Cut candidates with naturalness evaluation.

Principles (spec 6): never cut just because it is silent or long; keep natural
breathing room; protect mid-utterance, laughter pauses and reactions; check the
picture does not jump (position/orientation) and the audio seam is smooth.
Tempo and naturalness conflict -> naturalness wins (low naturalness lowers the
recommendation; candidates below a floor are shown as "not recommended").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

import numpy as np

from editai.analysis.features import (Features, active_mask, frame_at, frame_similarity, runs,
                                      scene_changes)
from editai.audio.extract import to_db
from editai.subtitles.model import Cue


@dataclass
class CutProfile:
    name: str
    min_silence: float        # shortest silence worth considering
    keep_before: float        # breathing room kept after the previous speech
    keep_after: float         # room kept before the next speech
    min_cut: float            # do not propose cuts shorter than this
    wait_min: float           # no-speech stretch considered as waiting / travel time


LONG_FORM = CutProfile("長尺", min_silence=1.6, keep_before=0.40, keep_after=0.30, min_cut=0.6,
                       wait_min=10.0)
SHORTS = CutProfile("Shorts", min_silence=0.7, keep_before=0.15, keep_after=0.12, min_cut=0.3,
                    wait_min=3.0)
PROFILES = {"long": LONG_FORM, "shorts": SHORTS}

FILLERS = re.compile(r"^(え[えー]*と?|あ[のー]+|えー+|あー+|うーん|んー+|まあ|その[ー]*)[、。…]*$")
REACTION_WORDS = re.compile(r"(笑|ｗ|w{2,}|草|ははは|あはは|ふふ|やば|ヤバ|まじ|マジ|えっ|うわ|わあ|ぎゃ|"
                            r"なんで|嘘|うそ|死んだ|きた|来た|すご|最高|やった|おい|ちょ)")


@dataclass
class CutCandidate:
    start: float
    end: float
    kind: str                 # silence | restatement | repetition | filler | waiting | travel
    reason: str
    base_score: float         # how much the cut helps the tempo (0..1)
    naturalness: float = 1.0
    warnings: list[str] = field(default_factory=list)
    context: str = ""

    @property
    def saving(self) -> float:
        return self.end - self.start

    @property
    def recommendation(self) -> float:
        return float(np.clip(self.base_score * (0.25 + 0.75 * self.naturalness), 0, 1))


# ----------------------------------------------------------------- events
def reaction_times(feats: Features, cues: list[Cue]) -> list[float]:
    """Moments of reaction / laughter: transcript words OR sudden voice bursts
    that also coincide with another clue (never loudness alone)."""
    out = [c.start for c in cues if REACTION_WORDS.search(c.text)]
    total = feats.voice_total()
    if len(total):
        db = to_db(total)
        k = int(3.0 / feats.hop)
        base = _rolling_median(db, k)
        spikes = np.where(db - base > 14)[0]
        multi = _multi_speaker_mask(feats)
        last = -10.0
        for i in spikes:
            t = i * feats.hop
            if t - last < 1.0:
                continue
            # a burst counts only with a second clue: several people at once, or a visual event
            vis = feats.visual_change is not None and \
                feats.visual_change[min(len(feats.visual_change) - 1, int(t * feats.frame_fps))] > 0.12
            if (multi is not None and multi[min(len(multi) - 1, i)]) or vis:
                out.append(t)
                last = t
    return sorted(out)


def _rolling_median(db: np.ndarray, k: int) -> np.ndarray:
    step = max(1, k // 4)
    idx = np.arange(0, len(db), step)
    meds = np.array([np.median(db[max(0, i - k):i + 1]) for i in idx])
    return np.interp(np.arange(len(db)), idx, meds)


def _multi_speaker_mask(feats: Features) -> np.ndarray | None:
    if len(feats.voice) < 2:
        return None
    masks = [active_mask(v) for v in feats.voice.values()]
    n = min(len(m) for m in masks)
    return np.sum(np.stack([m[:n] for m in masks]), axis=0) >= 2


# ------------------------------------------------------------- candidates
def speech_runs(feats: Features, cues: list[Cue]) -> list[tuple[float, float]]:
    """Speech intervals from audio activity, merged with subtitle cues."""
    spans = runs(active_mask(feats.voice_total()), feats.hop)
    spans += [(c.start, c.end) for c in cues]
    spans.sort()
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1] + 0.05:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def silence_candidates(feats: Features, cues: list[Cue], p: CutProfile) -> list[CutCandidate]:
    speech = speech_runs(feats, cues)
    out = []
    bounds = [(0.0, 0.0)] + speech + [(feats.duration, feats.duration)]
    for (_a0, prev_end), (next_start, _b1) in zip(bounds, bounds[1:]):
        gap = next_start - prev_end
        if gap < p.min_silence:
            continue
        s = prev_end + (p.keep_before if prev_end > 0 else 0.0)
        e = next_start - (p.keep_after if next_start < feats.duration else 0.0)
        if e - s < p.min_cut:
            continue
        long_wait = gap >= p.wait_min
        kind = "waiting" if long_wait else "silence"
        reason = (f"{gap:.1f}秒 誰も話していません" + ("（待ち時間・移動時間の可能性）" if long_wait else "")
                  + f"。前後に {p.keep_before:.2f}秒/{p.keep_after:.2f}秒 の間を残します")
        score = min(1.0, 0.35 + gap / 8.0)
        out.append(CutCandidate(s, e, kind, reason, score))
    return out


def transcript_candidates(cues: list[Cue], p: CutProfile) -> list[CutCandidate]:
    out = []
    cs = sorted(cues, key=lambda c: c.start)
    for i, c in enumerate(cs):
        txt = c.text.strip()
        if FILLERS.match(txt) and c.duration < 2.5:
            out.append(CutCandidate(c.start, c.end, "filler", f"つなぎ言葉「{txt}」だけの発言です", 0.45))
            continue
        nxt = next((d for d in cs[i + 1:] if d.speaker == c.speaker), None)
        if nxt and nxt.start - c.end < 3.0 and len(txt) >= 2:
            sim = SequenceMatcher(None, txt, nxt.text[:len(txt) + 4]).ratio()
            if (nxt.text.startswith(txt[: max(2, len(txt) // 2)]) and len(txt) < len(nxt.text)) or sim > 0.75:
                out.append(CutCandidate(c.start, nxt.start, "restatement",
                                        f"言い直しの可能性: 「{txt}」→「{nxt.text[:30]}」", 0.6))
                continue
        for d in cs[i + 1:]:
            if d.start - c.end > 30:
                break
            if d.speaker == c.speaker and len(txt) >= 8 and SequenceMatcher(None, txt, d.text).ratio() > 0.85:
                out.append(CutCandidate(d.start, d.end, "repetition",
                                        f"{d.start - c.start:.0f}秒前と同じ内容の繰り返し: 「{d.text[:30]}」", 0.35))
                break
    return out


# ------------------------------------------------------------ naturalness
def evaluate(c: CutCandidate, feats: Features, cues: list[Cue], reactions: list[float],
             scenes: list[float], p: CutProfile) -> CutCandidate:
    pen = 0.0
    w = c.warnings
    # 1. mid-utterance (cuts that are not themselves transcript-based)
    for q in cues:
        inside_start = q.start + 0.05 < c.start < q.end - 0.05
        inside_end = q.start + 0.05 < c.end < q.end - 0.05
        if (inside_start or inside_end) and c.kind not in ("restatement", "repetition", "filler"):
            pen += 0.6
            w.append(f"発言の途中で切れます（「{q.text[:20]}」）")
            break
    voice = feats.voice_total()
    if len(voice) and c.kind in ("silence", "waiting"):
        thr = np.percentile(voice, 60)
        for t, label in ((c.start, "開始"), (c.end, "終了")):
            i = feats.idx(t)
            if i < len(voice) and voice[i] > thr * 2 and voice[i] > 1e-3:
                pen += 0.3
                w.append(f"カット{label}位置で声が出ています")
                break
    # 2. laughter pause / reaction just after the cut
    for r in reactions:
        if c.end - 0.1 <= r <= c.end + 1.2:
            pen += 0.35
            w.append("直後にリアクション・笑いがあり、その「間」が失われる可能性があります")
            break
        if c.start <= r <= c.end:
            pen += 0.5
            w.append("リアクション・笑いを含む部分です")
            break
    # 3. visual continuity (position / orientation jump in game footage)
    sim = frame_similarity(frame_at(feats, c.start - 0.25), frame_at(feats, c.end + 0.25))
    near_scene = any(abs(s - c.start) < 0.6 or abs(s - c.end) < 0.6 for s in scenes)
    if sim is not None and not near_scene:
        if sim < 0.55:
            pen += 0.4
            w.append("カット前後で画面が大きく変わります（位置や向きが飛ぶ可能性）")
        elif sim < 0.7:
            pen += 0.15
            w.append("カット前後で画面が少し変わります")
    if feats.visual_change is not None and c.kind in ("waiting", "silence") and c.saving > 3:
        a, b = int(c.start * feats.frame_fps), int(c.end * feats.frame_fps)
        seg = feats.visual_change[a:b]
        if len(seg) and float(np.mean(seg)) > 0.08:
            c.kind = "travel" if c.kind == "waiting" else c.kind
            if c.saving > 8:
                w.append("画面が動き続けています（移動中）。突然別の場所へ飛んだように見えないか確認してください")
                pen += 0.15
    # 4. audio seam (game sound level jump)
    if feats.other_audio is not None and len(feats.other_audio):
        a = feats.other_audio[max(0, feats.idx(c.start) - 4):feats.idx(c.start) + 1]
        b = feats.other_audio[feats.idx(c.end):feats.idx(c.end) + 5]
        if len(a) and len(b):
            d = abs(float(to_db(np.array([a.mean()]))[0] - to_db(np.array([b.mean()]))[0]))
            if d > 12:
                pen += 0.2
                w.append(f"ゲーム音の大きさが急に変わります（約{d:.0f}dB）。短いクロスフェードを推奨")
    # 5. subtitles that would be broken
    broken = [q for q in cues if (q.start < c.start < q.end) or (q.start < c.end < q.end)]
    if broken and c.kind in ("silence", "waiting", "travel"):
        w.append("字幕の表示途中にかかります")
        pen += 0.1
    c.naturalness = float(np.clip(1.0 - pen, 0.0, 1.0))
    # context: surrounding conversation
    before = [q for q in cues if q.end <= c.start + 0.05][-1:]
    after = [q for q in cues if q.start >= c.end - 0.05][:1]
    c.context = " … ".join(
        [f"前: {q.speaker + '「' if q.speaker else '「'}{q.text[:30]}」" for q in before] +
        [f"後: {q.speaker + '「' if q.speaker else '「'}{q.text[:30]}」" for q in after])
    return c


def find_cuts(feats: Features, cues: list[Cue], profile: CutProfile = LONG_FORM,
              min_naturalness: float = 0.0) -> list[CutCandidate]:
    reactions = reaction_times(feats, cues)
    scenes = scene_changes(feats)
    cands = silence_candidates(feats, cues, profile) + transcript_candidates(cues, profile)
    cands = [evaluate(c, feats, cues, reactions, scenes, profile) for c in cands]
    # drop overlaps: keep the better recommendation
    cands.sort(key=lambda c: -c.recommendation)
    chosen: list[CutCandidate] = []
    for c in cands:
        if all(c.end <= o.start or c.start >= o.end for o in chosen):
            chosen.append(c)
    return sorted([c for c in chosen if c.naturalness >= min_naturalness], key=lambda c: c.start)
