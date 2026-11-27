import pytest

pytest.importorskip("PySide6")

from editai.ai.plan import Proposal, parse_plan  # noqa: E402
from editai.core.config import AppStore  # noqa: E402
from editai.timeline import ops  # noqa: E402
from editai.ui.context import AppContext  # noqa: E402
from editai.ui.main_window import MainWindow  # noqa: E402
from tests.fakes import FakeOllama  # noqa: E402


@pytest.fixture
def win(qtbot, isolated_home):
    ctx = AppContext(AppStore(isolated_home / "app.sqlite"))
    w = MainWindow(ctx)
    qtbot.addWidget(w)
    ctx.new_project("ai")
    ctx.edit("追加", ops.add_media, 1, "video", 30.0, 1)
    yield w
    if ctx.project:
        ctx.close_project()


def test_proposal_apply_reject_persist_and_history(win):
    ctx = win.ctx
    acts = parse_plan({"actions": [
        {"type": "cut_range", "start": 5, "end": 8, "reason": "長い沈黙", "confidence": 0.8},
        {"type": "cut_range", "start": 20, "end": 21, "reason": "言い直し"}]}).actions
    ctx.add_proposals([Proposal(source="analysis", action=a) for a in acts])
    panel = win.editor.proposal_panel
    assert panel.tree.topLevelItemCount() == 2
    first = ctx.proposals[0].id
    n = ctx.apply_proposal_ids([first])
    assert n == 1 and ctx.session.timeline.duration == pytest.approx(27.0)
    ctx.reject_proposal_ids([ctx.proposals[1].id])
    assert [p.status for p in ctx.proposals] == ["applied", "rejected"]
    assert panel.tree.topLevelItemCount() == 0          # only pending shown
    assert ctx.store.acceptance_rates()["cut_range"] == (1, 2)
    win.editor.undo()                                     # one undo reverts the applied proposal
    assert ctx.session.timeline.duration == pytest.approx(30.0)
    win.editor.redo()
    root = ctx.project.root
    ctx.close_project()
    ctx.open_project(root)                                # edits and decisions are persisted
    assert ctx.session.timeline.duration == pytest.approx(27.0)
    assert [p.status for p in ctx.proposals] == ["applied", "rejected"]


def test_preview_jumps_editor(win):
    ctx = win.ctx
    ctx.add_proposals([Proposal(action=parse_plan({"actions": [
        {"type": "cut_range", "start": 10, "end": 12}]}).actions[0])])
    panel = win.editor.proposal_panel
    panel._preview(panel.tree.topLevelItem(0))
    assert win.editor.preview.position == pytest.approx(8.0)


def test_assistant_with_local_fake_ollama(win, qtbot, fake_ollama):
    ctx = win.ctx
    ctx.update_settings(ctx.settings.model_copy(update={"ollama_host": fake_ollama}))
    page = win.assistant
    page.refresh_models()
    # Wait for *this* refresh: the list may already hold models from a real Ollama
    # running on this PC (queried when the page was created).
    qtbot.waitUntil(lambda: page.model.findData("local-model:latest") >= 0, timeout=5000)
    assert ctx.settings.ai_model == "local-model:latest"
    FakeOllama.reply = {"summary": "2か所カット", "actions": [
        {"type": "cut_range", "start": 3, "end": 4, "reason": "沈黙"},
        {"type": "switch_view", "member": "存在しない", "start": 1, "end": 2}]}
    page.input.setText("テンポよくして")
    with qtbot.waitSignal(page.answered, timeout=10000):
        page.send()
    assert "2か所カット" in page.answer.toPlainText()
    assert [p.status for p in ctx.proposals] == ["pending", "invalid"]
    assert ctx.session.timeline.duration == pytest.approx(30.0)   # nothing applied automatically


def test_settings_reject_remote_ollama(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: shown.append(a[2]))
    sp = win.settings_page
    sp.ollama.setText("http://evil.example.com:11434")
    sp.save()
    assert shown and "localhost" in shown[0]
    assert win.ctx.settings.ollama_host.startswith("http://127.0.0.1")
