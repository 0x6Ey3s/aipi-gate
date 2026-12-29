"""Two web pages: the visitor's screen and the guard's control page."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import ROOT, DisplayConfig
from .remote import RemoteControl

log = logging.getLogger(__name__)
WEB = ROOT / "aipigate" / "web"


class Display:
    """What the visitor must see now. Safe to use from several threads."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state = {"kind": "idle", "text": "Welcome", "step": 0, "seconds": 0, "number": 0}

    def show(self, kind: str, text: str, step: int = 0, seconds: float = 0) -> None:
        """`step` is 1 = face, 2 = live person, 3 = decision. `seconds` starts a countdown."""
        with self._lock:
            if (kind, text) == (self._state["kind"], self._state["text"]):
                return
            number = self._state["number"] + 1
            self._state = {"kind": kind, "text": text, "step": step, "seconds": seconds, "number": number}
        log.info("SCREEN: %s", text)

    def state(self) -> dict:
        with self._lock:
            return dict(self._state)


class DisplayServer:
    """Serves the pages (read only) and receives signed remote orders."""

    def __init__(
        self,
        config: DisplayConfig,
        display: Display,
        remote: RemoteControl,
        on_order: Callable[[str], str],
        on_refused: Callable[[str, str], None],
        status: Callable[[], dict] = dict,
        history: Callable[[int], list[dict]] = lambda days: [],
        logs: Callable[[], list[dict]] = list,
        preview: Callable[[], bytes | None] = lambda: None,
    ):
        html = "text/html; charset=utf-8"  # everything is local: the door may have no Internet
        pages = {
            "/": ((WEB / "visitor.html").read_bytes(), html),
            "/control": ((WEB / "control.html").read_bytes(), html),
            "/archivo.woff2": ((WEB / "archivo.woff2").read_bytes(), "font/woff2"),
        }

        class Handler(BaseHTTPRequestHandler):
            timeout = 10
            server_version = "AiPiGate"
            sys_version = ""

            def do_GET(self) -> None:
                if self.path in pages:
                    self._answer(200, *pages[self.path])
                elif self.path == "/api/state":
                    self._json(200, display.state())
                elif self.path == "/api/status":
                    self._json(200, status())
                elif self.path in ("/api/journal/1", "/api/journal/7", "/api/journal/30"):
                    self._json(200, {"visits": history(int(self.path.rpartition("/")[2]))})
                elif self.path == "/api/logs":
                    self._json(200, {"lines": logs()})
                elif self.path.partition("?")[0] == "/api/camera.jpg":
                    image = preview()
                    if image is None:
                        self._json(404, {"error": "no image now"})
                    else:
                        self._answer(200, image, "image/jpeg")
                elif self.path == "/api/nonce":
                    self._json(200, {"nonce": remote.new_nonce()})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self) -> None:
                if self.path != "/api/order":
                    self._json(404, {"error": "not found"})
                    return
                try:
                    size = int(self.headers.get("Content-Length", 0))
                    if not 0 < size <= 2000:
                        raise ValueError("bad size")
                    data = json.loads(self.rfile.read(size))
                    order, nonce, signature = (str(data.get(key, "")) for key in ("order", "nonce", "signature"))
                except (ValueError, AttributeError):
                    self._json(400, {"error": "bad request"})
                    return
                reason = remote.refusal(order, nonce, signature)
                if reason:
                    on_refused(self.client_address[0], reason)
                    self._json(403, {"error": reason})
                else:
                    self._json(200, {"result": on_order(order)})

            def _json(self, code: int, data: dict) -> None:
                self._answer(code, json.dumps(data).encode(), "application/json")

            def _answer(self, code: int, body: bytes, kind: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_) -> None:
                pass  # the page asks for the state several times per second

        self._server = ThreadingHTTPServer((config.host, config.port), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="display", daemon=True)

    def start(self) -> DisplayServer:
        self._thread.start()
        return self

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
