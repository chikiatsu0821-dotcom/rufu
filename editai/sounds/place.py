"""Placing library sounds on the timeline, and rule-based sound suggestions."""

from __future__ import annotations

import re

from editai.ai.plan import AddSound, Proposal
from editai.sounds.library import SoundLibrary
from editai.timeline.model import Clip, Timeline, Track
from editai.timeline.ops import EditError, MIN_CLIP

SE_TRACK = "効果音"
BGM_TRACK = "BGM"

WORD_TO_CATEGORY = [
    (re.compile(r"えっ|うわ|びっくり|まじ|マジ|嘘|うそ"), "驚き"),
    (re.compile(r"なんで|おい|ちょ|いや"), "ツッコミ"),
    (re.compile(r"死んだ|やらかし|失敗|最悪|終わった"), "失敗"),
    (re.compile(r"やった|できた|成功|勝った|最高|クリア"), "成功"),
    (re.compile(r"爆発|クリーパー|ドカン|TNT"), "爆発"),
]


def named_audio_track(tl: Timeline, name: str, duck: bool = False) -> Track:
    for t in tl.tracks:
        if t.kind == "audio" and t.name == name:
            return t
    t = Track(kind="audio", name=name, role="other", duck=duck)
    tl.tracks.append(t)
    return t


def place_sound(tl: Timeline, media_id: int, duration: float, at: float, kind: str = "se",
                trim_in: float = 0.0, trim_out: float | None = None, volume: float = 0.8,
                fade_in: float = 0.0, fade_out: float = 0.0, label: str = "") -> str:
    """Add a library sound as a clip on the 効果音 / BGM track (a new lane if occupied)."""
    out = min(trim_out or duration, duration)
    if out - trim_in < MIN_CLIP:
        raise EditError("音源の範囲が短すぎます。")
    base = BGM_TRACK if kind == "bgm" else SE_TRACK
    end = at + (out - trim_in)
    for n in range(1, 10):
        name = base if n == 1 else f"{base}{n}"
        tr = named_audio_track(tl, name, duck=(kind == "bgm"))
        if tr.locked:
            continue
        if not any(c.start < end and c.end > at for c in tl.clips_on(tr.id)):
            c = Clip(track_id=tr.id, media_id=media_id, start=at, in_point=trim_in, out_point=out,
                     audio_stream=0, volume=volume, fade_in=min(fade_in, (out - trim_in) / 2),
                     fade_out=min(fade_out, (out - trim_in) / 2), label=label)
            tl.clips.append(c)
            return c.id
    raise EditError("空いているトラックがありません。")


def suggest_sounds(cues, highlights, lib: SoundLibrary, basis: str, max_count: int = 12) -> list[Proposal]:
    """Suggest REGISTERED sound effects for reaction moments. Never searches the internet."""
    out: list[Proposal] = []
    used_times: list[float] = []
    for c in cues:
        for pat, cat in WORD_TO_CATEGORY:
            if pat.search(c.text):
                cands = lib.search(kind="se", category=cat)
                if not cands or any(abs(t - c.start) < 4 for t in used_times):
                    break
                s = cands[0]
                out.append(Proposal(source="audio", basis=basis, action=AddSound(
                    sound=s.name, at=max(0.0, c.start - 0.05), volume=s.volume * 0.8,
                    reason=f"「{c.text[:15]}」に合わせて{cat}の効果音", confidence=0.45)))
                used_times.append(c.start)
                break
        if len(out) >= max_count:
            break
    return out
