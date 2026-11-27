import numpy as np
import pytest

from editai.analysis.cuts import LONG_FORM, SHORTS, CutCandidate, evaluate, find_cuts, transcript_candidates
from editai.analysis.features import FRAME_H, FRAME_W, Features, active_mask, frame_similarity
from editai.analysis.highlights import find_highlights
from editai.analysis.tempo import analyse_tempo
from editai.subtitles.model import Cue

HOP = 0.05


def voice(dur, spans, level=0.3, noise=0.003, seed=0):
    rng = np.random.default_rng(seed)
    env = (np.abs(rng.normal(0, noise, int(dur / HOP) + 1))).astype(np.float32)
    for a, b in spans:
        env[int(a / HOP):int(b / HOP)] = level * (1 + 0.1 * rng.random(int(b / HOP) - int(a / HOP)))
    return env


def frames(dur, jump_at=None, fps=2.0):
    n = int(dur * fps) + 1
    rng = np.random.default_rng(1)
    base = rng.integers(0, 255, (FRAME_H, FRAME_W)).astype(np.uint8)
    other = rng.integers(0, 255, (FRAME_H, FRAME_W)).astype(np.uint8) // 3
    f = np.repeat(base[None], n, axis=0)
    if jump_at is not None:
        f[int(jump_at * fps):] = other
    change = np.concatenate([[0.0], np.abs(np.diff(f.astype(np.int16), axis=0)).mean(axis=(1, 2)) / 255])
    return f, change.astype(np.float32)


def feats_for(dur, spans, jump_at=None, speakers=None):
    f = Features(duration=dur)
    if speakers:
        for name, sp in speakers.items():
            f.voice[name] = voice(dur, sp, seed=hash(name) % 100)
    else:
        f.voice["A"] = voice(dur, spans)
    f.frames, f.visual_change = frames(dur, jump_at)
    return f


def test_active_mask_closes_breaths():
    env = voice(10, [(1, 2), (2.15, 3)])
    m = active_mask(env)
    assert m[int(2.1 / HOP)]          # 150 ms breath bridged
    assert not m[int(5 / HOP)]


def test_silence_cut_keeps_breathing_room():
    f = feats_for(20, [(0, 4), (10, 14)])
    cuts = find_cuts(f, [])
    c = next(c for c in cuts if c.start > 3)
    assert c.start == pytest.approx(4 + LONG_FORM.keep_before, abs=0.06)
    assert c.end == pytest.approx(10 - LONG_FORM.keep_after, abs=0.06)
    assert c.naturalness > 0.9 and c.warnings == []
    assert "誰も話していません" in c.reason


def test_short_pauses_are_not_cut():
    f = feats_for(20, [(0, 4), (5.0, 9), (9.8, 14)])     # 1.0 s and 0.8 s pauses: natural
    assert not [c for c in find_cuts(f, []) if 3 < c.start < 10]


def test_shorts_profile_is_tighter():
    f = feats_for(20, [(0, 4), (5.0, 9)])
    cuts = find_cuts(f, [], SHORTS)
    assert any(abs(c.start - (4 + SHORTS.keep_before)) < 0.06 for c in cuts)


def test_laughter_right_after_pause_is_protected():
    cues = [Cue(start=0, end=4, text="それでさ、どうなったと思う", speaker="A"),
            Cue(start=10.1, end=11.5, text="あはははは！", speaker="B")]
    f = feats_for(20, [(0, 4), (10.1, 11.5)])
    c = next(c for c in find_cuts(f, cues) if c.start > 3)
    assert c.naturalness < 0.8
    assert any("リアクション" in w for w in c.warnings)
    assert "前:" in c.context and "後:" in c.context


def test_visual_jump_is_flagged():
    f = feats_for(30, [(0, 4), (12, 16)], jump_at=8.0)
    c = next(c for c in find_cuts(f, []) if c.start > 3)
    assert any("位置や向き" in w for w in c.warnings)
    f2 = feats_for(30, [(0, 4), (12, 16)])
    c2 = next(c for c in find_cuts(f2, []) if c.start > 3)
    assert not any("位置や向き" in w for w in c2.warnings)


def test_mid_utterance_cut_is_penalised():
    cues = [Cue(start=1, end=5, text="今からダイヤを掘りに行きます", speaker="A")]
    f = feats_for(10, [(1, 5)])
    c = evaluate(CutCandidate(3.0, 7.0, "silence", "AI提案", 0.8), f, cues, [], [], LONG_FORM)
    assert c.naturalness <= 0.4 and any("発言の途中" in w for w in c.warnings)


def test_restatement_and_filler():
    cues = [Cue(start=0, end=1, text="ダイヤが", speaker="A"),
            Cue(start=1.5, end=3.5, text="ダイヤが見つかった！", speaker="A"),
            Cue(start=5, end=5.8, text="えーと", speaker="B")]
    kinds = {c.kind: c for c in transcript_candidates(cues, LONG_FORM)}
    assert kinds["restatement"].start == 0 and kinds["restatement"].end == 1.5
    assert "filler" in kinds


def test_frame_similarity():
    a = np.full((FRAME_H, FRAME_W), 100, np.uint8)
    assert frame_similarity(a, a) == pytest.approx(1.0)
    assert frame_similarity(a, 255 - a) < 0.5
    assert frame_similarity(None, a) is None


def test_highlight_needs_more_than_volume():
    dur = 60
    spans = [(i, i + 3) for i in range(0, 60, 5)]
    f = feats_for(dur, spans)
    f.voice["A"][int(20 / HOP):int(22 / HOP)] = 3.0          # loud burst only
    hs = find_highlights(f, [], min_score=0.0)
    loud_only = [h for h in hs if h.start <= 21 <= h.end]
    assert loud_only and all(h.score <= 0.3 for h in loud_only)
    assert any("音量のみ" in r for h in loud_only for r in h.reasons)

    cues = [Cue(start=40, end=41, text="うわあああ！やばい！", speaker="B"),
            Cue(start=40.5, end=42, text="あははは死んだ", speaker="A")]
    f2 = feats_for(dur, [], speakers={"A": spans + [(40, 42.5)], "B": [(40, 42)]})
    f2.voice["A"][int(40 / HOP):int(42 / HOP)] = 3.0
    hs2 = find_highlights(f2, cues)
    best = max(hs2, key=lambda h: h.score)
    assert best.start <= 40.5 <= best.end and best.score > 0.5
    assert set(best.players) >= {"A", "B"}
    assert any("リアクション" in r for r in best.reasons)


def test_tempo_report():
    f = feats_for(180, [(0, 30), (150, 180)])
    r = analyse_tempo(f, [])
    assert r.longest_quiet[1] - r.longest_quiet[0] == pytest.approx(120, abs=0.2)
    assert r.slow_parts and any("誰も話していない" in n for n in r.notes)
    rs = analyse_tempo(feats_for(70, [(5, 70)], jump_at=None), [], shorts=True)
    assert rs.hook_ok is False and any("冒頭" in n for n in rs.notes)
