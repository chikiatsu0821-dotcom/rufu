import json

import pytest

from editai.effects import model as fx
from editai.quality.check import apply_fix, check_subtitles, check_timeline, run_quality, QualityReport
from editai.subtitles import ops as sops
from editai.subtitles.model import CaptionStyle, Cue, get_subs
from editai.templates import apply as tapply
from editai.templates.store import EffectTemplate, TemplateStore
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.session import EditSession


@pytest.fixture
def store(tmp_path):
    s = TemplateStore(tmp_path / "t.sqlite")
    yield s
    s.close()


def test_presets_five_tiers_and_styles(store):
    tiers = {t["tier"] for t in store.list()}
    assert tiers == {"caption", "effect", "effect_set", "style"}
    names = [t["name"] for t in store.list("style")]
    assert set(names) == {"エンタメ実況", "シネマティック", "Shorts特化", "解説・ナチュラル"}
    shorts = store.get("style", "Shorts特化")
    assert shorts.cut_mode == "shorts" and shorts.target_length == 60
    store.save("material", "OP素材", {"files": ["C:/op.mp4"], "sounds": ["ジングル"]})
    assert store.get("material", "OP素材").sounds == ["ジングル"]


def test_versioning_duplicate_delete_restore(store, tmp_path):
    store.save("caption", "自作", CaptionStyle(font_size=50))
    store.save("caption", "自作", CaptionStyle(font_size=60))
    store.save("caption", "自作", CaptionStyle(font_size=60))      # unchanged -> no new version
    tid = next(t["id"] for t in store.list("caption") if t["name"] == "自作")
    assert [v["version"] for v in store.versions(tid)] == [2, 1]
    store.revert(tid, 1)
    assert store.get("caption", "自作").font_size == 50
    store.duplicate("caption", "自作", "自作2")
    with pytest.raises(ValueError):
        store.duplicate("caption", "自作", "自作2")
    store.delete("style", "シネマティック")
    assert store.get("style", "シネマティック") is None
    store.restore_presets()
    assert store.get("style", "シネマティック") is not None
    with pytest.raises(Exception):
        store.save("caption", "壊れ", {"font_size": 99999})
    with pytest.raises(ValueError):
        store.save("unknown", "x", {})
    f = store.export_json("caption", "自作", tmp_path / "cap.json")
    store.delete("caption", "自作")
    assert store.import_json(f) == ("caption", "自作")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"tier": "caption"}))
    with pytest.raises(ValueError):
        store.import_json(bad)


def test_apply_templates_undoable(store):
    tl = Timeline()
    ops.add_media(tl, 1, "video", 30.0, 1)
    s = EditSession(tl)
    st = store.get("style", "Shorts特化")
    s.apply("スタイル", tapply.apply_style, st, "Shorts特化", store.get("caption", st.caption_template))
    assert get_subs(s.timeline).default_style.anchor == "middle"
    prof = tapply.cut_profile_for(s.timeline)
    assert prof.keep_before == pytest.approx(0.15) and prof.name == "Shorts特化"
    assert tapply.switch_profile_for(s.timeline).min_hold == 1.5
    s.apply("演出セット", tapply.apply_effect_set, store.get("effect_set", "大きなリアクション"), 10.0)
    assert {e.type for e in fx.get_effects(s.timeline)} == {"zoom_in", "flash"}
    s.apply("演出", tapply.apply_effect, EffectTemplate(type="shake", length=0.5), 29.8)
    assert fx.get_effects(s.timeline)[-1].end == pytest.approx(30.0)
    s.undo(); s.undo(); s.undo()
    assert tapply.current_style(s.timeline) is None and fx.get_effects(s.timeline) == []


def tl_sub():
    tl = Timeline()
    ops.add_media(tl, 1, "video", 30.0, 1)
    return tl


def test_quality_subtitles_and_fixes():
    tl = tl_sub()
    sops.set_cues(tl, [Cue(start=1, end=1.3, text="これはとても長い字幕で読み切れない文章です"),
                       Cue(start=5, end=8, text="あ" * 60),
                       Cue(start=7, end=9, text="重なる字幕")])
    r = QualityReport()
    check_subtitles(tl, r, None, 0.05)
    msgs = [i.message for i in r.issues]
    assert any("表示時間が短く" in m for m in msgs)
    assert any("はみ出す" in m for m in msgs)
    assert any("重なって" in m for m in msgs)
    s = EditSession(tl)
    short = next(i for i in r.issues if "表示時間" in i.message)
    s.apply("修正", apply_fix, short.fix[1], short.fix[2])
    assert get_subs(s.timeline).cues[0].duration >= 1.5
    wide = next(i for i in r.issues if "はみ出す" in i.message)
    s.apply("修正", apply_fix, wide.fix[1], wide.fix[2])
    assert get_subs(s.timeline).default_style.font_size < 48
    with pytest.raises(Exception):
        apply_fix(tl, "os_system", {"cmd": "rm"})


def test_quality_subtitle_without_voice_suggests_shift():
    import numpy as np
    tl = tl_sub()
    sops.set_cues(tl, [Cue(start=5, end=6, text="ずれた字幕")])
    voice = np.zeros(int(30 / 0.05), np.float32)
    voice[int(5.8 / 0.05):int(7 / 0.05)] = 0.5
    r = QualityReport()
    check_subtitles(tl, r, voice, 0.05)
    i = next(i for i in r.issues if "ほとんど声がありません" in i.message)
    assert i.fix and i.fix[2]["delta"] == pytest.approx(0.8, abs=0.06)


def test_quality_timeline_checks():
    tl = tl_sub()
    ops.add_media(tl, 2, "video", 5.0, 1, at=35.0)            # 5 s black gap 30-35
    sops.set_cues(tl, [Cue(start=9, end=12, text="ここで話している途中")])
    ops.split_at(tl, 10.0)
    ops.delete_range(tl, 10.0, 11.0, ripple=True)              # cut inside the sentence
    from editai.sounds.place import place_sound
    place_sound(tl, 9, 1.0, 2.0, volume=2.0)
    for i in range(30):
        fx.add_effect(tl, "shake", i * 1.0, i * 1.0 + 3.0) if i == 0 else fx.add_effect(tl, "flash", i, i + 0.2)
    r = QualityReport()
    check_timeline(tl, r)
    text = " ".join(i.message for i in r.issues)
    assert "黒い画面" in text and "途中でカット" in text and "効果音が大きすぎる" in text
    assert "揺れ" in text and "多すぎ" in text


def test_run_quality_without_media():
    tl = tl_sub()
    r = run_quality(tl, with_audio=False)
    assert r.counts["error"] == 0
