"""Waveform overview of an audio stream for drawing on the timeline.

``PEAK_RATE`` values per second, each the loudest sample in that slice (0..255).
Decoded once in the background and cached in the project's cache folder (the key
includes the file size and modification time). The source is only read.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import numpy as np

from editai.audio.extract import _CREATE_NO_WINDOW, AudioDecodeError

PEAK_RATE = 50           # values per second (20 ms each)
DECODE_RATE = 4000       # Hz; enough to see loudness, cheap to decode


def compute_peaks(path: Path | str, stream: int = 0, ffmpeg: str | None = None) -> np.ndarray:
    """Loudness peaks (uint8, 0..255) of audio stream ``a:stream``, PEAK_RATE per second."""
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe:
        raise AudioDecodeError("ffmpeg が見つかりません。")
    cmd = [exe, "-v", "error", "-nostdin", "-i", str(path), "-map", f"0:a:{stream}", "-vn",
           "-ac", "1", "-ar", str(DECODE_RATE), "-f", "s16le", "-"]
    per_bin = DECODE_RATE // PEAK_RATE
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=_CREATE_NO_WINDOW)
    parts: list[np.ndarray] = []
    rest = np.zeros(0, np.int16)
    chunk_bytes = per_bin * 2 * 4096
    assert proc.stdout is not None
    while True:
        buf = proc.stdout.read(chunk_bytes)
        if not buf:
            break
        x = np.concatenate([rest, np.frombuffer(buf[: len(buf) // 2 * 2], np.int16)])
        n = len(x) // per_bin * per_bin
        if n:
            parts.append(np.abs(x[:n].astype(np.int32)).reshape(-1, per_bin).max(axis=1))
        rest = x[n:]
    if len(rest):
        parts.append(np.array([np.abs(rest.astype(np.int32)).max()]))
    err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    if proc.wait() != 0:
        raise AudioDecodeError(err.strip()[-300:] or "音声を読み込めません。")
    peaks = np.concatenate(parts) if parts else np.zeros(0, np.int32)
    # perceptual scale: quiet speech stays visible next to loud game sound
    db = 20 * np.log10(np.maximum(peaks, 1) / 32768.0)            # -90..0 dB
    return np.clip((db + 60) / 60 * 255, 0, 255).astype(np.uint8)  # -60 dB .. 0 dB -> 0..255


def cache_path(cache_dir: Path, path: Path, stream: int, size: int, mtime_ns: int) -> Path:
    h = hashlib.sha1(f"{Path(path).resolve()}|{size}|{mtime_ns}|{stream}|{PEAK_RATE}".encode()).hexdigest()
    return Path(cache_dir) / "waveforms" / f"{h[:24]}.npy"


def load_or_compute(cache_dir: Path | None, path: Path, stream: int,
                    ffmpeg: str | None = None) -> np.ndarray:
    st = Path(path).stat()
    cp = cache_path(cache_dir, path, stream, st.st_size, st.st_mtime_ns) if cache_dir else None
    if cp is not None and cp.exists():
        try:
            return np.load(cp)
        except (OSError, ValueError):
            cp.unlink(missing_ok=True)
    peaks = compute_peaks(path, stream, ffmpeg)
    if cp is not None:
        cp.parent.mkdir(parents=True, exist_ok=True)
        tmp = cp.with_suffix(".tmp.npy")
        np.save(tmp, peaks)
        tmp.replace(cp)
    return peaks


def column_peaks(peaks: np.ndarray, src_start: float, src_per_px: float, n_px: int) -> np.ndarray:
    """Loudest value for each of ``n_px`` screen columns starting at source time ``src_start``."""
    if n_px <= 0 or len(peaks) == 0:
        return np.zeros(max(n_px, 0), np.uint8)
    n = len(peaks)
    edges = np.floor((src_start + np.arange(n_px + 1) * src_per_px) * PEAK_RATE).astype(np.int64)
    lo = np.clip(edges[:-1], 0, n)
    out = np.zeros(n_px, np.uint8)
    ok = np.flatnonzero((edges[:-1] < n) & (edges[1:] > 0))
    if len(ok) == 0:
        return out
    idx = np.minimum(lo[ok], n - 1)
    # reduceat: max of peaks[idx[i]:idx[i+1]] (or peaks[idx[i]] when equal); the last
    # slice would run to the end of the array, so it is computed on its own
    red = np.maximum.reduceat(peaks, idx)
    last_hi = int(min(max(edges[ok[-1] + 1], idx[-1] + 1), n))
    red[-1] = peaks[idx[-1]:last_hi].max()
    out[ok] = red
    return out
