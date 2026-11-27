"""FFmpeg filter chains for effects (applied to the program video of one chunk)."""

from __future__ import annotations

from editai.effects.model import Effect


def _f(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


def effect_filters(effects: list[Effect], t0: float, t1: float, w: int, h: int, fps: float) -> list[str]:
    """Filters (comma-joined later) for effects overlapping [t0, t1), times local to the chunk."""
    out: list[str] = []
    scale = h / 1080
    for e in effects:
        a, b = e.start - t0, e.end - t0
        if b <= 0 or a >= t1 - t0:
            continue
        a, b = max(0.0, a), min(t1 - t0, b)
        d = max(1e-3, b - a)
        en = f"between(t,{_f(a)},{_f(b)})"
        p = f"min(max((t-{_f(a)})/{_f(d)},0),1)"     # 0..1 progress
        if e.type in ("zoom_in", "zoom_out", "scale"):
            zmax = e.zoom
            pt = f"min(max((it-{_f(a)})/{_f(d)},0),1)"     # zoompan uses 'it' (input time)
            ease = f"(1-cos(PI*{pt}))/2"                  # smooth start and end
            if e.type == "zoom_in":
                z = f"1+({_f(zmax)}-1)*{ease}"
            elif e.type == "zoom_out":
                z = f"{_f(zmax)}-({_f(zmax)}-1)*{ease}"
            else:
                z = _f(zmax)
            zen = f"between(it,{_f(a)},{_f(b)})"
            out.append(f"zoompan=z='if({zen},{z},1)':x='(iw-iw/zoom)*{_f(e.cx)}':"
                       f"y='(ih-ih/zoom)*{_f(e.cy)}':d=1:s={w}x{h}:fps={_f(fps)}")
        elif e.type == "shake":
            amp = e.amplitude * scale * (0.5 + e.strength)
            m = int(amp * 2 + 4)
            out.append(f"pad=w=iw+{2 * m}:h=ih+{2 * m}:x={m}:y={m}:color=black")
            fq = 40 * e.speed
            out.append(f"crop=w={w}:h={h}:x='{m}+if({en},{_f(amp)}*sin(t*{_f(fq)}),0)':"
                       f"y='{m}+if({en},{_f(amp)}*cos(t*{_f(fq * 1.3)}),0)'")
        elif e.type == "flash":
            out.append(f"eq=brightness='if({en},{_f(0.9 * e.strength)}*(1-{p}),0)':eval=frame")
        elif e.type == "transition":
            out.append(f"eq=brightness='if({en},-{_f(e.strength)}*(1-abs(2*{p}-1)),0)':eval=frame")
        elif e.type == "fade_in":
            out.append(f"fade=t=in:st={_f(a)}:d={_f(d)}")
        elif e.type == "fade_out":
            out.append(f"fade=t=out:st={_f(a)}:d={_f(d)}")
        elif e.type == "freeze":
            fa, fb = int(round(a * fps)), max(int(round(a * fps)), int(round(b * fps)) - 1)
            # freezeframes takes the replacement frame from a SECOND video input. Feed it the
            # same picture; left unconnected, FFmpeg silently bound an unrelated input's video.
            k = len(out)
            out.append(f"split[fz{k}a][fz{k}b];[fz{k}a][fz{k}b]"
                       f"freezeframes=first={fa}:last={fb}:replace={fa}")
        elif e.type == "highlight_box":
            bw, bh = int(e.w * w), int(e.h * h)
            bx, by = int(e.cx * w - bw / 2), int(e.cy * h - bh / 2)
            col = e.color.lstrip("#")
            out.append(f"drawbox=x={bx}:y={by}:w={bw}:h={bh}:color=0x{col}@{_f(e.opacity)}:"
                       f"t={max(2, int(6 * scale))}:enable='{en}'")
    return out
