"""Whitelisted mapping from approved plan actions to timeline operations.

This is the only bridge between AI proposals and the project. Each action type
maps to one fixed, validated operation. Nothing is evaluated or executed.
"""

from __future__ import annotations

from collections.abc import Callable

from editai.ai.plan import Proposal
from editai.multicam import ops as mops
from editai.timeline import ops
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError

# extension point: Phase 8 registers effect / sound handlers here
HANDLERS: dict[str, Callable[[Timeline, object], None]] = {}


def _member_id(tl: Timeline, name: str) -> str:
    for m in mops.get_mv(tl).members:
        if m.name == name:
            return m.id
    raise EditError(f"「{name}」というメンバーはいません。")


def _track_id(tl: Timeline, name: str) -> str:
    for t in tl.tracks:
        if t.name == name:
            return t.id
    raise EditError(f"「{name}」というトラックはありません。")


def apply_one(tl: Timeline, a) -> None:
    t = a.type
    if t == "cut_range":
        ops.delete_range(tl, a.start, min(a.end, tl.duration), ripple=True)
    elif t == "split":
        ops.split_at(tl, a.at)
    elif t == "switch_view":
        mops.switch_angle(tl, _member_id(tl, a.member), a.start, min(a.end, tl.duration))
    elif t == "set_track_volume":
        ops.set_track_props(tl, _track_id(tl, a.track), volume=a.volume)
    elif t == "mute_track":
        ops.set_track_props(tl, _track_id(tl, a.track), muted=a.muted)
    elif t in ("highlight", "note"):
        return  # informational only
    elif t in HANDLERS:
        HANDLERS[t](tl, a)
    else:
        raise EditError(f"この種類の提案はまだ適用できません: {t}")


def apply_proposals(tl: Timeline, proposals: list[Proposal]) -> int:
    """Apply several approved proposals as ONE undoable step.
    Cuts are applied from the end backwards so earlier times stay valid."""
    def key(p: Proposal):
        a = p.action
        is_cut = a.type == "cut_range"
        return (1 if is_cut else 0, -(getattr(a, "start", 0.0) if is_cut else 0.0))

    n = 0
    for p in sorted(proposals, key=key):
        apply_one(tl, p.action)
        n += 1
    return n


# ---- Phase 8 handlers -----------------------------------------------------------
# resolves a library sound name -> (media_id, duration, kind, volume); set by the app
SOUND_RESOLVER: Callable[[str], tuple[int, float, str, float]] | None = None
_EFFECT_MAP = {"fade": "fade_out"}


def _add_effect(tl: Timeline, a) -> None:
    from editai.effects.model import add_effect
    add_effect(tl, _EFFECT_MAP.get(a.effect, a.effect), a.start, a.end, strength=a.strength, source="ai")


def _add_sound(tl: Timeline, a) -> None:
    from editai.sounds.place import place_sound
    if SOUND_RESOLVER is None:
        raise EditError("音源ライブラリが使えません。")
    media_id, duration, kind, volume = SOUND_RESOLVER(a.sound)
    place_sound(tl, media_id, duration, a.at, kind=kind, volume=a.volume or volume, label=a.sound)


HANDLERS["add_effect"] = _add_effect
HANDLERS["add_sound"] = _add_sound
