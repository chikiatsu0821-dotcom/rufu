"""Transcription with faster-whisper (optional dependency).

- Model names come from faster-whisper itself (never invented here).
- A model is downloaded ONLY when the caller passes allow_download=True, which the
  UI does after asking the user. Otherwise only locally cached models are used.
- Uses the shared GPU lock, so Whisper and the LLM never run on the GPU together.
- Audio is processed in chunks so long recordings do not need huge memory.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from editai.ai.resources import GPU_LOCK
from editai.audio.extract import decode_audio
from editai.subtitles.model import Cue
from editai.timeline.model import Timeline

SR = 16000
CHUNK = 600.0  # seconds


class TranscribeError(RuntimeError):
    pass


def whisper_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("faster_whisper") is not None


def available_models() -> list[str]:
    try:
        from faster_whisper.utils import available_models as am
        return list(am())
    except ImportError:
        return []


def model_cached(name: str, download_root: Path | None) -> bool:
    try:
        from faster_whisper.utils import download_model
        download_model(name, local_files_only=True,
                       cache_dir=str(download_root) if download_root else None)
        return True
    except Exception:
        return False


@dataclass
class Segment:
    start: float
    end: float
    text: str


_model_cache: dict[tuple, object] = {}


def load_model(name: str, use_gpu: bool, download_root: Path | None, allow_download: bool):
    if not whisper_available():
        raise TranscribeError("faster-whisper がインストールされていません（pip install faster-whisper）。")
    if name not in available_models():
        raise TranscribeError(f"「{name}」は faster-whisper のモデル一覧にありません。")
    if not allow_download and not model_cached(name, download_root):
        raise TranscribeError(f"モデル「{name}」がまだダウンロードされていません。")
    from faster_whisper import WhisperModel

    key = (name, use_gpu, str(download_root))
    if key in _model_cache:
        return _model_cache[key], use_gpu
    root = str(download_root) if download_root else None
    if use_gpu:
        try:
            m = WhisperModel(name, device="cuda", compute_type="float16", download_root=root,
                             local_files_only=not allow_download)
            _model_cache.clear()
            _model_cache[key] = m
            return m, True
        except Exception:
            use_gpu = False   # no CUDA / not enough VRAM -> CPU fallback
    m = WhisperModel(name, device="cpu", compute_type="int8", download_root=root,
                     local_files_only=not allow_download)
    _model_cache.clear()
    _model_cache[(name, False, str(download_root))] = m
    return m, False


def unload_models() -> None:
    _model_cache.clear()


def transcribe_array(audio: np.ndarray, model, language: str | None = "ja",
                     progress: Callable[[float], None] | None = None,
                     cancel: threading.Event | None = None, base_offset: float = 0.0,
                     total: float | None = None) -> list[Segment]:
    total = total or len(audio) / SR
    out: list[Segment] = []
    for i in range(0, len(audio), int(CHUNK * SR)):
        chunk = audio[i:i + int(CHUNK * SR)]
        t0 = i / SR
        segments, _info = model.transcribe(chunk, language=language, vad_filter=True,
                                           beam_size=5, condition_on_previous_text=False)
        for s in segments:
            if cancel is not None and cancel.is_set():
                raise TranscribeError("文字起こしを中止しました。")
            text = s.text.strip()
            if text:
                out.append(Segment(base_offset + t0 + s.start, base_offset + t0 + s.end, text))
            if progress:
                progress(min(1.0, (t0 + s.end) / total))
    return out


@dataclass
class TrackJob:
    """Transcribe one timeline audio track; results are mapped onto the timeline."""
    speaker: str
    pieces: list[tuple[Path, int, float, float, float]]  # (path, stream, in, out, timeline_start)


def jobs_for_tracks(tl: Timeline, track_ids: list[str], media_paths: dict[int, Path],
                    speaker_names: dict[str, str]) -> list[TrackJob]:
    jobs = []
    for tid in track_ids:
        tr = tl.track(tid)
        pieces = [(media_paths[c.media_id], c.audio_stream or 0, c.in_point, c.out_point, c.start)
                  for c in tl.clips_on(tid) if c.enabled and c.media_id in media_paths]
        if pieces:
            jobs.append(TrackJob(speaker_names.get(tid, tr.name), pieces))
    return jobs


def run_jobs(jobs: list[TrackJob], model_name: str, use_gpu: bool, download_root: Path | None,
             allow_download: bool, language: str | None = "ja", ffmpeg: str | None = None,
             progress: Callable[[float], None] | None = None,
             cancel: threading.Event | None = None) -> tuple[list[Cue], bool]:
    """Returns (cues in timeline time, used_gpu)."""
    total = sum(p[3] - p[2] for j in jobs for p in j.pieces) or 1.0
    done = 0.0
    cues: list[Cue] = []
    with GPU_LOCK.acquire("whisper"):
        model, used_gpu = load_model(model_name, use_gpu, download_root, allow_download)
        for job in jobs:
            for path, stream, a, b, tl_start in job.pieces:
                if cancel is not None and cancel.is_set():
                    raise TranscribeError("文字起こしを中止しました。")
                audio = decode_audio(path, stream, SR, a, b - a, ffmpeg)

                def prog(f, base=done, span=b - a):
                    if progress:
                        progress(min(1.0, (base + f * span) / total))
                segs = transcribe_array(audio, model, language, prog, cancel)
                for s in segs:
                    st, en = tl_start + s.start, tl_start + min(s.end, b - a)
                    if en - st > 0.05:
                        cues.append(Cue(start=st, end=en, text=s.text, speaker=job.speaker,
                                        speaker_confidence=0.9))
                done += b - a
    if progress:
        progress(1.0)
    return sorted(cues, key=lambda c: c.start), used_gpu
