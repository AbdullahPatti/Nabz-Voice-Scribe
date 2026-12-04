"""Nabz Scribe local app server. Everything stays on the device: the browser records, this server runs the
pipeline (app/pipeline.py) and returns the checked note. Bind is 127.0.0.1 only.

    python app/server.py            # then open http://127.0.0.1:8765 (Chrome on the phone)

Endpoints: GET / (the page), POST /api/dictate (body: 16 kHz mono 16-bit WAV) -> JSON, GET /api/health.
Dictations are written to a temporary file and deleted after the run; nothing is logged except timings.
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pipeline import Pipeline  # noqa: E402

PIPE = Pipeline()
LOCK = threading.Lock()  # one dictation at a time: the phone has 4 fast cores
MAX_BYTES = 16000 * 2 * 120 + 44  # two minutes of audio


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, (HERE / "static" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/health":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/dictate":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 44 or n > MAX_BYTES:
            return self._send(400, {"error": "send 1 s to 2 min of 16 kHz mono WAV"})
        body = self.rfile.read(n)
        if body[:4] != b"RIFF" or body[8:12] != b"WAVE":
            return self._send(400, {"error": "not a WAV file"})
        fd, path = tempfile.mkstemp(suffix=".wav")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(body)
            with LOCK:
                result = PIPE.run(path)
            self._send(200, result)
        except Exception as e:  # report, don't crash the server
            self._send(500, {"error": f"{type(e).__name__}: {e}"})
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def log_message(self, fmt, *args):  # no request logs: they would carry nothing useful and might carry PHI
        pass


if __name__ == "__main__":
    port = int(os.environ.get("NABZ_PORT", "8765"))
    print(f"Nabz Scribe on http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
