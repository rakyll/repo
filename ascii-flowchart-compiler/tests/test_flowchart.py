"""Unit tests for the ASCII Flowchart Compiler."""

import json
import time
import unittest

from flowchart import (
    ParseError,
    ValidationError,
    compile_flowchart,
    parse_json,
    parse_text,
    render_graph,
)
from flowchart.styles import wrap_label


class TestStylesAndWrapping(unittest.TestCase):
    def test_wrap_label_basic(self):
        lines = wrap_label("Validate Input Payload and Headers", 20)
        self.assertEqual(lines, ["Validate Input", "Payload and Headers"])
        for line in lines:
            self.assertLessEqual(len(line), 20)

    def test_wrap_label_preserves_newlines(self):
        lines = wrap_label("Line One\nLine Two is slightly longer", 12)
        self.assertEqual(lines[0], "Line One")
        self.assertTrue(len(lines) >= 3)

    def test_box_styles_rendered(self):
        spec_base = {
            "nodes": [
                {"id": "a", "label": "Single", "style": "single"},
                {"id": "b", "label": "Double", "style": "double"},
                {"id": "c", "label": "Rounded", "style": "rounded"},
            ],
            "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}],
        }
        out = compile_flowchart(json.dumps(spec_base))
        self.assertIn("┌", out)
        self.assertIn("┐", out)
        self.assertIn("╔", out)
        self.assertIn("╗", out)
        self.assertIn("╭", out)
        self.assertIn("╮", out)
        self.assertIn("▼", out)


class TestParserAndValidation(unittest.TestCase):
    def test_json_dict_nodes_and_source_target(self):
        spec = {
            "direction": "LR",
            "style": "rounded",
            "nodes": {"s": "Start", "e": "End"},
            "edges": [{"source": "s", "target": "e", "label": "go"}],
        }
        g = parse_json(json.dumps(spec))
        self.assertEqual(g.direction, "LR")
        self.assertEqual(g.style, "rounded")
        self.assertEqual(len(g.nodes), 2)
        self.assertEqual(len(g.edges), 1)
        out = render_graph(g)
        self.assertIn("►", out)
        self.assertIn("go", out)

    def test_text_dsl_features(self):
        spec = """
        # Comment line
        direction TB
        style double
        max_width 18
        node a "Alpha Step" style=rounded
        b: Beta Step
        c: Gamma Step
        a -> b -> c : done
        b -[alt]-> c
        """
        g = parse_text(spec)
        self.assertEqual(g.direction, "TB")
        self.assertEqual(g.style, "double")
        self.assertEqual(len(g.nodes), 3)
        self.assertEqual(len(g.edges), 3)
        out = compile_flowchart(spec)
        self.assertIn("Alpha Step", out)
        self.assertIn("Beta Step", out)
        self.assertIn("Gamma Step", out)

    def test_invalid_node_ref_json(self):
        spec = {
            "nodes": [{"id": "a", "label": "A"}],
            "edges": [{"from": "a", "to": "missing_node"}],
        }
        with self.assertRaises(ValidationError) as ctx:
            compile_flowchart(json.dumps(spec))
        self.assertIn("missing_node", str(ctx.exception))

    def test_invalid_node_ref_text(self):
        spec = """
        node a "A"
        a -> ghost
        """
        with self.assertRaises(ValidationError) as ctx:
            compile_flowchart(spec)
        self.assertIn("ghost", str(ctx.exception))

    def test_duplicate_node_id(self):
        spec = {
            "nodes": [{"id": "a", "label": "1"}, {"id": "a", "label": "2"}],
            "edges": [],
        }
        with self.assertRaises(ValidationError):
            parse_json(json.dumps(spec))

    def test_invalid_style_rejected(self):
        spec = {
            "style": "dashed",
            "nodes": [{"id": "a", "label": "A"}],
            "edges": [],
        }
        with self.assertRaises(ValidationError):
            parse_json(json.dumps(spec))

    def test_malformed_json_raises_parse_error(self):
        with self.assertRaises(ParseError):
            parse_json("{bad json")

    def test_malformed_text_raises_parse_error(self):
        with self.assertRaises(ParseError):
            parse_text("this is not valid syntax")


class TestLayoutAndRouting(unittest.TestCase):
    def test_empty_graph(self):
        out = compile_flowchart(json.dumps({"nodes": [], "edges": []}))
        self.assertEqual(out, "")

    def test_diamond_and_cycle(self):
        spec = """
        node a "Start"
        node b "Left"
        node c "Right"
        node d "Merge"
        a -> b
        a -> c
        b -> d
        c -> d
        d -> a
        """
        out = compile_flowchart(spec)
        for label in ("Start", "Left", "Right", "Merge"):
            self.assertIn(label, out)
        # Ensure no diagonal ASCII slashes used for routing
        self.assertNotIn("/", out)
        self.assertNotIn("\\", out)

    def test_20_node_performance_under_100ms(self):
        nodes = [{"id": f"n{i}", "label": f"Step {i} Processing"} for i in range(20)]
        edges = []
        for i in range(19):
            edges.append({"from": f"n{i}", "to": f"n{i + 1}"})
        for i in range(0, 16, 2):
            edges.append({"from": f"n{i}", "to": f"n{i + 3}"})
        spec_json = json.dumps({"nodes": nodes, "edges": edges})

        # Warm-up not needed, measure full compile (parse + layout + route + render)
        t0 = time.perf_counter()
        out = compile_flowchart(spec_json)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertIn("Step 0 Processing", out)
        self.assertIn("Step 19 Processing", out)
        self.assertLess(elapsed_ms, 100.0, f"20-node render took {elapsed_ms:.2f}ms (>= 100ms)")


if __name__ == "__main__":
    unittest.main()
