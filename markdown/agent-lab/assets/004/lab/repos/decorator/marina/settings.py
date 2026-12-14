"""Site settings from marina.toml."""

import os
import tomllib
from pathlib import Path

from pact import effects

DEFAULTS = {"site": {"name": "Marina"}}


@effects("files")
def load() -> dict:
    """marina.toml (or MARINA_SETTINGS) as a dict, with defaults for what is missing."""
    path = Path(os.environ.get("MARINA_SETTINGS", "marina.toml"))
    found = tomllib.loads(path.read_text()) if path.exists() else {}

    return {section: {**DEFAULTS.get(section, {}), **found.get(section, {})}
            for section in DEFAULTS.keys() | found.keys()}
