"""Render a Timeline to a new media file with FFmpeg (non-destructive).

- One input per *segment* (fast input seeking with -ss/-t), filter graph written
  to a script file (keeps the command line short on Windows).
- Long timelines are rendered in chunks and joined with the concat demuxer.
- The output path may never be one of the source files.
"""

from __future__ import annotations

import functools
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from editai.timeline.model import EPS, Timeline

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
MAX_INPUTS_PER_CHUNK = 60


class RenderError(RuntimeError):
    pass


# FFmpeg 7.0 added "-/filter_complex <file>" and deprecated "-filter_complex_script";
# FFmpeg 8.0 removed the old option. Pick the one the installed build understands.
NEW_SCRIPT_OPTION = "-/filter_complex"
OLD_SCRIPT_OPTION = "-filter_complex_script"


@functools.lru_cache(maxsize=8)
def ffmpeg_major_version(exe: str) -> int | None:
    """Major version of an ffmpeg executable, or None if unknown (e.g. git builds)."""
    try:
        r = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10,
                           creationflags=_CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"ffmpeg version n?(\d+)\.", r.stdout)
    return int(m.group(1)) if m else None


def filter_script_option(major: int | None) -> str:
    """Option that reads a filter graph from a file. Unknown versions are treated as new."""
    return OLD_SCRIPT_OPTION if major is not None and major < 7 else NEW_SCRIPT_OPTION


@dataclass
class RenderSettings:
    width: int = 1280
    height: int = 720
    fps: float = 30.0
    video_codec: str = "libx264"
    crf: int = 23
    preset: str = "veryfast"
    audio_bitrate: str = "192k"
    sample_rate: int = 48000
    burn_subtitles: bool = False
    audio_only: bool = False      # WAV stem (e.g. one track group for CapCut)

    @classmethod
    def preview(cls) -> "RenderSettings":
        return cls(width=960, height=540, crf=28, preset="ultrafast", audio_bitrate="128k")


@dataclass
class VideoSeg:
    t0: float
    t1: float
    media_id: int | None   # None = black
    src_in: float = 0.0


@dataclass
class AudioPiece:
    media_id: int
    stream: int
    t0: float              # timeline start (within range)
    src_in: float
    dur: float
    gain: float
    fade_in: float
    fade_out: float
    duck: bool = False


def video_segments(tl: Timeline, t0: float, t1: float) -> list[VideoSeg]:
    """Flatten the visible video into consecutive segments covering [t0, t1)."""
    cuts = {t0, t1}
    for c in tl.clips:
        if tl.track(c.track_id).kind != "video":
            continue
        for x in (c.start, c.end):
            if t0 < x < t1:
                cuts.add(x)
    pts = sorted(cuts)
    segs: list[VideoSeg] = []
    for a, b in zip(pts, pts[1:]):
        if b - a < EPS:
            continue
        c = tl.video_clip_at((a + b) / 2)
        seg = VideoSeg(a, b, c.media_id if c else None, c.source_time(a) if c else 0.0)
        prev = segs[-1] if segs else None
        if (prev and prev.media_id == seg.media_id and
                (seg.media_id is None or abs(prev.src_in + (prev.t1 - prev.t0) - seg.src_in) < 1e-4)):
            prev.t1 = b  # merge continuous pieces
        else:
            segs.append(seg)
    return segs


def audio_pieces(tl: Timeline, t0: float, t1: float) -> list[AudioPiece]:
    out = []
    for c in tl.clips:
        tr = tl.track(c.track_id)
        if tr.kind != "audio" or tr.muted or not c.enabled or c.audio_stream is None:
            continue
        a, b = max(c.start, t0), min(c.end, t1)
        if b - a <= EPS:
            continue
        out.append(AudioPiece(
            media_id=c.media_id, stream=c.audio_stream, t0=a - t0, src_in=c.source_time(a),
            dur=b - a, gain=c.volume * tr.volume,
            fade_in=c.fade_in if c.start >= t0 - EPS else 0.0,
            fade_out=c.fade_out if c.end <= t1 + EPS else 0.0,
            duck=tr.duck,
        ))
    return out


def _fmt(x: float) -> str:
    return f"{x:.6f}".rstrip("0").rstrip(".") or "0"


def build_chunk(tl: Timeline, media_paths: dict[int, Path], t0: float, t1: float,
                s: RenderSettings, out: Path, script: Path,
                script_option: str = NEW_SCRIPT_OPTION, video_only: bool = False) -> list[str]:
    """Return ffmpeg args (without the executable) rendering [t0, t1) to out.
    video_only=True renders the picture without sound (render_timeline muxes the sound
    from a separate audio-only pass; see D-021)."""
    inputs: list[str] = []
    filters: list[str] = []
    n_in = 0
    vlabels = []
    for i, seg in enumerate([] if s.audio_only else video_segments(tl, t0, t1)):
        dur = seg.t1 - seg.t0
        lab = f"v{i}"
        if seg.media_id is None:
            filters.append(f"color=c=black:s={s.width}x{s.height}:r={_fmt(s.fps)}:d={_fmt(dur)},"
                           f"format=yuv420p,setsar=1[{lab}]")
        else:
            inputs += ["-ss", _fmt(seg.src_in), "-t", _fmt(dur), "-i", str(media_paths[seg.media_id])]
            filters.append(
                f"[{n_in}:v:0]scale={s.width}:{s.height}:force_original_aspect_ratio=decrease,"
                f"pad={s.width}:{s.height}:(ow-iw)/2:(oh-ih)/2,fps={_fmt(s.fps)},setsar=1,"
                # tpad: a source that ends a few frames early must not shorten the segment,
                # or every later segment would slide earlier (picture/sound drift).
                f"format=yuv420p,tpad=stop_mode=clone:stop_duration={_fmt(dur)},"
                f"trim=duration={_fmt(dur)},setpts=PTS-STARTPTS[{lab}]")
            n_in += 1
        vlabels.append(f"[{lab}]")
    total = t1 - t0
    vpost = ""
    from editai.effects.model import get_effects
    from editai.effects.render import effect_filters
    eff = [] if s.audio_only else effect_filters(get_effects(tl), t0, t1, s.width, s.height, s.fps)
    if eff:
        vpost += "," + ",".join(eff)
    if s.burn_subtitles and not s.audio_only:
        from editai.subtitles.ass import write_ass
        from editai.subtitles.model import get_subs
        subs = get_subs(tl)
        if subs.cues:
            # shift cues into this chunk's local time
            for c in subs.cues:
                c.start, c.end = c.start - t0, c.end - t0
            subs.cues = [c for c in subs.cues if c.end > 0 and c.start < total]
            ass = write_ass(script.with_suffix(".ass"), subs, s.width, s.height)
            esc = ass.as_posix().replace(":", "\\:").replace("'", "\\'")
            vpost += f",subtitles='{esc}'"
    if s.audio_only:
        pass
    elif len(vlabels) == 1:
        filters.append(f"{vlabels[0]}null{vpost}[vout]")
    else:
        filters.append(f"{''.join(vlabels)}concat=n={len(vlabels)}:v=1:a=0{vpost}[vout]")

    if video_only and not s.audio_only:
        script.write_text(";\n".join(filters), encoding="utf-8")
        return ["-hide_banner", "-nostdin", "-y", *inputs, script_option, str(script),
                "-map", "[vout]", "-an",
                "-c:v", s.video_codec, "-preset", s.preset, "-crf", str(s.crf), "-pix_fmt", "yuv420p",
                "-r", _fmt(s.fps), "-t", _fmt(total),
                "-progress", "pipe:1", "-nostats", str(out)]

    main_l, duck_l = [], []
    for k, ap in enumerate(audio_pieces(tl, t0, t1)):
        inputs += ["-ss", _fmt(ap.src_in), "-t", _fmt(ap.dur), "-i", str(media_paths[ap.media_id])]
        chain = (f"[{n_in}:a:{ap.stream}]aresample={s.sample_rate},"
                 f"aformat=channel_layouts=stereo,atrim=duration={_fmt(ap.dur)},"
                 f"asetpts=PTS-STARTPTS,volume={_fmt(ap.gain)}")
        if ap.fade_in > 0:
            chain += f",afade=t=in:st=0:d={_fmt(min(ap.fade_in, ap.dur))}"
        if ap.fade_out > 0:
            fo = min(ap.fade_out, ap.dur)
            chain += f",afade=t=out:st={_fmt(ap.dur - fo)}:d={_fmt(fo)}"
        delay = int(round(ap.t0 * 1000))
        if delay > 0:
            # FFmpeg 9 keeps the old timestamps on adelay's output, and amix then drops the
            # delayed piece (the chunk ends early and its last sentence goes missing).
            # Renumber the timestamps from the sample count so amix sees the delay. (D-021)
            chain += f",adelay={delay}:all=1,asetpts=N/SR/TB"
        filters.append(chain + f"[a{k}]")
        (duck_l if ap.duck else main_l).append(f"[a{k}]")
        n_in += 1

    def mix(labels: list[str], out: str) -> None:
        if len(labels) > 1:
            filters.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[{out}]")
        else:
            filters.append(f"{labels[0]}anull[{out}]")

    tail = f"apad,atrim=duration={_fmt(total)}[aout]"
    if main_l and duck_l:
        mix(main_l, "main")
        mix(duck_l, "bgm")
        # BGM ducking: compress the music while voices / game sounds are present
        filters.append("[main]asplit=2[m1][msc]")
        filters.append("[bgm][msc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[bgmd]")
        filters.append(f"[m1][bgmd]amix=inputs=2:normalize=0:duration=longest,{tail}")
    elif main_l or duck_l:
        mix(main_l or duck_l, "mixed")
        filters.append(f"[mixed]{tail}")
    else:
        filters.append(f"anullsrc=r={s.sample_rate}:cl=stereo,atrim=duration={_fmt(total)}[aout]")

    script.write_text(";\n".join(filters), encoding="utf-8")
    if s.audio_only:
        return ["-hide_banner", "-nostdin", "-y", *inputs, script_option, str(script),
                "-map", "[aout]", "-c:a", "pcm_s16le", "-ar", str(s.sample_rate), "-t", _fmt(total),
                "-progress", "pipe:1", "-nostats", str(out)]
    return ["-hide_banner", "-nostdin", "-y", *inputs,
            script_option, str(script),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", s.video_codec, "-preset", s.preset, "-crf", str(s.crf), "-pix_fmt", "yuv420p",
            "-r", _fmt(s.fps),
            "-c:a", "aac", "-b:a", s.audio_bitrate, "-ar", str(s.sample_rate),
            "-t", _fmt(total), "-movflags", "+faststart",
            "-progress", "pipe:1", "-nostats", str(out)]


def chunk_ranges(tl: Timeline, max_inputs: int = MAX_INPUTS_PER_CHUNK) -> list[tuple[float, float]]:
    """Split [0, duration) so each chunk needs at most ~max_inputs inputs."""
    dur = tl.duration
    if dur <= 0:
        return []
    bounds = sorted({0.0, dur, *(x for c in tl.clips for x in (c.start, c.end) if 0 < x < dur)})
    ranges: list[tuple[float, float]] = []
    a, last_ok = 0.0, None
    for b in bounds[1:]:
        n = len(video_segments(tl, a, b)) + len(audio_pieces(tl, a, b))
        if n > max_inputs and last_ok is not None and last_ok > a:
            ranges.append((a, last_ok))
            a = last_ok
        last_ok = b
    ranges.append((a, dur))
    return ranges


def render_timeline(tl: Timeline, media_paths: dict[int, Path], out: Path,
                    settings: RenderSettings | None = None, ffmpeg: str | None = None,
                    progress: Callable[[float], None] | None = None,
                    cancel: threading.Event | None = None) -> Path:
    s = settings or RenderSettings()
    # Safety checks first: never touch a source file, whatever else is wrong.
    out = Path(out).resolve()
    sources = {Path(p).resolve() for p in media_paths.values()}
    if out in sources:
        raise RenderError("書き出し先が元素材と同じです。元ファイルは上書きできません。")
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe:
        raise RenderError("ffmpeg が見つかりません。")
    if tl.duration <= 0:
        raise RenderError("タイムラインが空です。")
    script_option = filter_script_option(ffmpeg_major_version(exe))
    used = {c.media_id for c in tl.clips}
    missing = [str(media_paths.get(m, m)) for m in used
               if m not in media_paths or not Path(media_paths[m]).exists()]
    if missing:
        raise RenderError("見つからない素材があります: " + ", ".join(missing[:5]))
    out.parent.mkdir(parents=True, exist_ok=True)
    total = tl.duration
    ranges = chunk_ranges(tl)
    # Picture and sound are rendered in separate passes and muxed at the end (D-021):
    # FFmpeg 9 can stall for good when one process decodes many pieces of both, and
    # joining the sound as sample-exact WAV avoids AAC gaps at chunk borders.
    a_set = replace(s, audio_only=True)
    v_share = 0.0 if s.audio_only else 0.85

    def report(base: float, share: float, sec: float) -> None:
        if progress:
            progress(min(1.0, base + share * sec / total))

    def pass_(kind: str, tmpdir: Path, single_out: Path | None) -> Path:
        ext = ".wav" if kind == "audio" else ".mp4"
        base, share = (0.0, v_share) if kind == "video" else (v_share, (1.0 - v_share) * 0.9)
        parts, done = [], 0.0
        for i, (a, b) in enumerate(ranges):
            part = single_out if (single_out and len(ranges) == 1) else tmpdir / f"{kind}{i:04d}{ext}"
            args = build_chunk(tl, media_paths, a, b, a_set if kind == "audio" else s, part,
                               tmpdir / f"{kind}_graph{i}.txt", script_option,
                               video_only=kind == "video")
            _run_ffmpeg([exe, *args], lambda sec, d=done: report(base, share, d + sec), cancel)
            done += b - a
            parts.append(part)
        if len(parts) == 1:
            return parts[0]
        joined = single_out or tmpdir / f"{kind}_all{ext}"
        lst = tmpdir / f"{kind}_list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        _run_ffmpeg([exe, "-hide_banner", "-nostdin", "-y", "-f", "concat", "-safe", "0",
                     "-i", str(lst), "-c", "copy", "-progress", "pipe:1", "-nostats", str(joined)],
                    None, cancel)
        return joined

    with tempfile.TemporaryDirectory(prefix="editai_render_") as tmp:
        tmpdir = Path(tmp)
        if s.audio_only:
            pass_("audio", tmpdir, out)
        else:
            video = pass_("video", tmpdir, None)
            sound = pass_("audio", tmpdir, None)
            _run_ffmpeg([exe, "-hide_banner", "-nostdin", "-y", "-i", str(video), "-i", str(sound),
                         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                         "-c:a", "aac", "-b:a", s.audio_bitrate, "-ar", str(s.sample_rate),
                         "-t", _fmt(total), "-movflags", "+faststart",
                         "-progress", "pipe:1", "-nostats", str(out)], None, cancel)
    if progress:
        progress(1.0)
    return out


def _run_ffmpeg(cmd: list[str], on_time: Callable[[float], None] | None,
                cancel: threading.Event | None) -> None:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=_CREATE_NO_WINDOW)
    err_lines: list[str] = []
    t = threading.Thread(target=lambda: err_lines.extend(proc.stderr), daemon=True)
    t.start()
    assert proc.stdout is not None
    for line in proc.stdout:
        if cancel is not None and cancel.is_set():
            proc.kill()
            proc.wait()
            raise RenderError("書き出しを中止しました。")
        if line.startswith("out_time_us=") and on_time:
            try:
                on_time(int(line.split("=", 1)[1]) / 1e6)
            except ValueError:
                pass
    proc.wait()
    t.join(timeout=2)
    if proc.returncode != 0:
        raise RenderError("FFmpeg が失敗しました: " + "".join(err_lines[-8:])[-800:])
