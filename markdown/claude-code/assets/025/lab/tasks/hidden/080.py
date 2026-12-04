import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import argparse

from lendshelf.cli import build_parser


def test_every_argument_has_help() -> None:
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    for name in ("list", "add-item", "add-member", "checkout", "return", "overdue", "search", "import"):
        for action in sub.choices[name]._actions:
            if isinstance(action, argparse._HelpAction):
                continue
            assert action.help, f"{name}: {action.dest}"
