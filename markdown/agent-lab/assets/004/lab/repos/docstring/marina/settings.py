"""Site settings from marina.toml."""

import os
import tomllib
from pathlib import Path

DEFAULTS = {"site": {"name": "Marina"}}


def load() -> dict:
    """marina.toml (or MARINA_SETTINGS) as a dict, with defaults for what is missing.

    Side effects: files
    """
    path = Path(os.environ.get("MARINA_SETTINGS", "marina.toml"))
    found = tomllib.loads(path.read_text()) if path.exists() else {}

    return {section: {**DEFAULTS.get(section, {}), **found.get(section, {})}
            for section in DEFAULTS.keys() | found.keys()}
