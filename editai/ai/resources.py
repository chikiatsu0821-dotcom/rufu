"""GPU / memory awareness for AI work on an RTX 4060 Ti 8GB class machine.

- Only one heavy GPU job at a time (LLM and Whisper never run together on the GPU).
- Performance modes decide whether AI may run and whether to force CPU.
- If CapCut is running (e.g. exporting), AI work is held back in CapCut priority
  mode and the user is told why.
"""

from __future__ import annotations

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

import psutil

from editai.core import env_check
from editai.core.config import PerformanceMode

MIN_FREE_VRAM_MB = {"llm": 3500, "whisper": 2500}
CAPCUT_PROCESS_NAMES = ("capcut.exe", "capcut", "jianyingpro.exe")


@dataclass
class ResourceSnapshot:
    cpu_pct: float
    ram_used_gb: float
    ram_total_gb: float
    gpu_name: str | None = None
    gpu_util_pct: int | None = None
    vram_used_mb: int | None = None
    vram_total_mb: int | None = None
    capcut_running: bool = False
    # VRAM already held by the model we are about to use (Ollama keeps it loaded for a
    # while). It is "used" for nvidia-smi but available to the next request of that model.
    reclaimable_vram_mb: int = 0

    @property
    def vram_free_mb(self) -> int | None:
        if self.vram_total_mb is None or self.vram_used_mb is None:
            return None
        return self.vram_total_mb - self.vram_used_mb + self.reclaimable_vram_mb

    @property
    def ram_free_gb(self) -> float:
        return self.ram_total_gb - self.ram_used_gb


def capcut_running() -> bool:
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() in CAPCUT_PROCESS_NAMES:
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def vram_held_mb(loaded_models: list[dict], model: str) -> int:
    """VRAM (MB) that Ollama's /api/ps reports for ``model`` (0 if it is not loaded)."""
    total = 0
    for m in loaded_models:
        if model and (m.get("name") == model or m.get("model") == model):
            try:
                total += int(m.get("size_vram") or 0)
            except (TypeError, ValueError):
                continue
    return total // (1024 * 1024)


def snapshot(with_gpu: bool = True) -> ResourceSnapshot:
    vm = psutil.virtual_memory()
    s = ResourceSnapshot(cpu_pct=psutil.cpu_percent(None), ram_used_gb=vm.used / 1024**3,
                         ram_total_gb=vm.total / 1024**3, capcut_running=capcut_running())
    if with_gpu:
        gpus = env_check.query_nvidia_gpus()
        if gpus:
            g = gpus[0]
            s.gpu_name, s.gpu_util_pct = g.name, g.utilization_pct
            s.vram_used_mb, s.vram_total_mb = g.vram_used_mb, g.vram_total_mb
    return s


@dataclass
class Decision:
    allowed: bool
    use_gpu: bool
    message: str = ""


def decide(kind: str, mode: PerformanceMode, snap: ResourceSnapshot, user_forced: bool = False
           ) -> Decision:
    """Whether an AI job ('llm' | 'whisper' | 'analysis') may run now, and on which device."""
    if mode == PerformanceMode.CAPCUT_PRIORITY and snap.capcut_running and not user_forced:
        return Decision(False, False, "CapCut優先モードのため、CapCutの起動中はAI処理を待機しています。"
                                      "急ぐ場合は「今すぐ実行」を押してください。")
    if mode == PerformanceMode.LIGHTWEIGHT:
        return Decision(True, False, "軽量モード: CPUで処理します（時間がかかります）。")
    if snap.ram_free_gb < 2.0:
        return Decision(user_forced, False,
                        "空きメモリが少ないため処理を控えています。他のアプリを閉じてください。")
    if snap.vram_total_mb is None:
        return Decision(True, False, "GPUを検出できないためCPUで処理します。")
    need = MIN_FREE_VRAM_MB.get(kind, 1500)
    free = snap.vram_free_mb or 0
    if free < need:
        msg = f"GPUのメモリ（VRAM）が不足しています（空き {free}MB / 必要 約{need}MB）。CPUで処理します。"
        if snap.capcut_running:
            msg += " CapCutがGPUを使用中の可能性があります。"
        return Decision(True, False, msg)
    if snap.gpu_util_pct is not None and snap.gpu_util_pct > 85 and mode != PerformanceMode.AI_ANALYSIS:
        return Decision(True, False, f"GPUの使用率が高いため（{snap.gpu_util_pct}%）CPUで処理します。")
    return Decision(True, True, "")


class GpuJobLock:
    """Process-wide lock: at most one heavy GPU job (LLM or Whisper) at a time."""

    def __init__(self):
        self._lock = threading.Lock()
        self.current: str | None = None
        self.since: float | None = None

    @contextmanager
    def acquire(self, kind: str, timeout: float = 600):
        if not self._lock.acquire(timeout=timeout):
            raise RuntimeError(f"他のAI処理（{self.current}）が終わるのを待っています。しばらくしてから再実行してください。")
        self.current, self.since = kind, time.monotonic()
        try:
            yield
        finally:
            self.current, self.since = None, None
            self._lock.release()

    @property
    def busy(self) -> bool:
        return self._lock.locked()


GPU_LOCK = GpuJobLock()
