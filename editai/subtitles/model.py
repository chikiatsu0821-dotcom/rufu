"""Editable subtitle data (stored in Timeline.meta so it undoes with edits)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from editai.timeline import ops as tops
from editai.timeline.model import Timeline, new_id

META_KEY = "subtitles"
Animation = Literal["none", "fade", "pop", "slide_up", "typewriter"]
Anchor = Literal["bottom", "top", "middle"]


class CaptionStyle(BaseModel):
    font_family: str = "Noto Sans JP"
    font_size: int = Field(default=48, ge=8, le=300)
    bold: bool = True
    color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: float = Field(default=3.0, ge=0, le=20)
    shadow: float = Field(default=1.0, ge=0, le=20)
    background_color: str = "#000000"
    background_opacity: float = Field(default=0.0, ge=0, le=1)
    anchor: Anchor = "bottom"
    margin_v: int = Field(default=60, ge=0, le=1000)    # px from the anchored edge (1080p basis)
    margin_h: int = Field(default=80, ge=0, le=1000)
    line_spacing: float = Field(default=1.15, ge=0.5, le=3)
    letter_spacing: float = Field(default=0.0, ge=-10, le=50)
    animation: Animation = "none"
    animation_duration: float = Field(default=0.2, ge=0, le=3)


class Cue(BaseModel):
    id: str = Field(default_factory=new_id)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str
    speaker: str = ""           # member name or free text
    speaker_confidence: float | None = None
    style: str = ""             # style name override ("" = speaker style or default)

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("字幕の終了は開始より後にしてください。")
        return self

    @property
    def duration(self) -> float:
        return self.end - self.start


class Subtitles(BaseModel):
    cues: list[Cue] = Field(default_factory=list)
    default_style: CaptionStyle = Field(default_factory=CaptionStyle)
    speaker_styles: dict[str, CaptionStyle] = Field(default_factory=dict)
    named_styles: dict[str, CaptionStyle] = Field(default_factory=dict)

    def sorted(self) -> "Subtitles":
        self.cues.sort(key=lambda c: (c.start, c.end))
        return self

    def style_for(self, cue: Cue) -> CaptionStyle:
        if cue.style and cue.style in self.named_styles:
            return self.named_styles[cue.style]
        return self.speaker_styles.get(cue.speaker, self.default_style)

    def at(self, t: float) -> list[Cue]:
        return [c for c in self.cues if c.start <= t < c.end]


def get_subs(tl: Timeline) -> Subtitles:
    return Subtitles.model_validate(tl.meta.get(META_KEY) or {})


def set_subs(tl: Timeline, subs: Subtitles) -> None:
    tl.meta[META_KEY] = subs.sorted().model_dump(mode="json")


def _on_range_delete(tl: Timeline, t0: float, t1: float, ripple: bool) -> None:
    if META_KEY not in tl.meta:
        return
    subs = get_subs(tl)
    kept = []
    for c in subs.cues:
        r = tops.remap_interval(c.start, c.end, t0, t1, ripple)
        if r is None or r[1] - r[0] < 0.05:
            continue
        c.start, c.end = r
        kept.append(c)
    subs.cues = kept
    set_subs(tl, subs)


tops.RANGE_DELETE_HOOKS.append(_on_range_delete)


def transcript_for_ai(tl: Timeline) -> list[dict]:
    return [{"start": c.start, "end": c.end, "speaker": c.speaker, "text": c.text}
            for c in get_subs(tl).cues]
