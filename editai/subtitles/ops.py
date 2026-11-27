"""Undoable subtitle operations (all take the Timeline first, like timeline ops)."""

from __future__ import annotations

import re

from editai.subtitles.model import CaptionStyle, Cue, Subtitles, get_subs, set_subs
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError

MIN_CUE = 0.1


def _find(subs: Subtitles, cue_id: str) -> Cue:
    for c in subs.cues:
        if c.id == cue_id:
            return c
    raise EditError("字幕が見つかりません。")


def add_cue(tl: Timeline, start: float, end: float, text: str, speaker: str = "") -> str:
    subs = get_subs(tl)
    try:
        c = Cue(start=start, end=end, text=text, speaker=speaker)
    except ValueError as exc:
        raise EditError(str(exc)) from exc
    subs.cues.append(c)
    set_subs(tl, subs)
    return c.id


def delete_cues(tl: Timeline, ids: list[str]) -> None:
    subs = get_subs(tl)
    subs.cues = [c for c in subs.cues if c.id not in set(ids)]
    set_subs(tl, subs)


def update_cue(tl: Timeline, cue_id: str, **changes) -> None:
    allowed = {"start", "end", "text", "speaker", "style"}
    if set(changes) - allowed:
        raise EditError("変更できない項目があります。")
    subs = get_subs(tl)
    c = _find(subs, cue_id)
    data = c.model_dump()
    data.update(changes)
    if "speaker" in changes:
        data["speaker_confidence"] = 1.0   # set by the user
    try:
        new = Cue.model_validate(data)
    except ValueError as exc:
        raise EditError(str(exc)) from exc
    subs.cues[subs.cues.index(c)] = new
    set_subs(tl, subs)


def split_cue(tl: Timeline, cue_id: str, at: float, text_pos: int | None = None) -> None:
    """Split at time `at`. Text is split at text_pos, or proportionally at a natural break."""
    subs = get_subs(tl)
    c = _find(subs, cue_id)
    if not (c.start + MIN_CUE <= at <= c.end - MIN_CUE):
        raise EditError("分割位置が字幕の範囲外です。")
    if text_pos is None:
        text_pos = natural_break(c.text, (at - c.start) / c.duration)
    left, right = c.text[:text_pos].strip(), c.text[text_pos:].strip()
    if not left or not right:
        raise EditError("文字を分けられる位置がありません。")
    i = subs.cues.index(c)
    subs.cues[i] = c.model_copy(update={"end": at, "text": left})
    subs.cues.insert(i + 1, Cue(start=at, end=c.end, text=right, speaker=c.speaker,
                                speaker_confidence=c.speaker_confidence, style=c.style))
    set_subs(tl, subs)


def natural_break(text: str, ratio: float) -> int:
    target = max(1, min(len(text) - 1, round(len(text) * ratio)))
    best, best_d = target, 10**9
    for m in re.finditer(r"[、。！？!?,.\s]", text):
        pos = m.end()
        if 0 < pos < len(text) and abs(pos - target) < best_d:
            best, best_d = pos, abs(pos - target)
    return best if best_d <= max(3, len(text) // 4) else target


def merge_cues(tl: Timeline, ids: list[str]) -> None:
    subs = get_subs(tl)
    sel = sorted((_find(subs, i) for i in ids), key=lambda c: c.start)
    if len(sel) < 2:
        raise EditError("結合する字幕を2つ以上選んでください。")
    speakers = {c.speaker for c in sel}
    joiner = "" if all(_is_cjk_end(c.text) for c in sel[:-1]) else " "
    merged = Cue(start=sel[0].start, end=max(c.end for c in sel),
                 text=joiner.join(c.text for c in sel),
                 speaker=sel[0].speaker if len(speakers) == 1 else "", style=sel[0].style)
    keep = [c for c in subs.cues if c.id not in {x.id for x in sel}]
    subs.cues = keep + [merged]
    set_subs(tl, subs)


def _is_cjk_end(text: str) -> bool:
    return bool(text) and ord(text[-1]) > 0x2E80


def shift_cues(tl: Timeline, ids: list[str] | None, delta: float) -> None:
    subs = get_subs(tl)
    for c in subs.cues:
        if ids is None or c.id in ids:
            if c.start + delta < 0:
                raise EditError("0秒より前には移動できません。")
            c.start += delta
            c.end += delta
    set_subs(tl, subs)


def replace_text(tl: Timeline, find: str, repl: str, regex: bool = False,
                 ids: list[str] | None = None) -> int:
    """一括修正. Returns number of cues changed."""
    if not find:
        raise EditError("検索する文字を入力してください。")
    subs = get_subs(tl)
    pat = None
    if regex:
        try:
            pat = re.compile(find)
        except re.error as exc:
            raise EditError(f"正規表現が正しくありません: {exc}") from exc
    n = 0
    for c in subs.cues:
        if ids is not None and c.id not in ids:
            continue
        new = pat.sub(repl, c.text) if pat else c.text.replace(find, repl)
        if new != c.text:
            if not new.strip():
                raise EditError("置換すると空になる字幕があります。")
            c.text = new
            n += 1
    set_subs(tl, subs)
    return n


def set_cues(tl: Timeline, cues: list[Cue], replace: bool = True) -> None:
    subs = get_subs(tl)
    subs.cues = list(cues) if replace else subs.cues + list(cues)
    set_subs(tl, subs)


def set_style(tl: Timeline, style: CaptionStyle, speaker: str | None = None) -> None:
    subs = get_subs(tl)
    if speaker:
        subs.speaker_styles[speaker] = style
    else:
        subs.default_style = style
    set_subs(tl, subs)
