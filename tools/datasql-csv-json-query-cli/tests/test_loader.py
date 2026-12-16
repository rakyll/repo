"""Unit tests for datasql.loader."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import tempfile
import unittest

from datasql.loader import (
    derive_alias,
    load_file_into_sqlite,
    load_tables,
    resolve_inputs,
)


class TestLoader(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.conn = sqlite3.connect(":memory:")

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def test_load_csv_with_bom_and_type_inference(self) -> None:
        csv_path = self.root / "users.csv"
        csv_path.write_text(
            "\ufeffid,name,score,notes,empty_col\n"
            "1,Alice,10,,\n"
            "2,Bob,12.5,vip,\n"
            "3,Charlie,,regular,\n",
            encoding="utf-8",
        )
        schema = load_file_into_sqlite(self.conn, "users", csv_path)
        self.assertEqual(schema.row_count, 3)
        types = {c.name: c.sql_type for c in schema.columns}
        self.assertEqual(types["id"], "INTEGER")
        self.assertEqual(types["name"], "TEXT")
        self.assertEqual(types["score"], "REAL")
        self.assertEqual(types["notes"], "TEXT")
        self.assertEqual(types["empty_col"], "NULL")

        rows = self.conn.execute("SELECT id, name, score, notes, empty_col FROM users ORDER BY id").fetchall()
        self.assertEqual(rows[0], (1, "Alice", 10.0, None, None))
        self.assertEqual(rows[1], (2, "Bob", 12.5, "vip", None))
        self.assertEqual(rows[2], (3, "Charlie", None, "regular", None))

    def test_csv_mixed_numeric_and_text_promotes_to_text(self) -> None:
        csv_path = self.root / "mixed.csv"
        csv_path.write_text("code\n100\nABC\n200\n", encoding="utf-8")
        schema = load_file_into_sqlite(self.conn, "mixed", csv_path)
        self.assertEqual(schema.columns[0].sql_type, "TEXT")
        rows = self.conn.execute("SELECT code FROM mixed").fetchall()
        self.assertEqual(rows, [("100",), ("ABC",), ("200",)])

    def test_load_json_array_and_nested_values(self) -> None:
        json_path = self.root / "events.json"
        json_path.write_text(
            '[{"id": 1, "active": true, "meta": {"k": "v"}}, {"id": 2, "active": false, "ratio": 0.5}]',
            encoding="utf-8",
        )
        schema = load_file_into_sqlite(self.conn, "events", json_path)
        types = {c.name: c.sql_type for c in schema.columns}
        self.assertEqual(types["id"], "INTEGER")
        self.assertEqual(types["active"], "INTEGER")
        self.assertEqual(types["meta"], "TEXT")
        self.assertEqual(types["ratio"], "REAL")

        rows = self.conn.execute("SELECT id, active, meta, ratio FROM events ORDER BY id").fetchall()
        self.assertEqual(rows[0], (1, 1, '{"k": "v"}', None))
        self.assertEqual(rows[1], (2, 0, None, 0.5))

    def test_load_jsonl_with_blank_lines(self) -> None:
        jsonl_path = self.root / "orders.jsonl"
        jsonl_path.write_text(
            '{"order_id": 10, "user_id": 1, "amount": 25.5}\n'
            "\n"
            '{"order_id": 11, "user_id": 2, "amount": 10}\n',
            encoding="utf-8",
        )
        schema = load_file_into_sqlite(self.conn, "orders", jsonl_path)
        self.assertEqual(schema.row_count, 2)
        types = {c.name: c.sql_type for c in schema.columns}
        self.assertEqual(types["amount"], "REAL")

    def test_resolve_inputs_aliases_and_duplicates(self) -> None:
        f1 = self.root / "2026-sales-data.csv"
        f2 = self.root / "other.json"
        f1.write_text("a\n1\n", encoding="utf-8")
        f2.write_text('[{"b": 2}]', encoding="utf-8")

        self.assertEqual(derive_alias(f1), "t_2026_sales_data")
        resolved = resolve_inputs([f1], [f"custom={f2}"])
        self.assertEqual(resolved, [("custom", f2), ("t_2026_sales_data", f1)])

        with self.assertRaises(ValueError):
            resolve_inputs([f1, f1], [])
        with self.assertRaises(ValueError):
            resolve_inputs([], ["bad_spec_without_equals"])
        with self.assertRaises(ValueError):
            resolve_inputs([], ["1invalid=path.csv"])

    def test_load_tables_multi_file(self) -> None:
        f1 = self.root / "a.csv"
        f2 = self.root / "b.ndjson"
        f1.write_text("id,val\n1,x\n", encoding="utf-8")
        f2.write_text('{"id": 1, "score": 99}\n', encoding="utf-8")
        schemas = load_tables(self.conn, [("a", f1), ("b", f2)])
        self.assertEqual([s.alias for s in schemas], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
