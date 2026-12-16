"""Command-line interface for stubhttp."""

from __future__ import annotations

import argparse
import json
import signal
import sys
from typing import IO, Sequence

from stubhttp.server import RequestLogEntry, create_server
from stubhttp.spec import SpecError, load_spec


class _ExitCodeArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that exits with code 1 on parse errors."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise SystemExit(1)


def build_parser() -> argparse.ArgumentParser:
    parser = _ExitCodeArgumentParser(
        prog="stubhttp",
        description="Serve declarative JSON HTTP route specs over 127.0.0.1.",
    )
    parser.add_argument(
        "spec",
        help="Path to the declarative JSON route specification file.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate the route spec and exit 0 (valid) or 1 (invalid) without serving.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="TCP port to bind on 127.0.0.1 (use 0 for an ephemeral port). Default: 8080.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format for check results, server status, and request logs. Default: text.",
    )
    return parser


def _write_line(stream: IO[str], line: str) -> None:
    stream.write(line + "\n")
    stream.flush()


def main(
    argv: Sequence[str] | None = None,
    stdout: IO[str] | None = None,
    stderr: IO[str] | None = None,
) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr

    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        return 0 if code == 0 else 1

    if not (0 <= args.port <= 65535):
        msg = f"Invalid port {args.port}: must be between 0 and 65535"
        if args.format == "json":
            _write_line(out, json.dumps({"ok": False, "errors": [msg]}))
        else:
            _write_line(err, f"Error: {msg}")
        return 1

    try:
        spec = load_spec(args.spec)
    except SpecError as exc:
        if args.format == "json":
            _write_line(
                out,
                json.dumps({"ok": False, "spec": args.spec, "errors": exc.errors}),
            )
        else:
            for error_msg in exc.errors:
                _write_line(err, f"Error: {error_msg}")
        return 1

    if args.check:
        if args.format == "json":
            _write_line(
                out,
                json.dumps(
                    {"ok": True, "spec": args.spec, "routes": len(spec.routes)}
                ),
            )
        else:
            _write_line(
                out,
                f"OK: {len(spec.routes)} route(s) valid in {args.spec}",
            )
        return 0

    def on_request(entry: RequestLogEntry) -> None:
        if args.format == "json":
            _write_line(out, entry.format_json())
        else:
            _write_line(out, entry.format_text())

    try:
        server = create_server(spec, port=args.port, host="127.0.0.1", on_request=on_request)
    except OSError as exc:
        msg = f"Failed to bind 127.0.0.1:{args.port}: {exc}"
        if args.format == "json":
            _write_line(out, json.dumps({"ok": False, "errors": [msg]}))
        else:
            _write_line(err, f"Error: {msg}")
        return 1

    if args.format == "json":
        _write_line(
            out,
            json.dumps(
                {
                    "event": "listening",
                    "host": server.host,
                    "port": server.port,
                    "url": server.url,
                    "routes": len(spec.routes),
                }
            ),
        )
    else:
        _write_line(
            out,
            f"Listening on {server.url} ({len(spec.routes)} route(s))",
        )

    def _handle_sigterm(signum: int, frame: object) -> None:
        raise KeyboardInterrupt

    previous_handler = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, _handle_sigterm)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
        server.server_close()

    return 0
