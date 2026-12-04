import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

def test_all_declared() -> None:
    for path in sorted(SRC.glob("*.py")):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text())
        exported = None
        public = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                public.add(node.name)
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                    exported = set(ast.literal_eval(node.value))
        assert exported is not None, path.name
        assert public <= exported, (path.name, public - exported)
