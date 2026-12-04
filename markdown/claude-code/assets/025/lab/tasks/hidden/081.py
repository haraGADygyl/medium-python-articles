import ast
import re
from datetime import date
from pathlib import Path

import pytest

SRC = Path('src/lendshelf')

import argparse

from lendshelf.cli import build_parser


def test_epilog() -> None:
    parser = build_parser()
    assert parser.epilog and "lendshelf checkout T1 M1" in parser.epilog
    assert issubclass(parser.formatter_class, argparse.RawDescriptionHelpFormatter)
