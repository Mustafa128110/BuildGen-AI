"""Controllable OpenAI-compatible stub for the disposable F01 Compose suite."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Lock

from buildgen_api.generation_provider import DATA

RECTANGLES = json.loads((Path(DATA) / "fixture-v1.json").read_text())
STATE_LOCK = Lock()
HOLD = re.compile(r"f01:(hold|invalid|unavailable|timeout):[a-f0-9-]{36}")
calls = []
gates = {}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == "/test/ready":
            return self.reply(200, {"ready": True})
        if self.path == "/test/calls":
            with STATE_LOCK:
                snapshot = list(calls)
            return self.reply(200, snapshot)
        self.reply(404, {})

    def do_POST(self):
        if self.path.startswith("/test/release?case="):
            case = self.path.partition("=")[2]
            with STATE_LOCK:
                gate = gates.get(case)
            if gate is None:
                return self.reply(404, {})
            gate.set()
            return self.reply(200, {})
        if self.path != "/v1/chat/completions":
            return self.reply(404, {})
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 2_200_000:
            return self.reply(400, {})
        try:
            body = json.loads(self.rfile.read(size))
            brief = json.loads(body["messages"][1]["content"])
            note = brief["text"]
        except (KeyError, ValueError, TypeError, IndexError):
            return self.reply(400, {})
        control = HOLD.fullmatch(note)
        mode = control[1] if control else "normal"
        with STATE_LOCK:
            gate = gates.setdefault(note, Event()) if mode in {"hold", "timeout"} else None
            calls.append(body)
        if gate is not None:
            gate.wait(10)
        if mode == "unavailable":
            return self.reply(503, {})
        content = "invalid layout" if mode == "invalid" else json.dumps(RECTANGLES)
        self.reply(200, {"choices": [{"message": {"content": content}}]})

    def log_message(self, *_args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("0.0.0.0", 4001), Handler) as server:
        server.serve_forever()
