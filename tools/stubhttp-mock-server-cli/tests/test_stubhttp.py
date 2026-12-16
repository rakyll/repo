"""Offline unit tests for stubhttp."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from stubhttp.cli import main
from stubhttp.server import RequestLogEntry, create_server
from stubhttp.spec import SpecError, load_spec, validate_spec


def _http_request(
    url: str,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read()


class TestSpecValidation(unittest.TestCase):
    def test_valid_routes_object_and_list(self) -> None:
        spec_obj = validate_spec(
            {
                "routes": [
                    {
                        "method": "get",
                        "path": "/health",
                        "status": 200,
                        "headers": {"X-App": "stubhttp"},
                        "body": {"ok": True},
                        "delay": 0,
                    }
                ]
            }
        )
        self.assertEqual(len(spec_obj.routes), 1)
        self.assertEqual(spec_obj.routes[0].method, "GET")
        self.assertEqual(spec_obj.routes[0].path, "/health")

        spec_list = validate_spec([{"method": "POST", "path": "/items", "status": 201}])
        self.assertEqual(len(spec_list.routes), 1)
        self.assertEqual(spec_list.routes[0].status, 201)

    def test_invalid_method_and_path(self) -> None:
        with self.assertRaises(SpecError) as ctx:
            validate_spec({"routes": [{"method": "BOGUS", "path": "no-slash"}]})
        joined = "\n".join(ctx.exception.errors)
        self.assertIn("unsupported HTTP method", joined)
        self.assertIn("starting with '/'", joined)

    def test_invalid_status_headers_delay_and_unknown_fields(self) -> None:
        with self.assertRaises(SpecError) as ctx:
            validate_spec(
                {
                    "extra": 1,
                    "routes": [
                        {
                            "method": "GET",
                            "path": "/bad",
                            "status": True,
                            "headers": {"X-Num": 123},
                            "delay": -0.5,
                            "unknown_field": "x",
                        }
                    ],
                }
            )
        joined = "\n".join(ctx.exception.errors)
        self.assertIn("Unknown top-level field", joined)
        self.assertIn("status", joined)
        self.assertIn("header value must be a string", joined)
        self.assertIn("delay", joined)
        self.assertIn("unknown field", joined)

    def test_duplicate_route_rejected(self) -> None:
        with self.assertRaises(SpecError) as ctx:
            validate_spec(
                {
                    "routes": [
                        {"method": "GET", "path": "/dup"},
                        {"method": "get", "path": "/dup"},
                    ]
                }
            )
        self.assertIn("duplicate route", "\n".join(ctx.exception.errors))

    def test_load_spec_missing_and_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "missing.json"
            with self.assertRaises(SpecError):
                load_spec(missing)

            bad_json = Path(tmpdir) / "bad.json"
            bad_json.write_text("{not-json", encoding="utf-8")
            with self.assertRaises(SpecError) as ctx:
                load_spec(bad_json)
            self.assertIn("Invalid JSON", ctx.exception.errors[0])


class TestCLI(unittest.TestCase):
    def test_check_valid_text_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "routes.json"
            spec_file.write_text(
                json.dumps({"routes": [{"method": "GET", "path": "/ping", "body": "pong"}]}),
                encoding="utf-8",
            )

            out_text = io.StringIO()
            err_text = io.StringIO()
            code_text = main([str(spec_file), "--check", "--format", "text"], stdout=out_text, stderr=err_text)
            self.assertEqual(code_text, 0)
            self.assertIn("OK: 1 route(s) valid", out_text.getvalue())
            self.assertEqual(err_text.getvalue(), "")

            out_json = io.StringIO()
            err_json = io.StringIO()
            code_json = main([str(spec_file), "--check", "--format", "json"], stdout=out_json, stderr=err_json)
            self.assertEqual(code_json, 0)
            payload = json.loads(out_json.getvalue().strip())
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["routes"], 1)

    def test_check_invalid_spec_exit_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "invalid.json"
            spec_file.write_text(json.dumps({"routes": [{"method": "GET", "path": "bad"}]}), encoding="utf-8")

            out_text = io.StringIO()
            err_text = io.StringIO()
            code_text = main([str(spec_file), "--check", "--format", "text"], stdout=out_text, stderr=err_text)
            self.assertEqual(code_text, 1)
            self.assertIn("Error:", err_text.getvalue())

            out_json = io.StringIO()
            err_json = io.StringIO()
            code_json = main([str(spec_file), "--check", "--format", "json"], stdout=out_json, stderr=err_json)
            self.assertEqual(code_json, 1)
            payload = json.loads(out_json.getvalue().strip())
            self.assertFalse(payload["ok"])
            self.assertGreaterEqual(len(payload["errors"]), 1)

    def test_invalid_port_and_bad_args_exit_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "routes.json"
            spec_file.write_text(json.dumps({"routes": []}), encoding="utf-8")

            out = io.StringIO()
            err = io.StringIO()
            code = main([str(spec_file), "--port", "70000", "--format", "json"], stdout=out, stderr=err)
            self.assertEqual(code, 1)
            payload = json.loads(out.getvalue().strip())
            self.assertFalse(payload["ok"])

            code_bad_flag = main([str(spec_file), "--unknown-flag"], stdout=io.StringIO(), stderr=io.StringIO())
            self.assertEqual(code_bad_flag, 1)


class TestServer(unittest.TestCase):
    def _start_server(self, spec_data: dict[str, object]) -> tuple[object, threading.Thread, list[RequestLogEntry]]:
        spec = validate_spec(spec_data)
        logs: list[RequestLogEntry] = []
        server = create_server(spec, port=0, on_request=logs.append)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread, logs

    def _stop_server(self, server: object, thread: threading.Thread) -> None:
        server.shutdown()  # type: ignore[attr-defined]
        server.server_close()  # type: ignore[attr-defined]
        thread.join(timeout=2)

    def test_ephemeral_port_and_custom_response(self) -> None:
        server, thread, logs = self._start_server(
            {
                "routes": [
                    {
                        "method": "POST",
                        "path": "/users",
                        "status": 201,
                        "headers": {"X-Custom": "created"},
                        "body": {"id": 42, "name": "Ada"},
                    }
                ]
            }
        )
        try:
            self.assertEqual(server.host, "127.0.0.1")  # type: ignore[attr-defined]
            self.assertGreater(server.port, 0)  # type: ignore[attr-defined]

            status, headers, body = _http_request(
                f"{server.url}/users",  # type: ignore[attr-defined]
                method="POST",
                data=b'{"name":"Ada"}',
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 201)
            self.assertEqual(headers.get("x-custom"), "created")
            self.assertIn("application/json", headers.get("content-type", ""))
            self.assertEqual(json.loads(body.decode("utf-8")), {"id": 42, "name": "Ada"})
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0].method, "POST")
            self.assertEqual(logs[0].path, "/users")
            self.assertEqual(logs[0].status, 201)
        finally:
            self._stop_server(server, thread)

    def test_delay_header_and_latency_recording(self) -> None:
        server, thread, logs = self._start_server(
            {
                "routes": [
                    {
                        "method": "GET",
                        "path": "/slow",
                        "status": 200,
                        "body": "done",
                        "delay": 0.08,
                    }
                ]
            }
        )
        try:
            t0 = time.monotonic()
            status, headers, body = _http_request(f"{server.url}/slow")  # type: ignore[attr-defined]
            elapsed = time.monotonic() - t0
            self.assertEqual(status, 200)
            self.assertEqual(body, b"done")
            self.assertIn("text/plain", headers.get("content-type", ""))
            self.assertGreaterEqual(elapsed, 0.07)
            self.assertEqual(len(logs), 1)
            self.assertGreaterEqual(logs[0].latency_ms, 70.0)
            self.assertTrue(logs[0].timestamp)
        finally:
            self._stop_server(server, thread)

    def test_404_and_405_method_mismatch(self) -> None:
        server, thread, logs = self._start_server(
            {
                "routes": [
                    {"method": "GET", "path": "/only-get", "status": 200, "body": "ok"}
                ]
            }
        )
        try:
            status_404, _, body_404 = _http_request(f"{server.url}/missing")  # type: ignore[attr-defined]
            self.assertEqual(status_404, 404)
            self.assertEqual(json.loads(body_404.decode("utf-8"))["error"], "Not Found")

            status_405, headers_405, body_405 = _http_request(
                f"{server.url}/only-get", method="DELETE"  # type: ignore[attr-defined]
            )
            self.assertEqual(status_405, 405)
            self.assertEqual(headers_405.get("allow"), "GET")
            self.assertEqual(json.loads(body_405.decode("utf-8"))["error"], "Method Not Allowed")

            self.assertEqual([entry.status for entry in logs], [404, 405])
        finally:
            self._stop_server(server, thread)

    def test_head_and_query_string_matching(self) -> None:
        server, thread, _ = self._start_server(
            {
                "routes": [
                    {"method": "HEAD", "path": "/ping", "status": 204, "headers": {"X-Pong": "1"}},
                    {"method": "GET", "path": "/search?q=one", "status": 200, "body": "exact"},
                    {"method": "GET", "path": "/any", "status": 200, "body": "wildcard-query"},
                ]
            }
        )
        try:
            status_head, headers_head, body_head = _http_request(
                f"{server.url}/ping", method="HEAD"  # type: ignore[attr-defined]
            )
            self.assertEqual(status_head, 204)
            self.assertEqual(headers_head.get("x-pong"), "1")
            self.assertEqual(body_head, b"")

            status_q1, _, body_q1 = _http_request(f"{server.url}/search?q=one")  # type: ignore[attr-defined]
            self.assertEqual(status_q1, 200)
            self.assertEqual(body_q1, b"exact")

            status_q2, _, _ = _http_request(f"{server.url}/search?q=two")  # type: ignore[attr-defined]
            self.assertEqual(status_q2, 404)

            status_any, _, body_any = _http_request(f"{server.url}/any?foo=bar")  # type: ignore[attr-defined]
            self.assertEqual(status_any, 200)
            self.assertEqual(body_any, b"wildcard-query")
        finally:
            self._stop_server(server, thread)

    def test_request_log_formatting(self) -> None:
        entry = RequestLogEntry(
            timestamp="2026-12-16T07:00:00+00:00",
            method="GET",
            path="/health",
            status=200,
            latency_ms=1.234,
        )
        text = entry.format_text()
        self.assertIn("GET /health -> 200 (1.234ms)", text)

        parsed = json.loads(entry.format_json())
        self.assertEqual(parsed["event"], "request")
        self.assertEqual(parsed["method"], "GET")
        self.assertEqual(parsed["path"], "/health")
        self.assertEqual(parsed["status"], 200)
        self.assertEqual(parsed["latency_ms"], 1.234)

    def test_cli_subprocess_serve_json_and_sigterm(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_file = Path(tmpdir) / "routes.json"
            spec_file.write_text(
                json.dumps({"routes": [{"method": "GET", "path": "/hello", "body": {"msg": "hi"}}]}),
                encoding="utf-8",
            )

            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.Popen(
                [sys.executable, "-m", "stubhttp", str(spec_file), "--port", "0", "--format", "json"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            try:
                assert proc.stdout is not None
                first_line = proc.stdout.readline()
                listening = json.loads(first_line)
                self.assertEqual(listening["event"], "listening")
                self.assertEqual(listening["host"], "127.0.0.1")
                self.assertGreater(listening["port"], 0)

                status, _, body = _http_request(f"{listening['url']}/hello")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body.decode("utf-8")), {"msg": "hi"})

                log_line = proc.stdout.readline()
                req_log = json.loads(log_line)
                self.assertEqual(req_log["event"], "request")
                self.assertEqual(req_log["method"], "GET")
                self.assertEqual(req_log["path"], "/hello")
                self.assertEqual(req_log["status"], 200)
            finally:
                proc.terminate()
                exit_code = proc.wait(timeout=5)
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
            self.assertEqual(exit_code, 0)


if __name__ == "__main__":
    unittest.main()
