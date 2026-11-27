"""Minimal Ollama HTTP client - loopback only.

Model names are never hard-coded: the user chooses from the models actually
installed (``/api/tags``). Requests go only to the local machine.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

DEFAULT_HOST = "http://127.0.0.1:11434"


class OllamaError(RuntimeError):
    pass


def ensure_local(host: str) -> str:
    u = urlparse(host)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise OllamaError(f"Ollama のアドレスが正しくありません: {host}")
    name = u.hostname
    if name == "localhost":
        return host.rstrip("/")
    try:
        if ipaddress.ip_address(name).is_loopback:
            return host.rstrip("/")
    except ValueError:
        pass
    raise OllamaError("外部へのデータ送信を防ぐため、Ollama はこのPC（localhost）のみ接続できます。")


class OllamaClient:
    def __init__(self, host: str = DEFAULT_HOST, timeout: float = 300):
        self.host = ensure_local(host)
        self.timeout = timeout

    def _req(self, path: str, payload: dict | None = None, timeout: float | None = None) -> dict:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.host + path, data=data,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if payload is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            raise OllamaError(f"Ollama エラー {exc.code}: {body}") from exc
        except (urllib.error.URLError, socket.timeout, ConnectionError) as exc:
            raise OllamaError("Ollama に接続できません。Ollama が起動しているか確認してください。") from exc

    def is_running(self) -> bool:
        try:
            self._req("/api/version", timeout=1.5)
            return True
        except OllamaError:
            return False

    def list_models(self) -> list[dict]:
        """Installed models: [{'name', 'size', 'parameter_size', 'quantization'}]."""
        data = self._req("/api/tags", timeout=5)
        out = []
        for m in data.get("models", []):
            d = m.get("details", {}) or {}
            out.append({"name": m.get("name") or m.get("model", ""), "size": m.get("size", 0),
                        "parameter_size": d.get("parameter_size", ""),
                        "quantization": d.get("quantization_level", "")})
        return out

    def loaded_models(self) -> list[dict]:
        try:
            return self._req("/api/ps", timeout=5).get("models", [])
        except OllamaError:
            return []

    def chat_json(self, model: str, messages: list[dict], schema: dict | None = None,
                  cpu_only: bool = False, keep_alive: str | int = "2m",
                  temperature: float = 0.2) -> str:
        if not model:
            raise OllamaError("AIモデルが選択されていません。設定画面またはAIアシスタントで選んでください。")
        options = {"temperature": temperature}
        if cpu_only:
            options["num_gpu"] = 0
        payload = {"model": model, "messages": messages, "stream": False,
                   "format": schema or "json", "options": options, "keep_alive": keep_alive}
        data = self._req("/api/chat", payload)
        return (data.get("message") or {}).get("content", "")

    def unload(self, model: str) -> None:
        """Free VRAM held by a model."""
        if model:
            try:
                self._req("/api/generate", {"model": model, "keep_alive": 0}, timeout=15)
            except OllamaError:
                pass
