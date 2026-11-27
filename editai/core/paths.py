"""Path validation helpers.

Source media is always treated as read-only: these helpers only *inspect* files.
"""

from __future__ import annotations

from pathlib import Path

VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".avi"})
AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".flac", ".ogg"})
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS


class PathValidationError(ValueError):
    """Raised when a user-supplied path is not acceptable."""


def media_kind_from_extension(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    return None


def validate_media_path(raw: str | Path) -> Path:
    """Return an absolute, resolved path to an existing supported media file."""
    if raw is None or str(raw).strip() == "":
        raise PathValidationError("パスが空です。")
    if "\x00" in str(raw):
        raise PathValidationError("パスに不正な文字が含まれています。")
    path = Path(raw).expanduser()
    try:
        path = path.resolve(strict=True)
    except (FileNotFoundError, OSError) as exc:
        raise PathValidationError(f"ファイルが見つかりません: {raw}") from exc
    if not path.is_file():
        raise PathValidationError(f"ファイルではありません: {path}")
    if media_kind_from_extension(path) is None:
        allowed = ", ".join(sorted(e.lstrip(".").upper() for e in MEDIA_EXTENSIONS))
        raise PathValidationError(f"未対応の形式です: {path.suffix}（対応形式: {allowed}）")
    return path


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def safe_folder_name(name: str, max_len: int = 40) -> str:
    """Make a Windows-safe folder name fragment from a project name."""
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if (c in bad or ord(c) < 32) else c for c in name).strip(" .")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10))}
    if cleaned.upper() in reserved:
        cleaned = f"_{cleaned}"
    return (cleaned or "project")[:max_len]
