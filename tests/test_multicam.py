import subprocess

import numpy as np
import pytest

from editai.audio.extract import decode_audio, rms_envelope, trim_cache
from editai.audio.roles import guess_roles, missing_roles
from editai.multicam import ops as mops
from editai.multicam.model import Member, MultiView, TrackAssignment
from editai.multicam.sync import SR, PairResult, combine, gcc_phat, sync_pair
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError
from editai.video.probe import AudioStreamInfo
from tests.conftest import needs_ffmpeg

RNG = np.random.default_rng(7)


def bursts(seconds, seed):
    """Speech-like signal: random noise bursts with pauses."""
    rng = np.random.default_rng(seed)
    x = np.zeros(int(seconds * SR), dtype=np.float32)
    t = 0
    while t < len(x):
        n = int(rng.uniform(0.1, 0.8) * SR)
        if rng.random() < 0.6:
            x[t:t + n] = rng.normal(0, 0.3, len(x[t:t + n]))
        t += n + int(rng.uniform(0.05, 0.4) * SR)
    return x


def make_decoder(signals):
    def dec(member, stream, start, dur):
        x = signals[member][stream]
        a = int(max(0, start) * SR)
        return x[a:a + int(dur * SR)]
    return dec


# ------------------------------------------------------------------ roles
def test_guess_roles_from_titles_and_order():
    s = [AudioStreamInfo(index=1, audio_index=0, codec="aac", title="Mic/Aux"),
         AudioStreamInfo(index=2, audio_index=1, codec="aac", title="Discord"),
         AudioStreamInfo(index=3, audio_index=2, codec="aac", title="Desktop Audio")]
    g = guess_roles(s)
    assert [x.role for x in g] == ["mic", "discord", "game"]
    assert not any(x.needs_confirmation for x in g)
    nameless = [x.model_copy(update={"title": None}) for x in s]
    g2 = guess_roles(nameless)
    assert [x.role for x in g2] == ["mic", "discord", "game"]
    assert all(x.needs_confirmation for x in g2)          # order-only -> must confirm
    one = guess_roles(nameless[:1])
    assert one[0].role == "other" and one[0].needs_confirmation
    assert missing_roles(["mic"]) == ["discord", "game"]


# ------------------------------------------------------------------- sync
def test_gcc_phat_recovers_offset_both_directions():
    master = bursts(60, 1)
    sig = master[int(7.25 * SR):] + RNG.normal(0, 0.05, len(master) - int(7.25 * SR)).astype(np.float32)
    lag, z = gcc_phat(master, sig)
    assert lag == pytest.approx(7.25, abs=0.002) and z > 40
    lag2, _ = gcc_phat(sig, master)
    assert lag2 == pytest.approx(-7.25, abs=0.002)


def test_sync_pair_with_multiple_clues():
    a_voice, b_voice, game = bursts(400, 1), bursts(400, 2), bursts(400, 3)
    d = int(12.5 * SR)  # B started 12.5 s after A
    n = len(a_voice) - d
    signals = {
        0: {0: a_voice, 1: b_voice * 0.7, 2: game},                       # A: mic, discord(B), game
        1: {0: b_voice[d:], 1: a_voice[d:] * 0.7, 2: game[d:] * 0.5 +     # B: mic, discord(A), game
                                                     RNG.normal(0, .02, n).astype(np.float32)},
    }
    res = sync_pair(make_decoder(signals), [0, 1, 2], [0, 1, 2], window=60, ref_window=120)
    assert res.offset == pytest.approx(12.5, abs=0.003)
    assert res.confidence > 0.8 and not res.needs_confirmation
    assert "組の一致" in res.method
    agreeing = [p for p in res.pairs if abs(p.offset - 12.5) < 0.02]
    assert len(agreeing) >= 3   # A mic↔B discord, A discord↔B mic, game↔game


def test_sync_other_started_earlier():
    v = bursts(300, 4)
    d = int(20 * SR)
    signals = {0: {0: v[d:]}, 1: {0: v}}   # member1 started 20 s BEFORE reference
    res = sync_pair(make_decoder(signals), [0], [0], window=60, ref_window=120)
    assert res.offset == pytest.approx(-20.0, abs=0.003) and res.confidence > 0.6


def test_unrelated_recordings_have_low_confidence():
    signals = {0: {0: bursts(200, 5)}, 1: {0: bursts(200, 6)}}
    res = sync_pair(make_decoder(signals), [0], [0], window=60, ref_window=120)
    assert res.needs_confirmation and res.warnings


def test_drift_detection():
    v = bursts(700, 8)
    d = 5.0
    # member1 clock runs fast by 300 ppm -> ~1080 ms/hour drift
    t_other = np.arange(int(690 * SR)) / SR
    src_t = d + t_other * (1 + 3e-4)
    other = np.interp(src_t * SR, np.arange(len(v)), v).astype(np.float32)
    signals = {0: {0: v}, 1: {0: other}}
    res = sync_pair(make_decoder(signals), [0], [0], window=60, ref_window=120,
                    ref_duration=700, other_duration=690)
    assert res.offset == pytest.approx(5.0, abs=0.02)  # averaged over the window under drift
    assert res.drift_ms_per_hour == pytest.approx(1080, rel=0.25)
    assert any("ズレ" in w for w in res.warnings)


# ----------------------------------------------------------- with FFmpeg
@needs_ffmpeg
def test_end_to_end_sync_with_real_files(tmp_path):
    common = tmp_path / "common.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anoisesrc=d=60:c=pink:r=48000:a=0.3:seed=11", "-af",
                    "volume='if(lt(mod(t,1.3),0.7),1,0.05)':eval=frame", str(common)], check=True)
    files = []
    for name, start in (("a", 0.0), ("b", 3.4)):
        f = tmp_path / f"{name}.mkv"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", str(common),
                        "-f", "lavfi", "-i", f"anoisesrc=d=60:r=48000:a=0.05:seed={ord(name)}",
                        "-map", "0:a", "-map", "1:a", "-c:a", "flac", "-t", "50", str(f)], check=True)
        files.append(f)

    def dec(member, stream, start, dur):
        return decode_audio(files[member], stream, SR, start, dur)
    res = sync_pair(dec, [0, 1], [0, 1], window=30, ref_window=50)
    assert res.offset == pytest.approx(3.4, abs=0.01)
    assert res.confidence > 0.6
    x = decode_audio(files[0], 1, 8000, 1.0, 2.0)
    assert len(x) == 16000 and rms_envelope(x, 8000).size == 40


def test_trim_cache(tmp_path):
    for i in range(5):
        f = tmp_path / "audio" / f"{i}.npy"
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(b"x" * 1000)
    freed = trim_cache(tmp_path, 2500)
    assert freed == 3000 and len(list((tmp_path / "audio").iterdir())) == 2


# ------------------------------------------------------- multiview timeline
def make_mv():
    roles = ["mic", "discord", "game"]
    mv = MultiView(members=[
        Member(name="A", media_id=1, offset=0.0,
               tracks=[TrackAssignment(stream=i, role=r) for i, r in enumerate(roles)]),
        Member(name="B", media_id=2, offset=2.0,
               tracks=[TrackAssignment(stream=i, role=r) for i, r in enumerate(roles)]),
    ])
    mv.reference_id = mv.members[0].id
    return mv


def build():
    tl = Timeline()
    mv = make_mv()
    mops.build_multiview_timeline(tl, mv, {1: 20.0, 2: 15.0})
    return tl, mops.get_mv(tl)


def test_build_layout_and_twelve_tracks_scale():
    tl, mv = build()
    names = [t.name for t in tl.tracks]
    assert names[:3] == ["メイン映像", "A視点", "B視点"]
    assert "A_マイク" in names and "B_ゲーム音" in names
    assert len(tl.tracks_of("audio")) == 6
    b_clips = [c for c in tl.clips if c.media_id == 2]
    assert all(c.start == 2.0 for c in b_clips) and len({c.group_id for c in b_clips}) == 1
    # 4 players x 3 tracks = 12 audio tracks
    big = MultiView(members=[Member(name=n, media_id=i, tracks=[TrackAssignment(stream=s) for s in range(3)])
                             for i, n in enumerate("ABCD", start=1)])
    tl2 = Timeline()
    mops.build_multiview_timeline(tl2, big, {i: 10.0 for i in range(1, 5)})
    assert len(tl2.tracks_of("audio")) == 12


def test_switch_angle_and_merge():
    tl, mv = build()
    a, b = mv.members
    assert mops.angle_at(tl, 5.0) == a.id
    mops.switch_angle(tl, b.id, 5.0, 8.0)
    sw = mops.program_switches(tl)
    assert [(round(x, 2), round(y, 2), m) for x, y, m in sw] == [
        (0, 5, a.id), (5, 8, b.id), (8, 20, a.id)]
    pg = tl.clip_at(mops.program_track(tl).id, 6.0)
    assert pg.in_point == pytest.approx(3.0)          # B's local time = 5 - offset 2
    mops.switch_angle(tl, a.id, 5.0, 8.0)             # back -> merges into one clip
    assert len(mops.program_switches(tl)) == 1
    with pytest.raises(EditError, match="録画していません"):
        mops.switch_angle(tl, b.id, 0.0, 1.5)          # B not recording yet


def test_switch_at_until_next_cut():
    tl, mv = build()
    a, b = mv.members
    mops.switch_angle(tl, b.id, 10, 12)
    t0, t1 = mops.switch_at(tl, b.id, 4.0)
    assert (t0, t1) == (4.0, 10.0)


def test_ripple_cut_keeps_multiview_sync():
    tl, mv = build()
    a, b = mv.members
    mops.switch_angle(tl, b.id, 6.0, 9.0)
    ops.delete_range(tl, 3.0, 4.0)
    # after the cut, at t=6 (was 7) program shows B at B-local 5
    c = tl.clip_at(mops.program_track(tl).id, 6.0)
    assert c.media_id == 2 and c.source_time(6.0) == pytest.approx(5.0)
    for tr in tl.tracks:
        if tr.member_id == b.id:
            bc = tl.clip_at(tr.id, 6.0)
            assert bc.source_time(6.0) == pytest.approx(5.0)


def test_adjust_offset_and_update_member_are_undoable():
    from editai.timeline.session import EditSession
    tl, mv = build()
    s = EditSession(tl)
    b = mv.members[1]
    s.apply("同期調整", mops.adjust_member_offset, b.id, 0.5)
    assert mops.get_mv(s.timeline).member(b.id).offset == pytest.approx(2.5)
    assert all(c.start == pytest.approx(2.5) for c in s.timeline.clips
               if c.media_id == 2 and s.timeline.track(c.track_id).member_id == b.id)
    tracks = [TrackAssignment(stream=0, role="discord", confirmed=True),
              TrackAssignment(stream=1, role="mic", confirmed=True),
              TrackAssignment(stream=2, role="game", confirmed=True)]
    s.apply("割り当て", mops.update_member, b.id, tracks=tracks)
    names = [t.name for t in s.timeline.tracks if t.member_id == b.id and t.kind == "audio"]
    assert names[0] == "B_Discord"
    s.undo()
    s.undo()
    assert mops.get_mv(s.timeline).member(b.id).offset == pytest.approx(2.0)
    assert mops.get_mv(s.timeline).unconfirmed()


def test_weak_unrelated_peaks_do_not_count_as_conflict():
    # Real numbers from the Windows 4-player test (ref C vs A, offset -4.8 s): four pairs
    # agree with z in the thousands; unrelated pairs (mic vs game ...) still reach z 30-90.
    # Those used to force "low confidence" (55 %) although the result was exact.
    agree = [PairResult(0, 1, -4.8, 1343.6, 1.0), PairResult(1, 0, -4.8, 2125.4, 1.0),
             PairResult(1, 1, -4.8, 1113.4, 1.0), PairResult(2, 2, -4.8, 15959.6, 1.0)]
    noise = [PairResult(0, 2, -38.597, 66.2, 1.0), PairResult(2, 1, 95.221, 47.0, 1.0),
             PairResult(2, 0, 31.85, 39.0, 0.96), PairResult(0, 0, -45.394, 30.3, 0.65)]
    offset, conf, _ = combine(agree + noise)
    assert offset == pytest.approx(-4.8) and conf >= 0.99
    # a conflicting clue of comparable strength still means "ask the user"
    offset, conf, _ = combine(agree + [PairResult(0, 2, 3.0, 9000.0, 1.0)])
    assert conf < 0.6


def test_conflicting_strong_clues_lower_confidence():
    v, g = bursts(200, 11), bursts(200, 12)
    d = int(4 * SR)
    # voice says +4 s, but an identical "game" track says 0 s -> must ask the user
    signals = {0: {0: v, 1: g}, 1: {0: v[d:], 1: g}}
    res = sync_pair(make_decoder(signals), [0, 1], [0, 1], window=60, ref_window=120)
    assert res.needs_confirmation
