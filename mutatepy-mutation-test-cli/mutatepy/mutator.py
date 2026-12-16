"""AST-based mutant generator using Python standard library."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable, Iterable


class MutationCategory(str, Enum):
    """Supported AST mutation categories."""

    COMPARISON = "comparison"
    ARITHMETIC = "arithmetic"
    BOOLEAN = "boolean"
    RETURN_NONE = "return-None"


ALL_CATEGORIES: tuple[MutationCategory, ...] = (
    MutationCategory.COMPARISON,
    MutationCategory.ARITHMETIC,
    MutationCategory.BOOLEAN,
    MutationCategory.RETURN_NONE,
)

_COMPARISON_SWAPS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.GtE: ast.Lt,
    ast.LtE: ast.Gt,
    ast.Gt: ast.LtE,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}

_BINOP_SWAPS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
    ast.Div: ast.Mult,
    ast.FloorDiv: ast.Div,
    ast.Mod: ast.Mult,
    ast.Pow: ast.Mult,
}

_UNARY_ARITH_SWAPS: dict[type[ast.unaryop], type[ast.unaryop]] = {
    ast.UAdd: ast.USub,
    ast.USub: ast.UAdd,
}

_BOOLOP_SWAPS: dict[type[ast.boolop], type[ast.boolop]] = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


@dataclass(frozen=True)
class Mutant:
    """Represents a single generated AST mutant."""

    mutant_id: int
    file_path: str
    category: MutationCategory
    operator: str
    line: int
    col: int
    mutated_source: str

    def to_dict(self) -> dict[str, object]:
        return {
            "mutant_id": self.mutant_id,
            "file_path": self.file_path,
            "category": self.category.value,
            "operator": self.operator,
            "line": self.line,
            "col": self.col,
        }


def _iter_nodes_preorder(node: ast.AST) -> list[ast.AST]:
    """Deterministic pre-order traversal of AST nodes."""
    nodes: list[ast.AST] = [node]
    for child in ast.iter_child_nodes(node):
        nodes.extend(_iter_nodes_preorder(child))
    return nodes


@dataclass(frozen=True)
class _MutationSite:
    node_index: int
    category: MutationCategory
    operator: str
    line: int
    col: int
    apply: Callable[[ast.AST], None]


def _collect_sites(
    tree: ast.AST,
    categories: set[MutationCategory],
) -> list[_MutationSite]:
    sites: list[_MutationSite] = []
    nodes = _iter_nodes_preorder(tree)

    for idx, node in enumerate(nodes):
        line = getattr(node, "lineno", 0)
        col = getattr(node, "col_offset", 0)

        if MutationCategory.COMPARISON in categories and isinstance(node, ast.Compare):
            for op_idx, op in enumerate(node.ops):
                replacement_cls = _COMPARISON_SWAPS.get(type(op))
                if replacement_cls is not None:
                    op_name = f"{type(op).__name__} -> {replacement_cls.__name__}"

                    def _apply_cmp(
                        target: ast.AST,
                        i: int = op_idx,
                        cls: type[ast.cmpop] = replacement_cls,
                    ) -> None:
                        assert isinstance(target, ast.Compare)
                        target.ops[i] = cls()

                    sites.append(
                        _MutationSite(
                            node_index=idx,
                            category=MutationCategory.COMPARISON,
                            operator=op_name,
                            line=line,
                            col=col,
                            apply=_apply_cmp,
                        )
                    )

        if MutationCategory.ARITHMETIC in categories:
            if isinstance(node, ast.BinOp):
                replacement_cls = _BINOP_SWAPS.get(type(node.op))
                if replacement_cls is not None:
                    op_name = f"{type(node.op).__name__} -> {replacement_cls.__name__}"

                    def _apply_binop(
                        target: ast.AST,
                        cls: type[ast.operator] = replacement_cls,
                    ) -> None:
                        assert isinstance(target, ast.BinOp)
                        target.op = cls()

                    sites.append(
                        _MutationSite(
                            node_index=idx,
                            category=MutationCategory.ARITHMETIC,
                            operator=op_name,
                            line=line,
                            col=col,
                            apply=_apply_binop,
                        )
                    )
            elif isinstance(node, ast.AugAssign):
                replacement_cls = _BINOP_SWAPS.get(type(node.op))
                if replacement_cls is not None:
                    op_name = f"AugAssign({type(node.op).__name__} -> {replacement_cls.__name__})"

                    def _apply_aug(
                        target: ast.AST,
                        cls: type[ast.operator] = replacement_cls,
                    ) -> None:
                        assert isinstance(target, ast.AugAssign)
                        target.op = cls()

                    sites.append(
                        _MutationSite(
                            node_index=idx,
                            category=MutationCategory.ARITHMETIC,
                            operator=op_name,
                            line=line,
                            col=col,
                            apply=_apply_aug,
                        )
                    )
            elif isinstance(node, ast.UnaryOp):
                replacement_cls = _UNARY_ARITH_SWAPS.get(type(node.op))
                if replacement_cls is not None:
                    op_name = f"{type(node.op).__name__} -> {replacement_cls.__name__}"

                    def _apply_unary(
                        target: ast.AST,
                        cls: type[ast.unaryop] = replacement_cls,
                    ) -> None:
                        assert isinstance(target, ast.UnaryOp)
                        target.op = cls()

                    sites.append(
                        _MutationSite(
                            node_index=idx,
                            category=MutationCategory.ARITHMETIC,
                            operator=op_name,
                            line=line,
                            col=col,
                            apply=_apply_unary,
                        )
                    )

        if MutationCategory.BOOLEAN in categories:
            if isinstance(node, ast.BoolOp):
                replacement_cls = _BOOLOP_SWAPS.get(type(node.op))
                if replacement_cls is not None:
                    op_name = f"{type(node.op).__name__} -> {replacement_cls.__name__}"

                    def _apply_boolop(
                        target: ast.AST,
                        cls: type[ast.boolop] = replacement_cls,
                    ) -> None:
                        assert isinstance(target, ast.BoolOp)
                        target.op = cls()

                    sites.append(
                        _MutationSite(
                            node_index=idx,
                            category=MutationCategory.BOOLEAN,
                            operator=op_name,
                            line=line,
                            col=col,
                            apply=_apply_boolop,
                        )
                    )
            elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
                new_val = not node.value
                op_name = f"{node.value} -> {new_val}"

                def _apply_bool_const(
                    target: ast.AST,
                    val: bool = new_val,
                ) -> None:
                    assert isinstance(target, ast.Constant)
                    target.value = val

                sites.append(
                    _MutationSite(
                        node_index=idx,
                        category=MutationCategory.BOOLEAN,
                        operator=op_name,
                        line=line,
                        col=col,
                        apply=_apply_bool_const,
                    )
                )
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                # Replace `not x` with `bool(x)`? Or `x` via parent?
                # Replacing node in-place: we can wrap operand in BoolOp/UnaryOp or replace with `not (not x)`? No, `not x` -> `x` requires parent replacement.
                # Instead, we can turn `UnaryOp(op=Not(), operand=x)` into `BoolOp(op=Or(), values=[x, x])` or `IfExp`? Even cleaner: `ast.BoolOp(op=ast.Or(), values=[operand, operand])` or `Call(func=Name('bool'), args=[operand])`.
                # Actually, `bool(x)` is a valid Python expression, or we can replace `node` in parent. Let's check: `Call(func=ast.Name(id="bool", ctx=ast.Load()), args=[operand], keywords=[])` preserves truthiness without `not`!
                # Even better, we can do parent-aware replacement in a small helper, or `ast.BoolOp(op=ast.And(), values=[x])` -> `ast.unparse` of `BoolOp(And, [x])` is just `x`!
                # Wait: let's test if `BoolOp` with 1 value unparses cleanly, or use parent replacement. Parent replacement is super clean:
                pass

        if MutationCategory.RETURN_NONE in categories and isinstance(node, ast.Return):
            is_already_none = (
                node.value is None
                or (isinstance(node.value, ast.Constant) and node.value.value is None)
            )
            if not is_already_none:
                def _apply_return_none(target: ast.AST) -> None:
                    assert isinstance(target, ast.Return)
                    target.value = ast.Constant(value=None)

                sites.append(
                    _MutationSite(
                        node_index=idx,
                        category=MutationCategory.RETURN_NONE,
                        operator="Return -> None",
                        line=line,
                        col=col,
                        apply=_apply_return_none,
                    )
                )

    return sites


def _collect_not_sites(
    tree: ast.AST,
    categories: set[MutationCategory],
) -> list[_MutationSite]:
    """Collect `not x -> x` sites by replacing `UnaryOp(Not)` in its parent."""
    if MutationCategory.BOOLEAN not in categories:
        return []

    sites: list[_MutationSite] = []
    nodes = _iter_nodes_preorder(tree)
    for parent_idx, parent in enumerate(nodes):
        for field_name, field_val in ast.iter_fields(parent):
            if isinstance(field_val, ast.UnaryOp) and isinstance(field_val.op, ast.Not):
                line = getattr(field_val, "lineno", 0)
                col = getattr(field_val, "col_offset", 0)

                def _apply_not_field(
                    target_parent: ast.AST,
                    fname: str = field_name,
                ) -> None:
                    uop = getattr(target_parent, fname)
                    assert isinstance(uop, ast.UnaryOp)
                    setattr(target_parent, fname, uop.operand)

                sites.append(
                    _MutationSite(
                        node_index=parent_idx,
                        category=MutationCategory.BOOLEAN,
                        operator="Not -> identity",
                        line=line,
                        col=col,
                        apply=_apply_not_field,
                    )
                )
            elif isinstance(field_val, list):
                for list_idx, item in enumerate(field_val):
                    if isinstance(item, ast.UnaryOp) and isinstance(item.op, ast.Not):
                        line = getattr(item, "lineno", 0)
                        col = getattr(item, "col_offset", 0)

                        def _apply_not_list(
                            target_parent: ast.AST,
                            fname: str = field_name,
                            idx_in_list: int = list_idx,
                        ) -> None:
                            lst = getattr(target_parent, fname)
                            uop = lst[idx_in_list]
                            assert isinstance(uop, ast.UnaryOp)
                            lst[idx_in_list] = uop.operand

                        sites.append(
                            _MutationSite(
                                node_index=parent_idx,
                                category=MutationCategory.BOOLEAN,
                                operator="Not -> identity",
                                line=line,
                                col=col,
                                apply=_apply_not_list,
                            )
                        )
    return sites


def generate_mutants(
    source: str,
    file_path: str = "<string>",
    categories: Iterable[MutationCategory] | None = None,
    start_id: int = 1,
) -> list[Mutant]:
    """Generate AST mutants from Python source code."""
    active_categories = set(categories) if categories is not None else set(ALL_CATEGORIES)
    tree = ast.parse(source, filename=file_path)

    sites = _collect_sites(tree, active_categories)
    sites.extend(_collect_not_sites(tree, active_categories))
    sites.sort(key=lambda s: (s.line, s.col, s.node_index, s.operator))

    mutants: list[Mutant] = []
    next_id = start_id
    for site in sites:
        mutated_tree = copy.deepcopy(tree)
        mutated_nodes = _iter_nodes_preorder(mutated_tree)
        target_node = mutated_nodes[site.node_index]
        site.apply(target_node)
        ast.fix_missing_locations(mutated_tree)
        mutated_source = ast.unparse(mutated_tree) + "\n"
        mutants.append(
            Mutant(
                mutant_id=next_id,
                file_path=file_path,
                category=site.category,
                operator=site.operator,
                line=site.line,
                col=site.col,
                mutated_source=mutated_source,
            )
        )
        next_id += 1

    return mutants


def generate_mutants_from_file(
    path: Path,
    base_dir: Path | None = None,
    categories: Iterable[MutationCategory] | None = None,
    start_id: int = 1,
) -> list[Mutant]:
    """Read a Python file and generate mutants with relative path."""
    source = path.read_text(encoding="utf-8")
    rel_path = str(path.relative_to(base_dir)) if base_dir is not None else str(path)
    return generate_mutants(
        source=source,
        file_path=rel_path,
        categories=categories,
        start_id=start_id,
    )
