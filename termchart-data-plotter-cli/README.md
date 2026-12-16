# TermChart

Zero-dependency Python CLI and library that renders CSV and JSONL numeric data into terminal bar charts, Braille line plots, and inline sparklines using only the Python standard library.

## Features

- **Zero dependencies**: Pure Python 3 stdlib (`argparse`, `csv`, `json`, `math`, `dataclasses`).
- **Multiple chart modes**:
  - `bar`: Horizontal Unicode block bar charts with auto-scaled axes and value labels.
  - `line`: High-resolution Unicode Braille (`U+2800`–`U+28FF`) line plots with multi-series support.
  - `sparkline`: Compact single-line Unicode block (`▁▂▃▄▅▆▇█`) sparklines with deterministic downsampling.
- **Flexible input**: Reads CSV or JSONL from a file path or `stdin` (`-` or omitted).
- **Edge-case safe**: Deterministic handling for empty, single-point, and constant series.

## Runnable CLI Examples

### 1. Bar Chart from CSV (stdin)

```bash
printf "month,revenue\nJan,120\nFeb,185\nMar,150\nApr,240\n" | python3 -m termchart -m bar -w 45 --title "Q1-Q2 Revenue" --legend "USD (k)"
```

### 2. Braille Line Plot from JSONL (stdin)

```bash
printf '{"t":"00:00","cpu":18,"mem":42}\n{"t":"00:05","cpu":54,"mem":48}\n{"t":"00:10","cpu":37,"mem":51}\n{"t":"00:15","cpu":82,"mem":59}\n' | python3 -m termchart -m line -w 40 -H 6 --title "Host Metrics"
```

### 3. Inline Sparkline from CSV (stdin)

```bash
printf "step,latency\n1,12\n2,28\n3,19\n4,45\n5,31\n6,15\n" | python3 -m termchart -m sparkline --label "Latency" --legend "ms"
```

### 4. Reading from a File

```bash
python3 -c 'import pathlib; pathlib.Path("/tmp/termchart_demo.csv").write_text("day,hits\nMon,40\nTue,75\nWed,60\n")' && python3 -m termchart -m bar -w 38 --title "Daily Hits" /tmp/termchart_demo.csv
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
