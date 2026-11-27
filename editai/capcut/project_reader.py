"""READ-ONLY inspection of CapCut desktop project folders.

CapCut has no public API and its project format changes between versions (newer
versions may encrypt the project file). This module only reads and summarises;
writing is disabled (WRITE_ENABLED = False) until format, compatibility and safety
have been verified with real projects. Structure assumptions are documented in
docs/CAPCUT.md and must be checked against each CapCut version.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

WRITE_ENABLED = False
CANDIDATE_FILES = ("draft_content.json", "draft_info.json")
US = 1_000_000  # CapCut times are in microseconds

# CapCut versions whose format has been verified by reading real projects (none yet).
VERIFIED_VERSIONS: dict[str, str] = {}


class CapCutReadError(RuntimeError):
    pass


@dataclass
class CCSegment:
    track_type: str
    start: float
    duration: float
    source_start: float | None
    material: str          # path or text content
    extra: dict = field(default_factory=dict)


@dataclass
class CCProject:
    folder: Path
    file: Path
    app_version: str | None
    duration: float | None
    tracks: dict[str, int] = field(default_factory=dict)        # type -> count
    segments: list[CCSegment] = field(default_factory=list)
    fonts: list[str] = field(default_factory=list)
    animations: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def verified(self) -> bool:
        return bool(self.app_version and self.app_version in VERIFIED_VERSIONS)

    def summary(self) -> str:
        lines = [f"ファイル: {self.file.name}", f"CapCut バージョン: {self.app_version or '不明'}"
                 + ("（検証済み）" if self.verified else "（未検証の形式）"),
                 f"長さ: {self.duration:.2f} 秒" if self.duration is not None else "長さ: 不明",
                 "トラック: " + (", ".join(f"{k} {v}" for k, v in self.tracks.items()) or "なし"),
                 f"クリップ数: {len(self.segments)}", f"フォント: {', '.join(self.fonts) or 'なし'}",
                 f"アニメーション: {self.animations}"]
        lines += [f"⚠ {w}" for w in self.warnings]
        return "\n".join(lines)


def find_project_file(folder: Path) -> Path:
    folder = Path(folder)
    if folder.is_file():
        return folder
    for name in CANDIDATE_FILES:
        f = folder / name
        if f.exists():
            return f
    raise CapCutReadError("CapCut のプロジェクトファイル（draft_content.json 等）が見つかりません。")


def _sec(v) -> float | None:
    try:
        return float(v) / US
    except (TypeError, ValueError):
        return None


def read_project(folder: Path) -> CCProject:
    """Parse a project folder read-only. Unknown / encrypted formats raise CapCutReadError."""
    f = find_project_file(folder)
    raw = f.read_bytes()            # read-only: never opened for writing
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CapCutReadError("プロジェクトファイルを読めません（暗号化された新しい形式の可能性）。"
                              "このバージョンには対応していません。") from exc
    if not isinstance(data, dict):
        raise CapCutReadError("想定外の形式です。")
    ver = data.get("new_version") or data.get("version")
    app = (data.get("last_modified_platform") or {}).get("app_version") or \
        (data.get("platform") or {}).get("app_version")
    p = CCProject(folder=Path(folder), file=f, app_version=str(app or ver) if (app or ver) else None,
                  duration=_sec(data.get("duration")))
    mats = data.get("materials") or {}
    lookup: dict[str, str] = {}
    for kind in ("videos", "audios"):
        for m in mats.get(kind, []) or []:
            lookup[m.get("id", "")] = m.get("path") or m.get("material_name") or ""
    for m in mats.get("texts", []) or []:
        content = m.get("content", "")
        try:   # newer versions store rich text JSON inside "content"
            obj = json.loads(content)
            content = obj.get("text", content) if isinstance(obj, dict) else content
        except (json.JSONDecodeError, TypeError):
            pass
        lookup[m.get("id", "")] = content
        font = m.get("font_name") or (m.get("font_path") and Path(m["font_path"]).stem)
        if font and font not in p.fonts:
            p.fonts.append(font)
    p.animations = len(mats.get("material_animations", []) or [])
    for tr in data.get("tracks", []) or []:
        tt = tr.get("type", "unknown")
        p.tracks[tt] = p.tracks.get(tt, 0) + 1
        for seg in tr.get("segments", []) or []:
            tgt = seg.get("target_timerange") or {}
            src = seg.get("source_timerange") or {}
            p.segments.append(CCSegment(
                track_type=tt, start=_sec(tgt.get("start")) or 0.0,
                duration=_sec(tgt.get("duration")) or 0.0, source_start=_sec(src.get("start")),
                material=lookup.get(seg.get("material_id", ""), ""),
                extra={"speed": seg.get("speed"), "volume": seg.get("volume")}))
    if not p.verified:
        p.warnings.append("このCapCutバージョンの形式は未検証です。内容が正しく読めていない可能性があります。")
    missing = [s.material for s in p.segments if s.track_type in ("video", "audio") and s.material
               and not Path(s.material).exists()]
    if missing:
        p.warnings.append(f"見つからない素材が {len(missing)} 件あります（このPCの外で作られた可能性）。")
    return p


def write_project(*_a, **_k):
    """Deliberately disabled. See module docstring."""
    raise CapCutReadError("CapCut プロジェクトへの書き込みは無効です（形式・互換性・安全性の確認が終わるまで）。")
