import numpy as np
import pytest

from editai.multicam import director as vd
from editai.multicam import ops as mops
from editai.multicam.model import Member, MultiView, TrackAssignment
from editai.subtitles.model import Cue
from editai.timeline.model import Timeline

HOP = 0.05


def env(dur, spans, level=0.3, seed=0):
    rng = np.random.default_rng(seed)
    e = np.abs(rng.normal(0, 0.003, int(dur / HOP) + 1)).astype(np.float32)
    for a, b, lv in spans:
        e[int(a / HOP):int(b / HOP)] = lv
    return e


def scenario():
    dur = 40
    names = {"a": "A", "b": "B", "c": "C"}
    voice = {"a": env(dur, [(0, 11, 0.3), (15, 19, 0.3)], seed=1),
             "b": env(dur, [(11.5, 13.5, 1.5)], seed=2),            # B bursts while A is talking? A ends 11
             "c": env(dur, [(30, 38, 0.3)], seed=3)}
    vis_c = np.zeros(int(dur * 2) + 1, np.float32)
    vis_c[int(22 * 2):int(25 * 2)] = 0.4                           # something happens on C's screen
    cues = [Cue(start=11.6, end=13.4, text="うわっ！クリーパー！", speaker="B")]
    sig = vd.build_signals(dur, voice, HOP, cues, {"c": vis_c}, {}, names)
    return dur, names, sig


def test_reaction_event_and_speaker_views():
    dur, names, sig = scenario()
    segs = vd.suggest_views(sig, names)
    at = {}
    for s in segs:
        for t in (5, 12.5, 23, 34):
            if s.start <= t < s.end:
                at[t] = (s.member_id, s.reason)
    assert at[5][0] == "a" and "話して" in at[5][1]
    assert at[12.5][0] == "b"
    assert at[23][0] == "c" and "出来事" in at[23][1]
    assert at[34][0] == "c"
    assert all(s.end - s.start >= vd.LONG_FORM.min_hold - 1e-6 for s in segs[1:-1])


def test_no_flicker_on_short_blips():
    dur = 30
    names = {"a": "A", "b": "B"}
    voice = {"a": env(dur, [(0, 30, 0.3)], seed=1),
             "b": env(dur, [(10, 10.4, 0.3), (14, 14.3, 0.3)], seed=2)}
    sig = vd.build_signals(dur, voice, HOP, [], {}, {}, names)
    segs = vd.suggest_views(sig, names)
    assert len(segs) == 1 and segs[0].member_id == "a"


def test_unavailable_member_never_chosen():
    dur = 20
    names = {"a": "A", "b": "B"}
    voice = {"a": env(dur, [(0, 4, 0.3)], seed=1), "b": env(dur, [(0, 20, 0.6)], seed=2)}
    avail = {"b": np.r_[np.zeros(int(10 / vd.STEP)), np.ones(int(10 / vd.STEP) + 1)].astype(bool)}
    sig = vd.build_signals(dur, voice, HOP, [], {}, avail, names)
    segs = vd.suggest_views(sig, names)
    for s in segs:
        if s.member_id == "b":
            assert s.start >= 10 - 1e-6


def test_check_switches():
    names = {"a": "A", "b": "B"}
    sw = []
    t = 0.0
    for i in range(30):
        sw.append((t, t + 1.0, "a" if i % 2 == 0 else "b"))
        t += 1.0
    issues = vd.check_switches(sw, names)
    msgs = " ".join(i.message for i in issues)
    assert "多すぎます" in msgs and "行ったり来たり" in msgs and "秒しかありません" in msgs
    calm = [(0, 20, "a"), (20, 45, "b"), (45, 70, "a")]
    assert vd.check_switches(calm, names) == []


def test_to_proposals_skips_current_view():
    tl = Timeline()
    mv = MultiView(members=[Member(name=n, media_id=i, tracks=[TrackAssignment(stream=0, role="mic")])
                            for i, n in enumerate(["A", "B"], start=1)])
    mops.build_multiview_timeline(tl, mv, {1: 30.0, 2: 30.0})
    mv = mops.get_mv(tl)
    a, b = mv.members
    segs = [vd.ViewSegment(0, 10, a.id, "A話す"), vd.ViewSegment(10, 15, b.id, "Bリアクション"),
            vd.ViewSegment(15, 30, a.id, "A話す")]
    props = vd.to_proposals(tl, segs)
    assert len(props) == 1 and props[0].action.member == "B"
    assert props[0].action.start == pytest.approx(10)
