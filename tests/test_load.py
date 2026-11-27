"""Load tests: long recordings and many edits must stay fast (no media needed)."""
import time

import numpy as np

from editai.analysis.cuts import find_cuts
from editai.analysis.features import Features
from editai.analysis.highlights import find_highlights
from editai.multicam import director as vd
from editai.multicam import ops as mops
from editai.multicam.model import Member, MultiView, TrackAssignment
from editai.subtitles.model import Cue
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.session import EditSession


def test_many_edits_and_undo_are_fast():
    s = EditSession()
    s.apply("追加", ops.add_media, 1, "video", 3 * 3600.0, 3)       # 3 h recording, 3 audio tracks
    t = time.perf_counter()
    for i in range(300):                                             # 300 cuts
        x = 3 * 3600.0 - 30 * (i + 1)
        s.apply("カット", ops.delete_range, x, x + 5)
    elapsed = time.perf_counter() - t
    assert len(s.timeline.clips) > 1000
    assert elapsed < 30, elapsed
    t = time.perf_counter()
    for _ in range(50):
        s.undo()
    assert time.perf_counter() - t < 10


def test_one_hour_analysis_four_players_is_fast():
    dur = 3600.0
    hop = 0.05
    n = int(dur / hop) + 1
    rng = np.random.default_rng(0)
    f = Features(duration=dur)
    for name in "ABCD":
        e = np.abs(rng.normal(0, 0.003, n)).astype(np.float32)
        t = 0
        while t < n:
            k = int(rng.uniform(0.5, 6) / hop)
            if rng.random() < 0.5:
                e[t:t + k] = 0.3
            t += k + int(rng.uniform(0.5, 4) / hop)
        f.voice[name] = e
    cues = [Cue(start=i * 7.0, end=i * 7.0 + 2, text="やばい" if i % 50 == 0 else "普通の会話", speaker="A")
            for i in range(500)]
    t = time.perf_counter()
    cuts = find_cuts(f, cues)
    hl = find_highlights(f, cues)
    names = {k: k for k in "ABCD"}
    sig = vd.build_signals(dur, f.voice, hop, cues, {}, {}, names)
    segs = vd.suggest_views(sig, names)
    elapsed = time.perf_counter() - t
    assert cuts and hl and segs
    assert elapsed < 60, elapsed


def test_multiview_twelve_tracks_long():
    tl = Timeline()
    mv = MultiView(members=[Member(name=n, media_id=i, tracks=[TrackAssignment(stream=s) for s in range(3)])
                            for i, n in enumerate("ABCD", start=1)])
    mops.build_multiview_timeline(tl, mv, {i: 7200.0 for i in range(1, 5)})
    mv = mops.get_mv(tl)
    t = time.perf_counter()
    for k in range(200):
        mops.switch_angle(tl, mv.members[k % 4].id, k * 30.0, k * 30.0 + 20)
    assert time.perf_counter() - t < 20
    assert len(tl.tracks_of("audio")) == 12
