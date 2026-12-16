"""Stdlib HTTP mock server implementation."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from stubhttp.spec import RouteSpec


@dataclass(frozen=True)
class RequestLogEntry:
    """Structured log entry for a handled HTTP request."""

    timestamp: str
    method: str
    path: str
    status: int
    latency_ms: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def format_text(self) -> str:
        return (
            f"[{self.timestamp}] {self.method} {self.path} -> "
            f"{self.status} ({self.latency_ms:.3f}ms)"
        )

    def format_json(self) -> str:
        payload = {"event": "request", **self.to_dict()}
        return json.dumps(payload)


class _StubRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler backed by a RouteSpec."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        # Suppress BaseHTTPRequestHandler's default stderr logging so CLI output
        # stays clean and deterministic in both text and json modes.
        return

    def _handle_request(self) -> None:
        start = time.monotonic()
        timestamp = datetime.now(timezone.utc).isoformat()
        server: StubHTTPServer = self.server  # type: ignore[assignment]

        # Drain request body if present so keep-alive / client writes complete cleanly.
        content_length = self.headers.get("Content-Length")
        if content_length:
            try:
                length = int(content_length)
                if length > 0:
                    self.rfile.read(length)
            except ValueError:
                pass

        route, allowed_methods = server.spec.match(self.command, self.path)

        if route is not None:
            if route.delay > 0:
                time.sleep(route.delay)
            status = route.status
            headers, body_bytes = route.response_headers_and_body()
        elif allowed_methods:
            status = 405
            headers = {
                "Content-Type": "application/json; charset=utf-8",
                "Allow": ", ".join(allowed_methods),
            }
            body_bytes = json.dumps(
                {
                    "error": "Method Not Allowed",
                    "method": self.command,
                    "path": self.path,
                    "allowed": allowed_methods,
                }
            ).encode("utf-8")
        else:
            status = 404
            headers = {"Content-Type": "application/json; charset=utf-8"}
            body_bytes = json.dumps(
                {
                    "error": "Not Found",
                    "method": self.command,
                    "path": self.path,
                }
            ).encode("utf-8")

        self.send_response(status)
        has_content_length = any(k.lower() == "content-length" for k in headers)
        for hk, hv in headers.items():
            self.send_header(hk, hv)
        if not has_content_length:
            self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Connection", "close")
        self.end_headers()

        if self.command != "HEAD" and body_bytes:
            self.wfile.write(body_bytes)

        latency_ms = round((time.monotonic() - start) * 1000.0, 3)
        entry = RequestLogEntry(
            timestamp=timestamp,
            method=self.command,
            path=self.path,
            status=status,
            latency_ms=latency_ms,
        )
        server.record_request(entry)

    def do_GET(self) -> None:
        self._handle_request()

    def do_POST(self) -> None:
        self._handle_request()

    def do_PUT(self) -> None:
        self._handle_request()

    def do_PATCH(self) -> None:
        self._handle_request()

    def do_DELETE(self) -> None:
        self._handle_request()

    def do_HEAD(self) -> None:
        self._handle_request()

    def do_OPTIONS(self) -> None:
        self._handle_request()


class StubHTTPServer(ThreadingHTTPServer):
    """Threaded localhost mock HTTP server."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        spec: RouteSpec,
        on_request: Callable[[RequestLogEntry], None] | None = None,
    ) -> None:
        self.spec = spec
        self.on_request = on_request
        self.request_logs: list[RequestLogEntry] = []
        self._log_lock = threading.Lock()
        super().__init__(server_address, _StubRequestHandler)

    @property
    def host(self) -> str:
        return str(self.server_address[0])

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def record_request(self, entry: RequestLogEntry) -> None:
        with self._log_lock:
            self.request_logs.append(entry)
        if self.on_request is not None:
            self.on_request(entry)


def create_server(
    spec: RouteSpec,
    port: int = 0,
    host: str = "127.0.0.1",
    on_request: Callable[[RequestLogEntry], None] | None = None,
) -> StubHTTPServer:
    """Create a StubHTTPServer bound to 127.0.0.1 (supports ephemeral port 0)."""
    return StubHTTPServer((host, port), spec, on_request=on_request)
