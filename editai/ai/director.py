"""AI Director: natural-language instruction -> validated edit proposals.

The model sees a compact, text-only summary of the project (no media files, no
paths) and must answer with JSON that matches EditPlan's schema.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from editai.ai.ollama_client import OllamaClient
from editai.ai.plan import (MAX_AI_CUT_SHARE, EditPlan, Proposal, check_action, parse_plan,
                            plan_json_schema)
from editai.ai.resources import GPU_LOCK
from editai.multicam import ops as mops
from editai.timeline.model import Timeline

SYSTEM_PROMPT = """あなたは動画編集のアシスタントです。ユーザーの指示に対し、編集の「提案」をJSONで返します。
提案は人間が確認してから適用します。必ず次のルールを守ってください。

- 出力は指定されたJSONスキーマに従うJSONのみ。説明文やコードは書かない。
- 最優先は「自然さ」。会話の途中・発言の途中・笑いの間・リアクションの直前直後を切らない。
- 無音や長さだけを理由に機械的にカットしない。テンポと自然さが衝突したら自然さを優先する。
- 視点切り替えは理由がある時だけ。頻繁すぎる切り替えは提案しない。話している人よりリアクションしている人を見せた方が良い場合もある。
- 時間はすべて秒（小数可）。動画の長さを超えない。
- member・track・sound には「利用できる名前」に書かれたものだけを使う。
- reason には日本語で、視聴者にとってなぜ良くなるかを短く書く。
- 自信がない提案は confidence を低くする。変更が不要なら type "note" で伝える。
"""


@dataclass
class DirectorContext:
    timeline: Timeline
    transcript: list[dict] = field(default_factory=list)   # [{start,end,speaker,text}]
    analysis: dict = field(default_factory=dict)            # silences, highlights ...
    sounds: list[str] = field(default_factory=list)
    focus: tuple[float, float] | None = None                # selected range / playhead window


def summarize(ctx: DirectorContext, max_lines: int = 160) -> str:
    tl = ctx.timeline
    mv = mops.get_mv(tl)
    lines = [f"動画の長さ: {tl.duration:.1f}秒 / フレームレート: {tl.fps:g}"]
    lines.append("トラック: " + ", ".join(
        f"{t.name}({'映像' if t.kind == 'video' else '音声'}{'・ミュート' if t.muted else ''}"
        f"{f'・音量{t.volume:.0%}' if t.kind == 'audio' and abs(t.volume - 1) > 1e-3 else ''})"
        for t in tl.tracks))
    if mv.members:
        lines.append("メンバー: " + ", ".join(m.name for m in mv.members))
        sw = mops.program_switches(tl)
        if sw:
            names = {m.id: m.name for m in mv.members}
            lines.append("現在の視点: " + "; ".join(
                f"{a:.1f}-{b:.1f}秒 {names.get(mid, '?')}" for a, b, mid in sw[:60]))
    if ctx.focus:
        lines.append(f"対象範囲: {ctx.focus[0]:.1f}秒〜{ctx.focus[1]:.1f}秒")
    if ctx.sounds:
        lines.append("登録済みの効果音・BGM: " + ", ".join(ctx.sounds[:80]))
    tr = ctx.transcript
    if ctx.focus:
        a, b = ctx.focus
        tr = [x for x in tr if x["end"] >= a - 20 and x["start"] <= b + 20]
    if tr:
        lines.append("文字起こし（開始-終了秒 話者: 内容）:")
        for x in tr[:max_lines]:
            lines.append(f"{x['start']:.1f}-{x['end']:.1f} {x.get('speaker') or '?'}: {x['text']}")
    for key, label in (("silences", "長い無音"), ("highlights", "盛り上がり候補"),
                       ("events", "出来事")):
        items = ctx.analysis.get(key) or []
        if items:
            lines.append(f"{label}: " + "; ".join(
                f"{i['start']:.1f}-{i['end']:.1f}" + (f" {i.get('label', '')}" if i.get('label') else "")
                for i in items[:40]))
    return "\n".join(lines)


def build_messages(instruction: str, ctx: DirectorContext) -> list[dict]:
    names = sorted({t.name for t in ctx.timeline.tracks})
    members = [m.name for m in mops.get_mv(ctx.timeline).members]
    usable = (f"利用できる名前 - member: {members or 'なし'} / track: {names or 'なし'} / "
              f"sound: {ctx.sounds[:80] or 'なし'}")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"【プロジェクト】\n{summarize(ctx)}\n\n{usable}\n\n【指示】\n{instruction}"},
    ]


def validate_into_proposals(plan: EditPlan, ctx: DirectorContext,
                            rates: dict[str, tuple[int, int]] | None = None) -> list[Proposal]:
    members = {m.name: m.id for m in mops.get_mv(ctx.timeline).members}
    sounds = set(ctx.sounds) if ctx.sounds else set()
    basis = ctx.timeline.fingerprint()
    dur = ctx.timeline.duration
    cut_total = 0.0   # seconds removed by the usable AI cuts so far in this answer
    out = []
    for a in plan.actions:
        problems = check_action(a, ctx.timeline, members, sounds)
        warnings = []
        if a.type == "cut_range" and not problems and dur > 0:
            length = min(a.end, dur) - max(a.start, 0.0)
            if (cut_total + length) / dur > MAX_AI_CUT_SHARE:
                problems.append(f"この回答のカットを合わせると動画の {MAX_AI_CUT_SHARE:.0%} を"
                                "超えて削除するため使えません")
            else:
                cut_total += length
        if a.type == "cut_range":   # AI cuts are checked against the conversation too
            for x in ctx.transcript:
                if x["start"] + 0.05 < a.start < x["end"] - 0.05 or x["start"] + 0.05 < a.end < x["end"] - 0.05:
                    warnings.append(f"発言の途中で切れます（「{x['text'][:20]}」）")
                    break
        out.append(Proposal(source="ai", action=a, problems=problems, warnings=warnings, basis=basis,
                            naturalness=(0.4 if warnings else None),
                            status="invalid" if problems else "pending"))
    if rates:  # rank by the user's past acceptance (auxiliary only)
        def score(p: Proposal) -> float:
            acc, tot = rates.get(p.action.type, (0, 0))
            prior = (acc + 1) / (tot + 2)
            return -(0.6 * p.action.confidence + 0.4 * prior)
        out.sort(key=score)
    return out


def ask(client: OllamaClient, model: str, instruction: str, ctx: DirectorContext,
        cpu_only: bool = False, rates: dict | None = None) -> tuple[str, list[Proposal]]:
    """Blocking call (run in a worker thread). Returns (summary, proposals)."""
    messages = build_messages(instruction, ctx)
    with GPU_LOCK.acquire("llm"):
        raw = client.chat_json(model, messages, schema=plan_json_schema(), cpu_only=cpu_only)
    plan = parse_plan(raw)
    return plan.summary, validate_into_proposals(plan, ctx, rates)


def proposals_to_json(props: list[Proposal]) -> list[dict]:
    return [json.loads(p.model_dump_json()) for p in props]
