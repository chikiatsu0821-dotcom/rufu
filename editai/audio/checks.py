"""Audio checks for multi-track recordings (suggestions only, never auto-applied).

- Same voice twice: member Y's mic and member X's Discord both contain Y's voice.
- Same game sound twice: several players' game tracks playing together.
- Clipping, noise, level differences between members, BGM covering voices.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from editai.ai.plan import MuteTrack, Note, Proposal, SetTrackVolume
from editai.analysis.features import active_mask
from editai.audio.extract import to_db
from editai.timeline.model import Timeline

HOP = 0.05


@dataclass
class AudioReport:
    issues: list[str] = field(default_factory=list)
    proposals: list[Proposal] = field(default_factory=list)


def env_correlation(a: np.ndarray, b: np.ndarray, max_lag: float = 0.6, hop: float = HOP
                    ) -> tuple[float, float]:
    """Best Pearson correlation of two RMS envelopes over small lags -> (corr, lag s)."""
    n = min(len(a), len(b))
    if n < 40:
        return 0.0, 0.0
    a = np.log1p(a[:n] * 100)
    b = np.log1p(b[:n] * 100)
    best, best_lag = -1.0, 0
    k = int(max_lag / hop)
    for lag in range(-k, k + 1):
        x = a[max(0, lag):n + min(0, lag)]
        y = b[max(0, -lag):n - max(0, lag)]
        if len(x) < 40 or x.std() < 1e-6 or y.std() < 1e-6:
            continue
        c = float(np.corrcoef(x, y)[0, 1])
        if c > best:
            best, best_lag = c, lag
    return max(best, 0.0), best_lag * hop


def check_duplicates(tl: Timeline, envs: dict[str, np.ndarray], basis: str,
                     member_names: dict[str, str]) -> AudioReport:
    r = AudioReport()
    tracks = {t.id: t for t in tl.tracks_of("audio") if not t.muted and t.id in envs}
    mics = [t for t in tracks.values() if t.role == "mic"]
    discords = [t for t in tracks.values() if t.role == "discord"]
    games = [t for t in tracks.values() if t.role == "game"]
    for d in discords:
        for m in mics:
            # mask to moments where this mic is speaking: Discord contains many voices
            act = active_mask(envs[m.id])
            if act.sum() < 40:
                continue
            n = min(len(act), len(envs[d.id]))
            corr, lag = env_correlation(envs[m.id][:n] * act[:n], envs[d.id][:n] * act[:n])
            if corr > 0.6:
                who = member_names.get(m.member_id, m.name)
                r.issues.append(f"{who}さんの声が「{m.name}」と「{d.name}」で二重になっています"
                                f"（ずれ約{abs(lag) * 1000:.0f}ms）")
                reason = (f"{who}さんの声がマイクとDiscordで重複しています。本人のマイクを優先してDiscord側を"
                          "ミュートする案です（必要な部分だけDiscordを使う・音量を下げる方法もあります）")
                r.proposals.append(Proposal(source="audio", basis=basis,
                                            action=MuteTrack(track=d.name, muted=True, reason=reason,
                                                             confidence=min(0.95, corr))))
                r.proposals.append(Proposal(source="audio", basis=basis,
                                            action=SetTrackVolume(track=d.name, volume=0.3,
                                                                  reason="両方を残して、Discord側の音量だけ下げる案",
                                                                  confidence=0.4)))
                break
    if len(games) >= 2:
        keep = games[0]
        for g in games[1:]:
            corr, _ = env_correlation(envs[keep.id], envs[g.id])
            if corr > 0.5:
                r.issues.append(f"「{keep.name}」と「{g.name}」で同じゲーム音が重なっています")
                r.proposals.append(Proposal(source="audio", basis=basis, action=SetTrackVolume(
                    track=g.name, volume=0.25, confidence=0.5,
                    reason=f"ゲーム音の重複を減らすため、メインの「{keep.name}」以外を小さくする案"
                           "（録画環境で音が違う場合は、場面ごとに切り替えてください）")))
            else:
                r.issues.append(f"「{keep.name}」と「{g.name}」のゲーム音は内容が異なります（各自の位置の音）。"
                                "同時に流すと騒がしい場合は音量を調整してください")
    return r


def check_quality(tl: Timeline, envs: dict[str, np.ndarray], basis: str,
                  clip_ratios: dict[str, float] | None = None) -> AudioReport:
    r = AudioReport()
    tracks = {t.id: t for t in tl.tracks_of("audio") if not t.muted and t.id in envs}
    speech_db = {}
    for tid, t in tracks.items():
        e = envs[tid]
        if len(e) < 20:
            continue
        db = to_db(e)
        act = active_mask(e)
        quiet = db[~act] if (~act).sum() > 20 else db
        floor = float(np.percentile(quiet, 50))
        if t.role in ("mic", None) and floor > -48:
            r.issues.append(f"「{t.name}」の無音部分のノイズが大きめです（約{floor:.0f}dB）")
        if act.sum() > 20 and t.role in ("mic",):
            speech_db[tid] = float(np.median(db[act]))
        if clip_ratios and clip_ratios.get(tid, 0) > 0.001:
            r.issues.append(f"「{t.name}」で音割れの可能性があります（{clip_ratios[tid] * 100:.2f}%）")
            r.proposals.append(Proposal(source="audio", basis=basis, action=Note(
                text=f"「{t.name}」が音割れしています。録音レベルを下げるか、該当部分の音量を下げてください。",
                reason="音割れ検出", confidence=0.7)))
    if len(speech_db) >= 2:
        target = float(np.median(list(speech_db.values())))
        for tid, v in speech_db.items():
            diff = v - target
            if abs(diff) > 6:
                t = tracks[tid]
                vol = float(np.clip(t.volume * 10 ** (-diff / 20), 0.1, 4.0))
                r.issues.append(f"「{t.name}」の声が他の人より{'大きい' if diff > 0 else '小さい'}です（{diff:+.0f}dB）")
                r.proposals.append(Proposal(source="audio", basis=basis, action=SetTrackVolume(
                    track=t.name, volume=round(vol, 2), confidence=0.6,
                    reason=f"声の大きさをそろえる（{diff:+.0f}dB → 0dB）")))
    voices = [envs[t] for t in speech_db] or [envs[t] for t, tr in tracks.items() if tr.role == "discord"]
    for tid, t in tracks.items():
        if t.name.startswith("BGM") and voices and not t.duck:
            v = np.max(np.stack([x[:len(envs[tid])] for x in voices if len(x) >= len(envs[tid])] or
                                [np.zeros(len(envs[tid]))]), axis=0)
            act = v > np.percentile(v, 70)
            if act.sum() > 20:
                bgm = float(np.median(to_db(envs[tid][act] * t.volume)))
                voice = float(np.median(to_db(v[act])))
                if bgm > voice - 10:
                    r.issues.append(f"「{t.name}」が声を邪魔しています（声との差 {voice - bgm:.0f}dB）")
                    r.proposals.append(Proposal(source="audio", basis=basis, action=SetTrackVolume(
                        track=t.name, volume=round(t.volume * 10 ** ((voice - 14 - bgm) / 20), 2),
                        confidence=0.6, reason="BGMを声より約14dB小さくする案（発言中の自動音量低下も設定できます）")))
    return r


def clip_ratio(x: np.ndarray) -> float:
    return float(np.mean(np.abs(x) > 0.985)) if len(x) else 0.0


def run_audio_check(tl: Timeline, media_paths: dict, cache_dir, ffmpeg=None, progress=None,
                    cancel=None) -> AudioReport:
    from editai.audio.extract import cached_decode, decode_audio
    from editai.multicam import ops as mops
    from editai.subtitles.speakers import track_envelope

    def dec(path, stream, sr, start, dur):
        return cached_decode(cache_dir, path, stream, sr, start or None, dur, ffmpeg)

    tracks = [t for t in tl.tracks_of("audio") if not t.muted]
    envs, clips = {}, {}
    for i, t in enumerate(tracks):
        if cancel is not None and cancel.is_set():
            raise RuntimeError("中止しました。")
        envs[t.id] = track_envelope(tl, t.id, media_paths, dec, 4000)
        first = next(iter(tl.clips_on(t.id)), None)
        if first is not None and first.media_id in media_paths:
            x = decode_audio(media_paths[first.media_id], first.audio_stream or 0, 16000,
                             first.in_point, min(first.duration, 300.0), ffmpeg)
            clips[t.id] = clip_ratio(x)
        if progress:
            progress((i + 1) / max(1, len(tracks)))
    names = {m.id: m.name for m in mops.get_mv(tl).members}
    basis = tl.fingerprint()
    dup = check_duplicates(tl, envs, basis, names)
    q = check_quality(tl, envs, basis, clips)
    return AudioReport(dup.issues + q.issues, dup.proposals + q.proposals)
