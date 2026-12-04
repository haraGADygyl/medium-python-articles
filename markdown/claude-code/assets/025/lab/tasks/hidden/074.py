import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def missing_docstrings(path: Path) -> list[str]:
    tree = ast.parse(path.read_text())
    missing = []
    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not child.name.startswith("_") and ast.get_docstring(child) is None:
                    missing.append(prefix + child.name)
                if isinstance(child, ast.ClassDef):
                    visit(child, child.name + ".")
    visit(tree, "")
    return missing


def test_docstrings() -> None:
    assert missing_docstrings(SRC / "reservations.py") == []
