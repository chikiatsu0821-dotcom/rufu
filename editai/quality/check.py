"""Edit quality check (spec 15). Finds problems; fixes are only offered.

Each issue may carry a fix: (label, op name, args). Fix ops are a fixed whitelist
applied through the undoable edit session after the user clicks it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from editai.effects.model import get_effects, overuse_warnings
from editai.multicam import ops as mops
from editai.subtitles.model import get_subs
from editai.timeline import ops as tops
from editai.timeline.model import EPS, Timeline

MIN_CUE = 0.8               # seconds
MAX_CPS = 12.0              # characters per second (Japanese reading speed)
FRAME_W, FRAME_H = 1920, 1080


@dataclass
class QualityIssue:
    time: float | None
    severity: str            # "error" | "warning" | "info"
    category: str
    message: str
    fix: tuple[str, str, dict[str, Any]] | None = None   # (button label, op name, kwargs)


@dataclass
class QualityReport:
    issues: list[QualityIssue] = field(default_factory=list)

    def add(self, *a, **k) -> None:
        self.issues.append(QualityIssue(*a, **k))

    @property
    def counts(self) -> dict[str, int]:
        c = {"error": 0, "warning": 0, "info": 0}
        for i in self.issues:
            c[i.severity] += 1
        return c


# ------------------------------------------------------------- fix whitelist
def _fix_extend_cue(tl: Timeline, cue_id: str, end: float) -> None:
    from editai.subtitles import ops as sops
    sops.update_cue(tl, cue_id, end=end)


def _fix_font_size(tl: Timeline, speaker: str | None, size: int) -> None:
    subs = get_subs(tl)
    st = subs.speaker_styles.get(speaker) if speaker else subs.default_style
    st = (st or subs.default_style).model_copy(update={"font_size": size})
    from editai.subtitles import ops as sops
    sops.set_style(tl, st, speaker or None)


def _fix_track_volume(tl: Timeline, track_id: str, volume: float) -> None:
    tops.set_track_props(tl, track_id, volume=volume)


def _fix_clip_volume(tl: Timeline, clip_ids: list[str], volume: float) -> None:
    tops.set_clip_props(tl, clip_ids, volume=volume)


def _fix_delete_effects(tl: Timeline, ids: list[str]) -> None:
    from editai.effects.model import delete_effects
    delete_effects(tl, ids)


def _fix_shift_cue(tl: Timeline, cue_id: str, delta: float) -> None:
    from editai.subtitles import ops as sops
    sops.shift_cues(tl, [cue_id], delta)


FIXES = {"extend_cue": _fix_extend_cue, "font_size": _fix_font_size, "track_volume": _fix_track_volume,
         "clip_volume": _fix_clip_volume, "delete_effects": _fix_delete_effects, "shift_cue": _fix_shift_cue}


def apply_fix(tl: Timeline, op: str, kwargs: dict) -> None:
    if op not in FIXES:
        raise tops.EditError("この修正は実行できません。")
    FIXES[op](tl, **kwargs)


# ------------------------------------------------------------------ checks
def check_subtitles(tl: Timeline, r: QualityReport, voice: np.ndarray | None, hop: float) -> None:
    subs = get_subs(tl)
    cues = sorted(subs.cues, key=lambda c: c.start)
    for i, c in enumerate(cues):
        nxt = cues[i + 1].start if i + 1 < len(cues) else tl.duration
        chars = len(c.text.replace("\n", ""))
        need = max(MIN_CUE, chars / MAX_CPS)
        if c.duration < need - 0.05:
            new_end = min(c.start + need, max(c.end, nxt - 0.05))
            fix = ("表示時間を延ばす", "extend_cue", {"cue_id": c.id, "end": round(new_end, 3)}) \
                if new_end > c.end + 0.05 else None
            r.add(c.start, "warning", "字幕", f"字幕「{c.text[:15]}」の表示時間が短く読み切れません"
                  f"（{c.duration:.1f}秒 / 目安{need:.1f}秒）", fix)
        st = subs.style_for(c)
        longest = max(len(line) for line in c.text.split("\n")) if c.text else 0
        width = longest * st.font_size * 1.0 + st.letter_spacing * longest
        if width > FRAME_W - 2 * st.margin_h:
            size = int((FRAME_W - 2 * st.margin_h) / max(1, longest) * 0.95)
            r.add(c.start, "warning", "字幕", f"字幕「{c.text[:15]}」が画面の横からはみ出す可能性があります",
                  ("文字を小さくする", "font_size", {"speaker": c.speaker if c.speaker in subs.speaker_styles
                                                     else None, "size": max(16, size)}))
        lines = c.text.count("\n") + 1
        height = lines * st.font_size * st.line_spacing + st.margin_v
        if height > FRAME_H * 0.5:
            r.add(c.start, "warning", "字幕", f"字幕「{c.text[:15]}」が大きすぎて画面を覆います")
        if i + 1 < len(cues) and cues[i + 1].start < c.end - 0.05 and \
                subs.style_for(cues[i + 1]).anchor == st.anchor:
            r.add(cues[i + 1].start, "warning", "字幕", f"字幕「{c.text[:10]}」と「{cues[i + 1].text[:10]}」が重なっています")
        if voice is not None and len(voice):
            a, b = int(c.start / hop), int(c.end / hop)
            seg = voice[a:b]
            thr = np.percentile(voice, 60) * 1.5 + 1e-6
            coverage = float(np.mean(seg > thr)) if len(seg) else 1.0
            if len(seg) and coverage < 0.3:
                # find speech nearby to suggest a shift
                lo, hi = max(0, a - int(2 / hop)), min(len(voice), b + int(2 / hop))
                near = np.where(voice[lo:hi] > thr)[0]
                fix = None
                if len(near):
                    delta = round((lo + near[0]) * hop - c.start, 2)
                    if abs(delta) > 0.1 and c.start + delta >= 0:
                        fix = ("声に合わせて移動", "shift_cue", {"cue_id": c.id, "delta": delta})
                r.add(c.start, "warning", "字幕",
                      f"字幕「{c.text[:15]}」の時間にほとんど声がありません（ずれの可能性・声 {coverage * 100:.0f}%）", fix)


def check_timeline(tl: Timeline, r: QualityReport) -> None:
    dur = tl.duration
    # black gaps / silent gaps
    for kind, label in (("video", "映像がない（黒い画面）"), ("audio", "音がまったくない")):
        spans = sorted((c.start, c.end) for c in tl.clips if tl.track(c.track_id).kind == kind
                       and c.enabled and not tl.track(c.track_id).muted)
        t = 0.0
        for a, b in spans:
            if a - t > 1.0:
                r.add(t, "warning", "つながり", f"{t:.1f}〜{a:.1f}秒 に{label}部分があります（{a - t:.1f}秒）")
            t = max(t, b)
        if spans and dur - t > 1.0:
            r.add(t, "warning", "つながり", f"最後の {dur - t:.1f}秒 に{label}部分があります")
    # cuts inside speech (jump in the same source on the main picture)
    cues = get_subs(tl).cues
    for tr in tl.tracks_of("video"):
        if tr.muted:
            continue
        cl = tl.clips_on(tr.id)
        for a, b in zip(cl, cl[1:]):
            if abs(a.end - b.start) < 1e-3 and a.media_id == b.media_id and b.in_point > a.out_point + 0.05:
                t = a.end
                hit = next((c for c in cues if c.start + 0.1 < t < c.end - 0.1), None)
                if hit:
                    r.add(t, "warning", "カット", f"発言「{hit.text[:15]}」の途中でカットされています")
        break   # only the top (visible) video track
    # sound effects too loud
    for tr in tl.tracks_of("audio"):
        if tr.name.startswith("効果音"):
            loud = [c for c in tl.clips_on(tr.id) if c.volume * tr.volume > 1.3]
            if loud:
                r.add(loud[0].start, "warning", "音量", f"効果音が大きすぎる可能性があります（{len(loud)}か所）",
                      ("効果音を80%にする", "clip_volume", {"clip_ids": [c.id for c in loud], "volume": 0.8}))
    # effects
    effs = get_effects(tl)
    for w in overuse_warnings(effs, dur):
        fix = None
        if "揺れ" in w:
            ids = [e.id for e in effs if e.type == "shake" and e.duration > 2.5]
            if ids:
                fix = ("長い揺れを削除", "delete_effects", {"ids": ids})
        r.add(None, "warning", "演出", w, fix)
    # multi-view
    mv = mops.get_mv(tl)
    if mv.members:
        from editai.multicam.director import check_switches
        names = {m.id: m.name for m in mv.members}
        for i in check_switches(mops.program_switches(tl), names):
            r.add(i.time, "warning", "視点", i.message)
        for m in mv.members:
            if m.drift_ms_per_hour is not None and abs(m.drift_ms_per_hour) > 40:
                r.add(None, "warning", "同期", f"{m.name}さんの録画は長時間で約{m.drift_ms_per_hour:.0f}ms/時ずれます")
            if m.id != mv.reference_id and not m.sync_confirmed:
                r.add(None, "info", "同期", f"{m.name}さんの同期がまだ確認されていません")
    for c in tl.clips:
        if c.fade_in + c.fade_out > c.duration + EPS:
            r.add(c.start, "warning", "音量", "フェードがクリップより長くなっています")


def run_quality(tl: Timeline, project=None, library=None, media_paths: dict | None = None,
                cache_dir=None, ffmpeg=None, with_audio: bool = True, progress=None, cancel=None
                ) -> QualityReport:
    r = QualityReport()
    voice, hop = None, 0.05
    envs = {}
    if with_audio and media_paths:
        from editai.analysis.features import compute_audio
        from editai.audio.extract import cached_decode
        from editai.subtitles.speakers import track_envelope

        feats = compute_audio(tl, media_paths, cache_dir, ffmpeg, progress)
        voice, hop = feats.voice_total(), feats.hop

        def dec(path, stream, sr, start, dur):
            return cached_decode(cache_dir, path, stream, sr, start or None, dur, ffmpeg)
        for t in tl.tracks_of("audio"):
            if not t.muted:
                envs[t.id] = track_envelope(tl, t.id, media_paths, dec, 4000)
    check_subtitles(tl, r, voice, hop)
    check_timeline(tl, r)
    if envs:
        from editai.audio.checks import check_duplicates, check_quality
        names = {m.id: m.name for m in mops.get_mv(tl).members}
        for i in check_duplicates(tl, envs, "", names).issues:
            if "二重" in i or "重なって" in i:
                r.add(None, "warning", "音声の重複", i)
        for i in check_quality(tl, envs, "").issues:
            if "BGM" in i:
                bgm = next((t for t in tl.tracks_of("audio") if t.name.startswith("BGM")), None)
                fix = ("BGMを小さくする", "track_volume", {"track_id": bgm.id, "volume": round(bgm.volume * 0.4, 2)}) \
                    if bgm else None
                r.add(None, "warning", "音量", i, fix)
    if project is not None:
        res = project.check_media()
        from editai.core.project import MediaStatus
        used = {c.media_id for c in tl.clips}
        for m in res[MediaStatus.MISSING]:
            r.add(None, "error" if m.id in used else "info", "素材", f"素材が見つかりません: {m.path}")
        for m in res[MediaStatus.CHANGED]:
            r.add(None, "warning", "素材", f"素材が変更されています: {m.path}")
        if library is not None:
            paths = {str(m.path) for m in project.list_media() if m.id in used}
            ids = [s.id for s in library.search() if str(s.path.resolve()) in paths]
            for i in library.license_issues(ids):
                r.add(None, "info", "ライセンス", i)
    order = {"error": 0, "warning": 1, "info": 2}
    r.issues.sort(key=lambda i: (order[i.severity], i.time if i.time is not None else -1))
    return r
