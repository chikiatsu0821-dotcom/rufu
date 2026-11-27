"""Test doubles."""

import json
from http.server import BaseHTTPRequestHandler

DEFAULT_REPLY = {"summary": "ok", "actions": [{"type": "cut_range", "start": 5, "end": 6,
                                               "reason": "沈黙", "confidence": 0.7}]}


class FakeOllama(BaseHTTPRequestHandler):
    reply = dict(DEFAULT_REPLY)
    seen: list = []

    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send({"models": [{"name": "local-model:latest", "size": 123,
                                    "details": {"parameter_size": "7B", "quantization_level": "Q4"}}]})
        else:
            self._send({"version": "x"})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.seen.append((self.path, data))
        if self.path == "/api/chat":
            self._send({"message": {"role": "assistant", "content": json.dumps(FakeOllama.reply)}})
        else:
            self._send({})
