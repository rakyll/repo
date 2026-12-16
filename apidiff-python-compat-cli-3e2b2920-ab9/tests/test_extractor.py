"""Unit tests for AST-based public API extraction."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from apidiff.extractor import extract_module_from_source, extract_package_from_dir


class TestExtractor(unittest.TestCase):
    def test_extracts_public_symbols_and_ignores_private(self) -> None:
        src = '''
VERSION = "1.0.0"
_INTERNAL_CONST = 42

def public_fn(a: int, b: str = "x") -> bool:
    return True

def _private_fn():
    pass

class PublicClass:
    CLASS_ATTR = 10
    _secret = 20

    def __init__(self, x: int) -> None:
        pass

    def run(self, y: float = 1.5) -> None:
        pass

    def _helper(self) -> None:
        pass

class _PrivateClass:
    pass
'''
        mod = extract_module_from_source(src, module_name="sample")
        self.assertIn("VERSION", mod.symbols)
        self.assertIn("public_fn", mod.symbols)
        self.assertIn("PublicClass", mod.symbols)
        self.assertNotIn("_INTERNAL_CONST", mod.symbols)
        self.assertNotIn("_private_fn", mod.symbols)
        self.assertNotIn("_PrivateClass", mod.symbols)

        cls_members = mod.symbols["PublicClass"].members
        self.assertIn("__init__", cls_members)
        self.assertIn("run", cls_members)
        self.assertIn("CLASS_ATTR", cls_members)
        self.assertNotIn("_helper", cls_members)
        self.assertNotIn("_secret", cls_members)

        # Implicit self should be stripped from instance methods
        init_params = cls_members["__init__"].signature.params
        self.assertEqual([p.name for p in init_params], ["x"])

    def test_respects_dunder_all(self) -> None:
        src = '''
__all__ = ["exported_fn", "ExportedClass"]

def exported_fn():
    pass

def unexported_fn():
    pass

class ExportedClass:
    pass
'''
        mod = extract_module_from_source(src, module_name="pkg")
        self.assertTrue(mod.has_dunder_all)
        self.assertEqual(set(mod.symbols.keys()), {"exported_fn", "ExportedClass"})

    def test_extracts_full_signature_kinds_and_async(self) -> None:
        src = '''
async def complex_fn(a, b=1, /, c=2, *args, d, e="ok", **kwargs):
    pass

class Svc:
    @staticmethod
    def ping(host: str) -> bool:
        return True
'''
        mod = extract_module_from_source(src, module_name="sig")
        sig = mod.symbols["complex_fn"].signature
        self.assertTrue(sig.is_async)
        self.assertEqual(
            [(p.name, p.kind, p.has_default, p.default_repr) for p in sig.params],
            [
                ("a", "positional_only", False, None),
                ("b", "positional_only", True, "1"),
                ("c", "positional_or_keyword", True, "2"),
                ("args", "var_positional", False, None),
                ("d", "keyword_only", False, None),
                ("e", "keyword_only", True, "'ok'"),
                ("kwargs", "var_keyword", False, None),
            ],
        )

        # @staticmethod should preserve its first parameter
        ping_sig = mod.symbols["Svc"].members["ping"].signature
        self.assertEqual([p.name for p in ping_sig.params], ["host"])

    def test_extract_package_from_dir_skips_private_modules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text("API_VER = 1\n", encoding="utf-8")
            (root / "core.py").write_text("def greet(): pass\n", encoding="utf-8")
            (root / "_internal.py").write_text("def secret(): pass\n", encoding="utf-8")
            sub = root / "sub"
            sub.mkdir()
            (sub / "__init__.py").write_text("def sub_fn(): pass\n", encoding="utf-8")

            pkg = extract_package_from_dir(root)
            self.assertEqual(set(pkg.modules.keys()), {"__init__", "core", "sub"})


if __name__ == "__main__":
    unittest.main()
