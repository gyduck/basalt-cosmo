"""Standard-library HTTP service: a tiny router plus static file mounting.

The launcher embeds one HTTP server that answers both the JSON API and the
local console pages. Routes are registered as (method, path) pairs; any GET
that no route claims falls through to the mounted static directory. Errors
carry an HTTP status and a JSON body so the console can render them.
"""

from __future__ import annotations

import json
import mimetypes
import os
import threading as threading_mod
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional, Union
from urllib.parse import parse_qs, unquote, urlparse


class ApiError(Exception):
    """Raised by route handlers; becomes a JSON error response."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class RawBytes:
    """Marker payload: send these bytes verbatim with an explicit type."""

    def __init__(self, data: bytes, content_type: str):
        self.data = data
        self.content_type = content_type


class Request:
    """Parsed view of one incoming HTTP request."""

    def __init__(self, method: str, path: str, query: dict, body: bytes):
        self.method = method
        self.path = path
        self.query = {k: v[0] for k, v in query.items()}
        self.body = body

    def json(self) -> dict:
        """Decode the body as a JSON object; ApiError(400) when malformed."""
        if not self.body:
            return {}
        try:
            decoded = json.loads(self.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "request body is not valid JSON")
        if not isinstance(decoded, dict):
            raise ApiError(400, "request body must be a JSON object")
        return decoded

    def flag(self, name: str) -> bool:
        """True when a query flag such as ?privileged=1 is present."""
        raw = self.query.get(name, "")
        return raw.lower() in ("1", "true", "yes", "on")


def _json_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class CosmoRequestHandler(BaseHTTPRequestHandler):
    server_version = "Basalt Cosmo/0.1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose_logging", False):
            super().log_message(fmt, *args)

    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        request = Request(method, unquote(parsed.path),
                          parse_qs(parsed.query), self._read_body())
        try:
            status, payload = self.server.app.handle_request(request)
        except Exception as exc:  # defensive: never leak a traceback
            status, payload = 500, RawBytes(
                _json_bytes({"error": "internal error: %s" % exc}),
                "application/json; charset=utf-8")
        self._send(status, payload)

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        return self.rfile.read(length) if length > 0 else b""

    def _send(self, status: int, payload: Union[bytes, RawBytes]) -> None:
        if isinstance(payload, RawBytes):
            body, content_type = payload.data, payload.content_type
        else:
            body, content_type = payload, "application/json; charset=utf-8"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self): self._handle("GET")
    def do_HEAD(self): self._handle("GET")
    def do_POST(self): self._handle("POST")
    def do_PUT(self): self._handle("PUT")
    def do_DELETE(self): self._handle("DELETE")


class CosmoHttpService:
    """Bundles a route table with a static-directory fallback.

    Routes map (method, path) to handler(request) -> (status, payload).
    Payloads are serialized as JSON unless wrapped in RawBytes. Handlers
    may raise ApiError to steer the status. Static GETs for unclaimed
    paths are served from the mounted directory; directories resolve to
    their index.html.
    """

    _EXTRA_TYPES = {
        ".html": "text/html; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
    }

    def __init__(self, static_dir: Optional[str] = None):
        self.routes: dict = {}
        self.static_dir = os.path.abspath(static_dir) if static_dir else None

    def route(self, method: str, path: str, handler: Callable) -> None:
        self.routes[(method.upper(), path)] = handler

    # ------------------------------------------------------------- dispatch
    def handle_request(self, request: Request):
        handler = self.routes.get((request.method, request.path))
        if handler is not None:
            try:
                status, payload = handler(request)
            except ApiError as exc:
                status, payload = exc.status, {"error": exc.message}
            if not isinstance(payload, RawBytes):
                payload = RawBytes(_json_bytes(payload),
                                   "application/json; charset=utf-8")
            return status, payload
        if request.path.startswith("/api/"):
            return 404, RawBytes(_json_bytes({"error": "no such API endpoint"}),
                                 "application/json; charset=utf-8")
        if request.method in ("GET", "HEAD") and self.static_dir:
            return self._serve_static(request.path)
        return 404, RawBytes(_json_bytes({"error": "not found"}),
                             "application/json; charset=utf-8")

    # -------------------------------------------------------------- static
    def _serve_static(self, url_path: str):
        root = self.static_dir
        relative = url_path.lstrip("/")
        candidate = os.path.normpath(os.path.join(root, relative))
        # traversal guard: the resolved path must stay inside the directory
        if candidate != root and not candidate.startswith(root + os.sep):
            return 403, RawBytes(_json_bytes({"error": "forbidden"}),
                                 "application/json; charset=utf-8")
        if os.path.isdir(candidate):
            candidate = os.path.join(candidate, "index.html")
        if not os.path.isfile(candidate):
            return 404, RawBytes(_json_bytes({"error": "not found"}),
                                 "application/json; charset=utf-8")
        try:
            with open(candidate, "rb") as fh:
                data = fh.read()
        except OSError:
            return 500, RawBytes(_json_bytes({"error": "read failure"}),
                                 "application/json; charset=utf-8")
        ext = os.path.splitext(candidate)[1].lower()
        content_type = self._EXTRA_TYPES.get(ext) or (
            mimetypes.guess_type(candidate)[0] or "application/octet-stream")
        return 200, RawBytes(data, content_type)


class CosmoServer:
    """Owns the listening socket and the request service."""

    def __init__(self, service: CosmoHttpService, host: str = "127.0.0.1",
                 port: int = 0):
        self.service = service
        inner = self

        class _Handler(CosmoRequestHandler):
            @property
            def app(self):
                return inner.service

        self._httpd = ThreadingHTTPServer((host, port), _Handler)
        self._httpd.app = service          # handler reads server.app
        self._httpd.daemon_threads = True
        self._thread: Optional[threading_mod.Thread] = None
        self._serving = False         # serving requested or begun
        self._serve_started = False   # serve_forever actually began

    @property
    def host(self) -> str:
        return self._httpd.server_address[0]

    @property
    def port(self) -> int:
        return self._httpd.server_address[1]

    @property
    def is_serving(self) -> bool:
        """True while serving has been requested (background or foreground)."""
        return self._serving

    @property
    def served_in_background(self) -> bool:
        """True when a dedicated thread runs serve_forever."""
        return self._thread is not None

    def serve_forever(self) -> None:
        self._serving = True
        self._serve_started = True
        try:
            self._httpd.serve_forever(poll_interval=0.2)
        finally:
            self._serving = False

    def start_background(self) -> None:
        self._serving = True
        self._serve_started = True
        self._thread = threading_mod.Thread(
            target=self.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._serving = False
        if self._serve_started:
            # Wait for the serving loop to leave; safe to call this from a
            # request thread of the very server being retired. A server
            # that never began serving needs no shutdown handshake.
            self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

