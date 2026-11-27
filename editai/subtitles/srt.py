"""SRT import / export (tolerant reader, strict writer)."""

from __future__ import annotations

import re
from pathlib import Path

from editai.subtitles.model import Cue

_TIME = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})")
_ARROW = re.compile(rf"{_TIME.pattern}\s*-->\s*{_TIME.pattern}")


class SrtError(ValueError):
    pass


def _sec(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def fmt_time(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(text: str, speaker_prefix: bool = True) -> list[Cue]:
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        m = _ARROW.search(lines[i])
        if not m:
            i += 1
            continue
        start = _sec(*m.groups()[:4])
        end = _sec(*m.groups()[4:])
        i += 1
        body = []
        while i < len(lines) and lines[i].strip() and not _ARROW.search(lines[i]):
            body.append(lines[i])
            i += 1
        # a numeric index line right before the next arrow belongs to the next cue
        if body and body[-1].strip().isdigit() and i < len(lines) and _ARROW.search(lines[i]):
            body.pop()
        txt = "\n".join(b.strip() for b in body).strip()
        txt = re.sub(r"</?[ibu]>|<font[^>]*>|</font>", "", txt)
        if not txt or end <= start:
            continue
        speaker = ""
        if speaker_prefix:
            sm = re.match(r"^([^:：\n]{1,20})[:：]\s*(.+)$", txt, re.S)
            if sm:
                speaker, txt = sm.group(1).strip(), sm.group(2).strip()
        cues.append(Cue(start=start, end=end, text=txt, speaker=speaker))
    if not cues and text.strip():
        raise SrtError("SRTとして読み込める字幕がありません。")
    return sorted(cues, key=lambda c: c.start)


def to_srt(cues: list[Cue], include_speaker: bool = False) -> str:
    out = []
    for n, c in enumerate(sorted(cues, key=lambda c: c.start), start=1):
        text = f"{c.speaker}: {c.text}" if include_speaker and c.speaker else c.text
        out.append(f"{n}\n{fmt_time(c.start)} --> {fmt_time(c.end)}\n{text}\n")
    return "\n".join(out)


def read_srt(path: Path, speaker_prefix: bool = True) -> list[Cue]:
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp932", "utf-16"):
        try:
            return parse_srt(raw.decode(enc), speaker_prefix)
        except UnicodeDecodeError:
            continue
    raise SrtError("文字コードを判別できません（UTF-8 / Shift_JIS に対応）。")


def write_srt(path: Path, cues: list[Cue], include_speaker: bool = False) -> Path:
    path = Path(path)
    path.write_text(to_srt(cues, include_speaker), encoding="utf-8-sig", newline="\r\n")
    return path
