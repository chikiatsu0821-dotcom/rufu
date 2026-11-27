"""AIアシスタント: natural-language editing requests -> proposals (local Ollama only)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout,
                               QWidget)
from PySide6.QtCore import Qt, Signal

from editai.ai import director
from editai.ai.ollama_client import OllamaClient, OllamaError
from editai.ai.resources import decide, snapshot, vram_held_mb
from editai.subtitles.model import transcript_for_ai
from editai.ui.context import AppContext
from editai.ui.pages.common import page_header
from editai.ui.proposals import ProposalPanel
from editai.ui.workers import run_in_background

EXAMPLES = ["もっとテンポよくして", "面白いところを探して", "この会話を自然に短くして",
            "この場面は別の人の視点にした方がいい？", "BGMを少し小さくして", "合う効果音を提案して"]


class AssistantPage(QWidget):
    answered = Signal()

    def __init__(self, ctx: AppContext, focus_provider: Callable[[], tuple[float, float] | None]
                 = lambda: None, sound_names: Callable[[], list[str]] = lambda: []):
        super().__init__()
        self.setObjectName("Page")
        self.ctx = ctx
        self.focus_provider = focus_provider
        self.sound_names = sound_names
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(page_header(
            "AIアシスタント",
            "このPCのAI（Ollama）に編集を相談します。AIは提案だけを行い、適用するかはあなたが決めます。"
            "データが外部に送信されることはありません。"))

        row = QHBoxLayout()
        self.status = QLabel("AIの状態を確認しています…")
        row.addWidget(self.status, 1)
        row.addWidget(QLabel("モデル"))
        self.model = QComboBox()
        self.model.setMinimumWidth(220)
        self.model.currentIndexChanged.connect(self._model_chosen)
        row.addWidget(self.model)
        b_ref = QPushButton("更新")
        b_ref.clicked.connect(self.refresh_models)
        row.addWidget(b_ref)
        self.cpu_only = QCheckBox("CPUのみ")
        self.cpu_only.setToolTip("GPUを使わずに実行します（CapCutの書き出し中など）")
        row.addWidget(self.cpu_only)
        lay.addLayout(row)

        ask = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("例: もっとテンポよくして")
        self.input.returnPressed.connect(self.send)
        ask.addWidget(self.input, 1)
        self.scope = QComboBox()
        self.scope.addItem("動画全体", "all")
        self.scope.addItem("IN〜OUTの範囲", "range")
        ask.addWidget(self.scope)
        self.b_send = QPushButton("相談する")
        self.b_send.setObjectName("Primary")
        self.b_send.clicked.connect(self.send)
        ask.addWidget(self.b_send)
        lay.addLayout(ask)
        ex = QHBoxLayout()
        for e in EXAMPLES:
            b = QPushButton(e)
            b.clicked.connect(lambda _=False, e=e: (self.input.setText(e), self.send()))
            ex.addWidget(b)
        ex.addStretch(1)
        lay.addLayout(ex)

        split = QSplitter(Qt.Orientation.Vertical)
        self.answer = QPlainTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setPlaceholderText("AIの回答の要約がここに表示されます。")
        split.addWidget(self.answer)
        self.panel = ProposalPanel(ctx, sources={"ai"})
        split.addWidget(self.panel)
        split.setSizes([120, 480])
        lay.addWidget(split, 1)

        ctx.settings_changed.connect(lambda _s: None)
        self.refresh_models()

    def client(self) -> OllamaClient:
        return OllamaClient(self.ctx.settings.ollama_host)

    def refresh_models(self) -> None:
        try:
            c = self.client()
        except OllamaError as exc:
            self.status.setText(f"⚠ {exc}")
            return
        # Only the latest refresh may update the list: an older request (e.g. to a previous
        # Ollama address) can finish later and must not overwrite the newer result.
        self._models_request = getattr(self, "_models_request", 0) + 1
        req = self._models_request

        def done(models) -> None:
            if req == self._models_request:
                self._models_loaded(models)

        def failed(msg: str) -> None:
            if req == self._models_request:
                self.status.setText(f"⚠ {msg}")

        run_in_background(lambda: (c.is_running() and c.list_models()) or None, owner=self,
                          on_done=done, on_error=failed)

    def _models_loaded(self, models) -> None:
        self.model.blockSignals(True)
        self.model.clear()
        if models is None:
            self.status.setText("⚠ Ollama が起動していません。Ollama を起動して「更新」を押してください。")
        elif not models:
            self.status.setText("⚠ AIモデルがインストールされていません。Ollama でモデルを導入してください"
                                "（導入するモデルとライセンスはご自身で確認してください）。")
        else:
            self.status.setText(f"● Ollama 接続中（モデル {len(models)} 個）")
            for m in models:
                label = m["name"] + (f"  {m['parameter_size']}" if m["parameter_size"] else "")
                self.model.addItem(label, m["name"])
            i = self.model.findData(self.ctx.settings.ai_model)
            self.model.setCurrentIndex(max(0, i))
        self.model.blockSignals(False)
        # The saved model may be unset or no longer installed (or installed on another Ollama):
        # keep the setting in step with what the list shows, never a model that is not there.
        if self.model.count() and self.model.currentData() != self.ctx.settings.ai_model:
            self._model_chosen()

    def _model_chosen(self) -> None:
        name = self.model.currentData()
        if name and name != self.ctx.settings.ai_model:
            self.ctx.update_settings(self.ctx.settings.model_copy(update={"ai_model": name}))

    def build_context(self) -> director.DirectorContext:
        p = self.ctx.project
        focus = self.focus_provider() if self.scope.currentData() == "range" else None
        return director.DirectorContext(
            timeline=self.ctx.session.timeline.model_copy(deep=True),
            transcript=transcript_for_ai(self.ctx.session.timeline),
            analysis=dict(p.get_state("analysis", {}) or {}),
            sounds=self.sound_names(), focus=focus)

    def send(self, forced: bool = False) -> None:
        text = self.input.text().strip()
        if not text:
            return
        if not self.ctx.project or not self.ctx.session:
            QMessageBox.information(self, "AIアシスタント", "先にプロジェクトを開いてください。")
            return
        if self.scope.currentData() == "range" and not self.focus_provider():
            QMessageBox.information(self, "AIアシスタント", "動画編集画面で IN と OUT を指定してください。")
            return
        model = self.model.currentData() or self.ctx.settings.ai_model
        try:
            client = self.client()
        except OllamaError as exc:
            QMessageBox.warning(self, "AIアシスタント", str(exc))
            return
        mode = self.ctx.settings.performance_mode
        self.b_send.setEnabled(False)

        def check_resources():   # worker thread: nvidia-smi and Ollama may take a moment
            snap = snapshot()
            snap.reclaimable_vram_mb = vram_held_mb(client.loaded_models(), model)
            return decide("llm", mode, snap, user_forced=forced)

        run_in_background(check_resources, owner=self,
                          on_done=lambda d: self._start(d, client, model, text),
                          on_error=self._failed)

    def _start(self, d, client: OllamaClient, model: str, text: str) -> None:
        if not d.allowed:
            self.b_send.setEnabled(True)
            ans = QMessageBox.question(self, "AI処理を待機中", d.message + "\n\n今すぐ実行しますか？")
            if ans == QMessageBox.StandardButton.Yes:
                self.send(forced=True)
            return
        if d.message:
            self.ctx.message.emit(d.message)
        cpu_only = self.cpu_only.isChecked() or not d.use_gpu
        rates = self.ctx.store.acceptance_rates()
        ctxdata = self.build_context()
        self.answer.setPlainText("考えています…（ローカルAIのため時間がかかる場合があります）")
        run_in_background(director.ask, client, model, text, ctxdata, cpu_only, rates, owner=self,
                          on_done=self._answered, on_error=self._failed)

    def _answered(self, result) -> None:
        summary, props = result
        self.b_send.setEnabled(True)
        bad = sum(1 for p in props if p.status == "invalid")
        self.answer.setPlainText((summary or "（要約なし）") + f"\n\n提案 {len(props)} 件"
                                 + (f"（うち {bad} 件はこのプロジェクトでは使えません）" if bad else ""))
        self.ctx.add_proposals(props, replace_source="ai")
        self.answered.emit()

    def _failed(self, msg: str) -> None:
        self.b_send.setEnabled(True)
        self.answer.setPlainText(f"⚠ {msg}")
        self.answered.emit()
