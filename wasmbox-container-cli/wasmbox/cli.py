"""Command-line interface for WasmBox Container CLI."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .manifest import ManifestError
from .runtime import RuntimeAdapterError, execute_run_plan, prepare_run_plan
from .store import StoreError, build_bundle, list_bundles, load_bundle, remove_bundles


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wasmbox",
        description="Package, inspect, and run WASI .wasm modules via JSON manifests.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=None,
        help="Override local state directory (default: $WASMBOX_HOME or ~/.wasmbox).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # build
    p_build = subparsers.add_parser(
        "build",
        help="Package a .wasm module and JSON manifest into the local store.",
    )
    p_build.add_argument(
        "-m",
        "--manifest",
        type=Path,
        required=True,
        help="Path to JSON manifest file.",
    )
    p_build.add_argument(
        "-w",
        "--wasm",
        type=Path,
        default=None,
        help="Path to .wasm module (overrides manifest 'module' field).",
    )
    p_build.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Overwrite an existing bundle with the same name.",
    )
    p_build.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output bundle metadata as JSON.",
    )

    # inspect
    p_inspect = subparsers.add_parser(
        "inspect",
        help="Show bundle metadata and manifest details.",
    )
    p_inspect.add_argument("name", help="Bundle name to inspect.")
    p_inspect.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output full bundle details as JSON.",
    )

    # ps
    p_ps = subparsers.add_parser(
        "ps",
        help="List stored bundles/containers.",
    )
    p_ps.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output bundle list as JSON.",
    )

    # rm
    p_rm = subparsers.add_parser(
        "rm",
        help="Remove one or more stored bundles.",
    )
    p_rm.add_argument("names", nargs="+", help="Bundle name(s) to remove.")

    # run
    p_run = subparsers.add_parser(
        "run",
        help="Run a stored bundle using wasmtime or wasmer.",
    )
    p_run.add_argument("name", help="Bundle name to run.")
    p_run.add_argument(
        "--runtime",
        choices=("auto", "wasmtime", "wasmer"),
        default=None,
        help="Override manifest runtime adapter.",
    )
    p_run.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the resolved runtime command without executing it.",
    )
    p_run.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output dry-run plan as JSON (implies --dry-run when combined or used with --dry-run).",
    )
    p_run.add_argument(
        "extra_args",
        nargs="*",
        help="Extra arguments passed to the WASI module (prefix with --).",
    )

    return parser


def _cmd_build(args: argparse.Namespace) -> int:
    record = build_bundle(
        manifest_path=args.manifest,
        wasm_path=args.wasm,
        state_dir=args.state_dir,
        force=args.force,
    )
    if args.as_json:
        print(json.dumps(record.to_dict(), indent=2))
    else:
        meta = record.metadata
        print(
            f"Built bundle '{meta.name}' (id={meta.id}, version={meta.version}, "
            f"size={meta.size_bytes} bytes)"
        )
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    record = load_bundle(args.name, state_dir=args.state_dir)
    if args.as_json:
        print(json.dumps(record.to_dict(), indent=2))
        return 0

    meta = record.metadata
    manifest = record.manifest
    print(f"Name:       {meta.name}")
    print(f"ID:         {meta.id}")
    print(f"Version:    {meta.version}")
    print(f"Created:    {meta.created_at}")
    print(f"SHA256:     {meta.sha256}")
    print(f"Size:       {meta.size_bytes} bytes")
    print(f"Runtime:    {manifest.runtime}")
    print(f"WASM Path:  {record.wasm_path}")
    print(f"Args:       {list(manifest.args)}")
    print(f"Env:        {manifest.env}")
    print(f"Mounts:     {[m.to_dict() for m in manifest.mounts]}")
    print(f"Limits:     {manifest.limits.to_dict()}")
    return 0


def _cmd_ps(args: argparse.Namespace) -> int:
    records = list_bundles(state_dir=args.state_dir)
    if args.as_json:
        print(json.dumps([r.to_dict() for r in records], indent=2))
        return 0

    if not records:
        print("No bundles found.")
        return 0

    header = f"{'NAME':<20} {'ID':<14} {'VERSION':<10} {'SIZE':>10}  {'RUNTIME':<10} {'CREATED'}"
    print(header)
    for rec in records:
        m = rec.metadata
        print(
            f"{m.name:<20} {m.id:<14} {m.version:<10} {m.size_bytes:>10}  {m.runtime:<10} {m.created_at}"
        )
    return 0


def _cmd_rm(args: argparse.Namespace) -> int:
    removed = remove_bundles(args.names, state_dir=args.state_dir)
    for name in removed:
        print(f"Removed '{name}'")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    record = load_bundle(args.name, state_dir=args.state_dir)
    extra_args = list(args.extra_args)
    if extra_args and extra_args[0] == "--":
        extra_args = extra_args[1:]

    plan = prepare_run_plan(
        bundle_name=record.metadata.name,
        wasm_path=record.wasm_path,
        manifest=record.manifest,
        runtime_override=args.runtime,
        extra_args=extra_args,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        if args.as_json:
            print(json.dumps(plan.to_dict(), indent=2))
        else:
            avail = "available" if plan.runtime_available else "not installed on PATH"
            print(f"Runtime: {plan.runtime} ({avail})")
            print(f"Command: {shlex.join(plan.command)}")
        return 0

    return execute_run_plan(plan, timeout_sec=record.manifest.limits.timeout_sec)


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    passthrough_args: list[str] = []
    if "--" in raw_argv:
        sep_idx = raw_argv.index("--")
        passthrough_args = raw_argv[sep_idx + 1 :]
        raw_argv = raw_argv[:sep_idx]

    parser = _build_parser()
    args = parser.parse_args(raw_argv)
    if getattr(args, "command", None) == "run" and passthrough_args:
        args.extra_args = list(args.extra_args) + passthrough_args

    try:
        if args.command == "build":
            return _cmd_build(args)
        if args.command == "inspect":
            return _cmd_inspect(args)
        if args.command == "ps":
            return _cmd_ps(args)
        if args.command == "rm":
            return _cmd_rm(args)
        if args.command == "run":
            return _cmd_run(args)
        parser.print_help(sys.stderr)
        return 1
    except (ManifestError, StoreError, RuntimeAdapterError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
