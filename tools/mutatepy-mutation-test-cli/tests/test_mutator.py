"""Unit tests for mutatepy.mutator."""

from __future__ import annotations

import ast
import unittest

from mutatepy.mutator import MutationCategory, generate_mutants


class TestMutator(unittest.TestCase):
    def test_comparison_mutations(self) -> None:
        src = (
            "def check(a, b, items):\n"
            "    return (a == b, a < b, a <= b, a is b, a in items)\n"
        )
        mutants = generate_mutants(src, categories=[MutationCategory.COMPARISON])
        operators = {m.operator for m in mutants}
        self.assertIn("Eq -> NotEq", operators)
        self.assertIn("Lt -> GtE", operators)
        self.assertIn("LtE -> Gt", operators)
        self.assertIn("Is -> IsNot", operators)
        self.assertIn("In -> NotIn", operators)
        self.assertTrue(all(m.category == MutationCategory.COMPARISON for m in mutants))

    def test_arithmetic_mutations(self) -> None:
        src = (
            "def calc(x, y):\n"
            "    z = x + y - 1\n"
            "    z += x * y / 2\n"
            "    return -z + (x // y) + (x % y) + (x ** 2)\n"
        )
        mutants = generate_mutants(src, categories=[MutationCategory.ARITHMETIC])
        operators = {m.operator for m in mutants}
        self.assertIn("Add -> Sub", operators)
        self.assertIn("Sub -> Add", operators)
        self.assertIn("Mult -> Div", operators)
        self.assertIn("Div -> Mult", operators)
        self.assertIn("FloorDiv -> Div", operators)
        self.assertIn("Mod -> Mult", operators)
        self.assertIn("Pow -> Mult", operators)
        self.assertIn("USub -> UAdd", operators)
        self.assertIn("AugAssign(Add -> Sub)", operators)

    def test_boolean_mutations(self) -> None:
        src = (
            "def logic(a, b):\n"
            "    if a and b:\n"
            "        return True\n"
            "    if not a or b:\n"
            "        return False\n"
            "    return not b\n"
        )
        mutants = generate_mutants(src, categories=[MutationCategory.BOOLEAN])
        operators = {m.operator for m in mutants}
        self.assertIn("And -> Or", operators)
        self.assertIn("Or -> And", operators)
        self.assertIn("True -> False", operators)
        self.assertIn("False -> True", operators)
        self.assertIn("Not -> identity", operators)
        self.assertTrue(any("return b" in m.mutated_source for m in mutants))

    def test_return_none_mutations(self) -> None:
        src = (
            "def f(x):\n"
            "    if x > 0:\n"
            "        return x + 1\n"
            "    if x < 0:\n"
            "        return None\n"
            "    return\n"
        )
        mutants = generate_mutants(src, categories=[MutationCategory.RETURN_NONE])
        self.assertEqual(len(mutants), 1)
        self.assertEqual(mutants[0].operator, "Return -> None")
        self.assertIn("return None", mutants[0].mutated_source)

    def test_category_filtering(self) -> None:
        src = "def f(a, b):\n    return (a + b) == 10 and True\n"
        comp_only = generate_mutants(src, categories=[MutationCategory.COMPARISON])
        self.assertEqual(len(comp_only), 1)
        self.assertEqual(comp_only[0].category, MutationCategory.COMPARISON)

    def test_mutants_are_valid_python(self) -> None:
        src = (
            "def complex_fn(a, b, flag):\n"
            "    x = a + b\n"
            "    if x >= 10 and not flag:\n"
            "        return True\n"
            "    return x\n"
        )
        mutants = generate_mutants(src)
        self.assertGreaterEqual(len(mutants), 5)
        for mutant in mutants:
            ast.parse(mutant.mutated_source)


if __name__ == "__main__":
    unittest.main()
