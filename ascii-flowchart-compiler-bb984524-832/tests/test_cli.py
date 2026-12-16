"""CLI integration tests for `python3 -m flowchart`."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TestCLI(unittest.TestCase):
    def _run_cli(self, args, stdin_data=None):
        return subprocess.run(
            [sys.executable, "-m", "flowchart", *args],
            input=stdin_data,
            text=True,
            capture_output=True,
            encoding="utf-8",
        )

    def test_cli_json_file_and_overrides(self):
        spec = {
            "nodes": [
                {"id": "a", "label": "First Node"},
                {"id": "b", "label": "Second Node"},
            ],
            "edges": [{"from": "a", "to": "b", "label": "next"}],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / "graph.json"
            out_path = Path(tmpdir) / "out.txt"
            in_path.write_text(json.dumps(spec), encoding="utf-8")

            res = self._run_cli(
                [str(in_path), "--style", "rounded", "--direction", "LR", "-o", str(out_path)]
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            rendered = out_path.read_text(encoding="utf-8")
            self.assertIn("╭", rendered)
            self.assertIn("►", rendered)
            self.assertIn("First Node", rendered)
            self.assertIn("Second Node", rendered)

    def test_cli_stdin_text_spec(self):
        spec = "node x \"Hello World\"\nnode y \"Done\"\nx -> y\n"
        res = self._run_cli(["-f", "text", "-s", "double"], stdin_data=spec)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("╔", res.stdout)
        self.assertIn("Hello World", res.stdout)
        self.assertIn("▼", res.stdout)

    def test_cli_invalid_node_ref_nonzero_exit(self):
        spec = json.dumps({
            "nodes": [{"id": "a", "label": "Only A"}],
            "edges": [{"from": "a", "to": "nonexistent"}],
        })
        res = self._run_cli(["-"], stdin_data=spec)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("nonexistent", res.stderr)
        self.assertEqual(res.stdout, "")

    def test_cli_missing_file_nonzero_exit(self):
        res = self._run_cli(["/nonexistent/path/to/spec.json"])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("Error", res.stderr)


if __name__ == "__main__":
    unittest.main()
