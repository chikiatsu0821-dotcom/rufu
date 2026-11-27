"""Applying templates to a timeline (all undoable through EditSession)."""

from __future__ import annotations

from editai.effects.model import get_effects, set_effects
from editai.subtitles.model import CaptionStyle, get_subs, set_subs
from editai.templates.store import EditStyle, EffectSetTemplate, EffectTemplate
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError

STYLE_KEY = "style"


def apply_caption(tl: Timeline, style: CaptionStyle, speaker: str | None = None) -> None:
    subs = get_subs(tl)
    if speaker:
        subs.speaker_styles[speaker] = style
    else:
        subs.default_style = style
    set_subs(tl, subs)


def apply_effect(tl: Timeline, tpl: EffectTemplate, at: float) -> None:
    if at >= tl.duration:
        raise EditError("再生位置が動画の外です。")
    e = tpl.to_effect(at)
    e.end = min(e.end, tl.duration)
    set_effects(tl, get_effects(tl) + [e])


def apply_effect_set(tl: Timeline, tpl: EffectSetTemplate, at: float) -> None:
    effs = get_effects(tl)
    for item in tpl.items:
        t = at + item.offset
        if 0 <= t < tl.duration:
            e = item.effect.to_effect(t)
            e.end = min(e.end, tl.duration)
            effs.append(e)
    set_effects(tl, effs)


def apply_style(tl: Timeline, style: EditStyle, name: str, caption: CaptionStyle | None) -> None:
    """Remember the editing style (used by analysis / view suggestions) and set captions."""
    tl.meta[STYLE_KEY] = {"name": name, **style.model_dump(mode="json")}
    if caption is not None:
        apply_caption(tl, caption)


def current_style(tl: Timeline) -> EditStyle | None:
    data = tl.meta.get(STYLE_KEY)
    if not data:
        return None
    return EditStyle.model_validate({k: v for k, v in data.items() if k != "name"})


def cut_profile_for(tl: Timeline):
    """Cut profile derived from the project's editing style (or None for defaults)."""
    from editai.analysis.cuts import CutProfile, PROFILES

    st = current_style(tl)
    if st is None:
        return None
    base = PROFILES[st.cut_mode]
    return CutProfile(name=tl.meta[STYLE_KEY].get("name", base.name), min_silence=st.min_silence,
                      keep_before=st.keep_before, keep_after=st.keep_after, min_cut=base.min_cut,
                      wait_min=base.wait_min)


def switch_profile_for(tl: Timeline):
    from editai.multicam.director import SwitchProfile

    st = current_style(tl)
    if st is None:
        return None
    return SwitchProfile(min_hold=st.switch_min_hold, switch_cost=st.switch_cost,
                         max_per_minute=60.0 / max(st.switch_min_hold, 0.5) * 0.5)
