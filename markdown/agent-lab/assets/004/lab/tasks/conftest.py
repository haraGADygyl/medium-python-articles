"""Shared by the hidden tests: a small marina, driven through the command line."""

import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest


class Office:
    def __init__(self, root):
        self.root = root
        self.env = dict(os.environ, MARINA_DB=str(root / "office.db"),
                        MARINA_SETTINGS=str(root / "office.toml"), MARINA_TODAY="2026-05-01")

    def run(self, *args, today=None, ok=True):
        env = dict(self.env, MARINA_TODAY=today) if today else self.env
        done = subprocess.run([sys.executable, "-m", "marina", *map(str, args)], env=env,
                              capture_output=True, text=True, timeout=120)
        if ok:
            assert done.returncode == 0, done.stderr

        return done

    def sql(self, query, *values):
        with sqlite3.connect(self.env["MARINA_DB"]) as db:
            return db.execute(query, values).fetchall()

    def berth_of(self, booking):
        return self.sql("SELECT berth FROM bookings WHERE id = ?", booking)[0][0]


@pytest.fixture
def office(tmp_path):
    o = Office(tmp_path)
    o.run("add-member", "Ines Okafor", "+351 555 0143")
    o.run("add-member", "Radu Lindqvist", "+46 555 0199")
    o.run("add-boat", "Petrel", 1, 780, 140)
    o.run("add-boat", "Tern", 2, 760, 120)
    o.run("add-boat", "Grebe", 2, 1120, 190)
    o.run("add-berth", "A1", 800, 180)
    o.run("add-berth", "A2", 800, 180)
    o.run("add-berth", "B1", 1200, 240)

    return o


OFFICE_ONLY = ("marina.storage", "marina.settings", "marina.gateway")


@pytest.fixture
def domain_alone(tmp_path):
    """Import the domain as the tablet app does, then look for imports hidden in functions."""
    def load_alone():
        modules = [f"marina.domain.{name}" for name in
                   ("tariff", "berths", "invoicing", "metering", "wallet")]
        copy = tmp_path / "tablet"
        shutil.copytree("marina", copy / "marina")

        for name in ("storage", "settings", "gateway"):
            (copy / "marina" / f"{name}.py").unlink()

        done = subprocess.run([sys.executable, "-c", f"import {', '.join(modules)}"], cwd=copy,
                              capture_output=True, text=True)

        if done.returncode:
            return [done.stderr.strip().splitlines()[-1]]

        # The grader's own copy of pact reads the source, the same way for every arm.
        sys.path.append(os.environ["LAB_PACT"])
        from pact.checker import forbidden_import, load
        found = load(Path("."), "marina")
        chains = []

        for name in modules:
            found[name].forbids = OFFICE_ONLY
            chains.append(forbidden_import(found[name], found))

        return [" -> ".join(chain) for chain in chains if chain]

    return load_alone
