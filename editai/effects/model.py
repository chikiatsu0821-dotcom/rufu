"""Visual effects as editable data on the timeline (meta), rendered by FFmpeg."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from editai.timeline import ops as tops
from editai.timeline.model import Timeline, new_id
from editai.timeline.ops import EditError

META_KEY = "effects"
EffectType = Literal["zoom_in", "zoom_out", "scale", "shake", "flash", "fade_in", "fade_out",
                     "freeze", "transition", "highlight_box"]
EFFECT_JA = {"zoom_in": "ズームイン", "zoom_out": "ズームアウト", "scale": "拡大", "shake": "画面揺れ",
             "flash": "フラッシュ", "fade_in": "フェードイン", "fade_out": "フェードアウト",
             "freeze": "画面停止", "transition": "トランジション（暗転）", "highlight_box": "強調枠"}


class Effect(BaseModel):
    id: str = Field(default_factory=new_id)
    type: EffectType
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    strength: float = Field(default=0.5, ge=0, le=1)      # general intensity
    speed: float = Field(default=1.0, ge=0.1, le=10)      # shake frequency / zoom easing speed
    zoom: float = Field(default=1.3, ge=1.0, le=4.0)      # max scale for zoom / scale
    amplitude: float = Field(default=12.0, ge=0, le=200)  # shake in pixels (1080p basis)
    opacity: float = Field(default=0.8, ge=0, le=1)
    cx: float = Field(default=0.5, ge=0, le=1)            # zoom centre / box position
    cy: float = Field(default=0.5, ge=0, le=1)
    w: float = Field(default=0.3, gt=0, le=1)             # box size (fraction of frame)
    h: float = Field(default=0.3, gt=0, le=1)
    color: str = "#F5D03D"
    source: str = "user"                                   # user | ai | analysis

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("演出の終了は開始より後にしてください。")
        return self

    @property
    def duration(self) -> float:
        return self.end - self.start


def get_effects(tl: Timeline) -> list[Effect]:
    return [Effect.model_validate(x) for x in tl.meta.get(META_KEY, [])]


def set_effects(tl: Timeline, effects: list[Effect]) -> None:
    tl.meta[META_KEY] = [e.model_dump(mode="json") for e in sorted(effects, key=lambda e: e.start)]


def add_effect(tl: Timeline, type: str, start: float, end: float, **params) -> str:
    if end > tl.duration + 1e-3:
        end = tl.duration
    try:
        e = Effect(type=type, start=start, end=end, **params)
    except ValueError as exc:
        raise EditError(str(exc)) from exc
    effs = get_effects(tl)
    effs.append(e)
    set_effects(tl, effs)
    return e.id


def update_effect(tl: Timeline, effect_id: str, **changes) -> None:
    effs = get_effects(tl)
    for i, e in enumerate(effs):
        if e.id == effect_id:
            data = e.model_dump()
            data.update(changes)
            try:
                effs[i] = Effect.model_validate(data)
            except ValueError as exc:
                raise EditError(str(exc)) from exc
            set_effects(tl, effs)
            return
    raise EditError("演出が見つかりません。")


def delete_effects(tl: Timeline, ids: list[str]) -> None:
    set_effects(tl, [e for e in get_effects(tl) if e.id not in set(ids)])


def overuse_warnings(effects: list[Effect], duration: float) -> list[str]:
    w = []
    if not effects or duration <= 0:
        return w
    minutes = max(duration / 60, 0.5)
    per_min = len(effects) / minutes
    if per_min > 6:
        w.append(f"演出が多すぎます（1分あたり約{per_min:.0f}個）。見づらくなる可能性があります。")
    shake = sum(e.duration for e in effects if e.type == "shake")
    if shake / duration > 0.05 or any(e.type == "shake" and e.duration > 2.5 for e in effects):
        w.append("画面揺れが長い・多いです。視聴者が酔う可能性があります。")
    flashes = [e for e in effects if e.type == "flash"]
    for a, b in zip(flashes, flashes[1:]):
        if b.start - a.start < 1.0:
            w.append("フラッシュが連続しています（光の点滅に注意）。")
            break
    s = sorted(effects, key=lambda e: e.start)
    for i, a in enumerate(s):
        for b in s[i + 1:]:
            if b.start >= a.end:
                break
            if a.type == b.type or {a.type, b.type} <= {"zoom_in", "zoom_out", "scale"}:
                w.append(f"{EFFECT_JA[a.type]}と{EFFECT_JA[b.type]}が重なっています（{a.start:.1f}秒付近）。")
                break
    return w


def _on_range_delete(tl: Timeline, t0: float, t1: float, ripple: bool) -> None:
    if META_KEY not in tl.meta:
        return
    out = []
    for e in get_effects(tl):
        r = tops.remap_interval(e.start, e.end, t0, t1, ripple)
        if r and r[1] - r[0] > 0.05:
            e.start, e.end = r
            out.append(e)
    set_effects(tl, out)


tops.RANGE_DELETE_HOOKS.append(_on_range_delete)
