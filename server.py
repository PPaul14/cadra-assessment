#!/usr/bin/env python3
"""HTTP server for the internal project dashboard.

Run from the repository root:  python server.py
Routes:
  GET  /             -> dashboard.html
  GET  /health       -> {"status": "ok"}
  GET  /api/metrics  -> {"status": "ok", "as_of": "2026-10-31", "metrics": {...}}
  POST /api/ask      -> {"answer", "status", "trace_id", "sources"}
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.agent import answer_question
from src.metrics import AS_OF, scalar_metrics

DASHBOARD = (
    ROOT
    / "internal-project-dashboard-ai-engineer-beginner"
    / "Starter"
    / "dashboard.html"
)
PORT = int(os.environ.get("PORT", "8080"))
AS_OF_STR = AS_OF.isoformat()


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, path: Path) -> None:
        if not path.exists():
            return self._send(404, {"status": "error", "error": "not found"})
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self) -> None:
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path in ("/", "/dashboard.html", "/index.html"):
            return self._send_html(DASHBOARD)
        if path == "/health":
            return self._send(200, {"status": "ok"})
        if path == "/api/metrics":
            return self._send(
                200,
                {
                    "status": "ok",
                    "as_of": AS_OF_STR,
                    "metrics": scalar_metrics(),
                },
            )
        return self._send(404, {"status": "error", "error": "not found"})

    def do_POST(self) -> None:
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path != "/api/ask":
            return self._send(404, {"status": "error", "error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            body = {}
        question = (body or {}).get("question")
        if not question:
            return self._send(
                400, {"status": "error", "error": "missing 'question'"}
            )
        result = answer_question(question)
        return self._send(200, result)

    def log_message(self, fmt, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"dashboard server listening on http://0.0.0.0:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
