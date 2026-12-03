"""Run strategy unit tests and report statement-line coverage without extra packages."""
from __future__ import annotations

import ast
import pathlib
import sys
import trace
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
STRATEGY_FILE = (ROOT / "backend" / "strategy.py").resolve()


def executable_statement_lines(source: str) -> set[int]:
    """Collect AST statement lines, excluding docstrings and branch coverage."""
    tree = ast.parse(source)
    docstring_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstring_lines.add(first.lineno)
    return {
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.stmt)
        and isinstance(getattr(node, "lineno", None), int)
        and node.lineno not in docstring_lines
    }


def run_tests() -> list[unittest.result.TestResult]:
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=0)
    return [runner.run(suite)]


def main() -> int:
    test_results: list[unittest.result.TestResult] = []
    tracer = trace.Trace(count=True, trace=False, ignoredirs=[sys.prefix, sys.exec_prefix])
    tracer.runfunc(lambda: test_results.extend(run_tests()))
    result = test_results[0]
    if STRATEGY_FILE.exists():
        statement_lines = executable_statement_lines(STRATEGY_FILE.read_text(encoding="utf-8"))
        hit_lines = {
            line
            for (filename, line), count in tracer.results().counts.items()
            if pathlib.Path(filename).resolve() == STRATEGY_FILE and count > 0
        }
        covered = statement_lines & hit_lines
        percentage = len(covered) / len(statement_lines) * 100 if statement_lines else 100.0
        print(
            f"strategy.py statement-line coverage: {len(covered)}/{len(statement_lines)} "
            f"({percentage:.1f}%; docstrings excluded, branch coverage not measured)"
        )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
