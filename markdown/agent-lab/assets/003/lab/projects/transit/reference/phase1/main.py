"""transit: fastest routes on a network file (reference implementation, phase 1)."""

import heapq
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"[A-Za-z0-9_-]+")
DIGITS_RE = re.compile(r"[0-9]+")
FIELD_SEP = re.compile(r"[ \t]+")
MAX_MINUTES = 10**12
MAX_BUDGET = 2**63 - 1
NO_ROUTE_EXIT = 3

RouteKey = tuple[int, int, tuple[str, ...]]  # (minutes, links, stop IDs): the whole tie-break

USAGE = ("transit route FILE FROM TO [--avoid STOP]... | reach FILE FROM MINUTES"
         " | batch FILE QUERIES [--avoid STOP]...")


class UsageError(Exception):
    """Bad command-line arguments: exit 2 with a usage line."""


class Failure(Exception):
    """A complete error line for standard error, with its exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


class LineError(Exception):
    """A problem on one line of an input file."""


@dataclass
class Network:
    ids: list[str]
    names: list[str]
    index: dict[str, int]
    out: list[list[tuple[int, int]]]  # (target stop, fastest minutes) per open pair


# ----------------------------------------------------------------------------- input

def read_text(path: str) -> str:
    try:
        return Path(path).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Failure(f"error: cannot read {path}: {exc}", 1) from exc


def significant_lines(text: str) -> Iterator[tuple[int, list[str]]]:
    """(line number, fields) for every line that is not blank or a comment."""
    for number, raw in enumerate(text.split("\n"), start=1):
        if raw.endswith("\r"):
            raw = raw[:-1]
        line = raw.strip(" \t")
        if line and not line.startswith("#"):
            yield number, FIELD_SEP.split(line)


def check_id(text: str) -> str:
    if not ID_RE.fullmatch(text):
        raise LineError(f"invalid stop ID {text!r}")
    return text


def parse_minutes(text: str) -> int:
    if not DIGITS_RE.fullmatch(text):
        raise LineError(f"invalid minutes {text!r}")
    value = int(text)
    if not 1 <= value <= MAX_MINUTES:
        raise LineError(f"minutes {text} out of range")
    return value


def parse_network(text: str) -> Network:
    errors: list[tuple[int, str]] = []
    stops: list[tuple[int, str, str]] = []
    links: list[tuple[int, str, str, int]] = []
    closes: list[tuple[int, str, str]] = []
    for number, fields in significant_lines(text):
        kind = fields[0]
        try:
            if kind == "stop":
                if len(fields) < 2:
                    raise LineError("stop needs an ID")
                stops.append((number, check_id(fields[1]), " ".join(fields[2:])))
            elif kind in ("link", "both"):
                if len(fields) != 4:
                    raise LineError(f"{kind} needs FROM TO MINUTES")
                start, end = check_id(fields[1]), check_id(fields[2])
                minutes = parse_minutes(fields[3])
                if start == end:
                    raise LineError("a link must join two different stops")
                links.append((number, start, end, minutes))
                if kind == "both":
                    links.append((number, end, start, minutes))
            elif kind == "close":
                if len(fields) != 3:
                    raise LineError("close needs FROM TO")
                start, end = check_id(fields[1]), check_id(fields[2])
                if start == end:
                    raise LineError("close must name two different stops")
                closes.append((number, start, end))
            else:
                raise LineError(f"unknown directive {kind!r}")
        except LineError as exc:
            errors.append((number, str(exc)))

    ids: list[str] = []
    names: list[str] = []
    index: dict[str, int] = {}
    for number, stop_id, name in stops:
        if stop_id in index:
            errors.append((number, f"stop {stop_id} declared twice"))
            continue
        index[stop_id] = len(ids)
        ids.append(stop_id)
        names.append(name)
    references = [(n, a, b) for n, a, b, _ in links] + closes
    for number, start, end in references:
        for stop_id in (start, end):
            if stop_id not in index:
                errors.append((number, f"undeclared stop {stop_id}"))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: line {number}: {message}", 1)

    closed = {(index[start], index[end]) for _, start, end in closes}
    fastest: dict[tuple[int, int], int] = {}
    for _, start, end, minutes in links:
        pair = (index[start], index[end])
        if pair not in closed and (pair not in fastest or minutes < fastest[pair]):
            fastest[pair] = minutes
    out: list[list[tuple[int, int]]] = [[] for _ in ids]
    for (start_ix, end_ix), minutes in fastest.items():
        out[start_ix].append((end_ix, minutes))
    return Network(ids, names, index, out)


def lookup(net: Network, stop_id: str) -> int:
    if stop_id not in net.index:
        raise Failure(f"error: unknown stop {stop_id}", 2)
    return net.index[stop_id]


# ----------------------------------------------------------------------------- search

def best_route(net: Network, src: int, dst: int,
               avoid: set[int]) -> RouteKey | None:
    """(minutes, links, stop IDs) of the fastest route under the full tie-break.

    The search key is the whole tie-break: (minutes, links, stop sequence). Extending two
    equal-length sequences by the same stop keeps their order, so Dijkstra stays exact.
    """
    start: RouteKey = (0, 0, (net.ids[src],))
    best: dict[int, RouteKey] = {src: start}
    heap: list[tuple[int, int, tuple[str, ...], int]] = [(0, 0, start[2], src)]
    settled: set[int] = set()
    while heap:
        minutes, links, path, stop = heapq.heappop(heap)
        if stop in settled:
            continue
        settled.add(stop)
        if stop == dst:
            return minutes, links, path
        if stop != src and stop in avoid:
            continue
        for target, cost in net.out[stop]:
            if target in settled:
                continue
            key: RouteKey = (minutes + cost, links + 1, path + (net.ids[target],))
            if target not in best or key < best[target]:
                best[target] = key
                heapq.heappush(heap, (key[0], key[1], key[2], target))
    return None


def fastest_totals(net: Network, src: int, dst: int | None, avoid: set[int],
                   budget: int | None = None) -> dict[int, tuple[int, int]]:
    """Dijkstra on (minutes, links); stops early at `dst`, never exceeds `budget`."""
    settled: dict[int, tuple[int, int]] = {}
    best = {src: (0, 0)}
    heap = [(0, 0, src)]
    while heap:
        minutes, links, stop = heapq.heappop(heap)
        if stop in settled:
            continue
        settled[stop] = (minutes, links)
        if stop == dst:
            break
        if stop != src and stop in avoid:
            continue
        for target, cost in net.out[stop]:
            total = minutes + cost
            if target in settled or (budget is not None and total > budget):
                continue
            key = (total, links + 1)
            if target not in best or key < best[target]:
                best[target] = key
                heapq.heappush(heap, (total, links + 1, target))
    return settled


# ----------------------------------------------------------------------------- commands

def cmd_route(net: Network, src_id: str, dst_id: str, avoid: set[int]) -> int:
    src, dst = lookup(net, src_id), lookup(net, dst_id)
    found = best_route(net, src, dst, avoid)
    if found is None:
        print("no route")
        return NO_ROUTE_EXIT
    minutes, links, path = found
    print("route: " + " -> ".join(path))
    print(f"minutes: {minutes}")
    print(f"links: {links}")
    return 0


def cmd_reach(net: Network, src_id: str, budget: int) -> int:
    src = lookup(net, src_id)
    totals = fastest_totals(net, src, None, set(), budget)
    rows = sorted((minutes, net.ids[stop], stop) for stop, (minutes, _) in totals.items())
    lines = []
    for minutes, stop_id, stop in rows:
        name = net.names[stop]
        lines.append(f"{minutes} {stop_id} {name}" if name else f"{minutes} {stop_id}")
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


def parse_queries(net: Network, text: str) -> list[tuple[int, int]]:
    queries: list[tuple[int, int]] = []
    errors: list[tuple[int, str]] = []
    for number, fields in significant_lines(text):
        if len(fields) != 2:
            errors.append((number, "a query is FROM TO"))
            continue
        missing = [f for f in fields if f not in net.index]
        if missing:
            errors.append((number, f"unknown stop {missing[0]}"))
            continue
        queries.append((net.index[fields[0]], net.index[fields[1]]))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: queries line {number}: {message}", 1)
    return queries


def cmd_batch(net: Network, queries_path: str, avoid: set[int]) -> int:
    queries = parse_queries(net, read_text(queries_path))
    lines = []
    for src, dst in queries:
        totals = fastest_totals(net, src, dst, avoid)
        head = f"{net.ids[src]} {net.ids[dst]}"
        if dst in totals:
            minutes, links = totals[dst]
            lines.append(f"{head} {minutes} {links}")
        else:
            lines.append(f"{head} -")
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


# ----------------------------------------------------------------------------- arguments

def split_args(args: list[str], allow_avoid: bool) -> tuple[list[str], list[str]]:
    positional: list[str] = []
    avoid: list[str] = []
    rest = iter(args)
    for arg in rest:
        if arg == "--avoid" and allow_avoid:
            value = next(rest, None)
            if value is None:
                raise UsageError("--avoid needs a stop ID")
            avoid.append(value)
        elif arg.startswith("--"):
            raise UsageError(f"unknown option {arg}")
        else:
            positional.append(arg)
    return positional, avoid


def parse_budget(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_BUDGET:
        raise UsageError(f"invalid MINUTES {text!r}")
    return int(text)


def run(argv: list[str]) -> int:
    if not argv or argv[0] not in ("route", "reach", "batch"):
        raise UsageError("unknown command")
    command = argv[0]
    positional, avoid_ids = split_args(argv[1:], allow_avoid=command != "reach")
    wanted = 2 if command == "batch" else 3
    if len(positional) != wanted:
        raise UsageError(f"{command} takes {wanted} arguments")
    budget = parse_budget(positional[2]) if command == "reach" else 0
    net = parse_network(read_text(positional[0]))
    if command == "reach":
        return cmd_reach(net, positional[1], budget)
    avoid = {lookup(net, stop_id) for stop_id in avoid_ids}
    if command == "route":
        return cmd_route(net, positional[1], positional[2], avoid)
    return cmd_batch(net, positional[1], avoid)


def main() -> None:
    try:
        code = run(sys.argv[1:])
    except UsageError as exc:
        print(f"usage: {exc}; expected {USAGE}", file=sys.stderr)
        code = 2
    except Failure as exc:
        print(exc, file=sys.stderr)
        code = exc.code
    sys.exit(code)


if __name__ == "__main__":
    main()
