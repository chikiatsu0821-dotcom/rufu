import json

import pytest

from editai.capcut import project_reader as pr
from editai.capcut.export import ExportError, ExportOptions, export_package, stem_groups
from editai.multicam import ops as mops
from editai.multicam.model import Member, MultiView, TrackAssignment
from editai.render.ffmpeg_render import RenderSettings
from editai.sounds.place import place_sound
from editai.subtitles import ops as sops
from editai.subtitles.model import Cue
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.video.probe import probe
from tests.conftest import needs_ffmpeg

US = 1_000_000


def draft(tracks=None, materials=None, duration=0, version="5.9.0"):
    return {"duration": duration, "version": 360000, "new_version": "110.0.0",
            "last_modified_platform": {"app_version": version},
            "materials": materials or {}, "tracks": tracks or []}


def write(tmp_path, data, name="draft_content.json"):
    d = tmp_path / "proj"
    d.mkdir(exist_ok=True)
    (d / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return d


def seg(mid, start, dur, src=0):
    return {"material_id": mid, "target_timerange": {"start": int(start * US), "duration": int(dur * US)},
            "source_timerange": {"start": int(src * US), "duration": int(dur * US)}}


def test_empty_project(tmp_path):
    p = pr.read_project(write(tmp_path, draft()))
    assert p.segments == [] and p.tracks == {} and p.app_version == "5.9.0"
    assert not p.verified and any("未検証" in w for w in p.warnings)


def test_video_audio_text_font_animation_split_move_multitrack(tmp_path):
    mats = {"videos": [{"id": "v1", "path": str(tmp_path / "a.mp4")}],
            "audios": [{"id": "a1", "path": str(tmp_path / "bgm.mp3")},
                       {"id": "a2", "path": str(tmp_path / "se.wav")}],
            "texts": [{"id": "t1", "content": json.dumps({"text": "こんにちは"}), "font_name": "Noto Sans JP"}],
            "material_animations": [{"id": "an1"}]}
    tracks = [{"type": "video", "segments": [seg("v1", 0, 3, 0), seg("v1", 5, 4, 3)]},   # split + moved
              {"type": "audio", "segments": [seg("a1", 0, 9)]},
              {"type": "audio", "segments": [seg("a2", 2, 0.5)]},
              {"type": "text", "segments": [seg("t1", 1, 2)]}]
    p = pr.read_project(write(tmp_path, draft(tracks, mats, 9 * US)))
    assert p.duration == 9.0
    assert p.tracks == {"video": 1, "audio": 2, "text": 1}
    v = [s for s in p.segments if s.track_type == "video"]
    assert [(s.start, s.duration, s.source_start) for s in v] == [(0, 3, 0), (5, 4, 3)]
    assert next(s for s in p.segments if s.track_type == "text").material == "こんにちは"
    assert p.fonts == ["Noto Sans JP"] and p.animations == 1
    assert any("見つからない素材" in w for w in p.warnings)
    assert "クリップ数: 5" in p.summary()


def test_encrypted_or_missing(tmp_path):
    d = tmp_path / "enc"
    d.mkdir()
    (d / "draft_content.json").write_bytes(b"\x8a\x01\xff binary encrypted")
    with pytest.raises(pr.CapCutReadError, match="暗号化"):
        pr.read_project(d)
    with pytest.raises(pr.CapCutReadError):
        pr.read_project(tmp_path / "nothing")


def test_reader_never_writes_and_writing_disabled(tmp_path):
    d = write(tmp_path, draft())
    f = d / "draft_content.json"
    before = (f.read_bytes(), f.stat().st_mtime_ns)
    pr.read_project(d)
    assert (f.read_bytes(), f.stat().st_mtime_ns) == before
    assert pr.WRITE_ENABLED is False
    with pytest.raises(pr.CapCutReadError, match="無効"):
        pr.write_project(d, {})


def test_stem_groups():
    tl = Timeline()
    mv = MultiView(members=[Member(name=n, media_id=i, tracks=[
        TrackAssignment(stream=0, role="mic"), TrackAssignment(stream=1, role="discord"),
        TrackAssignment(stream=2, role="game")]) for i, n in enumerate("AB", start=1)])
    mops.build_multiview_timeline(tl, mv, {1: 10.0, 2: 10.0})
    place_sound(tl, 9, 1.0, 1.0)
    place_sound(tl, 8, 10.0, 0.0, kind="bgm")
    g = stem_groups(tl, "role")
    assert set(g) == {"声", "ゲーム音", "効果音", "BGM"} and len(g["声"]) == 4
    assert len(stem_groups(tl, "track")) == 8


@needs_ffmpeg
def test_export_package(tmp_path, media_dir):
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 3)
    ops.set_track_props(tl, tl.tracks[1].id, role="mic")
    ops.set_track_props(tl, tl.tracks[3].id, role="game")
    ops.delete_range(tl, 0.5, 0.8)
    sops.set_cues(tl, [Cue(start=0.1, end=1.0, text="やあ", speaker="A")])
    paths = {1: media_dir / "player_a.mp4"}
    out = tmp_path / "capcut_pkg"
    seen = []
    files = export_package(tl, paths, out, ExportOptions(settings=RenderSettings(
        width=320, height=180, crf=35, preset="ultrafast")), progress=seen.append)
    names = sorted(str(p.relative_to(out)).replace("\\", "/") for p in files)
    assert "01_video.mp4" in names and "02_video_noaudio.mp4" in names
    assert "subtitles.srt" in names and "markers.csv" in names and "README_CapCut.txt" in names
    stems = sorted((out / "audio").glob("*.wav"))
    assert len(stems) == 3
    for st in stems:      # every stem has exactly the edited length -> aligned at 0 s in CapCut
        assert probe(st).duration == pytest.approx(tl.duration, abs=0.03)
    assert probe(out / "02_video_noaudio.mp4").duration == pytest.approx(tl.duration, abs=0.1)
    assert "A: やあ" in (out / "subtitles_speaker.srt").read_text(encoding="utf-8-sig")
    assert "編集点" in (out / "markers.csv").read_text(encoding="utf-8-sig")
    assert seen[-1] == 1.0
    with pytest.raises(ExportError, match="空ではありません"):
        export_package(tl, paths, out, ExportOptions())
    with pytest.raises(ExportError, match="元素材"):
        export_package(tl, paths, media_dir, ExportOptions())
