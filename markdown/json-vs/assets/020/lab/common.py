"""Shared helpers: the series' records, and the non-Python encoders.

Every external encoder takes JSON Lines on stdin and writes one line per input
line, so a Python list of texts goes in and a list of texts of the same length
comes out.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "payload"))
from make_payload import build  # noqa: E402,F401  (re-exported for the lab)


def string_id(record: dict) -> dict:
    """The record with observation_id as a string, which JCS requires past 2**53."""
    return {**record, "observation_id": str(record["observation_id"])}


def compact(value) -> str:
    """The series' wire encoding."""
    return json.dumps(value, separators=(",", ":"))


def python_sorted(value) -> str:
    """What most Python code means by 'canonical JSON'."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(text: str | bytes) -> str:
    """SHA-256 hex digest of the UTF-8 bytes."""
    data = text.encode() if isinstance(text, str) else text

    return hashlib.sha256(data).hexdigest()


def run_lines(command: list[str], lines: list[str]) -> list[str]:
    """Pipe JSON Lines through a command and return its output lines."""
    result = subprocess.run(command, input="\n".join(lines) + "\n", cwd=HERE,
                            capture_output=True, check=True, text=True)
    output = result.stdout.removesuffix("\n").split("\n")

    if len(output) != len(lines):
        raise RuntimeError(f"{command[0]}: {len(lines)} in, {len(output)} out")

    return output


def node(mode: str, lines: list[str]) -> list[str]:
    """encode.mjs: 'stringify' or 'canonicalize'."""
    return run_lines(["node", "encode.mjs", mode], lines)


def php(lines: list[str]) -> list[str]:
    """encode.php: recursive ksort, then json_encode with its defaults."""
    return run_lines(["php", "encode.php"], lines)


def jq(lines: list[str]) -> list[str]:
    """jq with sorted keys and compact output."""
    return run_lines(["jq", "-cS", "."], lines)


def postgres(lines: list[str]) -> list[str]:
    """Each line through jsonb and back to text, in the lab's container."""
    sql = ("\\set QUIET on\n"
           "CREATE TEMP TABLE raw (n int GENERATED ALWAYS AS IDENTITY, line text);\n"
           "COPY raw (line) FROM STDIN WITH (FORMAT csv, DELIMITER E'\\x01', QUOTE E'\\x02');\n")
    query = "SELECT line::jsonb::text FROM raw ORDER BY n;"
    script = sql + "\n".join(lines) + "\n\\.\n" + query + "\n"
    result = subprocess.run(
        ["docker", "exec", "-i", "jcs-lab-pg", "psql", "-U", "postgres", "-qAt",
         "-v", "ON_ERROR_STOP=1", "-f", "-"],
        input=script, capture_output=True, check=True, text=True)
    output = result.stdout.removesuffix("\n").split("\n")

    if len(output) != len(lines):
        raise RuntimeError(f"postgres: {len(lines)} in, {len(output)} out")

    return output
