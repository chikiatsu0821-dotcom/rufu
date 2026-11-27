import hashlib

import pytest

from editai.core.paths import PathValidationError
from editai.video.probe import (ProbeError, format_duration, parse_ffprobe_json, parse_rate,
                                probe)
from tests.conftest import needs_ffmpeg


def test_parse_rate():
    assert parse_rate("30000/1001") == (29.97, "30000/1001")
    assert parse_rate("0/0") == (None, None)
    assert parse_rate(None) == (None, None)
    assert parse_rate("abc") == (None, None)


def test_format_duration():
    assert format_duration(None) == "-"
    assert format_duration(61.5) == "01:01.500"
    assert format_duration(3725.0) == "1:02:05.000"
    assert format_duration(59.9996) == "01:00.000"
    # negative values (sync offsets): was "-1:59:55.200" for -4.8 s
    assert format_duration(-4.8) == "-00:04.800"
    assert format_duration(-3725.0) == "-1:02:05.000"
    assert format_duration(-0.0001) == "00:00.000"


def test_parse_json_audio_with_cover_art(tmp_path):
    f = tmp_path / "song.mp3"
    f.write_bytes(b"x")
    data = {
        "format": {"duration": "10.5", "size": "1", "format_name": "mp3"},
        "streams": [
            {"index": 0, "codec_type": "audio", "codec_name": "mp3", "channels": 2,
             "sample_rate": "44100"},
            {"index": 1, "codec_type": "video", "codec_name": "mjpeg", "width": 500,
             "height": 500, "disposition": {"attached_pic": 1}},
        ],
    }
    info = parse_ffprobe_json(data, f)
    assert info.kind == "audio" and info.video is None
    assert info.audio_track_count == 1 and info.audio_streams[0].sample_rate == 44100


def test_parse_json_no_streams(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"x")
    with pytest.raises(ProbeError):
        parse_ffprobe_json({"format": {}, "streams": []}, f)


@needs_ffmpeg
def test_probe_multitrack_video(media_dir):
    src = media_dir / "player_a.mp4"
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    info = probe(src)
    assert info.kind == "video"
    assert info.resolution == "320x180"
    assert info.video.fps == 30.0 and info.video.codec == "h264"
    assert info.audio_track_count == 3
    assert [a.audio_index for a in info.audio_streams] == [0, 1, 2]
    assert [a.title for a in info.audio_streams] == ["Mic", "Discord", "Game"]
    assert info.audio_streams[0].sample_rate == 48000
    assert info.audio_streams[2].sample_rate == 44100
    assert all(a.channels == 2 and a.codec == "aac" for a in info.audio_streams)
    assert 1.9 < info.duration < 2.2
    # source must be untouched (read-only handling)
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before


@needs_ffmpeg
def test_probe_video_without_audio_and_wav(media_dir):
    v = probe(media_dir / "video_only.mkv")
    assert v.kind == "video" and v.audio_track_count == 0 and v.video.fps == 25.0
    a = probe(media_dir / "tone.wav")
    assert a.kind == "audio" and a.video is None
    assert a.audio_streams[0].channels == 1 and a.audio_streams[0].codec.startswith("pcm")


@needs_ffmpeg
def test_probe_errors(media_dir):
    with pytest.raises(PathValidationError):
        probe(media_dir / "notes.txt")
    with pytest.raises(ProbeError):
        probe(media_dir / "broken.mp4")


def test_probe_without_ffprobe(tmp_path, monkeypatch):
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x")
    monkeypatch.setattr("shutil.which", lambda _n: None)
    with pytest.raises(ProbeError, match="ffprobe"):
        probe(f)
