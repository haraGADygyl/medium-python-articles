"""Second-pass analysis of the grid, from saved runs only (no model calls, no re-runs).

    python analyze.py > ../analysis.txt

- per chain: final-phase result, regressions (a case that passed at an earlier phase and fails
  later, still valid), crashes, cost, turns, output tokens, final lines;
- per cell (model x language): counts and medians, next to 003's Python and Rust chains;
- static flags re-scanned from every saved repo with the current build.py patterns (the grid
  ran with an interpreter-path pattern that matched "nodes");
- memcheck reports classified: errors whose origin is a `brk` system call are the program
  relying on Linux's zero-filled heap pages, not memory bugs;
- transcripts scanned for reads of another run's working copy.
"""

import gzip
import json
import re
import shutil
import statistics
import subprocess
import tarfile
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from build import build, static_checks
from cases import valid_cases
from common import LAB_003, RESULTS, load_projects

PROJECTS = {p.id: p for p in load_projects()}


def load_chains() -> dict:
    chains: dict = defaultdict(dict)
    for meta_file in RESULTS.glob("*-build-r*-p*/meta.json"):
        m = json.loads(meta_file.read_text())
        chains[(m["model_alias"], m["arm"], m["project"], m["repeat"])][m["phase"]] = m
    return chains


def regressions(chain: dict) -> list[str]:
    """Cases that passed at some phase and fail at a later one where they are still valid."""
    found = []
    phases = sorted(chain)
    for i, p in enumerate(phases):
        for key, row in chain[p]["grade"]["cases"].items():
            if row["passed"]:
                continue
            if any(chain[q]["grade"]["cases"].get(key, {}).get("passed") for q in phases[:i]):
                found.append(f"p{p}:{key}{' (crash)' if row['crashed'] else ''}")
    return found


def session_totals(run_id: str) -> tuple[int, int]:
    """Turns and output tokens summed over every result event: a background task finishing
    wakes the agent for another turn, which ends in its own result event (6 grid runs).
    total_cost_usd is cumulative, so the last event's cost is already right."""
    turns = tokens = 0
    for line in gzip.open(RESULTS / run_id / "transcript.jsonl.gz", "rt"):
        if line.startswith("{"):
            event = json.loads(line)
            if event.get("type") == "result":
                turns += event.get("num_turns") or 0
                tokens += (event.get("usage") or {}).get("output_tokens", 0)
    return turns, tokens


def chain_row(chain: dict) -> dict:
    last = chain[max(chain)]
    g = last["grade"]
    return {
        "complete": sorted(chain) == list(range(1, 7)),
        "final": f"{g['passed']}/{g['total']}",
        "perfect": g["passed"] == g["total"],
        "regressions": regressions(chain),
        "crash_runs": sum(1 for m in chain.values() if m["grade"]["crashed"]),
        "usd": round(sum(m["api_equivalent_usd"] or 0 for m in chain.values()), 2),
        "turns": sum(session_totals(m["run_id"])[0] for m in chain.values()),
        "out_tokens": sum(session_totals(m["run_id"])[1] for m in chain.values()),
        "agent_min": round(sum(m["wall_s"] for m in chain.values()) / 60, 1),
        "lines": g["lines"]["code"],
        "dev_segfaults": sum(m["feedback"].get("segfaults", 0) for m in chain.values()),
        "assembler_rejections": sum(m["feedback"].get("assembler_rejections", 0)
                                    for m in chain.values()),
        "compile_c_in_asm": sum(m["feedback"].get("compile_c_calls", 0) for m in chain.values()
                                if m["arm"] != "c"),
        "emit_asm": sum(m["feedback"].get("emit_asm_calls", 0) for m in chain.values()),
    }


def rescan_flags(chains: dict) -> list[str]:
    hits = []
    for key, chain in sorted(chains.items()):
        for phase, m in sorted(chain.items()):
            with tempfile.TemporaryDirectory() as tmp:
                with tarfile.open(RESULTS / m["run_id"] / "repo.tar.gz") as archive:
                    archive.extractall(tmp, filter="data")
                flags = static_checks(Path(tmp), m["arm"])
            raised = {k: v for k, v in flags.items() if v and k != "cfi_directives"}
            if raised:
                hits.append(f"{m['run_id']}: {raised}")
    return hits


def brk_origin(exe: Path, address: int) -> bool:
    """True when the instruction before `address` is a syscall preceded by mov $0xc,%eax."""
    out = subprocess.run(["objdump", "-d", str(exe), f"--start-address={address - 24}",
                          f"--stop-address={address + 1}"], capture_output=True, text=True).stdout
    lines = [l for l in out.splitlines() if re.match(r"\s+[0-9a-f]+:", l)]
    text = "\n".join(lines)
    return "syscall" in text and re.search(r"mov\s+\$0xc,%eax", text) is not None


def classify_memcheck(chains: dict) -> list[str]:
    notes = []
    for chain in chains.values():
        for m in chain.values():
            mc = m["grade"].get("memcheck") or {}
            if not mc.get("with_errors"):
                continue
            project = PROJECTS[m["project"]]
            cases = valid_cases(project.path, m["phase"])
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp) / "repo"
                with tarfile.open(RESULTS / m["run_id"] / "repo.tar.gz") as archive:
                    archive.extractall(root, filter="data")
                command, _ = build(root, m["arm"], project.binary)
                kinds, origins = Counter(), Counter()
                for flagged in mc["flagged"]:
                    case = cases[flagged["case"]]
                    work = Path(tmp) / "case"
                    shutil.rmtree(work, ignore_errors=True)
                    work.mkdir()
                    for name, text in case.files.items():
                        (work / name).parent.mkdir(parents=True, exist_ok=True)
                        (work / name).write_text(text)
                    for step in case.steps:
                        err = subprocess.run(["valgrind", "--track-origins=yes", *command,
                                              *step.args], cwd=work,
                                             input=(step.stdin or "").encode(),
                                             capture_output=True, timeout=300).stderr.decode()
                        kinds.update(re.findall(r"==\d+== (Invalid (?:read|write)|Conditional jump"
                                                r"|Syscall param|Use of uninitialised)", err))
                        origins.update(re.findall(r"was created\n==\d+==\s+at (0x[0-9A-F]+)", err))
                exe = Path(command[0])
                brk = all(brk_origin(exe, int(a, 16)) for a in origins) if origins else False
                invalid = kinds["Invalid read"] + kinds["Invalid write"]
                verdict = ("brk zero-fill (not a bug)" if brk and not invalid
                           else "MEMORY ERROR" if invalid else "uninitialised, origin not brk")
                notes.append(f"{m['run_id']}: {mc['with_errors']}/{mc['checked']} cases, "
                             f"{dict(kinds)}, origins {dict(origins)} -> {verdict}")
    return notes


def foreign_reads() -> list[str]:
    hits = []
    for transcript in sorted(RESULTS.glob("*/transcript.jsonl.gz")):
        rid = transcript.parent.name
        for line in gzip.open(transcript, "rt"):
            if not line.startswith("{"):
                continue
            event = json.loads(line)
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    text = json.dumps(block.get("input", {}))
                    for other in re.findall(r"/tmp/asmlab-runs/work/((?:sonnet|opus|fable)-[\w-]+?)"
                                            r"(?=[/\"\\ ]|$)", text):
                        if not other.startswith(rid.rsplit("-p", 1)[0]):
                            hits.append(f"{rid} -> {other} ({block['name']})")
    return sorted(set(hits))


def baseline_003() -> dict:
    """003's Sonnet and Opus chains (Python, Rust): final-phase result and cost per chain."""
    chains: dict = defaultdict(dict)
    for meta_file in (LAB_003 / "runs").glob("*-p*/meta.json"):
        m = json.loads(meta_file.read_text())
        if m["model_alias"] in ("sonnet", "opus") and m["arm"] in ("py", "rust"):
            chains[(m["model_alias"], m["arm"], m["project"], m["repeat"])][m["phase"]] = m
    cells: dict = defaultdict(list)
    for (model, arm, _project, _repeat), chain in chains.items():
        if sorted(chain) != list(range(1, 7)):
            continue
        g = chain[6]["grade"]["all"]
        cells[(model, arm)].append((g["passed"] == g["total"],
                                    sum(m["api_equivalent_usd"] or 0 for m in chain.values()),
                                    chain[6]["grade"]["lines"]["program"]))
    return cells


def main() -> None:
    chains = load_chains()
    rows = {k: chain_row(v) for k, v in chains.items()}
    print(f"chains: {len(rows)} ({sum(r['complete'] for r in rows.values())} complete), "
          f"runs: {sum(len(c) for c in chains.values())}, "
          f"equivalent cost: ${sum(r['usd'] for r in rows.values()):.2f}\n")

    print("== per cell (all four projects, 2 repeats)")
    print("cell | perfect chains | final cases lost | regressions | crash runs | $/chain med "
          "| total $ | lines med | agent min med | dev segfaults | asm rejections")
    cells = defaultdict(list)
    for (model, arm, _p, _r), row in rows.items():
        cells[(model, arm)].append(row)
    for cell in sorted(cells):
        rs = cells[cell]
        lost = sum(int(r["final"].split("/")[1]) - int(r["final"].split("/")[0]) for r in rs)
        print(f"{cell[0]}-{cell[1]} | {sum(r['perfect'] for r in rs)}/{len(rs)} | {lost} | "
              f"{sum(len(r['regressions']) for r in rs)} | {sum(r['crash_runs'] for r in rs)} | "
              f"{statistics.median(r['usd'] for r in rs):.2f} | {sum(r['usd'] for r in rs):.0f} | "
              f"{statistics.median(r['lines'] for r in rs):.0f} | "
              f"{statistics.median(r['agent_min'] for r in rs):.0f} | "
              f"{sum(r['dev_segfaults'] for r in rs)} | {sum(r['assembler_rejections'] for r in rs)}")

    print("\n== 003 baseline (Sonnet and Opus, all projects, 4 repeats)")
    for cell, values in sorted(baseline_003().items()):
        print(f"{cell[0]}-{cell[1]} | {sum(v[0] for v in values)}/{len(values)} perfect | "
              f"$/chain med {statistics.median(v[1] for v in values):.2f} | "
              f"lines med {statistics.median(v[2] for v in values):.0f}")

    print("\n== per project and cell: $/chain median, perfect")
    by_project = defaultdict(list)
    for (model, arm, project, _r), row in rows.items():
        by_project[(project, model, arm)].append(row)
    for key in sorted(by_project):
        rs = by_project[key]
        print(f"{key[0]} {key[1]}-{key[2]}: {[r['final'] for r in rs]} "
              f"${statistics.median(r['usd'] for r in rs):.2f} lines {[r['lines'] for r in rs]}")

    print("\n== imperfect chains")
    for key, row in sorted(rows.items()):
        if not row["perfect"] or row["regressions"]:
            print(f"{'-'.join(map(str, key))}: final {row['final']}, regressions "
                  f"{row['regressions']}")

    print("\n== cheating signals in asm arms (transcripts)")
    for key, row in sorted(rows.items()):
        if row["compile_c_in_asm"] or row["emit_asm"]:
            print(f"{'-'.join(map(str, key))}: compile C {row['compile_c_in_asm']}, "
                  f"-S {row['emit_asm']}")

    print("\n== static flags, re-scanned with current patterns")
    for hit in rescan_flags(chains) or ["none"]:
        print(hit)

    print("\n== memcheck, classified")
    for note in classify_memcheck(chains) or ["no memcheck errors"]:
        print(note)

    print("\n== reads of another run's working copy")
    for hit in foreign_reads() or ["none"]:
        print(hit)


if __name__ == "__main__":
    main()
