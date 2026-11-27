"""Automatic sync of several players' recordings.

Method: GCC-PHAT cross-correlation of audio. Every pair of audio streams between
the reference member and the other member is tried (mic↔Discord, game↔game, ...),
because the same voice/game sound appears in several tracks. Agreeing offsets from
independent pairs raise the confidence (multiple clues, not one).

Offset convention: ``offset`` = timeline time at which the other recording's t=0
happens, relative to the reference recording's t=0. Positive = started later.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

SR = 4000                  # analysis sample rate (0.25 ms resolution)
AGREE_TOL = 0.02           # seconds: offsets closer than this agree
LOW_CONFIDENCE = 0.6
DISAGREE_SHARE = 0.25      # a conflicting pair counts if its peak is ≥ 25 % of the best one


@dataclass
class PairResult:
    ref_stream: int
    other_stream: int
    offset: float
    score: float           # peak prominence (z-score)
    confidence: float


@dataclass
class SyncResult:
    offset: float
    confidence: float
    method: str
    pairs: list[PairResult] = field(default_factory=list)
    drift_ms_per_hour: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def needs_confirmation(self) -> bool:
        return self.confidence < LOW_CONFIDENCE


def gcc_phat(ref: np.ndarray, sig: np.ndarray, sr: int = SR, max_lag: float | None = None,
             beta: float = 0.8) -> tuple[float, float]:
    """Return (lag seconds, prominence) where sig[n] ≈ ref[n + lag*sr]."""
    if len(ref) < sr or len(sig) < sr:
        return 0.0, 0.0
    ref = ref - ref.mean()
    sig = sig - sig.mean()
    n = len(ref) + len(sig)
    nfft = 1 << (n - 1).bit_length()
    R = np.fft.rfft(ref, nfft)
    S = np.fft.rfft(sig, nfft)
    cross = R * np.conj(S)
    cross /= np.maximum(np.abs(cross), 1e-12) ** beta
    cc = np.fft.irfft(cross, nfft)
    # lags 0..len(ref)-1 at the start, negative lags wrap to the end
    pos = cc[: len(ref)]
    neg = cc[nfft - len(sig) + 1:]
    full = np.concatenate([neg, pos])
    lags = np.arange(-(len(sig) - 1), len(ref))
    if max_lag is not None:
        m = np.abs(lags) <= int(max_lag * sr)
        full, lags = full[m], lags[m]
    a = np.abs(full)
    k = int(np.argmax(a))
    # prominence: peak above the background, robust to scale
    bg = np.median(a)
    spread = np.median(np.abs(a - bg)) * 1.4826 + 1e-12
    z = float((a[k] - bg) / spread)
    # parabolic interpolation for sub-sample precision
    lag = float(lags[k])
    if 0 < k < len(a) - 1:
        y0, y1, y2 = a[k - 1], a[k], a[k + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-12:
            lag += 0.5 * (y0 - y2) / den
    return lag / sr, z


def z_to_confidence(z: float) -> float:
    # calibrated on synthetic tests: unrelated recordings z≈8-11, matching z≥40
    # (even with heavy noise matching audio scored z>200; clock drift lowers it)
    return float(np.clip((z - 12.0) / 28.0, 0.0, 1.0))


def combine(pairs: list[PairResult]) -> tuple[float, float, str]:
    if not pairs:
        return 0.0, 0.0, "手掛かりなし"
    best = None
    for p in pairs:
        group = [q for q in pairs if abs(q.offset - p.offset) <= AGREE_TOL]
        weight = sum(q.confidence for q in group)
        if best is None or weight > best[0]:
            best = (weight, group)
    _, group = best
    top = max(group, key=lambda q: q.confidence)
    w = np.array([max(q.confidence, 1e-3) for q in group])
    offset = float(np.average([q.offset for q in group], weights=w))
    conf = top.confidence
    if len(group) >= 2:   # independent agreement boosts confidence
        conf = min(1.0, conf + 0.15 * (len(group) - 1))
    # A clue only contradicts the result if it is comparably strong. Unrelated tracks
    # (e.g. one player's mic vs the game sound) reach z≈30-90 on real speech/game audio,
    # while true matches score in the hundreds to thousands; those weak peaks must not
    # force a manual check when several strong pairs agree (seen on Windows test data).
    disagree = [q for q in pairs if q not in group and q.confidence > 0.5
                and q.score >= DISAGREE_SHARE * top.score]
    if disagree:  # strong clues point to different offsets -> always ask the user
        conf = min(conf * 0.6, LOW_CONFIDENCE - 0.05)
    method = f"音声波形の照合（{len(group)}組の一致）"
    return offset, conf, method


Decoder = Callable[[int, int, float, float], np.ndarray]   # (member, stream, start, dur)


def sync_pair(decode: Decoder, ref_streams: list[int], other_streams: list[int],
              window: float = 300.0, ref_window: float = 900.0,
              max_offset: float | None = None,
              ref_duration: float | None = None, other_duration: float | None = None
              ) -> SyncResult:
    """Estimate the offset of member 1 against member 0 (the reference)."""
    pairs: list[PairResult] = []
    ref_cache = {s: decode(0, s, 0.0, ref_window) for s in ref_streams}
    oth_cache = {s: decode(1, s, 0.0, window) for s in other_streams}
    for rs, ref in ref_cache.items():
        for os_, sig in oth_cache.items():
            if _silent(ref) or _silent(sig):
                continue
            lag, z = gcc_phat(ref, sig, max_lag=max_offset)
            pairs.append(PairResult(rs, os_, lag, z, z_to_confidence(z)))
    # other recording may have started BEFORE the reference: try the reverse direction
    if not pairs or max(p.confidence for p in pairs) < LOW_CONFIDENCE:
        ref_short = {s: decode(0, s, 0.0, window) for s in ref_streams}
        oth_long = {s: decode(1, s, 0.0, ref_window) for s in other_streams}
        for rs, ref in ref_short.items():
            for os_, sig in oth_long.items():
                if _silent(ref) or _silent(sig):
                    continue
                lag, z = gcc_phat(sig, ref, max_lag=max_offset)
                pairs.append(PairResult(rs, os_, -lag, z, z_to_confidence(z)))
    offset, conf, method = combine(pairs)
    res = SyncResult(offset, conf, method, pairs)
    if conf < LOW_CONFIDENCE:
        res.warnings.append("同期の確信度が低いため、手動で確認・調整してください。")
    # drift: measure again near the end of the overlap
    if conf >= LOW_CONFIDENCE and ref_duration and other_duration:
        best = max(res.pairs, key=lambda p: p.confidence)
        res.drift_ms_per_hour = measure_drift(decode, best.ref_stream, best.other_stream,
                                              offset, ref_duration, other_duration)
        if res.drift_ms_per_hour is not None and abs(res.drift_ms_per_hour) > 40:
            res.warnings.append(
                f"長時間でのズレを検出しました（1時間あたり約{res.drift_ms_per_hour:.0f}ms）。"
                "録画のフレームレートや音声のサンプリングを確認してください。")
    return res


def measure_drift(decode: Decoder, ref_stream: int, other_stream: int, offset: float,
                  ref_duration: float, other_duration: float, probe_len: float = 20.0,
                  search: float = 2.0) -> float | None:
    overlap_end = min(ref_duration, offset + other_duration)
    overlap_start = max(0.0, offset)
    if overlap_end - overlap_start < 4 * probe_len:
        return None
    t_ref = overlap_end - 2 * probe_len           # position in reference time
    sig = decode(1, other_stream, t_ref - offset, probe_len)
    ref = decode(0, ref_stream, t_ref - search, probe_len + 2 * search)
    if _silent(sig) or _silent(ref):
        return None
    lag, z = gcc_phat(ref, sig, max_lag=2 * search)
    if z_to_confidence(z) < 0.3:
        return None
    local_offset = (t_ref - search) + lag - (t_ref - offset)
    elapsed_h = (t_ref - overlap_start) / 3600.0
    if elapsed_h <= 0:
        return None
    return (local_offset - offset) * 1000.0 / elapsed_h


def _silent(x: np.ndarray) -> bool:
    return len(x) == 0 or float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) < 1e-4
