"""Timeline operations for multi-view editing.

Layout created by build_multiview_timeline:

    V  "メイン映像"  (program track: what the viewer sees; member_id = PROGRAM)
    V  "A視点", "B視点", ...   (each member's full recording, hidden from output)
    A  "A_マイク", "A_Discord", "A_ゲーム音", "B_マイク", ...   (every audio stream)

Each member's video + audio clips are linked, so ripple cuts keep everything in sync.
Switching the view only rewrites the program track.
"""

from __future__ import annotations

from editai.multicam.model import ROLE_JA, STATE_KEY, MultiView
from editai.timeline.model import EPS, Clip, Timeline, Track, new_id
from editai.timeline.ops import EditError, split_clip

PROGRAM = "__program__"


def get_mv(tl: Timeline) -> MultiView:
    return MultiView.model_validate(tl.meta.get(STATE_KEY) or {})


def set_mv(tl: Timeline, mv: MultiView) -> None:
    """Store multi-view settings inside the timeline so they undo/redo together."""
    tl.meta[STATE_KEY] = mv.model_dump(mode="json")


def program_track(tl: Timeline) -> Track:
    for t in tl.tracks:
        if t.member_id == PROGRAM:
            return t
    raise EditError("複数視点タイムラインがありません。先に「タイムラインを作成」してください。")


def member_video_track(tl: Timeline, member_id: str) -> Track:
    for t in tl.tracks:
        if t.kind == "video" and t.member_id == member_id:
            return t
    raise EditError("この視点の映像トラックがありません。")


def build_multiview_timeline(tl: Timeline, mv: MultiView, durations: dict[int, float],
                             main_member_id: str | None = None) -> None:
    """Replace the timeline with the multi-view layout (undoable via EditSession)."""
    if not mv.members:
        raise EditError("メンバーがいません。")
    mv.normalized()
    tl.tracks.clear()
    tl.clips.clear()
    pgm = Track(kind="video", name="メイン映像", member_id=PROGRAM)
    tl.tracks.append(pgm)
    video_tracks = {}
    for m in mv.members:
        t = Track(kind="video", name=f"{m.name}視点", member_id=m.id, muted=True)
        tl.tracks.append(t)
        video_tracks[m.id] = t
    for m in mv.members:
        dur = durations.get(m.media_id)
        if not dur:
            raise EditError(f"{m.name} の動画の長さが分かりません。")
        group = new_id()
        tl.clips.append(Clip(track_id=video_tracks[m.id].id, media_id=m.media_id, start=m.offset,
                             in_point=0.0, out_point=dur, group_id=group, label=m.name))
        for ta in m.tracks:
            tr = Track(kind="audio", name=f"{m.name}_{ROLE_JA.get(ta.role, '音声')}",
                       member_id=m.id, role=ta.role)
            tl.tracks.append(tr)
            tl.clips.append(Clip(track_id=tr.id, media_id=m.media_id, start=m.offset,
                                 in_point=0.0, out_point=dur, audio_stream=ta.stream,
                                 group_id=group, label=m.name))
    main = main_member_id or mv.members[0].id
    vt = video_tracks[main]
    for c in tl.clips_on(vt.id):
        tl.clips.append(c.model_copy(update={"id": new_id(), "track_id": pgm.id, "group_id": None}))
    set_mv(tl, mv)


def member_of_media(mv: MultiView, media_id: int) -> str | None:
    for m in mv.members:
        if m.media_id == media_id:
            return m.id
    return None


def angle_at(tl: Timeline, t: float) -> str | None:
    mv = get_mv(tl)
    c = tl.clip_at(program_track(tl).id, t)
    return member_of_media(mv, c.media_id) if c else None


def switch_angle(tl: Timeline, member_id: str, t0: float, t1: float) -> None:
    """Show member_id's view in [t0, t1) on the program track."""
    mv = get_mv(tl)
    if t1 - t0 <= EPS:
        raise EditError("切り替える範囲が短すぎます。")
    pgm = program_track(tl)
    src = member_video_track(tl, member_id)
    if pgm.locked:
        raise EditError("メイン映像トラックはロックされています。")
    for c in list(tl.clips_on(pgm.id)):
        if c.contains(t0):
            split_clip(tl, c.id, t0)
    for c in list(tl.clips_on(pgm.id)):
        if c.contains(t1):
            split_clip(tl, c.id, t1)
    tl.clips = [c for c in tl.clips
                if not (c.track_id == pgm.id and c.start >= t0 - EPS and c.end <= t1 + EPS)]
    added = 0
    for c in tl.clips_on(src.id):
        a, b = max(c.start, t0), min(c.end, t1)
        if b - a <= EPS:
            continue
        tl.clips.append(Clip(track_id=pgm.id, media_id=c.media_id, start=a,
                             in_point=c.source_time(a), out_point=c.source_time(b),
                             label=mv.member(member_id).name))
        added += 1
    if not added:
        raise EditError(f"{mv.member(member_id).name} はこの時間に録画していません。")
    merge_program(tl)


def switch_at(tl: Timeline, member_id: str, t: float) -> tuple[float, float]:
    """Switch from t until the next existing cut on the program track."""
    pgm = program_track(tl)
    cur = tl.clip_at(pgm.id, t)
    if cur is not None:
        t1 = cur.end
    else:
        later = [c.start for c in tl.clips_on(pgm.id) if c.start > t + EPS]
        t1 = min(later) if later else tl.duration
    switch_angle(tl, member_id, t, t1)
    return t, t1


def merge_program(tl: Timeline) -> None:
    pgm = program_track(tl)
    clips = tl.clips_on(pgm.id)
    i = 0
    while i < len(clips) - 1:
        a, b = clips[i], clips[i + 1]
        if (a.media_id == b.media_id and abs(a.end - b.start) < 1e-4
                and abs(a.out_point - b.in_point) < 1e-4):
            a.out_point = b.out_point
            tl.clips = [c for c in tl.clips if c.id != b.id]
            clips.pop(i + 1)
        else:
            i += 1


def program_switches(tl: Timeline) -> list[tuple[float, float, str | None]]:
    """(t0, t1, member_id) list of the program track, for display and checks."""
    mv = get_mv(tl)
    try:
        pgm = program_track(tl)
    except EditError:
        return []
    return [(c.start, c.end, member_of_media(mv, c.media_id)) for c in tl.clips_on(pgm.id)]


def adjust_member_offset(tl: Timeline, member_id: str, delta: float) -> None:
    """Manual sync fix: shift one member's clips (video+audio) by delta.
    The program pieces showing this member follow the new sync."""
    mv = get_mv(tl)
    member = mv.member(member_id)
    member.offset += delta
    member.sync_method = "手動調整"
    set_mv(tl, mv)
    ids = [c.id for c in tl.clips if c.media_id == member.media_id
           and tl.track(c.track_id).member_id == member_id]
    for c in tl.clips:
        if c.id in ids:
            c.start = max(0.0, c.start + delta)
    # program pieces of this member follow the new sync
    try:
        pgm = program_track(tl)
    except EditError:
        return
    for c in list(tl.clips_on(pgm.id)):
        if c.media_id == member.media_id:
            c.in_point -= delta
            c.out_point -= delta
            if c.in_point < 0:
                cut = -c.in_point
                c.in_point = 0.0
                c.start += cut
            if c.duration <= EPS:
                tl.clips = [x for x in tl.clips if x.id != c.id]


def update_member(tl: Timeline, member_id: str, **changes) -> None:
    """Change member settings (name, track roles, confirmations) - undoable."""
    mv = get_mv(tl)
    m = mv.member(member_id)
    data = m.model_dump()
    data.update(changes)
    mv.members[mv.members.index(m)] = type(m).model_validate(data)
    set_mv(tl, mv)
    if "tracks" in changes:  # keep audio track names/roles in step
        new = mv.member(member_id)
        for ta in new.tracks:
            for tr in tl.tracks:
                if tr.kind == "audio" and tr.member_id == member_id and any(
                        c.audio_stream == ta.stream for c in tl.clips_on(tr.id)):
                    tr.role = ta.role
                    tr.name = f"{new.name}_{ROLE_JA.get(ta.role, '音声')}"
