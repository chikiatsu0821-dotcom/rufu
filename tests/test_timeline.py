import pytest

from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError
from editai.timeline.session import EditSession


def tl_with_video(duration=10.0, streams=3):
    tl = Timeline()
    clips = ops.add_media(tl, 1, "video", duration, streams)
    return tl, clips


def test_add_video_creates_linked_tracks():
    tl, clips = tl_with_video()
    assert [t.name for t in tl.tracks] == ["V1", "A1", "A2", "A3"]
    assert len(clips) == 4 and len({c.group_id for c in clips}) == 1
    assert [c.audio_stream for c in clips] == [None, 0, 1, 2]
    # second media is appended after the first
    more = ops.add_media(tl, 2, "video", 5.0, 1)
    assert more[0].start == pytest.approx(10.0)
    assert tl.duration == pytest.approx(15.0)


def test_add_rejects_overlap_and_bad_duration():
    tl, _ = tl_with_video()
    with pytest.raises(EditError):
        ops.add_media(tl, 2, "video", 5.0, 0, at=3.0)
    with pytest.raises(EditError):
        ops.add_media(tl, 2, "video", None, 0)
    with pytest.raises(EditError):
        ops.add_media(tl, 2, "audio", 5.0, 0)


def test_split_keeps_links_per_side():
    tl, _ = tl_with_video()
    n = ops.split_at(tl, 4.0)
    assert n == 4 and len(tl.clips) == 8
    left = [c for c in tl.clips if c.start == 0]
    right = [c for c in tl.clips if c.start == pytest.approx(4.0)]
    assert len({c.group_id for c in left}) == 1 and len({c.group_id for c in right}) == 1
    assert left[0].group_id != right[0].group_id
    assert all(c.in_point == pytest.approx(4.0) and c.out_point == 10 for c in right)
    with pytest.raises(EditError):
        ops.split_at(tl, 50.0)


def test_delete_range_ripple_keeps_sync():
    tl, _ = tl_with_video()
    removed = ops.delete_range(tl, 2.0, 5.0)
    assert removed == pytest.approx(3.0)
    assert tl.duration == pytest.approx(7.0)
    for tr in tl.tracks:
        segs = [(round(c.start, 3), round(c.in_point, 3), round(c.out_point, 3))
                for c in tl.clips_on(tr.id)]
        assert segs == [(0.0, 0.0, 2.0), (2.0, 5.0, 10.0)]


def test_delete_range_refuses_with_locked_track():
    tl, _ = tl_with_video()
    ops.set_track_props(tl, tl.tracks[1].id, locked=True)
    with pytest.raises(EditError, match="ロック"):
        ops.delete_range(tl, 1, 2)


def test_move_group_and_overlap():
    tl, clips = tl_with_video(5.0, 1)
    second = ops.add_media(tl, 2, "video", 5.0, 1)
    with pytest.raises(EditError):
        ops.move_clips(tl, [clips[0].id], 2.0)  # would overlap second
    ops.move_clips(tl, [second[0].id], 3.0)
    assert all(c.start == pytest.approx(8.0) for c in second)  # linked audio moved too

def test_move_clamps_or_rejects():
    tl, clips = tl_with_video(5.0, 0)
    ops.move_clips(tl, [clips[0].id], -3)
    assert clips[0].start == 0
    ops.move_clips(tl, [clips[0].id], 2)
    assert clips[0].start == 2


def test_move_to_other_track():
    tl, clips = tl_with_video(5.0, 1)
    ops.unlink(tl, [clips[0].id])
    a2 = ops.ensure_track(tl, "audio", 1)
    ops.move_clips(tl, [clips[1].id], 0, target_track_id=a2.id)
    assert clips[1].track_id == a2.id
    with pytest.raises(EditError):
        ops.move_clips(tl, [clips[1].id], 0, target_track_id=tl.tracks[0].id)  # audio->video


def test_trim_bounds():
    tl, clips = tl_with_video(10.0, 1)
    v = clips[0]
    ops.trim_clip(tl, v.id, "start", 2.0, 10.0)
    assert v.start == 2.0 and v.in_point == 2.0 and clips[1].in_point == 2.0
    ops.trim_clip(tl, v.id, "end", 50.0, 10.0)    # cannot extend past source
    assert v.out_point == pytest.approx(10.0)
    ops.trim_clip(tl, v.id, "end", 6.0, 10.0)
    assert v.end == pytest.approx(6.0) and clips[1].end == pytest.approx(6.0)
    ops.trim_clip(tl, v.id, "start", -5, 10.0)    # cannot go before source start
    assert v.in_point == pytest.approx(0.0) and v.start == pytest.approx(0.0)


def test_join_only_continuous():
    tl, clips = tl_with_video(10.0, 0)
    ops.split_at(tl, 4.0)
    a, b = sorted(tl.clips, key=lambda c: c.start)
    j = ops.join_clips(tl, a.id, b.id)
    assert len(tl.clips) == 1 and j.duration == pytest.approx(10.0)
    ops.add_media(tl, 2, "video", 3.0, 0)
    with pytest.raises(EditError):
        ops.join_clips(tl, tl.clips[0].id, tl.clips[1].id)


def test_props_validation():
    tl, clips = tl_with_video(2.0, 1)
    ops.set_clip_props(tl, [clips[1].id], volume=0.5, fade_in=0.5)
    assert clips[1].volume == 0.5
    with pytest.raises(EditError):
        ops.set_clip_props(tl, [clips[1].id], fade_in=1.5, fade_out=1.0)
    with pytest.raises(EditError):
        ops.set_clip_props(tl, [clips[1].id], start=5)
    with pytest.raises(Exception):
        ops.set_clip_props(tl, [clips[1].id], volume=-1)


def test_locked_track_blocks_edits():
    tl, clips = tl_with_video(5.0, 0)
    ops.set_track_props(tl, tl.tracks[0].id, locked=True)
    with pytest.raises(EditError):
        ops.delete_clips(tl, [clips[0].id])
    with pytest.raises(EditError):
        ops.move_clips(tl, [clips[0].id], 1)


def test_session_undo_redo_roundtrip():
    s = EditSession()
    s.apply("追加", ops.add_media, 1, "video", 10.0, 2)
    snap0 = s.timeline.model_dump_json()
    s.apply("分割", ops.split_at, 5.0)
    s.apply("範囲削除", ops.delete_range, 1.0, 2.0)
    snap2 = s.timeline.model_dump_json()
    assert s.undo() == "範囲削除"
    assert s.undo() == "分割"
    assert s.timeline.model_dump_json() == snap0
    assert s.redo() == "分割" and s.redo() == "範囲削除"
    assert s.timeline.model_dump_json() == snap2
    assert s.redo() is None
    assert [label for _, label in s.log][:3] == ["追加", "分割", "範囲削除"]


def test_session_failed_edit_leaves_no_trace():
    s = EditSession()
    s.apply("追加", ops.add_media, 1, "video", 10.0, 0)
    before = s.timeline.model_dump_json()
    with pytest.raises(EditError):
        s.apply("失敗", ops.split_at, 99.0)
    assert s.timeline.model_dump_json() == before and len(s.undo_stack) == 1


def test_session_noop_not_recorded_and_redo_cleared():
    s = EditSession()
    s.apply("追加", ops.add_media, 1, "video", 10.0, 0)
    c = s.timeline.clips[0].id
    s.apply("移動0", ops.move_clips, [c], 0.0)
    assert len(s.undo_stack) == 1
    s.undo()
    assert s.can_redo
    s.apply("追加2", ops.add_media, 2, "video", 1.0, 0)
    assert not s.can_redo


def test_session_state_roundtrip():
    s = EditSession()
    s.apply("追加", ops.add_media, 1, "video", 10.0, 1)
    s2 = EditSession.from_state(s.to_state())
    assert s2.timeline == s.timeline and s2.log == s.log
    assert EditSession.from_state(None).timeline.clips == []
