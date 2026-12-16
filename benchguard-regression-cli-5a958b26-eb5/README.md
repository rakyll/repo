# BenchGuard Regression CLI (`benchguard`)

A zero-dependency, Python 3 stdlib CLI for benchmarking Python callables and scripts, recording JSON/JSONL baselines, detecting performance or memory regressions, and emitting flat JSONL directly compatible with `termchart` (`termchart-data-plotter-cli-b2ff9497-50b`).

## Features

- **Pure Python 3 stdlib** (`time.perf_counter`, `tracemalloc`, `statistics`, `json`, `argparse`, `unittest`)
- **Callable & script targets**: benchmark `module:callable` specs or `.py` script paths
- **Warmup & repeated iterations**: configurable `--warmup` and `--iterations`, reporting `median_ms`, `p95_ms`, `min_ms`, `max_ms`, and `peak_kb` (`tracemalloc` peak memory)
- **JSON & JSONL snapshots**: save single `.json` baselines or appendable `.jsonl` history logs
- **Regression detection**: `compare` subcommand exits non-zero (`1`) when duration or memory regressions exceed `--threshold-pct`
- **TermChart-ready JSONL**: emits flat single-line JSON objects with string `label`/`timestamp` and numeric metric keys (`median_ms`, `p95_ms`, `peak_kb`)

## Quick Start

### 1. Run a benchmark on a Python callable

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard run my_module:compute \
  --warmup 3 \
  --iterations 20 \
  --label compute-v1 \
  --output baseline.json
```

### 2. Run a benchmark on a Python script

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard run scripts/workload.py \
  --warmup 2 \
  --iterations 15 \
  --output current.jsonl
```

### 3. Append runs to a JSONL history and pipe into `termchart`

`benchguard run` emits flat JSONL to stdout by default, and `--append` lets you build a multi-run `.jsonl` history file:

```bash
# Append multiple runs to history.jsonl
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard run my_module:compute --label v1 --output history.jsonl --append
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard run my_module:compute --label v2 --output history.jsonl --append

# Pipe directly into termchart
cat history.jsonl | termchart --x label --y median_ms,p95_ms
```

Or pipe a single run directly:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard run my_module:compute --label nightly | termchart --x label --y median_ms
```

Example emitted JSONL line:

```json
{"label":"nightly","timestamp":"2026-12-16T06:55:32Z","target":"my_module:compute","warmup":1,"iterations":10,"median_ms":1.234,"p95_ms":1.567,"peak_kb":12.5,"min_ms":1.102,"max_ms":1.601}
```

### 4. Compare snapshots and fail on regressions

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m benchguard compare baseline.json current.json --threshold-pct 10.0
```

- Exits `0` if all checked metrics (`median_ms`, `p95_ms`, `peak_kb`) are within `+10.0%` of baseline (improvements are always allowed).
- Exits `1` if any metric regresses by more than `--threshold-pct`.
- Use `--format json` for machine-readable CI output, or `--metrics median_ms,peak_kb` to check specific metrics.

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```
