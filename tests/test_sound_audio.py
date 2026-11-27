import subprocess

import numpy as np
import pytest

import editai.ai.apply as ap
from editai.ai.plan import Proposal, parse_plan
from editai.audio.checks import check_duplicates, check_quality, env_correlation
from editai.effects.model import get_effects
from editai.sounds.library import SoundLibrary, guess_category
from editai.sounds.place import place_sound, suggest_sounds
from editai.subtitles.model import Cue
from editai.timeline import ops
from editai.timeline.model import Timeline, Track
from editai.timeline.ops import EditError
from tests.conftest import needs_ffmpeg

HOP = 0.05


@pytest.fixture
def lib(tmp_path):
    d = tmp_path / "sounds"
    (d / "効果音").mkdir(parents=True)
    for n in ("びっくり.wav", "explosion_big.mp3", "fanfare_win.wav", "memo.txt"):
        (d / "効果音" / n).write_bytes(b"x")
    lb = SoundLibrary(tmp_path / "lib.sqlite")
    n = lb.add_folder(d, "se")
    assert n == 3                                   # .txt ignored
    yield lb
    lb.close()


def test_library_search_edit_duplicate_remove(lib, tmp_path):
    assert {s.category for s in lib.search()} == {"驚き", "爆発", "成功"}
    s = lib.search("explosion")[0]
    lib.update(s.id, tags=["ドカン", "マイクラ"], favorite=True, license="credit", credit="Free SE")
    s = lib.get(s.id)
    assert s.favorite and s.tags == ["ドカン", "マイクラ"] and s.license == "credit"
    assert lib.search(tag="ドカン")[0].id == s.id
    assert lib.search(favorite_only=True)[0].id == s.id
    copy = lib.duplicate(s.id)
    assert lib.get(copy).name.endswith("(コピー)")
    with pytest.raises(ValueError):
        lib.update(s.id, license="stolen")
    with pytest.raises(ValueError):
        lib.update(s.id, path="/etc/passwd")
    issues = lib.license_issues([s.id, lib.search("びっくり")[0].id])
    assert any("クレジット" in i for i in issues) and any("未確認" in i for i in issues)
    lib.remove([copy])
    assert lib.get(copy) is None and s.path.exists()       # file untouched
    lib.mark_used(s.id)
    assert lib.history()[0].id == s.id
    assert guess_category("horror_bgm_01", "bgm") == "ホラー"


def test_place_sound_lanes_and_bgm_duck():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 30.0, 1)
    a = place_sound(tl, 9, 2.0, at=5.0)
    b = place_sound(tl, 9, 2.0, at=6.0)              # overlaps -> second lane
    names = [t.name for t in tl.tracks]
    assert "効果音" in names and "効果音2" in names
    place_sound(tl, 8, 60.0, at=0.0, kind="bgm", trim_in=5, trim_out=40, fade_out=2)
    bgm = next(t for t in tl.tracks if t.name == "BGM")
    assert bgm.duck
    c = next(c for c in tl.clips if c.track_id == bgm.id)
    assert c.duration == 35 and c.fade_out == 2
    assert a != b
    with pytest.raises(EditError):
        place_sound(tl, 9, 2.0, at=1.0, trim_in=1.999, trim_out=2.0)


def test_suggest_sounds_only_registered(lib):
    cues = [Cue(start=3, end=4, text="うわっ！", speaker="A"), Cue(start=5, end=6, text="やった！成功", speaker="B"),
            Cue(start=20, end=21, text="今日はいい天気", speaker="A")]
    props = suggest_sounds(cues, [], lib, "fp")
    assert [p.action.sound for p in props] == ["びっくり"]   # 2nd within 4 s of the first
    assert all(p.action.sound in lib.names() for p in props)


def test_handlers_effect_and_sound():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 30.0, 1)
    plan = parse_plan({"actions": [{"type": "add_effect", "effect": "zoom_in", "start": 2, "end": 3},
                                   {"type": "add_sound", "sound": "ドン", "at": 4}]})
    old = ap.SOUND_RESOLVER
    ap.SOUND_RESOLVER = lambda name: (7, 1.5, "se", 0.9)
    try:
        ap.apply_proposals(tl, [Proposal(action=a) for a in plan.actions])
    finally:
        ap.SOUND_RESOLVER = old
    assert get_effects(tl)[0].type == "zoom_in" and get_effects(tl)[0].source == "ai"
    se = next(c for c in tl.clips if c.media_id == 7)
    assert se.start == 4 and se.label == "ドン"


def env(dur, spans, level=0.3, seed=0):
    rng = np.random.default_rng(seed)
    e = np.abs(rng.normal(0, 0.002, int(dur / HOP) + 1)).astype(np.float32)
    for a, b in spans:
        e[int(a / HOP):int(b / HOP)] = level * (0.6 + 0.4 * rng.random(int(b / HOP) - int(a / HOP)))
    return e


def mv_tracks():
    tl = Timeline()
    for name, role, member in (("A_マイク", "mic", "a"), ("B_マイク", "mic", "b"),
                               ("B_Discord", "discord", "b"), ("A_ゲーム音", "game", "a"),
                               ("B_ゲーム音", "game", "b")):
        tl.tracks.append(Track(kind="audio", name=name, role=role, member_id=member))
    return tl, {t.name: t.id for t in tl.tracks}


def test_duplicate_voice_and_game():
    tl, ids = mv_tracks()
    rng = np.random.default_rng(3)
    a_spans = [(s, s + rng.uniform(0.5, 2)) for s in np.arange(1, 58, 3.0)]
    b_spans = [(s, s + 1) for s in np.arange(2.5, 58, 4.0)]
    a = env(60, a_spans, seed=1)
    game = env(60, [(s, s + 0.3) for s in np.arange(0, 60, 0.9)], 0.2, seed=5)
    envs = {ids["A_マイク"]: a, ids["B_マイク"]: env(60, b_spans, seed=2),
            ids["B_Discord"]: np.roll(a, 3) * 0.6 + env(60, [], seed=9),   # A's voice, 150 ms late
            ids["A_ゲーム音"]: game, ids["B_ゲーム音"]: np.roll(game, 1) * 0.8}
    r = check_duplicates(tl, envs, "fp", {"a": "A", "b": "B"})
    assert any("Aさんの声" in i and "二重" in i for i in r.issues)
    mute = [p for p in r.proposals if p.action.type == "mute_track"]
    assert mute and mute[0].action.track == "B_Discord"
    assert any(p.action.type == "set_track_volume" and p.action.track == "B_ゲーム音" for p in r.proposals)
    corr, lag = env_correlation(a, np.roll(a, 3))
    assert corr > 0.9 and lag == pytest.approx(-0.15, abs=0.051)


def test_quality_level_difference_and_bgm():
    tl, ids = mv_tracks()
    tl.tracks.append(Track(kind="audio", name="BGM", role="other"))
    spans = [(s, s + 1.5) for s in np.arange(0, 58, 3.0)]
    envs = {ids["A_マイク"]: env(60, spans, 0.3, 1), ids["B_マイク"]: env(60, spans, 0.05, 2),
            tl.tracks[-1].id: env(60, [(0, 60)], 0.25, 3)}
    r = check_quality(tl, envs, "fp")
    assert any("B_マイク" in i and "小さい" in i for i in r.issues)
    assert any("BGM" in i and "邪魔" in i for i in r.issues)
    vol = next(p for p in r.proposals if p.action.type == "set_track_volume" and p.action.track == "BGM")
    assert vol.action.volume < 1.0


@needs_ffmpeg
def test_bgm_ducking_render(tmp_path):
    from editai.audio.extract import decode_audio, rms_envelope
    from editai.render.ffmpeg_render import RenderSettings, render_timeline
    voice = tmp_path / "voice.wav"
    music = tmp_path / "music.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anoisesrc=d=6:a=0.5:seed=1", "-af", "highpass=f=1500,highpass=f=1500,volume='between(t,2,4)':eval=frame", str(voice)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=6", "-af", "volume=0.5",
                    str(music)], check=True)
    tl = Timeline()
    ops.add_media(tl, 1, "audio", 6.0, 1)
    place_sound(tl, 2, 6.0, 0.0, kind="bgm", volume=1.0)
    out = render_timeline(tl, {1: voice, 2: music}, tmp_path / "duck.mp4",
                          RenderSettings(width=160, height=90, crf=40, preset="ultrafast"))
    x = decode_audio(out, 0, 8000)
    # music-only part vs. voice part: estimate music level with a narrow look at 220 Hz
    def tone_level(seg):
        spec = np.abs(np.fft.rfft(seg))
        f = np.fft.rfftfreq(len(seg), 1 / 8000)
        return spec[(f > 200) & (f < 240)].mean()
    before = tone_level(x[int(0.5 * 8000):int(1.5 * 8000)])
    during = tone_level(x[int(2.5 * 8000):int(3.5 * 8000)])
    assert during < before * 0.6       # music ducked while the voice is present
    assert len(rms_envelope(x, 8000)) > 0
