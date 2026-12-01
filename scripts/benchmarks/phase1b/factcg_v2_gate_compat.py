#!/usr/bin/env python3
"""Verify the v2 evaluator is frozen except for its maintainer-approval gate."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

GATE_FUNCTIONS = {"preregistration_approved", "_require_approved_preregistration"}
LEGACY_REQUIRE = '''\
def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if APPROVAL_LINE not in text:
        raise SystemExit(
            "preregistration is not approved by the maintainer; "
            "refusing to run"
        )
'''
HARDENED_REQUIRE = '''\
def _require_approved_preregistration() -> None:
    text = (ROOT / PREREGISTRATION).read_text(encoding="utf-8")
    if not preregistration_approved(text):
        raise SystemExit(
            "preregistration is not approved by the maintainer; "
            "refusing to run"
        )
'''


def _function_dump(source: str) -> str:
    tree = ast.parse(source)
    function = next(
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    )
    return ast.dump(function, include_attributes=False)


def _module(
    source: str,
) -> tuple[ast.Module, dict[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    tree = ast.parse(source)
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if len(functions) != sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in tree.body
    ):
        raise ValueError("duplicate top-level function definitions")
    return tree, functions


def _without_gate(tree: ast.Module) -> str:
    body = [
        node
        for node in tree.body
        if not (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in GATE_FUNCTIONS
        )
    ]
    return ast.dump(
        ast.Module(body=body, type_ignores=tree.type_ignores),
        include_attributes=False,
    )


def _call_names(node: ast.AST) -> set[str]:
    return {
        item.func.attr if isinstance(item.func, ast.Attribute) else item.func.id
        for item in ast.walk(node)
        if isinstance(item, ast.Call)
        and isinstance(item.func, (ast.Attribute, ast.Name))
    }


def _string_constants(node: ast.AST) -> set[str]:
    return {
        item.value
        for item in ast.walk(node)
        if isinstance(item, ast.Constant) and isinstance(item.value, str)
    }


def _is_hardened_gate(
    approval: ast.FunctionDef | ast.AsyncFunctionDef,
    require: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    calls = _call_names(approval)
    strings = _string_constants(approval)
    imports_date = any(
        isinstance(item, ast.ImportFrom)
        and item.module == "datetime"
        and any(alias.name == "date" for alias in item.names)
        for item in ast.walk(approval)
    )
    gate_body = (
        imports_date
        and {"splitlines", "strip", "startswith", "endswith", "fromisoformat", "len"}
        <= calls
        and {"**Estado:**", " em ", ".", ">", "```", "~~~"} <= strings
        and "status_lines"
        in {item.id for item in ast.walk(approval) if isinstance(item, ast.Name)}
    )
    require_calls = _call_names(require)
    require_names = {
        item.id for item in ast.walk(require) if isinstance(item, ast.Name)
    }
    return (
        gate_body
        and "preregistration_approved" in require_calls
        and "SystemExit" in require_names
    )


def verify_gate_only_change(source: str, current: str) -> None:
    source_tree, source_functions = _module(source)
    current_tree, current_functions = _module(current)
    if "_require_approved_preregistration" not in source_functions:
        raise ValueError("source v2 evaluator has no approval gate")
    if "_require_approved_preregistration" not in current_functions:
        raise ValueError("current v2 evaluator has no approval gate")
    if _without_gate(source_tree) != _without_gate(current_tree):
        raise ValueError("v2 evaluator changed outside the maintainer-approval gate")

    source_has_hardened_gate = "preregistration_approved" in source_functions
    current_has_hardened_gate = "preregistration_approved" in current_functions
    source_require = ast.dump(
        source_functions["_require_approved_preregistration"], include_attributes=False
    )
    current_require = ast.dump(
        current_functions["_require_approved_preregistration"], include_attributes=False
    )
    if source_has_hardened_gate:
        if not current_has_hardened_gate or source_require != current_require:
            raise ValueError("current v2 evaluator changed the frozen approval gate")
    elif current_has_hardened_gate:
        if (
            source_require != _function_dump(LEGACY_REQUIRE)
            or current_require != _function_dump(HARDENED_REQUIRE)
        ):
            raise ValueError(
                "current v2 require gate is not the exact hardened implementation"
            )
        if not _is_hardened_gate(
            current_functions["preregistration_approved"],
            current_functions["_require_approved_preregistration"],
        ):
            raise ValueError(
                "current v2 approval gate is not the tested explicit-status gate"
            )
    elif source_require != current_require:
        raise ValueError(
            "legacy approval gate changed without the hardened replacement"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--current", required=True, type=Path)
    args = parser.parse_args()
    verify_gate_only_change(
        args.source.read_text(encoding="utf-8"),
        args.current.read_text(encoding="utf-8"),
    )
    print("V2_EVALUATOR_FROZEN: only the maintainer-approval gate may differ")


if __name__ == "__main__":
    main()
