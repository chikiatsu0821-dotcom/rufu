from types import SimpleNamespace

import numpy as np
import pytest

from editai.subtitles import ops as sops
from editai.subtitles import transcribe as tr
from editai.subtitles.model import CaptionStyle, Cue, get_subs, transcript_for_ai
from editai.subtitles.speakers import HOP, assign_speakers, dedupe_bleed
from editai.subtitles.srt import fmt_time, parse_srt, read_srt, to_srt, write_srt
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError, remap_interval
from editai.timeline.session import EditSession
from tests.conftest import needs_ffmpeg


def tl_with_subs():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 30.0, 1)
    sops.set_cues(tl, [Cue(start=1, end=3, text="こんにちは、今日は家を建てます", speaker="A"),
                       Cue(start=5, end=7, text="クリーパー来た！", speaker="B"),
                       Cue(start=10, end=12, text="やばい", speaker="A")])
    return tl


def test_srt_roundtrip_and_tolerance(tmp_path):
    raw = ("﻿1\r\n00:00:01,000 --> 00:00:02,500\r\nA: こんにちは\r\n\r\n"
           "2\n00:00:03.2 --> 00:00:04,000\n<i>二行目</i>\n続き\n"
           "3\n00:00:05,000 --> 00:00:06,000\nB：やばい\n")
    cues = parse_srt(raw)
    assert [(c.speaker, c.text) for c in cues] == [("A", "こんにちは"), ("", "二行目\n続き"), ("B", "やばい")]
    assert cues[1].start == pytest.approx(3.2)
    out = to_srt(cues, include_speaker=True)
    assert "00:00:01,000 --> 00:00:02,500\nA: こんにちは" in out
    assert [c.text for c in parse_srt(out)] == [c.text for c in cues]
    assert fmt_time(3725.5) == "01:02:05,500"
    f = write_srt(tmp_path / "x.srt", cues)
    assert f.read_bytes().startswith(b"\xef\xbb\xbf") and b"\r\n" in f.read_bytes()
    (tmp_path / "sj.srt").write_bytes("1\n00:00:01,000 --> 00:00:02,000\n日本語\n".encode("cp932"))
    assert read_srt(tmp_path / "sj.srt")[0].text == "日本語"


def test_cue_ops_and_undo():
    s = EditSession(tl_with_subs())
    first = get_subs(s.timeline).cues[0].id
    s.apply("分割", sops.split_cue, first, 2.0)
    texts = [c.text for c in get_subs(s.timeline).cues]
    assert texts[:2] == ["こんにちは、", "今日は家を建てます"]
    ids = [c.id for c in get_subs(s.timeline).cues[:2]]
    s.apply("結合", sops.merge_cues, ids)
    assert get_subs(s.timeline).cues[0].text == "こんにちは、今日は家を建てます"
    n = s.apply("一括修正", sops.replace_text, "やばい", "ヤバい")
    assert n == 1
    with pytest.raises(EditError):
        s.apply("壊す", sops.update_cue, first, end=0.5)
    with pytest.raises(EditError):
        s.apply("正規表現", sops.replace_text, "(", "x", True)
    s.undo()
    s.undo()
    s.undo()
    assert len(get_subs(s.timeline).cues) == 3


def test_ripple_cut_moves_and_trims_subtitles():
    tl = tl_with_subs()
    ops.delete_range(tl, 4.0, 6.0)       # cuts into cue 2 (5-7) and shifts cue 3
    cues = get_subs(tl).cues
    assert [(round(c.start, 2), round(c.end, 2)) for c in cues] == [(1, 3), (4, 5), (8, 10)]
    ops.delete_range(tl, 3.9, 5.1)       # removes the rest of cue 2 entirely
    assert len(get_subs(tl).cues) == 2
    assert remap_interval(1, 2, 5, 6, True) == (1, 2)
    assert remap_interval(7, 8, 5, 6, True) == (6, 7)
    assert remap_interval(5.2, 5.8, 5, 6, True) is None
    assert remap_interval(4, 7, 5, 6, False) == (4, 7)   # no ripple: spans the gap
    assert remap_interval(4, 7, 5, 6, True) == (4, 6)


def test_styles_per_speaker():
    tl = tl_with_subs()
    sops.set_style(tl, CaptionStyle(color="#FF0000"), speaker="B")
    subs = get_subs(tl)
    b = next(c for c in subs.cues if c.speaker == "B")
    assert subs.style_for(b).color == "#FF0000"
    assert subs.style_for(subs.cues[0]).color == "#FFFFFF"
    assert transcript_for_ai(tl)[1]["speaker"] == "B"


def test_speaker_assignment_from_mic_energy():
    n = int(20 / HOP)
    a_env = np.zeros(n, np.float32)
    b_env = np.zeros(n, np.float32)
    a_env[int(1 / HOP):int(3 / HOP)] = 0.5
    b_env[int(1 / HOP):int(3 / HOP)] = 0.05       # bleed of A's voice into B's mic
    b_env[int(5 / HOP):int(7 / HOP)] = 0.4
    a_env[int(10 / HOP):int(12 / HOP)] = 0.3
    b_env[int(10 / HOP):int(12 / HOP)] = 0.28     # both loud -> unclear
    cues = [Cue(start=1, end=3, text="x"), Cue(start=5, end=7, text="y"), Cue(start=10, end=12, text="z")]
    res = assign_speakers(cues, {"A": (a_env, 0.0), "B": (b_env, 0.0)})
    assert [c.speaker for c in res] == ["A", "B", ""]
    assert res[2].speaker_confidence < 0.2


def test_dedupe_bleed():
    cues = [Cue(start=1, end=3, text="クリーパー来た", speaker="A", speaker_confidence=0.9),
            Cue(start=1.1, end=3.1, text="クリーパーきた", speaker="B", speaker_confidence=0.2),
            Cue(start=1.2, end=2.5, text="まじで", speaker="C", speaker_confidence=0.9)]
    out = dedupe_bleed(cues)
    assert [c.speaker for c in out] == ["A", "C"]


class FakeWhisper:
    def transcribe(self, audio, **kw):
        assert kw["vad_filter"] is True
        dur = len(audio) / tr.SR
        segs = [SimpleNamespace(start=0.5, end=1.5, text=" こんにちは "),
                SimpleNamespace(start=1.6, end=min(3.0, dur), text="クリーパー")]
        return iter(s for s in segs if s.start < dur), None


def test_model_names_come_from_library():
    names = tr.available_models()
    if tr.whisper_available():
        assert "large-v3" in names and "small" in names
    with pytest.raises(tr.TranscribeError):
        tr.load_model("not-a-real-model", False, None, False)


def test_no_silent_download(tmp_path):
    if not tr.whisper_available():
        pytest.skip("faster-whisper not installed")
    with pytest.raises(tr.TranscribeError, match="ダウンロード"):
        tr.load_model("tiny", False, tmp_path / "empty_cache", allow_download=False)


@needs_ffmpeg
def test_pipeline_maps_to_timeline(tmp_path, media_dir, monkeypatch):
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 3)
    ops.move_clips(tl, [tl.clips[0].id], 5.0)          # whole group starts at 5 s
    track = tl.tracks_of("audio")[0]
    jobs = tr.jobs_for_tracks(tl, [track.id], {1: media_dir / "player_a.mp4"}, {track.id: "Aさん"})
    monkeypatch.setattr(tr, "load_model", lambda *a, **k: (FakeWhisper(), False))
    seen = []
    cues, used_gpu = tr.run_jobs(jobs, "small", True, None, False, progress=seen.append)
    assert not used_gpu and seen[-1] == 1.0
    assert [(c.start, c.text, c.speaker) for c in cues] == [(5.5, "こんにちは", "Aさん"),
                                                            (6.6, "クリーパー", "Aさん")]


def test_ass_generation():
    from editai.subtitles.ass import to_ass
    tl = tl_with_subs()
    sops.set_style(tl, CaptionStyle(color="#FF8000", anchor="top", animation="fade"), speaker="B")
    text = to_ass(get_subs(tl), 1280, 720)
    assert "PlayResY: 720" in text and "Style: Default" in text
    assert "&H000080FF" in text                     # BGR order for #FF8000
    assert "{\\fad(200,200)}クリーパー来た！" in text
    assert "Dialogue: 0,0:00:01.00,0:00:03.00,Default,A" in text


@needs_ffmpeg
def test_render_with_burned_subtitles(tmp_path, media_dir):
    from editai.render.ffmpeg_render import RenderSettings, render_timeline
    from editai.video.probe import probe
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 1)
    sops.set_cues(tl, [Cue(start=0.2, end=1.5, text="テスト字幕")])
    out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / "s.mp4",
                          RenderSettings(width=320, height=180, crf=35, preset="ultrafast",
                                         burn_subtitles=True))
    assert probe(out).duration == pytest.approx(2.0, abs=0.1)
