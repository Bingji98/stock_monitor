"""Zero-dependency AST + sys.settrace coverage runner for src/stock_monitor."""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = (ROOT / "src" / "stock_monitor").resolve()


def _executable_lines(py_file: Path) -> set[int]:
    """Extract executable statement line numbers via AST, skipping docstrings & stubs."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    lines: set[int] = set()

    def visit(node: ast.AST, in_type_checking: bool = False) -> None:
        if in_type_checking:
            return
        if isinstance(node, ast.If):
            test_src = ast.unparse(node.test)
            if test_src in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
                return
        if isinstance(node, ast.stmt):
            # Skip pure docstring expression statements and ellipsis protocol stubs
            if isinstance(node, ast.Expr) and isinstance(
                node.value, (ast.Constant,)
            ) and isinstance(node.value.value, (str, type(...))):
                return
            if hasattr(node, "lineno"):
                lines.add(node.lineno)
        for child in ast.iter_child_nodes(node):
            visit(child, in_type_checking)

    visit(tree)
    return lines


def main() -> int:
    min_cov = float(os.environ.get("MIN_COVERAGE", "85.0"))
    executed: dict[Path, set[int]] = {}
    tool_id = sys.monitoring.COVERAGE_ID
    src_prefix = str(SRC_ROOT)

    def on_line(code: Any, line_number: int) -> Any:
        fname = code.co_filename
        if src_prefix in fname:
            p = Path(fname).resolve()
            if p.is_relative_to(SRC_ROOT):
                executed.setdefault(p, set()).add(line_number)
        return sys.monitoring.DISABLE

    sys.path.insert(0, str(ROOT / "src"))
    sys.monitoring.use_tool_id(tool_id, "stock_monitor_cov")
    sys.monitoring.register_callback(tool_id, sys.monitoring.events.LINE, on_line)
    sys.monitoring.set_events(tool_id, sys.monitoring.events.LINE)
    try:
        rc = pytest.main(["-q", str(ROOT / "tests")])
    finally:
        sys.monitoring.set_events(tool_id, 0)
        sys.monitoring.register_callback(tool_id, sys.monitoring.events.LINE, None)
        sys.monitoring.free_tool_id(tool_id)

    if rc != 0:
        print(f"pytest failed with exit code {rc}")
        return int(rc)

    py_files = sorted(p.resolve() for p in SRC_ROOT.rglob("*.py"))
    total_stmts = 0
    total_hit = 0
    print("\n--- Coverage Report (src/stock_monitor) ---")
    print(f"{'Module':<50} {'Stmts':>6} {'Hit':>6} {'Cover':>8}")
    print("-" * 74)
    for pf in py_files:
        stmts = _executable_lines(pf)
        if not stmts:
            continue
        hits = stmts & executed.get(pf, set())
        pct = 100.0 * len(hits) / len(stmts)
        rel = str(pf.relative_to(ROOT / "src"))
        print(f"{rel:<50} {len(stmts):>6} {len(hits):>6} {pct:>7.1f}%")
        total_stmts += len(stmts)
        total_hit += len(hits)

    overall = 100.0 * total_hit / total_stmts if total_stmts else 100.0
    print("-" * 74)
    print(f"{'TOTAL':<50} {total_stmts:>6} {total_hit:>6} {overall:>7.1f}%")
    if overall < min_cov:
        print(f"FAIL: Coverage {overall:.1f}% is below threshold {min_cov:.1f}%")
        return 1
    print(f"PASS: Coverage {overall:.1f}% >= {min_cov:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
