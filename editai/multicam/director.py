"""View-switch suggestions for multi-player recordings (rule based, runs locally).

Scores every member at every step from:
  speaking   - their own mic is active (from their mic track, not Discord)
  reaction   - a burst on their mic while someone else is talking, or reaction words
  event      - a big visual change on THEIR screen (e.g. creeper, death, discovery)
and chooses a sequence with a switch penalty + minimum hold time (Viterbi), so the
view does not flicker. The speaker is not always chosen: a strong reaction from a
listener can win. Every switch carries a human-readable reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from editai.analysis.cuts import REACTION_WORDS, _rolling_median
from editai.analysis.features import FRAME_FPS, active_mask, decode_frames
from editai.audio.extract import to_db
from editai.multicam import ops as mops
from editai.subtitles.model import Cue
from editai.timeline.model import Timeline

STEP = 0.5


@dataclass
class SwitchProfile:
    min_hold: float = 3.0          # seconds a view should stay at least
    switch_cost: float = 1.6       # penalty for each change
    max_per_minute: float = 8.0    # warning threshold


LONG_FORM = SwitchProfile()
SHORTS = SwitchProfile(min_hold=1.5, switch_cost=1.0, max_per_minute=16.0)


@dataclass
class ViewSegment:
    start: float
    end: float
    member_id: str
    reason: str


@dataclass
class SwitchIssue:
    time: float
    message: str


@dataclass
class MemberSignals:
    speaking: np.ndarray
    reaction: np.ndarray
    event: np.ndarray
    available: np.ndarray            # member has footage at this step


def member_visual_change(tl: Timeline, member_id: str, media_paths: dict, ffmpeg=None) -> np.ndarray:
    """Visual change (0..1) of one member's own screen, in timeline time at FRAME_FPS."""
    n = int(tl.duration * FRAME_FPS) + 1
    frames = np.zeros((n, 36, 64), np.uint8)
    try:
        vt = mops.member_video_track(tl, member_id)
    except Exception:
        return np.zeros(n, np.float32)
    for c in tl.clips_on(vt.id):
        if c.media_id not in media_paths:
            continue
        f = decode_frames(media_paths[c.media_id], c.in_point, c.duration, FRAME_FPS, ffmpeg)
        a = int(round(c.start * FRAME_FPS))
        b = min(n, a + len(f))
        frames[a:b] = f[: b - a]
    diff = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2)) / 255.0
    return np.concatenate([[0.0], diff]).astype(np.float32)


def build_signals(duration: float, voice: dict[str, np.ndarray], hop: float, cues: list[Cue],
                  visual: dict[str, np.ndarray], available: dict[str, np.ndarray],
                  names: dict[str, str]) -> dict[str, MemberSignals]:
    """voice/visual/available keyed by member id; names: member id -> name (for cues)."""
    steps = int(duration / STEP) + 1
    masks = {m: active_mask(v) for m, v in voice.items()}

    def to_steps(arr: np.ndarray, rate_hop: float) -> np.ndarray:
        out = np.zeros(steps, np.float32)
        k = max(1, int(round(STEP / rate_hop)))
        for i in range(steps):
            seg = arr[i * k:(i + 1) * k]
            out[i] = float(seg.max()) if len(seg) else 0.0
        return out

    speaking = {m: to_steps(mask.astype(np.float32), hop) for m, mask in masks.items()}
    out: dict[str, MemberSignals] = {}
    by_name = {v: k for k, v in names.items()}
    for m in names:
        v = voice.get(m)
        burst = np.zeros(steps, np.float32)
        if v is not None and len(v):
            db = to_db(v)
            base = _rolling_median(db, int(5 / hop))
            excess = np.clip((db - base - 8) / 14, 0, 1) * masks[m][:len(db)]  # only real voice
            burst = to_steps(excess.astype(np.float32), hop)
        others = np.zeros(steps, np.float32)
        for o, s in speaking.items():
            if o != m:
                others = np.maximum(others, s)
        reaction = burst * (0.5 + 0.5 * others)        # bursts while others talk = reaction
        for c in cues:
            if REACTION_WORDS.search(c.text) and by_name.get(c.speaker) == m:
                a, b = int(c.start / STEP), int(c.end / STEP) + 1
                reaction[a:b] = np.maximum(reaction[a:b], 0.9)
        vis = visual.get(m)
        event = np.zeros(steps, np.float32)
        if vis is not None and len(vis):
            ev = np.clip((vis - 0.08) / 0.25, 0, 1)
            event = to_steps(ev.astype(np.float32), 1.0 / FRAME_FPS)
        avail = available.get(m)
        av = np.ones(steps, bool) if avail is None else to_steps(avail.astype(np.float32), STEP) > 0.5
        out[m] = MemberSignals(speaking.get(m, np.zeros(steps, np.float32)), reaction, event, av)
    return out


def suggest_views(signals: dict[str, MemberSignals], names: dict[str, str],
                  profile: SwitchProfile = LONG_FORM) -> list[ViewSegment]:
    members = list(signals)
    if not members:
        return []
    steps = len(next(iter(signals.values())).speaking)
    score = np.zeros((steps, len(members)), np.float32)
    for j, m in enumerate(members):
        s = signals[m]
        score[:, j] = 1.0 * s.speaking + 1.4 * s.reaction + 1.2 * s.event
        score[~s.available, j] = -50.0
    # Viterbi with switch cost
    cost = profile.switch_cost
    dp = score[0].copy()
    back = np.zeros((steps, len(members)), np.int32)
    for i in range(1, steps):
        stay = dp
        best_prev = int(np.argmax(dp))
        switch = dp[best_prev] - cost
        choose_switch = switch > stay
        back[i] = np.where(choose_switch, best_prev, np.arange(len(members)))
        dp = np.where(choose_switch, switch, stay) + score[i]
    path = [int(np.argmax(dp))]
    for i in range(steps - 1, 0, -1):
        path.append(int(back[i, path[-1]]))
    path.reverse()
    # enforce minimum hold: absorb short segments into the stronger neighbour
    segs: list[list] = []
    for i, j in enumerate(path):
        if segs and segs[-1][2] == j:
            segs[-1][1] = i + 1
        else:
            segs.append([i, i + 1, j])
    min_steps = int(profile.min_hold / STEP)

    def merge_equal(segs):
        merged = []
        for sgm in segs:
            if merged and merged[-1][2] == sgm[2]:
                merged[-1][1] = sgm[1]
            else:
                merged.append(sgm)
        return merged

    changed = True
    while changed and len(segs) > 1:
        changed = False
        for k, (a, b, j) in enumerate(segs):
            if b - a >= min_steps:
                continue
            sig_j = signals[members[j]]
            strong = float(max(sig_j.reaction[a:b].max(initial=0), sig_j.event[a:b].max(initial=0))) > 0.5
            if strong:
                # a real reaction / event: keep it and give it a natural minimum length
                need = min_steps - (b - a)
                right = segs[k + 1] if k + 1 < len(segs) else None
                left = segs[k - 1] if k > 0 else None
                take_r = min(need, (right[1] - right[0] - 1) if right else 0)
                take_r = max(0, take_r)
                if right and sig_j.available[b:b + take_r].all():
                    right[0] += take_r
                    segs[k][1] += take_r
                    need -= take_r
                if need > 0 and left and left[1] - left[0] - 1 >= need and sig_j.available[a - need:a].all():
                    left[1] -= need
                    segs[k][0] -= need
                    need = 0
                if need <= 0 or segs[k][1] - segs[k][0] >= min_steps:
                    continue
            left = segs[k - 1] if k > 0 else None
            right = segs[k + 1] if k + 1 < len(segs) else None
            target = None
            for nb in (left, right):
                if nb is not None and signals[members[nb[2]]].available[a:b].all():
                    if target is None or score[a:b, nb[2]].sum() > score[a:b, target[2]].sum():
                        target = nb
            if target is None:
                continue
            if target is left:
                left[1] = segs[k][1]
            else:
                right[0] = segs[k][0]
            segs.pop(k)
            segs = merge_equal(segs)
            changed = True
            break
    out = []
    for a, b, j in segs:
        m = members[j]
        s = signals[m]
        sp, re_, ev = s.speaking[a:b].mean(), s.reaction[a:b].max(initial=0), s.event[a:b].max(initial=0)
        nm = names.get(m, m)
        if ev >= max(re_, 0.5) and ev > 0.4:
            reason = f"{nm}さんの画面で大きな出来事があります"
        elif re_ > 0.5 and sp < 0.5:
            reason = f"{nm}さんのリアクションを見せると面白い場面です（話しているのは別の人）"
        elif re_ > 0.5:
            reason = f"{nm}さんが驚いています・盛り上がっています"
        elif sp > 0.3:
            reason = f"{nm}さんが話しています"
        else:
            reason = f"{nm}さんの視点を維持（状況が分かりやすい）"
        out.append(ViewSegment(a * STEP, b * STEP, m, reason))
    return out


def check_switches(switches: list[tuple[float, float, str | None]], names: dict[str, str],
                   profile: SwitchProfile = LONG_FORM, speaking: dict[str, np.ndarray] | None = None
                   ) -> list[SwitchIssue]:
    """Naturalness checks of an existing program (7-6)."""
    issues: list[SwitchIssue] = []
    if not switches:
        return issues
    total = switches[-1][1] - switches[0][0]
    n = sum(1 for a, b in zip(switches, switches[1:]) if a[2] != b[2])
    if total >= 30 and n / (total / 60) > profile.max_per_minute:
        issues.append(SwitchIssue(switches[0][0], f"視点の切り替えが多すぎます（1分あたり約{n / (total / 60):.0f}回）"))
    for k, (a, b, m) in enumerate(switches):
        if 0 < k < len(switches) - 1 and b - a < profile.min_hold * 0.6:
            issues.append(SwitchIssue(a, f"{names.get(m, '?')}さんの視点が{b - a:.1f}秒しかありません（意味のない切り替えの可能性）"))
        if k >= 2 and switches[k - 2][2] == m and switches[k - 1][2] != m and \
                (a - switches[k - 2][1]) < profile.min_hold:
            issues.append(SwitchIssue(switches[k - 1][0], "短い間に視点が行ったり来たりしています"))
        if speaking and k > 0 and m in speaking and switches[k - 1][2] in speaking:
            prev = switches[k - 1][2]
            i = int(a / STEP)
            sp_prev = speaking[prev]
            if 0 < i < len(sp_prev) - 1 and sp_prev[i - 1] > 0.5 and sp_prev[i + 1] > 0.5 \
                    and speaking[m][i] < 0.5:
                issues.append(SwitchIssue(a, f"{names.get(prev, '?')}さんの発言の途中で、話していない人の視点に切り替わります"))
    return issues


@dataclass
class ViewPlan:
    segments: list[ViewSegment] = field(default_factory=list)
    issues_now: list[SwitchIssue] = field(default_factory=list)


def run_view_analysis(tl: Timeline, media_paths: dict, cache_dir, ffmpeg=None,
                      profile: SwitchProfile = LONG_FORM, cues: list[Cue] | None = None,
                      progress=None, cancel=None) -> tuple[list[ViewSegment], list[SwitchIssue]]:
    from editai.audio.extract import cached_decode
    from editai.subtitles.model import get_subs
    from editai.subtitles.speakers import HOP, track_envelope

    mv = mops.get_mv(tl)
    names = {m.id: m.name for m in mv.members}
    cues = get_subs(tl).cues if cues is None else cues

    def dec(path, stream, sr, start, dur):
        return cached_decode(cache_dir, path, stream, sr, start or None, dur, ffmpeg)

    voice, visual, avail = {}, {}, {}
    steps = int(tl.duration / STEP) + 1
    for k, m in enumerate(mv.members):
        if cancel is not None and cancel.is_set():
            raise RuntimeError("分析を中止しました。")
        mic = [t for t in tl.tracks_of("audio") if t.member_id == m.id and t.role == "mic"]
        if mic:
            voice[m.id] = track_envelope(tl, mic[0].id, media_paths, dec, 4000)
        visual[m.id] = member_visual_change(tl, m.id, media_paths, ffmpeg)
        a = np.zeros(steps, bool)
        try:
            for c in tl.clips_on(mops.member_video_track(tl, m.id).id):
                a[int(c.start / STEP):int(c.end / STEP)] = True
        except Exception:
            pass
        avail[m.id] = a
        if progress:
            progress((k + 1) / max(1, len(mv.members)))
    sig = build_signals(tl.duration, voice, HOP, cues, visual, avail, names)
    segs = suggest_views(sig, names, profile)
    speaking = {m: s.speaking for m, s in sig.items()}
    issues = check_switches(mops.program_switches(tl), names, profile, speaking)
    return segs, issues


def to_proposals(tl: Timeline, segs: list[ViewSegment]):
    from editai.ai.plan import Proposal, SwitchView

    mv = mops.get_mv(tl)
    names = {m.id: m.name for m in mv.members}
    out = []
    for s in segs:
        mid = (s.start + s.end) / 2
        if mops.angle_at(tl, mid) == s.member_id:
            continue
        out.append(Proposal(source="multiview", basis=tl.fingerprint(),
                            action=SwitchView(member=names[s.member_id], start=s.start,
                                              end=min(s.end, tl.duration), reason=s.reason,
                                              confidence=0.6)))
    return out
