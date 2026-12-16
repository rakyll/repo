"""Public API diffing engine and semantic versioning recommendation."""

from __future__ import annotations

from typing import Dict, List

from apidiff.model import (
    ApiChange,
    DiffReport,
    ModuleAPI,
    PackageAPI,
    ParamInfo,
    SignatureInfo,
    SymbolInfo,
)


def _format_param_sig(param: ParamInfo) -> str:
    prefix = ""
    if param.kind == "var_positional":
        prefix = "*"
    elif param.kind == "var_keyword":
        prefix = "**"
    base = f"{prefix}{param.name}"
    if param.has_default:
        return f"{base}={param.default_repr}"
    return base


def _diff_signatures(
    module: str,
    symbol_name: str,
    old_sig: SignatureInfo,
    new_sig: SignatureInfo,
) -> List[ApiChange]:
    changes: List[ApiChange] = []

    if old_sig.is_async != new_sig.is_async:
        old_kind = "async def" if old_sig.is_async else "def"
        new_kind = "async def" if new_sig.is_async else "def"
        changes.append(
            ApiChange(
                severity="breaking",
                change_type="async_changed",
                module=module,
                symbol=symbol_name,
                detail=f"Callable changed from {old_kind} to {new_kind}",
                old_value=old_kind,
                new_value=new_kind,
            )
        )

    old_by_name: Dict[str, ParamInfo] = {p.name: p for p in old_sig.params}
    new_by_name: Dict[str, ParamInfo] = {p.name: p for p in new_sig.params}

    old_pos_idx: Dict[str, int] = {
        p.name: i
        for i, p in enumerate(
            p for p in old_sig.params if p.kind in ("positional_only", "positional_or_keyword")
        )
    }
    new_pos_idx: Dict[str, int] = {
        p.name: i
        for i, p in enumerate(
            p for p in new_sig.params if p.kind in ("positional_only", "positional_or_keyword")
        )
    }

    for old_p in old_sig.params:
        if old_p.name not in new_by_name:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="removed_parameter",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Removed parameter '{old_p.name}'",
                    old_value=_format_param_sig(old_p),
                    new_value=None,
                )
            )
            continue

        new_p = new_by_name[old_p.name]

        # Check parameter kind compatibility
        if old_p.kind != new_p.kind:
            is_compatible_relaxation = (
                (old_p.kind == "positional_only" and new_p.kind == "positional_or_keyword")
                or (old_p.kind == "keyword_only" and new_p.kind == "positional_or_keyword")
            )
            if is_compatible_relaxation:
                changes.append(
                    ApiChange(
                        severity="non_breaking",
                        change_type="param_kind_relaxed",
                        module=module,
                        symbol=symbol_name,
                        detail=f"Parameter '{old_p.name}' kind relaxed from {old_p.kind} to {new_p.kind}",
                        old_value=old_p.kind,
                        new_value=new_p.kind,
                    )
                )
            else:
                changes.append(
                    ApiChange(
                        severity="breaking",
                        change_type="param_kind_changed",
                        module=module,
                        symbol=symbol_name,
                        detail=f"Parameter '{old_p.name}' kind changed from {old_p.kind} to {new_p.kind}",
                        old_value=old_p.kind,
                        new_value=new_p.kind,
                    )
                )

        # Check positional order for positional parameters
        if old_p.name in old_pos_idx and new_p.name in new_pos_idx:
            if old_pos_idx[old_p.name] != new_pos_idx[new_p.name]:
                changes.append(
                    ApiChange(
                        severity="breaking",
                        change_type="param_reordered",
                        module=module,
                        symbol=symbol_name,
                        detail=(
                            f"Positional parameter '{old_p.name}' moved from index "
                            f"{old_pos_idx[old_p.name]} to {new_pos_idx[new_p.name]}"
                        ),
                        old_value=str(old_pos_idx[old_p.name]),
                        new_value=str(new_pos_idx[new_p.name]),
                    )
                )

        # Check default value changes
        if old_p.has_default and not new_p.has_default:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="param_became_required",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Parameter '{old_p.name}' lost its default value ({old_p.default_repr}) and is now required",
                    old_value=old_p.default_repr,
                    new_value=None,
                )
            )
        elif not old_p.has_default and new_p.has_default:
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="param_default_added",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Parameter '{old_p.name}' gained default value {new_p.default_repr}",
                    old_value=None,
                    new_value=new_p.default_repr,
                )
            )
        elif old_p.has_default and new_p.has_default and old_p.default_repr != new_p.default_repr:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="param_default_changed",
                    module=module,
                    symbol=symbol_name,
                    detail=(
                        f"Parameter '{old_p.name}' default changed from "
                        f"{old_p.default_repr} to {new_p.default_repr}"
                    ),
                    old_value=old_p.default_repr,
                    new_value=new_p.default_repr,
                )
            )

    # Check newly added parameters
    for new_p in new_sig.params:
        if new_p.name in old_by_name:
            continue
        if new_p.kind in ("var_positional", "var_keyword"):
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="added_parameter",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Added variadic parameter '{_format_param_sig(new_p)}'",
                    old_value=None,
                    new_value=_format_param_sig(new_p),
                )
            )
        elif new_p.has_default:
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="added_optional_parameter",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Added optional parameter '{_format_param_sig(new_p)}'",
                    old_value=None,
                    new_value=_format_param_sig(new_p),
                )
            )
        else:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="added_required_parameter",
                    module=module,
                    symbol=symbol_name,
                    detail=f"Added required parameter '{new_p.name}'",
                    old_value=None,
                    new_value=_format_param_sig(new_p),
                )
            )

    return changes


def _diff_classes(
    module: str,
    old_cls: SymbolInfo,
    new_cls: SymbolInfo,
) -> List[ApiChange]:
    changes: List[ApiChange] = []
    old_members = old_cls.members
    new_members = new_cls.members

    for member_name in sorted(old_members.keys()):
        qualified = f"{old_cls.name}.{member_name}"
        if member_name not in new_members:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="removed_member",
                    module=module,
                    symbol=qualified,
                    detail=f"Removed {old_members[member_name].kind} '{qualified}'",
                    old_value=old_members[member_name].kind,
                    new_value=None,
                )
            )
            continue

        old_m = old_members[member_name]
        new_m = new_members[member_name]
        if old_m.kind != new_m.kind:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="changed_member_kind",
                    module=module,
                    symbol=qualified,
                    detail=f"Member '{qualified}' changed kind from {old_m.kind} to {new_m.kind}",
                    old_value=old_m.kind,
                    new_value=new_m.kind,
                )
            )
        elif old_m.kind == "method" and old_m.signature and new_m.signature:
            changes.extend(_diff_signatures(module, qualified, old_m.signature, new_m.signature))
        elif old_m.kind == "constant" and old_m.value_repr != new_m.value_repr:
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="changed_constant",
                    module=module,
                    symbol=qualified,
                    detail=f"Class attribute '{qualified}' value changed from {old_m.value_repr} to {new_m.value_repr}",
                    old_value=old_m.value_repr,
                    new_value=new_m.value_repr,
                )
            )

    for member_name in sorted(new_members.keys()):
        if member_name not in old_members:
            qualified = f"{new_cls.name}.{member_name}"
            new_m = new_members[member_name]
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="added_member",
                    module=module,
                    symbol=qualified,
                    detail=f"Added {new_m.kind} '{qualified}'",
                    old_value=None,
                    new_value=new_m.kind,
                )
            )

    return changes


def _diff_modules(old_mod: ModuleAPI, new_mod: ModuleAPI) -> List[ApiChange]:
    changes: List[ApiChange] = []
    mod_name = old_mod.name

    for sym_name in sorted(old_mod.symbols.keys()):
        old_sym = old_mod.symbols[sym_name]
        if sym_name not in new_mod.symbols:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="removed_symbol",
                    module=mod_name,
                    symbol=sym_name,
                    detail=f"Removed public {old_sym.kind} '{sym_name}'",
                    old_value=old_sym.kind,
                    new_value=None,
                )
            )
            continue

        new_sym = new_mod.symbols[sym_name]
        if old_sym.kind != new_sym.kind:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="changed_symbol_kind",
                    module=mod_name,
                    symbol=sym_name,
                    detail=f"Symbol '{sym_name}' changed kind from {old_sym.kind} to {new_sym.kind}",
                    old_value=old_sym.kind,
                    new_value=new_sym.kind,
                )
            )
        elif old_sym.kind == "function" and old_sym.signature and new_sym.signature:
            changes.extend(_diff_signatures(mod_name, sym_name, old_sym.signature, new_sym.signature))
        elif old_sym.kind == "class":
            changes.extend(_diff_classes(mod_name, old_sym, new_sym))
        elif old_sym.kind == "constant" and old_sym.value_repr != new_sym.value_repr:
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="changed_constant",
                    module=mod_name,
                    symbol=sym_name,
                    detail=f"Constant '{sym_name}' value changed from {old_sym.value_repr} to {new_sym.value_repr}",
                    old_value=old_sym.value_repr,
                    new_value=new_sym.value_repr,
                )
            )

    for sym_name in sorted(new_mod.symbols.keys()):
        if sym_name not in old_mod.symbols:
            new_sym = new_mod.symbols[sym_name]
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="added_symbol",
                    module=mod_name,
                    symbol=sym_name,
                    detail=f"Added public {new_sym.kind} '{sym_name}'",
                    old_value=None,
                    new_value=new_sym.kind,
                )
            )

    return changes


def compare_packages(old_pkg: PackageAPI, new_pkg: PackageAPI) -> DiffReport:
    """Compare two PackageAPI snapshots and return a DiffReport."""
    changes: List[ApiChange] = []
    all_modules = sorted(set(old_pkg.modules.keys()) | set(new_pkg.modules.keys()))

    for mod_name in all_modules:
        old_mod = old_pkg.modules.get(mod_name)
        new_mod = new_pkg.modules.get(mod_name)

        if old_mod is not None and new_mod is None:
            changes.append(
                ApiChange(
                    severity="breaking",
                    change_type="removed_module",
                    module=mod_name,
                    symbol=mod_name,
                    detail=f"Removed public module '{mod_name}'",
                    old_value=mod_name,
                    new_value=None,
                )
            )
        elif old_mod is None and new_mod is not None:
            changes.append(
                ApiChange(
                    severity="non_breaking",
                    change_type="added_module",
                    module=mod_name,
                    symbol=mod_name,
                    detail=f"Added public module '{mod_name}'",
                    old_value=None,
                    new_value=mod_name,
                )
            )
        elif old_mod is not None and new_mod is not None:
            changes.extend(_diff_modules(old_mod, new_mod))

    return DiffReport(
        old_label=old_pkg.root_label,
        new_label=new_pkg.root_label,
        changes=changes,
        modules_compared=len(all_modules),
    )
