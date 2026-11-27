"""Generate an ASS subtitle file from Subtitles (for burning captions into exports)."""

from __future__ import annotations

from pathlib import Path

from editai.subtitles.model import CaptionStyle, Subtitles


def _ass_color(hex_color: str, alpha: float = 0.0) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = int(round(max(0.0, min(1.0, alpha)) * 255))
    return f"&H{a:02X}{b}{g}{r}".upper()


def _t(sec: float) -> str:
    cs = int(round(max(0.0, sec) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _style_line(name: str, st: CaptionStyle, scale: float) -> str:
    align = {"bottom": 2, "middle": 5, "top": 8}[st.anchor]
    border_style = 3 if st.background_opacity > 0 else 1
    back = _ass_color(st.background_color, 1 - st.background_opacity) if st.background_opacity > 0 \
        else _ass_color("#000000", 0.5)
    return (f"Style: {name},{st.font_family},{int(st.font_size * scale)},{_ass_color(st.color)},"
            f"{_ass_color(st.color)},{_ass_color(st.outline_color)},{back},{-1 if st.bold else 0},0,0,0,"
            f"100,100,{st.letter_spacing:g},0,{border_style},{st.outline_width * scale:g},"
            f"{st.shadow * scale:g},{align},{int(st.margin_h * scale)},{int(st.margin_h * scale)},"
            f"{int(st.margin_v * scale)},1")


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def _anim(st: CaptionStyle) -> str:
    ms = int(st.animation_duration * 1000)
    if st.animation == "fade":
        return f"{{\\fad({ms},{ms})}}"
    if st.animation == "pop":
        return f"{{\\fscx80\\fscy80\\t(0,{ms},\\fscx100\\fscy100)}}"
    if st.animation == "slide_up":
        return f"{{\\fad({ms},0)}}"
    return ""


def to_ass(subs: Subtitles, width: int = 1920, height: int = 1080) -> str:
    scale = height / 1080
    styles = {"Default": subs.default_style}
    for sp, st in subs.speaker_styles.items():
        styles[f"S_{len(styles)}"] = st
    speaker_style_name = {sp: f"S_{i + 1}" for i, sp in enumerate(subs.speaker_styles)}
    for nm, st in subs.named_styles.items():
        styles[f"N_{nm}"] = st
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
             "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
             "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
             "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"]
    lines += [_style_line(n, st, scale) for n, st in styles.items()]
    lines += ["", "[Events]",
              "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for c in subs.cues:
        if c.style and c.style in subs.named_styles:
            sname = f"N_{c.style}"
        else:
            sname = speaker_style_name.get(c.speaker, "Default")
        st = styles[sname]
        lines.append(f"Dialogue: 0,{_t(c.start)},{_t(c.end)},{sname},{_escape(c.speaker)},0,0,0,,"
                     f"{_anim(st)}{_escape(c.text)}")
    return "\n".join(lines) + "\n"


def write_ass(path: Path, subs: Subtitles, width: int, height: int) -> Path:
    Path(path).write_text(to_ass(subs, width, height), encoding="utf-8-sig")
    return Path(path)
