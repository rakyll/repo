"""CLI subprocess and golden-snapshot tests for termchart."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from termchart.renderers import render_bar, render_line, render_sparkline


def _run_cli(args: list[str], stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "termchart", *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=False,
    )


class TestCLISubprocess(unittest.TestCase):
    def test_cli_bar_from_csv_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sales.csv"
            path.write_text("item,qty\nApples,10\nBananas,20\nCherries,30\n", encoding="utf-8")
            proc = _run_cli(["-m", "bar", "--width", "32", "--title", "Sales", str(path)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Sales", proc.stdout)
            self.assertIn("Apples", proc.stdout)
            self.assertIn("30", proc.stdout)

    def test_cli_line_from_jsonl_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metrics.jsonl"
            path.write_text(
                '{"t":"00:00","v":10}\n{"t":"00:01","v":30}\n{"t":"00:02","v":20}\n',
                encoding="utf-8",
            )
            proc = _run_cli(["-m", "line", "-w", "28", "-H", "5", "--legend", "CPU%", str(path)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Legend: CPU%", proc.stdout)
            self.assertTrue(any(0x2800 < ord(ch) <= 0x28FF for ch in proc.stdout))

    def test_cli_sparkline_from_stdin_csv_and_jsonl(self) -> None:
        proc_csv = _run_cli(
            ["-m", "sparkline", "--label", "Lat", "--legend", "ms"],
            stdin_text="x,val\na,10\nb,20\nc,30\n",
        )
        self.assertEqual(proc_csv.returncode, 0, proc_csv.stderr)
        self.assertEqual(proc_csv.stdout.strip(), "Lat: ▁▅█ [ms]")

        proc_jsonl = _run_cli(
            ["-m", "sparkline", "-f", "jsonl", "-"],
            stdin_text='{"v": 5}\n{"v": 5}\n{"v": 5}\n',
        )
        self.assertEqual(proc_jsonl.returncode, 0, proc_jsonl.stderr)
        self.assertEqual(proc_jsonl.stdout.strip(), "▄▄▄")

    def test_cli_missing_file_returns_nonzero(self) -> None:
        proc = _run_cli(["-m", "bar", "/nonexistent/path/data.csv"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("termchart error:", proc.stderr)


class TestGoldenSnapshots(unittest.TestCase):
    def test_golden_bar_snapshot(self) -> None:
        actual = render_bar(
            [10, 20, 40],
            labels=["Jan", "Feb", "Mar"],
            width=30,
            title="Monthly",
            legend="USD",
        )
        expected = "\n".join(
            [
                "Monthly",
                "Jan │ █████▎                10",
                "Feb │ ██████████▌           20",
                "Mar │ █████████████████████ 40",
                "Legend: █ USD",
            ]
        )
        self.assertEqual(actual, expected)

    def test_golden_sparkline_snapshot(self) -> None:
        actual = render_sparkline([0, 25, 50, 75, 100], label="CPU", legend="%")
        self.assertEqual(actual, "CPU: ▁▃▅▆█ [%]")

    def test_golden_line_snapshot(self) -> None:
        actual = render_line(
            [0.0, 50.0, 100.0],
            labels=["t1", "t2", "t3"],
            width=20,
            height=4,
            title="Trend",
        )
        expected = "\n".join(
            [
                "Trend",
                "100 │⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣀⠤⠒⠉",
                "    │⠀⠀⠀⠀⠀⠀⠀⣀⠤⠒⠉⠀⠀⠀⠀",
                " 50 │⠀⠀⠀⢀⠤⠒⠉⠀⠀⠀⠀⠀⠀⠀⠀",
                "  0 │⡠⠔⠊⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀",
                "    └───────────────",
                "     t1           t3",
            ]
        )
        self.assertEqual(actual, expected)

    def test_golden_edge_cases_snapshot(self) -> None:
        self.assertEqual(render_bar([], title="Empty"), "Empty\n(empty)")
        self.assertEqual(render_line([], title="Empty"), "Empty\n(empty)")
        self.assertEqual(render_sparkline([], label="Empty"), "Empty: (empty)")
        self.assertEqual(render_sparkline([99]), "▄")
        self.assertEqual(render_sparkline([4, 4, 4, 4]), "▄▄▄▄")


if __name__ == "__main__":
    unittest.main()
