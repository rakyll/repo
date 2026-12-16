"""Offline unittest suite for httpspec CLI using local http.server."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from httpspec_cli.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent


class _MockAPIHandler(BaseHTTPRequestHandler):
    """In-memory local HTTP server handler for offline contract tests."""

    users: dict[str, dict[str, Any]] = {}
    next_id: int = 1

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: Any, headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/health"):
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "stub-api",
                    "items": [{"id": "a1", "score": 10}, {"id": "b2", "score": 25}],
                    "tags": ["alpha", "beta"],
                },
                headers={"X-Request-Id": "req-health-1"},
            )
            return

        if self.path.startswith("/slow"):
            time.sleep(0.08)
            self._send_json(200, {"slow": True})
            return

        if self.path.startswith("/echo-headers"):
            self._send_json(
                200,
                {
                    "authorization": self.headers.get("Authorization", ""),
                    "x_custom": self.headers.get("X-Custom", ""),
                    "path": self.path,
                },
            )
            return

        if self.path.startswith("/users/"):
            user_id = self.path.split("/users/", 1)[1].split("?", 1)[0]
            user = self.users.get(user_id)
            if not user:
                self._send_json(404, {"error": "not_found", "id": user_id})
                return
            self._send_json(200, user, headers={"X-User-Role": user["role"]})
            return

        if self.path == "/non-json":
            body = b"plain text response"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self._send_json(404, {"error": "unknown_route", "path": self.path})

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid_json"})
            return

        if self.path.startswith("/users"):
            user_id = f"u{self.__class__.next_id}"
            self.__class__.next_id += 1
            record = {
                "id": user_id,
                "name": data.get("name"),
                "role": data.get("role", "member"),
                "query": self.path.split("?", 1)[1] if "?" in self.path else "",
            }
            self.users[user_id] = record
            self._send_json(201, record, headers={"X-Request-Id": f"req-{user_id}"})
            return

        self._send_json(404, {"error": "unknown_route"})

    def do_DELETE(self) -> None:  # noqa: N802
        if self.path.startswith("/users/"):
            user_id = self.path.split("/users/", 1)[1].split("?", 1)[0]
            if user_id in self.users:
                del self.users[user_id]
                self.send_response(204)
                self.end_headers()
                return
            self._send_json(404, {"error": "not_found"})
            return
        self._send_json(404, {"error": "unknown_route"})


class HttpSpecTests(unittest.TestCase):
    server: ThreadingHTTPServer
    thread: threading.Thread
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _MockAPIHandler)
        port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockAPIHandler.users.clear()
        _MockAPIHandler.next_id = 1
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _write_suite(self, name: str, data: dict[str, Any]) -> Path:
        path = self.tmp_path / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_01_basic_get_and_text_report(self) -> None:
        suite = self._write_suite(
            "basic.json",
            {
                "name": "Health Check",
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "GET health",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {
                            "status": 200,
                            "json": {"ok": True, "service": "stub-api"},
                        },
                    }
                ],
            },
        )
        code = main(["run", str(suite), "--format", "text"])
        self.assertEqual(code, 0)

    def test_02_base_url_override(self) -> None:
        suite = self._write_suite(
            "override.json",
            {
                "name": "Override Base URL",
                "base_url": "http://127.0.0.1:9",
                "contracts": [
                    {
                        "name": "Health via override",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 200},
                    }
                ],
            },
        )
        code = main(["run", str(suite), "--base-url", self.base_url])
        self.assertEqual(code, 0)

    def test_03_variable_capture_and_interpolation_chain(self) -> None:
        suite = self._write_suite(
            "chain.json",
            {
                "name": "User Lifecycle",
                "base_url": self.base_url,
                "variables": {"role": "admin"},
                "contracts": [
                    {
                        "name": "Create user",
                        "request": {
                            "method": "POST",
                            "path": "/users",
                            "query": {"invite": "true"},
                            "body": {"name": "Ada", "role": "{{role}}"},
                        },
                        "expect": {
                            "status": 201,
                            "json": [
                                {"path": "id", "exists": True, "type": "string"},
                                {"path": "name", "eq": "Ada"},
                                {"path": "role", "eq": "{{role}}"},
                                {"path": "query", "eq": "invite=true"},
                            ],
                        },
                        "capture": {
                            "user_id": {"from": "json", "path": "id"},
                            "req_id": {"from": "header", "name": "x-request-id"},
                            "created_status": "status",
                        },
                    },
                    {
                        "name": "Fetch captured user",
                        "request": {"method": "GET", "path": "/users/{{user_id}}"},
                        "expect": {
                            "status": 200,
                            "headers": {"X-User-Role": "{{role}}"},
                            "json": {"id": "{{user_id}}", "name": "Ada"},
                        },
                    },
                    {
                        "name": "Delete captured user",
                        "request": {"method": "DELETE", "path": "/users/{{user_id}}"},
                        "expect": {"status": [200, 204]},
                    },
                    {
                        "name": "Confirm 404 after delete",
                        "request": {"method": "GET", "path": "/users/{{user_id}}"},
                        "expect": {
                            "status": 404,
                            "json": {"error": "not_found"},
                        },
                    },
                ],
            },
        )
        code = main(["run", str(suite)])
        self.assertEqual(code, 0)

    def test_04_cli_var_override_and_headers(self) -> None:
        suite = self._write_suite(
            "vars.json",
            {
                "name": "Header Vars",
                "base_url": self.base_url,
                "headers": {"Authorization": "Bearer {{token}}"},
                "variables": {"token": "default-tok", "custom": "one"},
                "contracts": [
                    {
                        "name": "Echo headers",
                        "request": {
                            "method": "GET",
                            "path": "/echo-headers",
                            "headers": {"X-Custom": "{{custom}}"},
                        },
                        "expect": {
                            "status": 200,
                            "json": {
                                "authorization": "Bearer override-tok",
                                "x_custom": "two",
                            },
                        },
                    }
                ],
            },
        )
        code = main(
            [
                "run",
                str(suite),
                "--var",
                "token=override-tok",
                "--var",
                "custom=two",
            ]
        )
        self.assertEqual(code, 0)

    def test_05_json_assertion_operators_and_paths(self) -> None:
        suite = self._write_suite(
            "ops.json",
            {
                "name": "JSON Operators",
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Assert operators",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {
                            "status": 200,
                            "headers": {
                                "Content-Type": {"contains": "application/json"},
                                "X-Request-Id": {"regex": "^req-health-\\d+$"},
                            },
                            "json": [
                                {"path": "ok", "type": "boolean", "eq": True},
                                {"path": "service", "ne": "other", "regex": "^stub-"},
                                {"path": "$.items[0].id", "eq": "a1"},
                                {"path": "items.1.score", "gt": 20, "lte": 25},
                                {"path": "tags", "type": "array", "length": 2, "contains": "alpha"},
                                {"path": "missing_field", "exists": False},
                            ],
                        },
                    }
                ],
            },
        )
        code = main(["run", str(suite)])
        self.assertEqual(code, 0)

    def test_06_latency_budget_pass_and_fail(self) -> None:
        pass_suite = self._write_suite(
            "latency_pass.json",
            {
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Fast health",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 200, "max_latency_ms": 2000},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(pass_suite)]), 0)

        fail_suite = self._write_suite(
            "latency_fail.json",
            {
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Slow endpoint exceeds 20ms",
                        "request": {"method": "GET", "path": "/slow"},
                        "expect": {"status": 200, "max_latency_ms": 20},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(fail_suite)]), 1)

    def test_07_json_report_format_and_exit_codes(self) -> None:
        suite = self._write_suite(
            "json_out.json",
            {
                "name": "JSON Report",
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Pass step",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 200},
                    },
                    {
                        "name": "Fail step",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 201},
                    },
                ],
            },
        )
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "httpspec"), "run", str(suite), "--format", "json"],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertEqual(report["suite_name"], "JSON Report")
        self.assertFalse(report["passed"])
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["passed_count"], 1)
        self.assertEqual(report["failed_count"], 1)

    def test_08_bail_stops_after_first_failure(self) -> None:
        suite = self._write_suite(
            "bail.json",
            {
                "name": "Bail Suite",
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Fails first",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 500},
                    },
                    {
                        "name": "Should be skipped",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 200},
                    },
                ],
            },
        )
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "httpspec"), "run", str(suite), "--bail", "--format", "json"],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertEqual(report["total"], 1)
        self.assertEqual(report["failed_count"], 1)

    def test_09_non_json_response_fails_json_assertion(self) -> None:
        suite = self._write_suite(
            "non_json.json",
            {
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Plain text fails json assert",
                        "request": {"method": "GET", "path": "/non-json"},
                        "expect": {"status": 200, "json": {"ok": True}},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(suite)]), 1)

    def test_10_missing_capture_and_undefined_variable_fail(self) -> None:
        missing_cap = self._write_suite(
            "missing_cap.json",
            {
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Missing capture",
                        "request": {"method": "GET", "path": "/health"},
                        "expect": {"status": 200},
                        "capture": {"nope": "json:does.not.exist"},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(missing_cap)]), 1)

        undef_var = self._write_suite(
            "undef_var.json",
            {
                "base_url": self.base_url,
                "contracts": [
                    {
                        "name": "Undefined var",
                        "request": {"method": "GET", "path": "/users/{{missing_var}}"},
                        "expect": {"status": 200},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(undef_var)]), 1)

    def test_11_missing_file_and_invalid_json_return_exit_1(self) -> None:
        self.assertEqual(main(["run", str(self.tmp_path / "does_not_exist.json")]), 1)
        bad_json = self.tmp_path / "bad.json"
        bad_json.write_text("{not valid json", encoding="utf-8")
        self.assertEqual(main(["run", str(bad_json)]), 1)

    def test_12_validate_subcommand(self) -> None:
        valid_suite = self._write_suite(
            "valid.json",
            {
                "name": "Valid Suite",
                "base_url": self.base_url,
                "contracts": [{"name": "c1", "request": {"method": "GET", "path": "/health"}}],
            },
        )
        self.assertEqual(main(["validate", str(valid_suite), "--format", "json"]), 0)

        invalid_suite = self._write_suite("invalid.json", {"name": "No contracts"})
        self.assertEqual(main(["validate", str(invalid_suite), "--format", "json"]), 1)

    def test_13_connection_error_returns_exit_1(self) -> None:
        suite = self._write_suite(
            "conn_err.json",
            {
                "base_url": "http://127.0.0.1:9",
                "contracts": [
                    {
                        "name": "Unreachable port",
                        "request": {"method": "GET", "path": "/health", "timeout_s": 1.0},
                        "expect": {"status": 200},
                    }
                ],
            },
        )
        self.assertEqual(main(["run", str(suite), "--format", "json"]), 1)


if __name__ == "__main__":
    unittest.main()
