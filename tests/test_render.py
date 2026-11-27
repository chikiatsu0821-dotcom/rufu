import pytest

from editai.render.ffmpeg_render import (NEW_SCRIPT_OPTION, OLD_SCRIPT_OPTION, RenderError,
                                         RenderSettings, audio_pieces, build_chunk, chunk_ranges,
                                         filter_script_option, render_timeline, video_segments)
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.video.probe import probe
from tests.conftest import needs_ffmpeg


def make_tl():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 3)
    return tl


@pytest.mark.parametrize("major, expected", [
    (6, OLD_SCRIPT_OPTION), (7, NEW_SCRIPT_OPTION), (8, NEW_SCRIPT_OPTION),
    (9, NEW_SCRIPT_OPTION), (None, NEW_SCRIPT_OPTION),
])
def test_filter_script_option_by_ffmpeg_version(major, expected):
    # FFmpeg 8 removed -filter_complex_script; 6.x does not know -/filter_complex.
    assert filter_script_option(major) == expected


def test_build_chunk_uses_given_script_option(tmp_path):
    tl = make_tl()
    args = build_chunk(tl, {1: tmp_path / "a.mp4"}, 0, 2.0, RenderSettings(),
                       tmp_path / "o.mp4", tmp_path / "g.txt", OLD_SCRIPT_OPTION)
    assert OLD_SCRIPT_OPTION in args and NEW_SCRIPT_OPTION not in args
    args = build_chunk(tl, {1: tmp_path / "a.mp4"}, 0, 2.0, RenderSettings(),
                       tmp_path / "o.mp4", tmp_path / "g.txt")
    assert NEW_SCRIPT_OPTION in args and OLD_SCRIPT_OPTION not in args


def test_video_segments_merge_and_gaps():
    tl = make_tl()
    ops.split_at(tl, 1.0)
    segs = video_segments(tl, 0, 2.0)
    assert len(segs) == 1 and segs[0].media_id == 1           # continuous -> merged
    ops.delete_range(tl, 0.5, 1.0, ripple=False)              # gap -> black
    segs = video_segments(tl, 0, 2.0)
    assert [s.media_id for s in segs] == [1, None, 1]
    assert segs[2].src_in == pytest.approx(1.0)


def test_audio_pieces_respect_mute_and_range():
    tl = make_tl()
    ops.set_track_props(tl, tl.tracks[2].id, muted=True)
    pieces = audio_pieces(tl, 0.5, 1.5)
    assert sorted(p.stream for p in pieces) == [0, 2]
    assert all(p.dur == pytest.approx(1.0) and p.src_in == pytest.approx(0.5) for p in pieces)


def test_chunk_ranges_split_long_timelines():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 100.0, 1)
    for t in range(1, 100):
        ops.split_at(tl, float(t))
        # make segments non-continuous so they cannot merge
    for c in tl.clips:
        c.in_point += 0.0
    ops.delete_range(tl, 0, 0.5)  # shift everything; still many pieces
    ranges = chunk_ranges(tl, max_inputs=20)
    assert len(ranges) > 1
    assert ranges[0][0] == 0 and ranges[-1][1] == pytest.approx(tl.duration)
    for (a, b), (c, _d) in zip(ranges, ranges[1:]):
        assert b == c


def test_refuses_to_overwrite_source(tmp_path):
    tl = make_tl()
    src = tmp_path / "a.mp4"
    src.write_bytes(b"x")
    with pytest.raises(RenderError, match="元ファイル"):
        render_timeline(tl, {1: src}, src)


@needs_ffmpeg
def test_render_mixes_all_tracks(tmp_path, media_dir):
    tl = make_tl()
    ops.split_at(tl, 1.0)
    ops.delete_range(tl, 0.4, 0.8)        # a cut in the middle
    seen = []
    out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / "o.mp4",
                          RenderSettings(width=320, height=180, crf=35, preset="ultrafast"),
                          progress=seen.append)
    info = probe(out)
    assert info.resolution == "320x180"
    assert info.audio_track_count == 1                  # mixed down
    assert info.duration == pytest.approx(1.6, abs=0.1)
    assert seen and seen[-1] == 1.0


@needs_ffmpeg
@pytest.mark.parametrize("delayed_first", [True, False])
def test_delayed_audio_piece_is_not_dropped(tmp_path, media_dir, delayed_first):
    # Regression (D-021): with FFmpeg 9, a piece placed later in the chunk (adelay) was
    # dropped by amix, so the export ended early and the last sentence after a cut vanished.
    import subprocess

    import numpy as np
    tl = make_tl()
    ops.delete_range(tl, 0.5, 0.8)        # second piece starts 0.5 s into the chunk
    if delayed_first:
        tl.clips.reverse()                # input order seen in real multi-track projects
    out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / "a.wav",
                          RenderSettings(audio_only=True))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-ac", "1", "-ar", "8000",
                        "-f", "s16le", "-"], capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    assert len(x) / 8000 == pytest.approx(1.7, abs=0.03)
    tail = x[int(1.2 * 8000):int(1.6 * 8000)]       # inside the delayed piece
    assert np.sqrt(np.mean(tail ** 2)) > 0.05


@needs_ffmpeg
def test_render_in_chunks(tmp_path, media_dir):
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 1)
    for t in (0.4, 0.8, 1.2, 1.6):
        ops.split_at(tl, t)
    ops.delete_range(tl, 0.3, 0.4)
    ops.delete_range(tl, 0.6, 0.7)
    import editai.render.ffmpeg_render as r
    old = r.MAX_INPUTS_PER_CHUNK
    r.MAX_INPUTS_PER_CHUNK = 3
    try:
        assert len(chunk_ranges(tl, 3)) > 1
        out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / "c.mp4",
                              RenderSettings(width=160, height=90, crf=40, preset="ultrafast"))
    finally:
        r.MAX_INPUTS_PER_CHUNK = old
    assert probe(out).duration == pytest.approx(tl.duration, abs=0.12)
