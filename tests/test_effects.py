import pytest

from editai.effects import model as fx
from editai.effects.render import effect_filters
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError
from editai.timeline.session import EditSession
from tests.conftest import needs_ffmpeg


def tl20():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 20.0, 1)
    return tl


def test_add_update_delete_and_undo():
    s = EditSession(tl20())
    eid = s.apply("ズーム", fx.add_effect, "zoom_in", 2.0, 3.0, zoom=1.5)
    s.apply("変更", fx.update_effect, eid, strength=0.9)
    assert fx.get_effects(s.timeline)[0].strength == 0.9
    with pytest.raises(EditError):
        s.apply("壊す", fx.update_effect, eid, end=1.0)
    with pytest.raises(EditError):
        s.apply("壊す", fx.add_effect, "zoom_in", 2.0, 3.0, zoom=99)
    s.apply("削除", fx.delete_effects, [eid])
    assert fx.get_effects(s.timeline) == []
    s.undo()
    assert len(fx.get_effects(s.timeline)) == 1


def test_effects_follow_ripple_cuts():
    tl = tl20()
    fx.add_effect(tl, "flash", 10.0, 10.5)
    fx.add_effect(tl, "shake", 4.0, 5.0)
    ops.delete_range(tl, 3.0, 6.0)
    effs = fx.get_effects(tl)
    assert len(effs) == 1 and effs[0].start == pytest.approx(7.0)


def test_overuse_warnings():
    effs = [fx.Effect(type="flash", start=i * 0.5, end=i * 0.5 + 0.2) for i in range(20)]
    effs.append(fx.Effect(type="shake", start=1, end=5))
    effs.append(fx.Effect(type="zoom_in", start=2, end=4))
    effs.append(fx.Effect(type="scale", start=3, end=6))
    w = " ".join(fx.overuse_warnings(effs, 60))
    assert "多すぎ" in w and "揺れ" in w and "点滅" in w and "重なって" in w
    assert fx.overuse_warnings([fx.Effect(type="zoom_in", start=1, end=2)], 60) == []


def test_filters_are_local_to_chunk():
    effs = [fx.Effect(type="flash", start=12, end=13)]
    assert effect_filters(effs, 0, 10, 320, 180, 30) == []
    f = effect_filters(effs, 10, 20, 320, 180, 30)
    assert "between(t,2,3)" in f[0]


@needs_ffmpeg
@pytest.mark.parametrize("etype", list(fx.EFFECT_JA))
def test_every_effect_renders(tmp_path, media_dir, etype):
    from editai.render.ffmpeg_render import RenderSettings, render_timeline
    from editai.video.probe import probe
    tl = Timeline()
    ops.add_media(tl, 1, "video", 2.0, 1)
    fx.add_effect(tl, etype, 0.5, 1.5, zoom=1.5, strength=0.8)
    out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / f"{etype}.mp4",
                          RenderSettings(width=320, height=180, crf=35, preset="ultrafast"))
    info = probe(out)
    assert info.resolution == "320x180"
    assert info.duration == pytest.approx(2.0, abs=0.12)


@needs_ffmpeg
@pytest.mark.parametrize("etype", ["zoom_in", "shake", "flash", "transition", "highlight_box", "fade_out"])
def test_effect_changes_picture_only_in_range(tmp_path, media_dir, etype):
    import numpy as np

    from editai.analysis.features import decode_frames
    from editai.render.ffmpeg_render import RenderSettings, render_timeline
    rs = RenderSettings(width=320, height=180, crf=18, preset="ultrafast")
    base = Timeline()
    ops.add_media(base, 1, "video", 2.0, 0)
    ref = render_timeline(base, {1: media_dir / "player_a.mp4"}, tmp_path / "ref.mp4", rs)
    tl = base.model_copy(deep=True)
    fx.add_effect(tl, etype, 0.8, 1.6, zoom=1.6, strength=1.0, amplitude=40)
    out = render_timeline(tl, {1: media_dir / "player_a.mp4"}, tmp_path / "fx.mp4", rs)
    fa = decode_frames(ref, 0, 2.0, fps=10).astype(np.int16)
    fb = decode_frames(out, 0, 2.0, fps=10).astype(np.int16)
    n = min(len(fa), len(fb))
    d = np.abs(fa[:n] - fb[:n])
    # thin outlines change few pixels: count clearly changed pixels instead of the mean
    changed = (d > 40).mean(axis=(1, 2)) if etype == "highlight_box" else d.mean(axis=(1, 2)) / 100
    visible = 0.004 if etype == "highlight_box" else 0.02   # thin outline at 64x36 sampling
    assert changed[2:6].max() < 0.002 if etype == "highlight_box" else changed[2:6].max() < 0.01
    assert changed[11:15].max() > visible            # 1.1-1.5 s: effect visible
