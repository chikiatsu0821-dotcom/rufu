"""Mixed preview sound (D-022): what you hear in the editor's preview."""
import subprocess

import numpy as np
import pytest

from editai.render.preview_mix import audio_key, build_mix, solo_timeline
from editai.timeline import ops
from editai.timeline.model import Timeline
from tests.conftest import needs_ffmpeg


def make_tl() -> Timeline:
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 3)      # V1 + A1 (440 Hz) / A2 (660 Hz) / A3 (noise)
    return tl


def audio_tracks(tl):
    return [t for t in tl.tracks if t.kind == "audio"]


def test_key_follows_what_you_hear_only():
    tl = make_tl()
    paths = {1: "a.mp4"}
    k = audio_key(tl, paths)
    a1 = audio_tracks(tl)[0]
    video = next(t for t in tl.tracks if t.kind == "video")
    ops.set_track_props(tl, video.id, muted=True)             # hiding the picture: same sound
    assert audio_key(tl, paths) == k
    ops.set_track_props(tl, a1.id, volume=1.5)
    k2 = audio_key(tl, paths)
    assert k2 != k
    ops.set_track_props(tl, a1.id, muted=True)
    assert audio_key(tl, paths) != k2
    assert audio_key(tl, paths, a1.id) != audio_key(tl, paths)   # solo is a different sound
    assert audio_key(tl, paths, video.id) == audio_key(tl, paths)  # not an audio track: ignored
    ops.delete_range(tl, 0.5, 1.0)
    assert audio_key(tl, paths) != k2


def test_solo_hears_only_that_track_and_leaves_the_original_alone():
    tl = make_tl()
    a1, a2, a3 = audio_tracks(tl)
    ops.set_track_props(tl, a1.id, muted=True)
    part = solo_timeline(tl, a1.id)                    # solo wins over the track's own mute
    assert [t.muted for t in audio_tracks(part)] == [False, True, True]
    assert tl.track(a1.id).muted and not tl.track(a2.id).muted      # project untouched
    assert [t.muted for t in audio_tracks(solo_timeline(tl, None))] == [True, False, False]


def _spectrum(path, sr=8000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                        "-f", "s16le", "-"], capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768
    mag = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    return x, lambda f: mag[(freqs > f - 15) & (freqs < f + 15)].max()


@needs_ffmpeg
def test_mix_contains_all_tracks_and_solo_only_one(tmp_path, media_dir):
    tl = make_tl()
    paths = {1: media_dir / "player_a.mp4"}
    a1, a2, _a3 = audio_tracks(tl)
    full, peak = _spectrum(build_mix(tl, paths, tmp_path / "full.wav"))
    assert len(full) / 8000 == pytest.approx(2.0, abs=0.1)
    assert peak(440) > 0 and peak(660) > 0.3 * peak(440)            # both voices are in the mix

    solo, speak = _spectrum(build_mix(tl, paths, tmp_path / "solo.wav", solo_track_id=a2.id))
    assert speak(660) > 20 * speak(440)                            # only the 660 Hz track

    ops.set_track_props(tl, a1.id, volume=0.0)
    ops.set_track_props(tl, a2.id, volume=0.0)
    ops.set_track_props(tl, _a3.id, muted=True)
    quiet, _ = _spectrum(build_mix(tl, paths, tmp_path / "quiet.wav"))
    assert np.sqrt(np.mean(quiet ** 2)) < 1e-3                     # volume 0 / mute are honoured
