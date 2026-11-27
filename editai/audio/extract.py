"""Decode audio streams to numpy arrays with FFmpeg (read-only on the source).

Results can be cached in the project's cache folder; the cache key includes the
source size and modification time so a changed file is decoded again.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class AudioDecodeError(RuntimeError):
    pass


def decode_audio(path: Path | str, stream: int = 0, sample_rate: int = 8000,
                 start: float | None = None, duration: float | None = None,
                 ffmpeg: str | None = None, timeout: float = 600) -> np.ndarray:
    """Return mono float32 samples in [-1, 1] of audio stream ``a:stream``."""
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe:
        raise AudioDecodeError("ffmpeg が見つかりません。")
    cmd = [exe, "-v", "error", "-nostdin"]
    if start is not None and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-i", str(path), "-map", f"0:a:{stream}", "-vn", "-ac", "1", "-ar", str(sample_rate),
            "-f", "f32le", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout,
                             creationflags=_CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise AudioDecodeError("音声の読み込みがタイムアウトしました。") from exc
    if out.returncode != 0:
        raise AudioDecodeError(out.stderr.decode("utf-8", "replace").strip()[-300:]
                               or "音声を読み込めません。")
    return np.frombuffer(out.stdout, dtype=np.float32).copy()


def cached_decode(cache_dir: Path | None, path: Path, stream: int, sample_rate: int,
                  start: float | None = None, duration: float | None = None,
                  ffmpeg: str | None = None) -> np.ndarray:
    if cache_dir is None:
        return decode_audio(path, stream, sample_rate, start, duration, ffmpeg)
    st = Path(path).stat()
    key = f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime_ns}|{stream}|{sample_rate}|{start}|{duration}"
    name = hashlib.sha1(key.encode("utf-8")).hexdigest()[:20] + ".npy"
    cache_dir = Path(cache_dir) / "audio"
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / name
    if f.exists():
        try:
            return np.load(f)
        except (OSError, ValueError):
            f.unlink(missing_ok=True)
    data = decode_audio(path, stream, sample_rate, start, duration, ffmpeg)
    np.save(f, data)
    return data


def rms_envelope(x: np.ndarray, sample_rate: int, hop: float = 0.05) -> np.ndarray:
    """RMS per hop (seconds). Returns values in linear amplitude."""
    n = max(1, int(sample_rate * hop))
    frames = len(x) // n
    if frames == 0:
        return np.zeros(0, dtype=np.float32)
    y = x[: frames * n].reshape(frames, n).astype(np.float64)
    return np.sqrt((y ** 2).mean(axis=1)).astype(np.float32)


def to_db(x: np.ndarray, floor: float = -100.0) -> np.ndarray:
    return np.maximum(20 * np.log10(np.maximum(x, 1e-10)), floor)


def cache_size_bytes(cache_dir: Path) -> int:
    return sum(f.stat().st_size for f in Path(cache_dir).rglob("*") if f.is_file())


def trim_cache(cache_dir: Path, max_bytes: int) -> int:
    """Delete oldest cache files until under max_bytes. Returns bytes freed.
    Cache files are regenerable, so this never touches project data or sources."""
    files = sorted((f for f in Path(cache_dir).rglob("*") if f.is_file()),
                   key=lambda f: f.stat().st_mtime)
    total = sum(f.stat().st_size for f in files)
    freed = 0
    for f in files:
        if total - freed <= max_bytes:
            break
        size = f.stat().st_size
        f.unlink(missing_ok=True)
        freed += size
    return freed
