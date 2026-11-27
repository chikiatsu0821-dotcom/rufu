"""Environment check (Phase 0).

Run from a terminal:  ``python -m editai.core.env_check``

Only local commands are executed and only ``localhost`` is contacted (Ollama).
Nothing is sent to external services.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

import psutil

_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _run(cmd: list[str], timeout: float = 10) -> str | None:
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace", creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


@dataclass
class ToolInfo:
    name: str
    path: str | None = None
    version: str | None = None

    @property
    def found(self) -> bool:
        return self.path is not None


@dataclass
class GpuInfo:
    name: str
    vram_total_mb: int
    vram_used_mb: int
    driver: str = ""
    utilization_pct: int | None = None


@dataclass
class EnvReport:
    os: str
    python_version: str
    python_ok: bool
    cpu_name: str
    cpu_cores_physical: int | None
    cpu_threads: int | None
    ram_total_gb: float
    ram_available_gb: float
    ffmpeg: ToolInfo
    ffprobe: ToolInfo
    ollama: ToolInfo
    ollama_server_running: bool
    gpus: list[GpuInfo] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def cpu_name() -> str:
    if sys.platform == "win32":
        out = _run(["powershell", "-NoProfile", "-Command",
                    "(Get-CimInstance Win32_Processor | Select-Object -First 1).Name"])
        if out:
            return out
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        m = re.search(r"model name\s*:\s*(.+)", cpuinfo.read_text(errors="replace"))
        if m:
            return m.group(1).strip()
    return platform.processor() or "不明"


def find_tool(name: str, version_args: list[str], override: str = "") -> ToolInfo:
    path = override if override and Path(override).is_file() else shutil.which(name)
    if not path:
        return ToolInfo(name=name)
    out = _run([path, *version_args])
    version = out.splitlines()[0] if out else None
    return ToolInfo(name=name, path=path, version=version)


def query_nvidia_gpus() -> list[GpuInfo]:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    out = _run([exe, "--query-gpu=name,memory.total,memory.used,driver_version,utilization.gpu",
                "--format=csv,noheader,nounits"])
    return parse_nvidia_smi(out or "")


def parse_nvidia_smi(text: str) -> list[GpuInfo]:
    gpus = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            continue
        try:
            util = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else None
            gpus.append(GpuInfo(name=parts[0], vram_total_mb=int(float(parts[1])),
                                vram_used_mb=int(float(parts[2])), driver=parts[3],
                                utilization_pct=util))
        except ValueError:
            continue
    return gpus


def ollama_server_running(host: str = "http://127.0.0.1:11434", timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"{host}/api/version", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def collect(ffmpeg_override: str = "", ffprobe_override: str = "") -> EnvReport:
    vm = psutil.virtual_memory()
    py_ok = sys.version_info[:2] == (3, 12)
    report = EnvReport(
        os=f"{platform.system()} {platform.release()} ({platform.version()})",
        python_version=platform.python_version(),
        python_ok=py_ok,
        cpu_name=cpu_name(),
        cpu_cores_physical=psutil.cpu_count(logical=False),
        cpu_threads=psutil.cpu_count(logical=True),
        ram_total_gb=round(vm.total / 1024**3, 1),
        ram_available_gb=round(vm.available / 1024**3, 1),
        ffmpeg=find_tool("ffmpeg", ["-version"], ffmpeg_override),
        ffprobe=find_tool("ffprobe", ["-version"], ffprobe_override),
        ollama=find_tool("ollama", ["--version"]),
        ollama_server_running=ollama_server_running(),
        gpus=query_nvidia_gpus(),
    )
    w = report.warnings
    if not py_ok:
        w.append(f"推奨は Python 3.12 です（現在 {report.python_version}）。")
    if not report.ffmpeg.found or not report.ffprobe.found:
        w.append("FFmpeg / ffprobe が見つかりません。動画の読み込みに必要です。")
    if not report.ollama.found:
        w.append("Ollama が見つかりません。ローカルAI機能（Phase 4以降）に必要です。")
    elif not report.ollama_server_running:
        w.append("Ollama はインストール済みですが、サーバーが起動していません。")
    if not report.gpus:
        w.append("NVIDIA GPU を検出できません。AI処理はCPUで実行されます（低速）。")
    elif report.gpus[0].vram_total_mb < 8000:
        w.append("VRAMが8GB未満です。AIモデルは軽量なものを推奨します。")
    if report.ram_total_gb < 16:
        w.append("RAMが16GB未満です。長尺動画の分析は軽量モードを推奨します。")
    return report


def format_report(r: EnvReport) -> str:
    def tool(t: ToolInfo) -> str:
        return f"{t.version or '(バージョン不明)'}  [{t.path}]" if t.found else "未検出"

    lines = [
        "=== Edit AI 環境チェック ===",
        f"OS        : {r.os}",
        f"Python    : {r.python_version} {'OK' if r.python_ok else '(3.12推奨)'}",
        f"CPU       : {r.cpu_name} ({r.cpu_cores_physical}コア/{r.cpu_threads}スレッド)",
        f"RAM       : {r.ram_total_gb} GB (空き {r.ram_available_gb} GB)",
    ]
    if r.gpus:
        for g in r.gpus:
            lines.append(f"GPU       : {g.name}  VRAM {g.vram_used_mb}/{g.vram_total_mb} MB  driver {g.driver}")
    else:
        lines.append("GPU       : NVIDIA GPU 未検出")
    lines += [
        f"FFmpeg    : {tool(r.ffmpeg)}",
        f"ffprobe   : {tool(r.ffprobe)}",
        f"Ollama    : {tool(r.ollama)}  サーバー: {'起動中' if r.ollama_server_running else '停止/未検出'}",
    ]
    if r.warnings:
        lines.append("--- 注意 ---")
        lines += [f"- {x}" for x in r.warnings]
    return "\n".join(lines)


def main() -> int:
    r = collect()
    if "--json" in sys.argv:
        print(json.dumps(r.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_report(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
