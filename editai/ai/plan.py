"""Structured edit plans (the ONLY form in which AI output can affect a project).

AI output -> JSON -> Pydantic validation -> timeline checks -> proposal shown to the
user -> (user approves) -> whitelisted timeline operation. Free text from the AI is
only ever displayed; it is never executed or evaluated.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator

from editai.timeline.model import Timeline, new_id

MAX_ACTIONS = 50


class _Base(BaseModel):
    model_config = {"extra": "forbid"}
    reason: str = Field(default="", max_length=400)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    @field_validator("reason")
    @classmethod
    def _plain(cls, v: str) -> str:
        return v.replace("\x00", "").strip()


class CutRange(_Base):
    type: Literal["cut_range"] = "cut_range"
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class SplitAt(_Base):
    type: Literal["split"] = "split"
    at: float = Field(ge=0)


class SwitchView(_Base):
    type: Literal["switch_view"] = "switch_view"
    member: str = Field(max_length=100)       # member name as shown to the user
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class SetTrackVolume(_Base):
    type: Literal["set_track_volume"] = "set_track_volume"
    track: str = Field(max_length=100)
    volume: float = Field(ge=0, le=4)


class MuteTrack(_Base):
    type: Literal["mute_track"] = "mute_track"
    track: str = Field(max_length=100)
    muted: bool = True


class Highlight(_Base):
    """Mark an interesting moment (no timeline change)."""
    type: Literal["highlight"] = "highlight"
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    title: str = Field(default="", max_length=120)


class AddEffect(_Base):
    type: Literal["add_effect"] = "add_effect"
    effect: Literal["zoom_in", "zoom_out", "shake", "flash", "fade", "freeze", "highlight_box"]
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    strength: float = Field(default=0.5, ge=0, le=1)


class AddSound(_Base):
    type: Literal["add_sound"] = "add_sound"
    sound: str = Field(max_length=200)        # name of a REGISTERED library sound
    at: float = Field(ge=0)
    volume: float = Field(default=0.8, ge=0, le=2)


class Note(_Base):
    """Advice that changes nothing (e.g. 'this part is fine as is')."""
    type: Literal["note"] = "note"
    text: str = Field(max_length=600)


Action = Annotated[Union[CutRange, SplitAt, SwitchView, SetTrackVolume, MuteTrack, Highlight,
                         AddEffect, AddSound, Note], Field(discriminator="type")]
ACTION_TYPES = ["cut_range", "split", "switch_view", "set_track_volume", "mute_track",
                "highlight", "add_effect", "add_sound", "note"]
ACTION_LABEL = {"cut_range": "カット", "split": "分割", "switch_view": "視点切り替え",
                "set_track_volume": "音量変更", "mute_track": "ミュート", "highlight": "見どころ",
                "add_effect": "演出", "add_sound": "効果音", "note": "アドバイス"}


class EditPlan(BaseModel):
    model_config = {"extra": "ignore"}
    summary: str = Field(default="", max_length=1000)
    actions: list[Action] = Field(default_factory=list, max_length=MAX_ACTIONS)


class PlanParseError(ValueError):
    pass


def parse_plan(raw: str | dict) -> EditPlan:
    """Strictly parse AI output. Accepts a JSON string (optionally fenced) or dict.
    Invalid individual actions are dropped, not "fixed"."""
    import json

    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):] if "{" in text else text
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise PlanParseError(f"AIの出力がJSONではありません: {exc}") from exc
    else:
        data = raw
    if not isinstance(data, dict):
        raise PlanParseError("AIの出力の形式が正しくありません。")
    actions_raw = data.get("actions", [])
    if not isinstance(actions_raw, list):
        raise PlanParseError("actions がリストではありません。")
    adapter = TypeAdapter(Action)
    good, dropped = [], 0
    for a in actions_raw[:MAX_ACTIONS]:
        try:
            good.append(adapter.validate_python(a))
        except ValidationError:
            dropped += 1
    summary = str(data.get("summary", ""))[:1000]
    if dropped:
        summary += f"（形式が正しくない提案 {dropped} 件を除外しました）"
    return EditPlan(summary=summary, actions=good)


def plan_json_schema() -> dict:
    return EditPlan.model_json_schema()


# --------------------------------------------------------------- proposals
class Proposal(BaseModel):
    id: str = Field(default_factory=new_id)
    source: Literal["ai", "analysis", "quality", "multiview", "audio"] = "ai"
    action: Action
    status: Literal["pending", "applied", "rejected", "invalid"] = "pending"
    problems: list[str] = Field(default_factory=list)   # makes the proposal unusable
    warnings: list[str] = Field(default_factory=list)   # usable, but check (naturalness etc.)
    basis: str = ""                                      # timeline fingerprint it was made for
    naturalness: float | None = None                    # 0..1, filled by cut analysis
    context: str = ""                                    # e.g. surrounding transcript

    @property
    def start(self) -> float | None:
        a = self.action
        return getattr(a, "start", None) if hasattr(a, "start") else getattr(a, "at", None)

    @property
    def end(self) -> float | None:
        return getattr(self.action, "end", None)


# Safety: a single AI cut may not remove more than this share of the timeline, and all AI cuts
# of one answer together may not either (see validate_into_proposals). Small local models
# sometimes answer "make it snappier" with a cut covering the whole video.
MAX_AI_CUT_SHARE = 0.5


def check_action(a, tl: Timeline, members: dict[str, str], sounds: set[str] | None = None
                 ) -> list[str]:
    """Return problems that make the action unusable on this timeline."""
    p = []
    dur = tl.duration
    if hasattr(a, "start") and hasattr(a, "end"):
        if a.end <= a.start:
            p.append("終了が開始より前です")
        if a.start > dur + 1e-3:
            p.append("動画の長さを超えています")
    if hasattr(a, "at") and a.at > dur + 1e-3:
        p.append("動画の長さを超えています")
    if a.type == "cut_range" and dur > 0:
        share = (min(a.end, dur) - max(a.start, 0.0)) / dur
        if share > MAX_AI_CUT_SHARE:
            p.append(f"動画の {share:.0%} を一度に削除する提案のため使えません"
                     "（大きく削る場合は手動で範囲を選んでください）")
    if a.type == "switch_view" and a.member not in members:
        p.append(f"「{a.member}」というメンバーはいません")
    if a.type in ("set_track_volume", "mute_track") and a.track not in {t.name for t in tl.tracks}:
        p.append(f"「{a.track}」というトラックはありません")
    if a.type == "add_sound" and sounds is not None and a.sound not in sounds:
        p.append(f"「{a.sound}」は音源ライブラリに登録されていません")
    return p
