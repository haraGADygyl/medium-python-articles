"""transit: fastest routes on a network file (sample bad solution, phase 2)."""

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
WALK = 0  # label of a link without a line; line labels are 1.. in ASCII order of their names
START = -1  # "arrived by no link yet": the first link of a route never pays a transfer

# The whole tie-break as one comparable key: minutes, links, stop IDs, then link labels.
RouteKey = tuple[int, int, tuple[str, ...], tuple[int, ...]]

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
    lines: list[str]  # label number -> line name; lines[WALK] is unused
    out: list[list[tuple[int, int, int]]]  # (target stop, label, fastest minutes)
    transfer: int

    def penalty(self, arrived: int, label: int) -> int:
        return 0 if arrived in (START, label) else self.transfer


@dataclass
class LinkLine:
    number: int
    start: str
    end: str
    minutes: int
    line: str | None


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


def check_id(text: str, what: str = "stop ID") -> str:
    if not ID_RE.fullmatch(text):
        raise LineError(f"invalid {what} {text!r}")
    return text


def parse_minutes(text: str, lowest: int = 1) -> int:
    if not DIGITS_RE.fullmatch(text):
        raise LineError(f"invalid minutes {text!r}")
    value = int(text)
    if not lowest <= value <= MAX_MINUTES:
        raise LineError(f"minutes {text} out of range")
    return value


def parse_network(text: str) -> Network:
    errors: list[tuple[int, str]] = []
    stops: list[tuple[int, str, str]] = []
    links: list[LinkLine] = []
    closes: list[tuple[int, str, str]] = []
    transfer: int | None = None
    for number, fields in significant_lines(text):
        kind = fields[0]
        try:
            if kind == "stop":
                if len(fields) < 2:
                    raise LineError("stop needs an ID")
                stops.append((number, check_id(fields[1]), " ".join(fields[2:])))
            elif kind in ("link", "both"):
                if len(fields) not in (4, 5):
                    raise LineError(f"{kind} needs FROM TO MINUTES [LINE]")
                start, end = check_id(fields[1]), check_id(fields[2])
                minutes = parse_minutes(fields[3])
                line = check_id(fields[4], "line") if len(fields) == 5 else None
                if start == end:
                    raise LineError("a link must join two different stops")
                links.append(LinkLine(number, start, end, minutes, line))
                if kind == "both":
                    links.append(LinkLine(number, end, start, minutes, line))
            elif kind == "close":
                if len(fields) != 3:
                    raise LineError("close needs FROM TO")
                start, end = check_id(fields[1]), check_id(fields[2])
                if start == end:
                    raise LineError("close must name two different stops")
                closes.append((number, start, end))
            elif kind == "transfer":
                if len(fields) != 2:
                    raise LineError("transfer needs MINUTES")
                value = parse_minutes(fields[1], lowest=0)
                if transfer is not None:
                    raise LineError("transfer given twice")
                transfer = value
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
    references = [(link.number, link.start, link.end) for link in links] + closes
    for number, start, end in references:
        for stop_id in (start, end):
            if stop_id not in index:
                errors.append((number, f"undeclared stop {stop_id}"))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: line {number}: {message}", 1)

    line_names = ["", *sorted({link.line for link in links if link.line is not None})]
    label_of = {name: label for label, name in enumerate(line_names) if label != WALK}
    closed = {(index[start], index[end]) for _, start, end in closes}
    fastest: dict[tuple[int, int, int], int] = {}
    for link in links:
        pair = (index[link.start], index[link.end])
        if pair in closed:
            continue
        label = WALK if link.line is None else label_of[link.line]
        same = [k for k in fastest if k[:2] == pair]
        if not same:
            fastest[(*pair, label)] = link.minutes
        elif link.minutes < fastest[same[0]]:
            del fastest[same[0]]
            fastest[(*pair, label)] = link.minutes
    out: list[list[tuple[int, int, int]]] = [[] for _ in ids]
    for (start_ix, end_ix, label), minutes in fastest.items():
        out[start_ix].append((end_ix, label, minutes))
    return Network(ids, names, index, line_names, out, transfer or 0)


def lookup(net: Network, stop_id: str) -> int:
    if stop_id not in net.index:
        raise Failure(f"error: unknown stop {stop_id}", 2)
    return net.index[stop_id]


# ----------------------------------------------------------------------------- search
#
# The transfer penalty depends on the line a route arrives on, so every search runs over
# states (stop, label of the arriving link) instead of over stops alone.

def best_route(net: Network, src: int, dst: int, avoid: set[int]) -> RouteKey | None:
    """(minutes, links, stop IDs, labels) of the fastest route under the full tie-break.

    Extending two equal-length routes that end in the same state by the same link keeps
    their order, so Dijkstra over states with the whole tie-break as its key is exact.
    """
    start: RouteKey = (0, 0, (net.ids[src],), ())
    best: dict[tuple[int, int], RouteKey] = {(src, START): start}
    heap: list[tuple[int, int, tuple[str, ...], tuple[int, ...], int, int]] = [
        (0, 0, start[2], (), src, START)]
    settled: set[tuple[int, int]] = set()
    while heap:
        minutes, links, path, labels, stop, arrived = heapq.heappop(heap)
        if (stop, arrived) in settled:
            continue
        settled.add((stop, arrived))
        if stop == dst:
            return minutes, links, path, labels
        if stop != src and stop in avoid:
            continue
        for target, label, cost in net.out[stop]:
            state = (target, label)
            if state in settled:
                continue
            key: RouteKey = (minutes + cost + net.penalty(arrived, label), links + 1,
                             path + (net.ids[target],), labels + (label,))
            if state not in best or key < best[state]:
                best[state] = key
                heapq.heappush(heap, (key[0], key[1], key[2], key[3], target, label))
    return None


def fastest_totals(net: Network, src: int, dst: int | None, avoid: set[int],
                   budget: int | None = None) -> dict[int, tuple[int, int]]:
    """Fastest (minutes, links) per stop; stops early at `dst`, never exceeds `budget`."""
    width = len(net.lines) + 1  # state number = stop * width + (label + 1)
    reached: dict[int, tuple[int, int]] = {}
    settled: set[int] = set()
    best = {src * width: (0, 0)}
    heap = [(0, 0, src, START)]
    while heap:
        minutes, links, stop, arrived = heapq.heappop(heap)
        state = stop * width + arrived + 1
        if state in settled:
            continue
        settled.add(state)
        if stop not in reached:
            reached[stop] = (minutes, links)
            if stop == dst:
                break
        if stop != src and stop in avoid:
            continue
        for target, label, cost in net.out[stop]:
            total = minutes + cost + net.penalty(arrived, label)
            next_state = target * width + label + 1
            if next_state in settled or (budget is not None and total > budget):
                continue
            key = (total, links + 1)
            if next_state not in best or key < best[next_state]:
                best[next_state] = key
                heapq.heappush(heap, (total, links + 1, target, label))
    return reached


# ----------------------------------------------------------------------------- commands

def segments(net: Network, path: tuple[str, ...], labels: tuple[int, ...]) -> list[str]:
    """One line per maximal run of consecutive links with the same label."""
    rows: list[str] = []
    first = 0
    for last in range(1, len(labels) + 1):
        if last == len(labels) or labels[last] != labels[first]:
            stops = " -> ".join(path[first:last + 1])
            label = labels[first]
            rows.append(f"walk: {stops}" if label == WALK else f"ride {net.lines[label]}: {stops}")
            first = last
    return rows


def cmd_route(net: Network, src_id: str, dst_id: str, avoid: set[int]) -> int:
    src, dst = lookup(net, src_id), lookup(net, dst_id)
    found = best_route(net, src, dst, avoid)
    if found is None:
        print("no route")
        return NO_ROUTE_EXIT
    minutes, links, path, labels = found
    print("route: " + " -> ".join(path))
    print(f"minutes: {minutes}")
    print(f"links: {links}")
    if any(label != WALK for label in labels):
        rows = segments(net, path, labels)
        print(f"transfers: {len(rows) - 1}")
        print("\n".join(rows))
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
