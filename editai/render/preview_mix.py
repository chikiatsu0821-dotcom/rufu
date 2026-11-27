"""Mixed sound for the in-app preview (D-022).

The preview player can only play one audio stream of one file, so the exact mix of
all audio tracks (track/clip volume, mute, fades, BGM ducking) is rendered in the
background with the same code as the export, and played alongside the picture.
"Solo" renders only one audio track. No Qt here: the UI wraps this in a worker.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from editai.render.ffmpeg_render import RenderError, RenderSettings, render_timeline
from editai.timeline.model import Timeline

MIX_SAMPLE_RATE = 24000


def audio_key(tl: Timeline, media_paths: dict[int, Path], solo_track_id: str | None = None) -> str:
    """Changes only when something you can HEAR changes (not for picture-only edits)."""
    audio_tracks = [t for t in tl.tracks if t.kind == "audio"]
    ids = {t.id for t in audio_tracks}
    data = {
        "solo": solo_track_id if solo_track_id in ids else None,
        "duration": round(tl.duration, 4),
        "tracks": [(t.id, t.muted, round(t.volume, 4), t.duck) for t in audio_tracks],
        "clips": sorted(
            (c.track_id, round(c.start, 4), round(c.in_point, 4), round(c.out_point, 4), c.media_id,
             c.audio_stream, c.enabled, round(c.volume, 4), round(c.fade_in, 4), round(c.fade_out, 4))
            for c in tl.clips if c.track_id in ids),
        "media": sorted((m, str(p)) for m, p in media_paths.items()),
    }
    return hashlib.sha1(json.dumps(data, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def solo_timeline(tl: Timeline, solo_track_id: str | None) -> Timeline:
    """Copy of the timeline where only the solo audio track is heard (None = unchanged copy)."""
    part = tl.model_copy(deep=True)
    if solo_track_id is None:
        return part
    for t in part.tracks:
        if t.kind == "audio":
            t.muted = t.id != solo_track_id
    return part


def build_mix(tl: Timeline, media_paths: dict[int, Path], out: Path,
              solo_track_id: str | None = None, ffmpeg: str = "ffmpeg") -> Path:
    """Render the heard sound of the whole timeline to a WAV file.

    WAV, not AAC: encoding a 3.5-hour mix to AAC took ~2.5 minutes on the test PC,
    while the mix itself took ~10 s; a WAV also seeks exactly. 24 kHz stereo keeps
    the file at ~0.35 GB per hour, which is plenty for judging the balance."""
    if tl.duration <= 0:
        raise RenderError("タイムラインが空です。")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    return render_timeline(solo_timeline(tl, solo_track_id), media_paths, out,
                           RenderSettings(audio_only=True, sample_rate=MIX_SAMPLE_RATE), ffmpeg)
