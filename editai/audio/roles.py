"""Suggest a role for each audio track (mic / discord / game / other).

Suggestions are NEVER applied silently: the UI shows them as "要確認" until the
user confirms. Track order alone only yields a low-confidence guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from editai.video.probe import AudioStreamInfo

KEYWORDS = {
    "mic": [r"mic", r"マイク", r"voice", r"声", r"narration", r"自分"],
    "discord": [r"discord", r"ディスコ", r"通話", r"vc\b", r"call", r"chat"],
    "game": [r"game", r"ゲーム", r"desktop", r"デスクトップ", r"system", r"app", r"minecraft",
             r"マイクラ"],
}
LOW_CONFIDENCE = 0.3
CONFIRM_THRESHOLD = 0.8


@dataclass
class RoleGuess:
    role: str          # mic | discord | game | other | unknown
    confidence: float  # 0..1
    reason: str

    @property
    def needs_confirmation(self) -> bool:
        return self.confidence < CONFIRM_THRESHOLD


def guess_roles(streams: list[AudioStreamInfo]) -> list[RoleGuess]:
    guesses: list[RoleGuess] = []
    for s in streams:
        title = (s.title or "").lower()
        hit = None
        for role, pats in KEYWORDS.items():
            if any(re.search(p, title) for p in pats):
                hit = role
                break
        if hit:
            guesses.append(RoleGuess(hit, 0.9, f"トラック名「{s.title}」から推定"))
        else:
            guesses.append(RoleGuess("unknown", 0.0, "トラック名がありません"))
    unknown = [i for i, g in enumerate(guesses) if g.role == "unknown"]
    if not unknown:
        return guesses
    if len(streams) == 1:
        guesses[0] = RoleGuess("other", LOW_CONFIDENCE,
                               "音声が1本だけです（マイク・Discord・ゲーム音が混ざっている可能性）")
        return guesses
    # low-confidence fallback by the common OBS order: mic, discord, game
    used = {g.role for g in guesses if g.role != "unknown"}
    order = [r for r in ("mic", "discord", "game") if r not in used]
    for i in unknown:
        role = order.pop(0) if order else "other"
        guesses[i] = RoleGuess(role, LOW_CONFIDENCE,
                               f"トラック{i + 1}番目のため仮に推定（録画設定で順番は変わります。確認してください）")
    return guesses


def missing_roles(roles: list[str]) -> list[str]:
    """Which of the expected roles are not assigned (e.g. only one track recorded)."""
    return [r for r in ("mic", "discord", "game") if r not in roles]
