"""Unit tests for datasql.query and datasql.formatter."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from datasql.formatter import format_result
from datasql.loader import load_tables
from datasql.query import QueryError, QueryResult, execute_readonly_query


class TestQueryAndFormatter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.conn = sqlite3.connect(":memory:")

        users = self.root / "users.csv"
        users.write_text(
            "id,name,dept\n"
            "1,Alice,eng\n"
            "2,Bob,eng\n"
            "3,Cara,sales\n",
            encoding="utf-8",
        )
        orders = self.root / "orders.jsonl"
        orders.write_text(
            '{"id": 101, "user_id": 1, "total": 50.0}\n'
            '{"id": 102, "user_id": 1, "total": 25.5}\n'
            '{"id": 103, "user_id": 2, "total": 10.0}\n',
            encoding="utf-8",
        )
        load_tables(self.conn, [("u", users), ("o", orders)])

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    def test_join_and_aggregation_query(self) -> None:
        sql = (
            "SELECT u.dept, COUNT(o.id) AS order_count, SUM(o.total) AS revenue "
            "FROM u LEFT JOIN o ON u.id = o.user_id "
            "GROUP BY u.dept ORDER BY u.dept"
        )
        result = execute_readonly_query(self.conn, sql)
        self.assertEqual(result.columns, ["dept", "order_count", "revenue"])
        self.assertEqual(result.rows, [("eng", 3, 85.5), ("sales", 0, None)])

    def test_cte_recursive_and_with_query_allowed(self) -> None:
        sql = "WITH eng_users AS (SELECT id, name FROM u WHERE dept = 'eng') SELECT name FROM eng_users ORDER BY id"
        result = execute_readonly_query(self.conn, sql)
        self.assertEqual(result.rows, [("Alice",), ("Bob",)])

    def test_readonly_enforcement_blocks_mutations_and_pragma_bypass(self) -> None:
        blocked_statements = [
            "INSERT INTO u (id, name, dept) VALUES (4, 'Dan', 'ops')",
            "UPDATE u SET dept = 'ops' WHERE id = 1",
            "DELETE FROM u WHERE id = 1",
            "DROP TABLE u",
            "CREATE TABLE evil (x INT)",
            "ALTER TABLE u ADD COLUMN extra TEXT",
            "ATTACH DATABASE ':memory:' AS extra_db",
            "PRAGMA query_only = OFF",
        ]
        for stmt in blocked_statements:
            with self.subTest(stmt=stmt):
                with self.assertRaises(QueryError):
                    execute_readonly_query(self.conn, stmt)

    def test_format_csv_json_jsonl_table(self) -> None:
        result = QueryResult(
            columns=["id", "name", "note"],
            rows=[(1, "Alice", None), (2, "Bob", "ok")],
        )

        csv_out = format_result(result, "csv")
        self.assertEqual(csv_out, "id,name,note\n1,Alice,\n2,Bob,ok\n")

        json_out = format_result(result, "json")
        self.assertEqual(
            json.loads(json_out),
            [
                {"id": 1, "name": "Alice", "note": None},
                {"id": 2, "name": "Bob", "note": "ok"},
            ],
        )

        jsonl_out = format_result(result, "jsonl")
        lines = jsonl_out.strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[0]), {"id": 1, "name": "Alice", "note": None})

        table_out = format_result(result, "table")
        self.assertIn("id | name  | note", table_out)
        self.assertIn("1  | Alice | NULL", table_out)
        self.assertIn("2  | Bob   | ok  ", table_out)

    def test_format_empty_jsonl(self) -> None:
        empty = QueryResult(columns=["a"], rows=[])
        self.assertEqual(format_result(empty, "jsonl"), "")
        self.assertEqual(format_result(empty, "json"), "[]\n")


if __name__ == "__main__":
    unittest.main()
