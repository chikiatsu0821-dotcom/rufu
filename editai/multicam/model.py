"""Multi-view (multi-player, multi-angle) project data."""

from __future__ import annotations

from pydantic import BaseModel, Field

from editai.timeline.model import AudioRole, new_id

STATE_KEY = "multiview"
MEMBER_COLORS = ["#3dd6f5", "#f5b83d", "#a78bfa", "#4ade80", "#f472b6", "#fb923c", "#60a5fa",
                 "#facc15"]
ROLE_JA = {"mic": "マイク", "discord": "Discord", "game": "ゲーム音", "other": "その他",
           "unknown": "未設定"}


class TrackAssignment(BaseModel):
    stream: int                       # audio stream index inside the member's file
    role: AudioRole = "unknown"
    confirmed: bool = False           # user checked it
    guess_reason: str = ""


class Member(BaseModel):
    id: str = Field(default_factory=new_id)
    name: str
    media_id: int
    offset: float = 0.0               # seconds; this member's t=0 on the shared time axis
    sync_confidence: float | None = None
    sync_method: str = ""
    sync_confirmed: bool = False
    drift_ms_per_hour: float | None = None
    tracks: list[TrackAssignment] = Field(default_factory=list)
    color: str = MEMBER_COLORS[0]

    def stream_for(self, role: str) -> int | None:
        for t in self.tracks:
            if t.role == role:
                return t.stream
        return None


class MultiView(BaseModel):
    members: list[Member] = Field(default_factory=list)
    reference_id: str | None = None   # member used as time reference (offset 0)

    def member(self, member_id: str) -> Member:
        for m in self.members:
            if m.id == member_id:
                return m
        raise KeyError(member_id)

    def normalized(self) -> "MultiView":
        """Shift offsets so the earliest recording starts at 0."""
        if not self.members:
            return self
        lo = min(m.offset for m in self.members)
        for m in self.members:
            m.offset -= lo
        return self

    def unconfirmed(self) -> list[str]:
        out = []
        for m in self.members:
            if not m.sync_confirmed and m.id != self.reference_id:
                out.append(f"{m.name}: 同期が未確認です")
            for t in m.tracks:
                if not t.confirmed:
                    out.append(f"{m.name}: 音声{t.stream + 1}の割り当てが未確認です")
        return out
