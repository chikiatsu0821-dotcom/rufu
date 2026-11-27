"""Media information via ffprobe.

Only reads the source file. Audio track *roles* (mic / Discord / game) are NOT
inferred here from stream order - that is a user-confirmed assignment (Phase 3).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from editai.core.paths import media_kind_from_extension, validate_media_path

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class ProbeError(RuntimeError):
    pass


class VideoStreamInfo(BaseModel):
    index: int
    codec: str
    width: int
    height: int
    fps: float | None = None
    fps_fraction: str | None = None
    pix_fmt: str | None = None
    duration: float | None = None


class AudioStreamInfo(BaseModel):
    index: int                 # ffprobe global stream index
    audio_index: int           # 0-based index among audio streams (ffmpeg "a:N")
    codec: str
    channels: int | None = None
    channel_layout: str | None = None
    sample_rate: int | None = None
    language: str | None = None
    title: str | None = None   # track title set by recorder (e.g. OBS), may hint at role
    duration: float | None = None


class MediaInfo(BaseModel):
    path: str
    kind: Literal["video", "audio"]
    format_name: str = ""
    duration: float | None = None
    size_bytes: int = 0
    bit_rate: int | None = None
    video: VideoStreamInfo | None = None
    audio_streams: list[AudioStreamInfo] = Field(default_factory=list)

    @property
    def audio_track_count(self) -> int:
        return len(self.audio_streams)

    @property
    def resolution(self) -> str:
        return f"{self.video.width}x{self.video.height}" if self.video else "-"


def parse_rate(rate: str | None) -> tuple[float | None, str | None]:
    if not rate or rate in ("0/0", "0"):
        return None, None
    try:
        frac = Fraction(rate)
    except (ValueError, ZeroDivisionError):
        return None, None
    if frac <= 0:
        return None, None
    return round(float(frac), 3), rate


def _f(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _i(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


_DEFAULT_HANDLER_NAMES = {"soundhandler", "videohandler", "core media audio", "core media video"}


def _track_title(tags: dict) -> str | None:
    for key in ("title", "handler_name"):
        v = (tags.get(key) or "").strip()
        if v and v.lower() not in _DEFAULT_HANDLER_NAMES and not v.lower().startswith("iso media"):
            return v
    return None


def parse_ffprobe_json(data: dict, path: Path) -> MediaInfo:
    fmt = data.get("format", {}) or {}
    streams = data.get("streams", []) or []
    video: VideoStreamInfo | None = None
    audio: list[AudioStreamInfo] = []
    for s in streams:
        ctype = s.get("codec_type")
        tags = s.get("tags", {}) or {}
        disp = s.get("disposition", {}) or {}
        if ctype == "video" and video is None and not disp.get("attached_pic"):
            fps, frac = parse_rate(s.get("avg_frame_rate"))
            if fps is None:
                fps, frac = parse_rate(s.get("r_frame_rate"))
            video = VideoStreamInfo(
                index=s.get("index", 0), codec=s.get("codec_name", "unknown"),
                width=_i(s.get("width")) or 0, height=_i(s.get("height")) or 0,
                fps=fps, fps_fraction=frac, pix_fmt=s.get("pix_fmt"),
                duration=_f(s.get("duration")),
            )
        elif ctype == "audio":
            audio.append(AudioStreamInfo(
                index=s.get("index", 0), audio_index=len(audio),
                codec=s.get("codec_name", "unknown"), channels=_i(s.get("channels")),
                channel_layout=s.get("channel_layout"), sample_rate=_i(s.get("sample_rate")),
                language=tags.get("language"), title=_track_title(tags),
                duration=_f(s.get("duration")),
            ))
    ext_kind = media_kind_from_extension(path)
    kind = "video" if video is not None else "audio"
    if video is None and not audio:
        raise ProbeError("映像・音声ストリームが見つかりません。")
    if ext_kind == "audio":
        kind = "audio"
        video = None  # cover art etc.
    duration = _f(fmt.get("duration"))
    if duration is None:
        cands = [x for x in [video.duration if video else None, *(a.duration for a in audio)] if x]
        duration = max(cands) if cands else None
    return MediaInfo(
        path=str(path), kind=kind, format_name=fmt.get("format_name", ""),
        duration=duration, size_bytes=_i(fmt.get("size")) or path.stat().st_size,
        bit_rate=_i(fmt.get("bit_rate")), video=video, audio_streams=audio,
    )


def probe(raw_path: str | Path, ffprobe: str | None = None, timeout: float = 60) -> MediaInfo:
    path = validate_media_path(raw_path)
    exe = ffprobe or shutil.which("ffprobe")
    if not exe:
        raise ProbeError("ffprobe が見つかりません。FFmpeg をインストールしてください。")
    cmd = [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout,
                             creationflags=_CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise ProbeError("メディア情報の取得がタイムアウトしました。") from exc
    if out.returncode != 0:
        msg = out.stderr.decode("utf-8", errors="replace").strip()
        raise ProbeError(f"メディア情報を取得できません: {msg[:300]}")
    try:
        data = json.loads(out.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ProbeError("ffprobe の出力を解析できません。") from exc
    return parse_ffprobe_json(data, path)


def format_duration(sec: float | None) -> str:
    if sec is None:
        return "-"
    total_ms = int(round(sec * 1000))
    # Format the magnitude and add the sign separately: divmod on a negative number floors,
    # which turned -4.8 s into "-1:59:55.200" (seen for sync offsets).
    sign = "-" if total_ms < 0 else ""
    total, ms = divmod(abs(total_ms), 1000)
    h, m, s = total // 3600, total % 3600 // 60, total % 60
    body = f"{h:d}:{m:02d}:{s:02d}.{ms:03d}" if h else f"{m:02d}:{s:02d}.{ms:03d}"
    return sign + body
