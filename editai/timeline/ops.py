"""Pure editing operations on a Timeline.

Every function mutates the given timeline in place and raises EditError when an
operation would be invalid (overlap, out of source range, locked track ...).
Callers (EditSession) snapshot the timeline first so failures leave no trace.
"""

from __future__ import annotations

from collections.abc import Iterable

from editai.timeline.model import EPS, Clip, Timeline, Track, new_id

MIN_CLIP = 1.0 / 120  # shortest allowed clip (seconds)

# Time-anchored data stored in Timeline.meta (subtitles, effects, markers ...)
# registers a hook here so ripple cuts keep it in sync: hook(tl, t0, t1, ripple)
RANGE_DELETE_HOOKS: list = []


class EditError(ValueError):
    pass


# --------------------------------------------------------------------- tracks
def ensure_track(tl: Timeline, kind: str, index: int) -> Track:
    """Return the index-th track of a kind, creating V1/V2.. or A1/A2.. as needed."""
    existing = tl.tracks_of(kind)  # type: ignore[arg-type]
    while len(existing) <= index:
        prefix = "V" if kind == "video" else "A"
        t = Track(kind=kind, name=f"{prefix}{len(existing) + 1}")  # type: ignore[arg-type]
        tl.tracks.append(t)
        existing.append(t)
    return existing[index]


def _check_unlocked(tl: Timeline, clips: Iterable[Clip]) -> None:
    for c in clips:
        if tl.track(c.track_id).locked:
            raise EditError(f"トラック「{tl.track(c.track_id).name}」はロックされています。")


def _overlaps(tl: Timeline, track_id: str, start: float, end: float, ignore: set[str]) -> bool:
    for c in tl.clips_on(track_id):
        if c.id in ignore:
            continue
        if start < c.end - EPS and end > c.start + EPS:
            return True
    return False


def _first_free_start(tl: Timeline, track_ids: list[str]) -> float:
    return max((c.end for c in tl.clips if c.track_id in track_ids), default=0.0)


# ---------------------------------------------------------------------- add
def add_media(tl: Timeline, media_id: int, kind: str, duration: float, audio_streams: int,
              at: float | None = None, video_track: int = 0, first_audio_track: int = 0,
              label: str = "") -> list[Clip]:
    """Place a media item. Video media gets one video clip + one audio clip per stream,
    all linked in one group. Returns created clips."""
    if duration is None or duration <= MIN_CLIP:
        raise EditError("長さが不明、または短すぎる素材は配置できません。")
    group = new_id()
    targets: list[tuple[Track, int | None]] = []
    if kind == "video":
        targets.append((ensure_track(tl, "video", video_track), None))
    for i in range(audio_streams):
        targets.append((ensure_track(tl, "audio", first_audio_track + i), i))
    if not targets:
        raise EditError("配置できる映像・音声がありません。")
    track_ids = [t.id for t, _ in targets]
    start = _first_free_start(tl, track_ids) if at is None else max(0.0, at)
    for tr, _ in targets:
        if tr.locked:
            raise EditError(f"トラック「{tr.name}」はロックされています。")
        if _overlaps(tl, tr.id, start, start + duration, set()):
            raise EditError("配置先に別のクリップがあります。空いている位置を指定してください。")
    created = []
    for tr, stream in targets:
        c = Clip(track_id=tr.id, media_id=media_id, start=start, in_point=0.0,
                 out_point=duration, audio_stream=stream,
                 group_id=group if len(targets) > 1 else None, label=label)
        tl.clips.append(c)
        created.append(c)
    return created


# -------------------------------------------------------------------- split
def split_clip(tl: Timeline, clip_id: str, t: float) -> tuple[Clip, Clip] | None:
    c = tl.clip(clip_id)
    if not (c.start + MIN_CLIP < t < c.end - MIN_CLIP):
        return None
    _check_unlocked(tl, [c])
    right = c.model_copy(update={"id": new_id(), "start": t, "in_point": c.source_time(t),
                                 "fade_in": 0.0})
    c.out_point = c.source_time(t)
    c.fade_out = 0.0
    tl.clips.append(right)
    return c, right


def split_at(tl: Timeline, t: float, clip_ids: list[str] | None = None) -> int:
    """Split clips under time t. With clip_ids, only those (and linked) clips.
    Linked groups stay linked on each side (left keeps group, right gets a new one)."""
    if clip_ids:
        candidates = tl.group_members(clip_ids)
    else:
        candidates = [c for c in tl.clips if not tl.track(c.track_id).locked]
    candidates = [c for c in candidates if c.contains(t)]
    new_groups: dict[str, str] = {}
    n = 0
    for c in candidates:
        res = split_clip(tl, c.id, t)
        if res:
            n += 1
            right = res[1]
            if right.group_id:
                right.group_id = new_groups.setdefault(right.group_id, new_id())
    if n == 0:
        raise EditError("再生位置にクリップがないため分割できません。")
    return n


# ------------------------------------------------------------------- delete
def delete_clips(tl: Timeline, clip_ids: list[str], linked: bool = True) -> int:
    targets = tl.group_members(clip_ids) if linked else [tl.clip(i) for i in clip_ids]
    _check_unlocked(tl, targets)
    ids = {c.id for c in targets}
    tl.clips = [c for c in tl.clips if c.id not in ids]
    return len(ids)


def delete_range(tl: Timeline, t0: float, t1: float, ripple: bool = True) -> float:
    """Remove [t0, t1) from every unlocked track. With ripple, later clips shift left
    so no gap remains (keeps all tracks in sync). Returns removed duration."""
    if t1 - t0 <= MIN_CLIP:
        raise EditError("削除する範囲が短すぎます。")
    if ripple and any(tr.locked for tr in tl.tracks):
        raise EditError("ロックされたトラックがあるため、詰めて削除できません（同期がずれるため）。")
    for c in list(tl.clips):
        if tl.track(c.track_id).locked:
            continue
        if c.contains(t0):
            split_clip(tl, c.id, t0)
    for c in list(tl.clips):
        if tl.track(c.track_id).locked:
            continue
        if c.contains(t1):
            split_clip(tl, c.id, t1)
    keep = []
    for c in tl.clips:
        inside = c.start >= t0 - EPS and c.end <= t1 + EPS
        if inside and not tl.track(c.track_id).locked:
            continue
        keep.append(c)
    tl.clips = keep
    if ripple:
        d = t1 - t0
        for c in tl.clips:
            if c.start >= t1 - EPS:
                c.start = max(0.0, c.start - d)
    for hook in RANGE_DELETE_HOOKS:
        hook(tl, t0, t1, ripple)
    return t1 - t0


def remap_interval(a: float, b: float, t0: float, t1: float, ripple: bool) -> tuple[float, float] | None:
    """Where does [a, b) end up after deleting [t0, t1)? None if fully removed."""
    d = (t1 - t0) if ripple else 0.0
    if b <= t0 + EPS:
        return a, b
    if a >= t1 - EPS:
        return a - d, b - d
    if a >= t0 - EPS and b <= t1 + EPS:
        return None
    na = a if a < t0 else t0 if ripple else t1
    nb = b - d if b > t1 else t0
    if nb - na <= EPS:
        return None
    return na, nb


# --------------------------------------------------------------------- move
def move_clips(tl: Timeline, clip_ids: list[str], delta: float,
               target_track_id: str | None = None) -> None:
    """Move clips (and linked clips) by delta seconds. Optionally move a single
    unlinked clip to another track of the same kind. Rejects overlaps."""
    clips = tl.group_members(clip_ids)
    _check_unlocked(tl, clips)
    if min(c.start for c in clips) + delta < -EPS:
        delta = -min(c.start for c in clips)
    moving = {c.id for c in clips}
    new_track: dict[str, str] = {}
    if target_track_id is not None:
        if len(clips) != 1:
            raise EditError("リンクされたクリップは別トラックへ移動できません。リンクを解除してください。")
        tgt = tl.track(target_track_id)
        if tgt.kind != tl.track(clips[0].track_id).kind or tgt.locked:
            raise EditError("このトラックには移動できません。")
        new_track[clips[0].id] = target_track_id
    for c in clips:
        tr = new_track.get(c.id, c.track_id)
        if _overlaps(tl, tr, c.start + delta, c.end + delta, moving):
            raise EditError("移動先に別のクリップがあります。")
    for c in clips:
        c.start = max(0.0, c.start + delta)
        if c.id in new_track:
            c.track_id = new_track[c.id]


# --------------------------------------------------------------------- trim
def trim_clip(tl: Timeline, clip_id: str, edge: str, new_time: float,
              source_duration: float | None, linked: bool = True) -> None:
    """Move a clip edge ('start' or 'end') to timeline time new_time.
    Bounded by source range and neighbouring clips. Linked clips trim together."""
    base = tl.clip(clip_id)
    clips = tl.group_members([clip_id]) if linked else [base]
    _check_unlocked(tl, clips)
    # compute delta from the base clip and apply the same to all linked clips
    if edge == "start":
        delta = new_time - base.start
        for c in clips:
            new_in = c.in_point + delta
            if new_in < -EPS:
                delta = max(delta, -c.in_point)
            if c.duration - delta < MIN_CLIP:
                delta = c.duration - MIN_CLIP
        for c in clips:
            if _overlaps(tl, c.track_id, c.start + delta, c.end, {x.id for x in clips}):
                raise EditError("隣のクリップと重なるためトリミングできません。")
        for c in clips:
            c.start += delta
            c.in_point += delta
    elif edge == "end":
        delta = new_time - base.end
        for c in clips:
            if source_duration is not None and c.out_point + delta > source_duration + EPS:
                delta = min(delta, source_duration - c.out_point)
            if c.duration + delta < MIN_CLIP:
                delta = MIN_CLIP - c.duration
        for c in clips:
            if _overlaps(tl, c.track_id, c.start, c.end + delta, {x.id for x in clips}):
                raise EditError("隣のクリップと重なるためトリミングできません。")
        for c in clips:
            c.out_point += delta
    else:
        raise EditError(f"unknown edge: {edge}")


# --------------------------------------------------------------------- join
def join_clips(tl: Timeline, left_id: str, right_id: str) -> Clip:
    """Join two adjacent clips that come from one continuous piece of the same source."""
    a, b = tl.clip(left_id), tl.clip(right_id)
    if a.start > b.start:
        a, b = b, a
    ok = (a.track_id == b.track_id and a.media_id == b.media_id
          and a.audio_stream == b.audio_stream
          and abs(a.end - b.start) < 1e-3 and abs(a.out_point - b.in_point) < 1e-3)
    if not ok:
        raise EditError("連続した同じ素材のクリップだけ結合できます。")
    _check_unlocked(tl, [a, b])
    a.out_point = b.out_point
    a.fade_out = b.fade_out
    tl.clips = [c for c in tl.clips if c.id != b.id]
    return a


def unlink(tl: Timeline, clip_ids: list[str]) -> None:
    for c in tl.group_members(clip_ids):
        c.group_id = None


def set_clip_props(tl: Timeline, clip_ids: list[str], **props) -> None:
    allowed = {"enabled", "volume", "fade_in", "fade_out", "label"}
    bad = set(props) - allowed
    if bad:
        raise EditError(f"変更できない項目: {', '.join(bad)}")
    for i in clip_ids:
        c = tl.clip(i)
        data = c.model_dump()
        data.update(props)
        validated = Clip.model_validate(data)
        if validated.fade_in + validated.fade_out > validated.duration + EPS:
            raise EditError("フェードの合計がクリップの長さを超えています。")
        for k in props:
            setattr(c, k, getattr(validated, k))


def set_track_props(tl: Timeline, track_id: str, **props) -> None:
    allowed = {"muted", "locked", "volume", "name", "member_id", "role", "duck"}
    bad = set(props) - allowed
    if bad:
        raise EditError(f"変更できない項目: {', '.join(bad)}")
    t = tl.track(track_id)
    data = t.model_dump()
    data.update(props)
    validated = Track.model_validate(data)
    for k in props:
        setattr(t, k, getattr(validated, k))
