"""Hand-off package for CapCut (no public API is assumed).

Creates a NEW folder (never touches sources):
  01_video.mp4            edited picture + full mix (optionally burned subtitles)
  02_video_noaudio.mp4    edited picture only (to combine with stems)
  audio/NN_<group>.wav    timeline-aligned stems (start at 0 - drop at the timeline start)
  subtitles.srt / subtitles_speaker.srt
  markers.csv             cut points, highlights, view switches
  README_CapCut.txt       how to import
"""

from __future__ import annotations

import csv
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from editai.render.ffmpeg_render import RenderSettings, render_timeline
from editai.subtitles.model import get_subs
from editai.subtitles.srt import write_srt
from editai.timeline.model import Timeline


class ExportError(RuntimeError):
    pass


@dataclass
class ExportOptions:
    video: bool = True
    video_without_audio: bool = True
    stems: bool = True
    stem_mode: str = "role"          # "role" (voice/game/bgm/se) | "track" (every track)
    subtitles: bool = True
    burn_subtitles: bool = False
    markers: bool = True
    settings: RenderSettings = field(default_factory=RenderSettings)


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "track"


def stem_groups(tl: Timeline, mode: str) -> dict[str, list[str]]:
    """name -> track ids. Muted tracks are excluded (they are muted in the edit too)."""
    audio = [t for t in tl.tracks_of("audio") if not t.muted]
    if mode == "track":
        return {t.name: [t.id] for t in audio}
    groups: dict[str, list[str]] = {}
    for t in audio:
        if t.name.startswith("BGM"):
            g = "BGM"
        elif t.name.startswith("効果音"):
            g = "効果音"
        elif t.role == "game":
            g = "ゲーム音"
        elif t.role in ("mic", "discord"):
            g = "声"
        else:
            g = "その他の音声"
        groups.setdefault(g, []).append(t.id)
    return groups


def only_tracks(tl: Timeline, track_ids: list[str], keep_video: bool) -> Timeline:
    part = tl.model_copy(deep=True)
    keep = set(track_ids)
    for t in part.tracks:
        if t.kind == "audio" and t.id not in keep:
            t.muted = True
        if t.kind == "video" and not keep_video:
            t.muted = True
    return part


def export_package(tl: Timeline, media_paths: dict[int, Path], out_dir: Path, opts: ExportOptions,
                   ffmpeg: str | None = None, progress=None, cancel: threading.Event | None = None,
                   names: dict[str, str] | None = None) -> list[Path]:
    out_dir = Path(out_dir)
    sources = {Path(p).resolve() for p in media_paths.values()}
    if any(src.parent == out_dir.resolve() for src in sources):
        raise ExportError("元素材と同じフォルダには書き出せません。別のフォルダを選んでください。")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ExportError("書き出し先のフォルダが空ではありません（上書き防止）。新しいフォルダを選んでください。")
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    jobs: list[tuple[str, Timeline, Path, RenderSettings]] = []
    s = opts.settings
    if opts.video:
        jobs.append(("video", tl, out_dir / "01_video.mp4",
                     RenderSettings(**{**s.__dict__, "burn_subtitles": opts.burn_subtitles})))
    if opts.video_without_audio:
        silent = only_tracks(tl, [], keep_video=True)
        jobs.append(("video_noaudio", silent, out_dir / "02_video_noaudio.mp4",
                     RenderSettings(**{**s.__dict__, "burn_subtitles": opts.burn_subtitles})))
    if opts.stems:
        (out_dir / "audio").mkdir(exist_ok=True)
        for i, (g, ids) in enumerate(stem_groups(tl, opts.stem_mode).items(), start=1):
            part = only_tracks(tl, ids, keep_video=False)
            jobs.append((g, part, out_dir / "audio" / f"{i:02d}_{_safe(g)}.wav",
                         RenderSettings(**{**s.__dict__, "audio_only": True})))
    for k, (_label, t, path, rs) in enumerate(jobs):
        if cancel is not None and cancel.is_set():
            raise ExportError("書き出しを中止しました。")

        def prog(f, k=k):
            if progress:
                progress((k + f) / max(1, len(jobs)))
        written.append(render_timeline(t, media_paths, path, rs, ffmpeg, prog, cancel))
    subs = get_subs(tl).cues
    if opts.subtitles and subs:
        written.append(write_srt(out_dir / "subtitles.srt", subs))
        written.append(write_srt(out_dir / "subtitles_speaker.srt", subs, include_speaker=True))
    if opts.markers:
        written.append(write_markers(tl, out_dir / "markers.csv", names or {}))
    written.append(write_readme(out_dir, written, tl.duration))
    if progress:
        progress(1.0)
    return written


def write_markers(tl: Timeline, path: Path, names: dict[str, str]) -> Path:
    from editai.multicam import ops as mops

    rows = []
    for tr in tl.tracks_of("video")[:1]:
        cl = tl.clips_on(tr.id)
        for a, b in zip(cl, cl[1:]):
            if abs(a.end - b.start) < 1e-3:
                rows.append((a.end, "編集点", ""))
    for a, _b, mid in mops.program_switches(tl)[1:]:
        rows.append((a, "視点切り替え", names.get(mid or "", "")))
    for c in get_subs(tl).cues:
        rows.append((c.start, "字幕", f"{c.speaker}: {c.text}" if c.speaker else c.text))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["時間(秒)", "時間", "種類", "内容"])
        for t, kind, text in sorted(rows):
            m, sec = divmod(t, 60)
            w.writerow([f"{t:.3f}", f"{int(m):02d}:{sec:06.3f}", kind, text])
    return path


def write_readme(out_dir: Path, files: list[Path], duration: float) -> Path:
    lines = [
        "Edit AI → CapCut 受け渡しパッケージ",
        "",
        f"長さ: {duration:.2f} 秒",
        "",
        "■ 使い方（CapCut デスクトップ版）",
        "1. CapCut で新しいプロジェクトを作成します。",
        "2. 「01_video.mp4」をタイムラインの先頭（0秒）に置くと、編集済みの映像と音声がそのまま使えます。",
        "   音声を個別に調整したい場合は「02_video_noaudio.mp4」と audio フォルダの WAV を、すべて 0 秒の位置に",
        "   並べてください（すべて同じ長さで、タイミングがそろっています）。",
        "3. 字幕は「テキスト」→「字幕をインポート」などから subtitles.srt を読み込みます",
        "   （メニューの名前は CapCut のバージョンによって異なります）。",
        "4. markers.csv には編集点・視点切り替え・字幕の時間が入っています（参考用）。",
        "",
        "※ CapCut のプロジェクトファイルへは書き込みません（安全性を確認できるまで無効）。",
        "※ 元の動画・音声ファイルは変更していません。",
        "",
        "■ ファイル一覧",
    ]
    lines += [f"- {p.relative_to(out_dir) if p.is_relative_to(out_dir) else p}" for p in files]
    path = out_dir / "README_CapCut.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    return path
