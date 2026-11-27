import json

import pytest

from editai.ai import director
from editai.ai.apply import apply_proposals
from editai.ai.ollama_client import OllamaClient, OllamaError, ensure_local
from editai.ai.plan import PlanParseError, Proposal, parse_plan
from editai.ai.resources import GPU_LOCK, Decision, ResourceSnapshot, decide, vram_held_mb
from editai.core.config import AppStore, PerformanceMode
from editai.multicam import ops as mops
from editai.multicam.model import Member, MultiView, TrackAssignment
from editai.timeline.model import Timeline
from editai.timeline.ops import EditError
from editai.timeline.session import EditSession
from tests.fakes import FakeOllama


def mv_timeline():
    tl = Timeline()
    mv = MultiView(members=[Member(name=n, media_id=i, tracks=[TrackAssignment(stream=0, role="mic")])
                            for i, n in enumerate(["A", "B"], start=1)])
    mops.build_multiview_timeline(tl, mv, {1: 60.0, 2: 60.0})
    return tl


# ------------------------------------------------------------ plan parsing
def test_parse_plan_drops_invalid_and_unknown_actions():
    raw = json.dumps({"summary": "テンポ改善", "actions": [
        {"type": "cut_range", "start": 1, "end": 2, "reason": "長い沈黙"},
        {"type": "run_python", "code": "import os; os.remove('x')"},         # unknown type
        {"type": "cut_range", "start": 1, "end": 2, "shell": "rm -rf /"},   # extra field
        {"type": "cut_range", "start": -5, "end": 2},                       # invalid value
        {"type": "note", "text": "ここは自然なので残しましょう"},
    ]})
    plan = parse_plan(raw)
    assert [a.type for a in plan.actions] == ["cut_range", "note"]
    assert "3 件を除外" in plan.summary


def test_parse_plan_rejects_non_json():
    with pytest.raises(PlanParseError):
        parse_plan("はい、カットします！")
    with pytest.raises(PlanParseError):
        parse_plan("[1,2]")
    assert parse_plan("```json\n{\"actions\": []}\n```").actions == []


def test_check_against_timeline():
    tl = mv_timeline()
    ctx = director.DirectorContext(tl, sounds=["ドン"])
    plan = parse_plan({"actions": [
        {"type": "switch_view", "member": "Z", "start": 1, "end": 2},
        {"type": "switch_view", "member": "B", "start": 1, "end": 2},
        {"type": "cut_range", "start": 100, "end": 120},
        {"type": "add_sound", "sound": "知らない音", "at": 3},
        {"type": "set_track_volume", "track": "A_マイク", "volume": 0.5},
    ]})
    props = director.validate_into_proposals(plan, ctx)
    assert [p.status for p in props] == ["invalid", "pending", "invalid", "invalid", "pending"]


def test_ai_cuts_may_not_remove_most_of_the_video():
    # Seen with qwen2.5:7b on Windows: "make it snappier" -> cut 0:00-end (the whole video).
    tl = mv_timeline()   # 60 s
    ctx = director.DirectorContext(tl)
    plan = parse_plan({"actions": [
        {"type": "cut_range", "start": 0, "end": 60},     # everything
        {"type": "cut_range", "start": 0, "end": 31},     # just over half on its own
        {"type": "cut_range", "start": 0, "end": 20},     # ok (20 s)
        {"type": "cut_range", "start": 25, "end": 35},    # ok (total 30 s = 50 %)
        {"type": "cut_range", "start": 40, "end": 42},    # would push the total past 50 %
    ]})
    props = director.validate_into_proposals(plan, ctx)
    assert [p.status for p in props] == ["invalid", "invalid", "pending", "pending", "invalid"]
    assert "100%" in props[0].problems[0]
    assert "合わせると" in props[4].problems[0]


def test_apply_whitelist_and_cut_order():
    tl = mv_timeline()
    s = EditSession(tl)
    props = [Proposal(action=a) for a in parse_plan({"actions": [
        {"type": "cut_range", "start": 10, "end": 12},
        {"type": "cut_range", "start": 30, "end": 35},
        {"type": "switch_view", "member": "B", "start": 40, "end": 45},
        {"type": "set_track_volume", "track": "B_マイク", "volume": 0.5},
        {"type": "highlight", "start": 1, "end": 3, "title": "見どころ"},
    ]}).actions]
    s.apply("AI提案を適用", apply_proposals, props)
    assert s.timeline.duration == pytest.approx(53.0)
    # switch planned at 40-45 in ORIGINAL time; after 7 s of earlier cuts it sits at 33-38
    b_id = mops.get_mv(s.timeline).members[1].id
    assert mops.angle_at(s.timeline, 35.0) == b_id
    assert mops.angle_at(s.timeline, 39.0) != b_id
    assert next(t for t in s.timeline.tracks if t.name == "B_マイク").volume == 0.5
    s.undo()  # one step undoes everything
    assert s.timeline.duration == pytest.approx(60.0)


def test_unsupported_effect_type_raises_safely():
    tl = mv_timeline()
    p = Proposal(action=parse_plan({"actions": [
        {"type": "add_effect", "effect": "zoom_in", "start": 1, "end": 2}]}).actions[0])
    import editai.ai.apply as ap
    saved = dict(ap.HANDLERS)
    ap.HANDLERS.clear()
    try:
        with pytest.raises(EditError):
            apply_proposals(tl, [p])
    finally:
        ap.HANDLERS.update(saved)


# ------------------------------------------------------------- client
def test_only_local_hosts_allowed():
    assert ensure_local("http://localhost:11434") == "http://localhost:11434"
    assert ensure_local("http://[::1]:11434/")
    for bad in ("http://example.com:11434", "http://192.168.1.10:11434", "ftp://127.0.0.1"):
        with pytest.raises(OllamaError):
            ensure_local(bad)


def test_client_and_director_end_to_end(fake_ollama):
    c = OllamaClient(fake_ollama)
    assert c.is_running()
    assert c.list_models()[0]["name"] == "local-model:latest"
    tl = mv_timeline()
    summary, props = director.ask(c, "local-model:latest", "テンポよくして",
                                  director.DirectorContext(tl, transcript=[
                                      {"start": 4, "end": 5, "speaker": "A", "text": "えーと"}]),
                                  cpu_only=True)
    assert summary == "ok" and props[0].status == "pending"
    path, payload = FakeOllama.seen[-1]
    assert path == "/api/chat" and payload["options"]["num_gpu"] == 0
    assert "えーと" in payload["messages"][1]["content"]
    assert payload["format"]["title"] == "EditPlan"       # schema-constrained output
    assert not GPU_LOCK.busy
    with pytest.raises(OllamaError, match="モデル"):
        c.chat_json("", [])


def test_client_reports_when_not_running():
    c = OllamaClient("http://127.0.0.1:9", timeout=1)
    assert not c.is_running()
    with pytest.raises(OllamaError, match="接続"):
        c.list_models()


# ----------------------------------------------------------- resources
def snap(**kw):
    base = dict(cpu_pct=10, ram_used_gb=8, ram_total_gb=32, gpu_name="RTX", gpu_util_pct=10,
                vram_used_mb=1000, vram_total_mb=8188, capcut_running=False)
    base.update(kw)
    return ResourceSnapshot(**base)


def test_decide_policies():
    assert decide("llm", PerformanceMode.AUTO, snap()) == Decision(True, True, "")
    d = decide("llm", PerformanceMode.AUTO, snap(vram_used_mb=6000))
    assert d.allowed and not d.use_gpu and "VRAM" in d.message
    d = decide("whisper", PerformanceMode.CAPCUT_PRIORITY, snap(capcut_running=True))
    assert not d.allowed and "CapCut" in d.message
    assert decide("whisper", PerformanceMode.CAPCUT_PRIORITY, snap(capcut_running=True),
                  user_forced=True).allowed
    assert not decide("llm", PerformanceMode.LIGHTWEIGHT, snap()).use_gpu
    assert not decide("llm", PerformanceMode.AUTO, snap(vram_total_mb=None, vram_used_mb=None)).use_gpu
    assert not decide("llm", PerformanceMode.AUTO, snap(ram_used_gb=31)).allowed


def test_vram_of_the_loaded_model_counts_as_free():
    # Seen on Windows: the 2nd request found qwen2.5:7b still in VRAM (5.5/8 GB used),
    # judged "not enough VRAM" and reloaded the same model on the CPU.
    ps = [{"name": "qwen2.5:7b", "model": "qwen2.5:7b", "size_vram": 4_800 * 1024 * 1024},
          {"name": "other:1b", "size_vram": 900 * 1024 * 1024}]
    assert vram_held_mb(ps, "qwen2.5:7b") == 4800
    assert vram_held_mb(ps, "missing") == 0
    assert vram_held_mb([], "qwen2.5:7b") == 0
    busy = snap(vram_used_mb=5600)
    assert not decide("llm", PerformanceMode.AUTO, busy).use_gpu
    busy.reclaimable_vram_mb = vram_held_mb(ps, "qwen2.5:7b")
    assert decide("llm", PerformanceMode.AUTO, busy).use_gpu


def test_gpu_lock_is_exclusive():
    with GPU_LOCK.acquire("llm"):
        assert GPU_LOCK.busy and GPU_LOCK.current == "llm"
        with pytest.raises(RuntimeError, match="待って"):
            with GPU_LOCK.acquire("whisper", timeout=0.05):
                pass
    assert not GPU_LOCK.busy


def test_decision_history_and_reset(tmp_path):
    st = AppStore(tmp_path / "a.sqlite")
    st.record_decision("ai", "cut_range", True)
    st.record_decision("ai", "cut_range", False)
    st.record_decision("ai", "switch_view", True)
    assert st.acceptance_rates() == {"cut_range": (1, 2), "switch_view": (1, 1)}
    assert len(st.decision_history()) == 3
    st.reset_decisions()
    assert st.decision_history() == []
    st.close()
