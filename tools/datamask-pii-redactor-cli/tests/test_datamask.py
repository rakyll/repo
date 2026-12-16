"""Offline unit tests for datamask."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from datamask.cli import main as cli_main
from datamask.detector import detect_pii
from datamask.formats import process_text
from datamask.masker import Masker, parse_rule


class TestDetector(unittest.TestCase):
    def test_detect_email_phone_ipv4_and_ignore_non_pii(self) -> None:
        text = (
            "Contact alice.smith@example.com or +1-555-234-5678 from 192.168.1.42 "
            "on 2026-12-16 (not 999.999.1.1)."
        )
        matches = detect_pii(text)
        found = [(m.pii_type, m.value) for m in matches]
        self.assertEqual(
            found,
            [
                ("email", "alice.smith@example.com"),
                ("phone", "+1-555-234-5678"),
                ("ipv4", "192.168.1.42"),
            ],
        )

    def test_detect_international_and_parenthesized_phones(self) -> None:
        text = "US: (415) 867-5309, UK: +44 20 7946 0958"
        matches = detect_pii(text, enabled_types=("phone",))
        self.assertEqual([m.value for m in matches], ["(415) 867-5309", "+44 20 7946 0958"])


class TestMasker(unittest.TestCase):
    def test_mask_mode_format_preserving(self) -> None:
        masker = Masker(mode="mask", seed="s1")
        masked = masker.mask_text(
            "Mail bob@acme.org, call 555-123-4567, host 10.20.30.40"
        )
        self.assertEqual(
            masked,
            "Mail b***@acme.org, call ***-***-4567, host 10.20.*.*",
        )

    def test_hash_mode_and_seed_determinism(self) -> None:
        m1 = Masker(mode="hash", seed="alpha")
        m2 = Masker(mode="hash", seed="alpha")
        m3 = Masker(mode="hash", seed="beta")

        sample = "user@example.com"
        out1 = m1.mask_text(sample)
        out2 = m2.mask_text(sample)
        out3 = m3.mask_text(sample)

        self.assertTrue(out1.startswith("sha256:"))
        self.assertEqual(out1, out2)
        self.assertNotEqual(out1, out3)

    def test_redact_mode(self) -> None:
        masker = Masker(mode="redact")
        self.assertEqual(
            masker.mask_text("Email: a@b.co IP: 127.0.0.1"),
            "Email: [REDACTED] IP: [REDACTED]",
        )

    def test_pii_type_override_rule(self) -> None:
        rules = [parse_rule("email:redact", default_mode="mask")]
        masker = Masker(mode="mask", rules=rules)
        out = masker.mask_text("a@b.co 10.0.0.1")
        self.assertEqual(out, "[REDACTED] 10.0.*.*")


class TestFormats(unittest.TestCase):
    def test_csv_column_rules_and_regex_fallback(self) -> None:
        csv_data = (
            "id,name,ssn,notes\n"
            "1,Alice Smith,123-45-6789,Reachable at alice@example.com\n"
            "2,Bob,,IP is 172.16.0.5\n"
        )
        rules = [
            parse_rule("col:ssn:redact"),
            parse_rule("name:mask"),
        ]
        masker = Masker(mode="mask", seed="seed-1", rules=rules)
        masked_csv, stats = process_text(csv_data, fmt="csv", masker=masker)

        lines = masked_csv.strip().splitlines()
        self.assertEqual(lines[0], "id,name,ssn,notes")
        self.assertEqual(lines[1], "1,A***h,[REDACTED],Reachable at a***@example.com")
        self.assertEqual(lines[2], "2,B**,\"\",IP is 172.16.*.*".replace("\"\"", ""))
        self.assertEqual(stats.records_processed, 2)
        self.assertEqual(stats.redactions_by_rule, {"name": 2, "ssn": 1})
        self.assertEqual(stats.redactions_by_type, {"email": 1, "ipv4": 1})

    def test_json_nested_key_and_wildcard_path_rules(self) -> None:
        payload = {
            "user": {"ssn": "999-00-1111", "email": "u@test.io"},
            "contacts": [
                {"label": "home", "secret": "token123", "note": "555-111-2222"},
                {"label": "work", "secret": "token456", "note": "10.1.2.3"},
            ],
        }
        rules = [
            parse_rule("key:user.ssn:redact"),
            parse_rule("path:contacts.*.secret:hash"),
        ]
        masker = Masker(mode="mask", seed="xyz", rules=rules)
        out_text, stats = process_text(json.dumps(payload), fmt="json", masker=masker)
        out_obj = json.loads(out_text)

        self.assertEqual(out_obj["user"]["ssn"], "[REDACTED]")
        self.assertEqual(out_obj["user"]["email"], "****@test.io")
        self.assertTrue(out_obj["contacts"][0]["secret"].startswith("sha256:"))
        self.assertEqual(out_obj["contacts"][0]["note"], "***-***-2222")
        self.assertEqual(out_obj["contacts"][1]["note"], "10.1.*.*")
        self.assertEqual(stats.records_processed, 1)
        self.assertEqual(stats.redactions_by_rule, {"user.ssn": 1, "contacts.*.secret": 2})

    def test_jsonl_processing_and_record_count(self) -> None:
        jsonl_data = (
            '{"id": 1, "msg": "hi a@b.com"}\n'
            "\n"
            '{"id": 2, "msg": "ip 8.8.8.8"}\n'
        )
        masker = Masker(mode="redact")
        out_text, stats = process_text(jsonl_data, fmt="jsonl", masker=masker)
        out_lines = out_text.strip().splitlines()
        self.assertEqual(len(out_lines), 2)
        self.assertEqual(json.loads(out_lines[0])["msg"], "hi [REDACTED]")
        self.assertEqual(json.loads(out_lines[1])["msg"], "ip [REDACTED]")
        self.assertEqual(stats.records_processed, 2)
        self.assertEqual(stats.total_redactions, 2)


class TestCLI(unittest.TestCase):
    def test_cli_in_place_and_summary_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "users.json"
            p.write_text('[{"email": "a@example.com"}, {"email": "b@example.com"}]', encoding="utf-8")

            stdout_buf = io.StringIO()
            with contextlib.redirect_stdout(stdout_buf):
                rc = cli_main(["--in-place", "--mode", "hash", "--seed", "s42", str(p)])

            self.assertEqual(rc, 0)
            summary = json.loads(stdout_buf.getvalue())
            self.assertEqual(summary["files_processed"], 1)
            self.assertEqual(summary["records_processed"], 2)
            self.assertEqual(summary["redactions_by_type"], {"email": 2})

            updated = json.loads(p.read_text(encoding="utf-8"))
            self.assertTrue(updated[0]["email"].startswith("sha256:"))
            self.assertNotEqual(updated[0]["email"], updated[1]["email"])

    def test_cli_out_single_and_multi_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            f1 = root / "a.csv"
            f2 = root / "b.jsonl"
            f1.write_text("email\nx@y.com\n", encoding="utf-8")
            f2.write_text('{"ip": "1.2.3.4"}\n', encoding="utf-8")

            single_out = root / "single.csv"
            with contextlib.redirect_stdout(io.StringIO()):
                rc1 = cli_main(["--out", str(single_out), str(f1)])
            self.assertEqual(rc1, 0)
            self.assertIn("****@y.com", single_out.read_text(encoding="utf-8"))

            out_dir = root / "masked_dir"
            stdout_buf = io.StringIO()
            with contextlib.redirect_stdout(stdout_buf):
                rc2 = cli_main(["--out", str(out_dir), str(f1), str(f2)])
            self.assertEqual(rc2, 0)
            summary = json.loads(stdout_buf.getvalue())
            self.assertEqual(summary["files_processed"], 2)
            self.assertTrue((out_dir / "a.csv").is_file())
            self.assertTrue((out_dir / "b.jsonl").is_file())

    def test_cli_conflicting_flags_rejected(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx1:
                cli_main(["--in-place", "--out", "out.json", "in.json"])
            self.assertEqual(ctx1.exception.code, 2)

            with self.assertRaises(SystemExit) as ctx2:
                cli_main(["--in-place", "-"])
            self.assertEqual(ctx2.exception.code, 2)

            with self.assertRaises(SystemExit) as ctx3:
                cli_main(["a.json", "b.json"])
            self.assertEqual(ctx3.exception.code, 2)

    def test_cli_stdin_to_stdout_and_summary_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            summary_path = Path(tmpdir) / "summary.json"
            stdin_buf = io.StringIO('{"ip": "192.168.0.1"}\n')
            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()

            with (
                contextlib.redirect_stdout(stdout_buf),
                contextlib.redirect_stderr(stderr_buf),
            ):
                orig_stdin = __import__("sys").stdin
                try:
                    __import__("sys").stdin = stdin_buf
                    rc = cli_main(
                        ["--format", "jsonl", "--summary-out", str(summary_path), "-"]
                    )
                finally:
                    __import__("sys").stdin = orig_stdin

            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(stdout_buf.getvalue())["ip"], "192.168.*.*")
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["total_redactions"], 1)
            self.assertEqual(summary["files"][0]["input"], "stdin")

    def test_no_detect_flag_only_applies_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "data.json"
            p.write_text('{"email": "a@b.com", "secret": "abc123"}', encoding="utf-8")

            stdout_buf = io.StringIO()
            stderr_buf = io.StringIO()
            with (
                contextlib.redirect_stdout(stdout_buf),
                contextlib.redirect_stderr(stderr_buf),
            ):
                rc = cli_main(["--no-detect", "--rule", "secret:redact", str(p)])

            self.assertEqual(rc, 0)
            out_obj = json.loads(stdout_buf.getvalue())
            self.assertEqual(out_obj["email"], "a@b.com")
            self.assertEqual(out_obj["secret"], "[REDACTED]")

    def test_invalid_rule_and_missing_file_errors(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                cli_main(["--rule", "col:", "file.csv"])
            self.assertEqual(ctx.exception.code, 2)

            rc = cli_main(["/nonexistent/path/does_not_exist.json"])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
