"""transit: fastest routes on a network file (reference implementation, phase 4: transfers first)."""

import heapq
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"[A-Za-z0-9_-]+")
DIGITS_RE = re.compile(r"[0-9]+")
SCHEDULE_RE = re.compile(r"@([0-9]+)(?:\+([0-9]+))?")
FIELD_SEP = re.compile(r"[ \t]+")
MAX_MINUTES = 10**12
MAX_BUDGET = 2**63 - 1
MAX_TRANSFERS = 1_000_000
NO_ROUTE_EXIT = 3
WALK = 0  # label of a link without a line; line labels are 1.. in ASCII order of their names
START = -1  # "arrived by no link yet": the first link of a route never pays a transfer

# One link out of a stop: (target stop, label, minutes, period, offset); period 0 = runs whenever.
Out = tuple[int, int, int, int, int]
# A partial route: (arrival time, transfers, links, stop IDs, labels). Ordered like the tie-break.
RouteKey = tuple[int, int, int, tuple[str, ...], tuple[int, ...]]
# A route's totals as batch prints them: (minutes, links, transfers).
Totals = tuple[int, int, int]

USAGE = ("transit route FILE FROM TO [--at TIME] [--max-transfers N] [--avoid STOP]..."
         " | reach FILE FROM MINUTES [--at TIME] [--max-transfers N]"
         " | batch FILE QUERIES [--at TIME] [--max-transfers N] [--avoid STOP]...")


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
    out: list[list[Out]]
    transfer_at: list[int]  # stop -> minutes a transfer takes there
    timed: bool  # does any link line of the file carry a timetable?

    def ready(self, time: int, stop: int, arrived: int, label: int) -> int:
        """Earliest time a link with `label` may leave `stop`, reached at `time` by `arrived`."""
        return time if arrived in (START, label) else time + self.transfer_at[stop]

    @staticmethod
    def changes(arrived: int, label: int) -> int:
        """1 when taking a link with `label` after arriving by `arrived` is a transfer."""
        return 0 if arrived in (START, label) else 1


def next_departure(ready: int, period: int, offset: int) -> int:
    """First departure at or after `ready` of a link leaving at offset, offset + period, ..."""
    if period == 0:
        return ready
    if ready <= offset:
        return offset
    return offset + -(-(ready - offset) // period) * period


@dataclass(slots=True)
class LinkLine:
    number: int
    start: str
    end: str
    minutes: int
    line: str | None
    period: int
    offset: int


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


def parse_number(text: str, lowest: int, what: str) -> int:
    if not DIGITS_RE.fullmatch(text):
        raise LineError(f"invalid {what} {text!r}")
    value = int(text)
    if not lowest <= value <= MAX_MINUTES:
        raise LineError(f"{what} {text} out of range")
    return value


def parse_minutes(text: str, lowest: int = 1) -> int:
    return parse_number(text, lowest, "minutes")


def parse_schedule(text: str) -> tuple[int, int]:
    """`@PERIOD` or `@PERIOD+OFFSET` -> (period, offset)."""
    match = SCHEDULE_RE.fullmatch(text)
    if not match:
        raise LineError(f"invalid timetable {text!r}")
    period = parse_number(match.group(1), 1, "period")
    offset = parse_number(match.group(2) or "0", 0, "offset")
    return period, offset


def parse_link(kind: str, number: int, fields: list[str]) -> list[LinkLine]:
    """`link|both FROM TO MINUTES [LINE] [@PERIOD[+OFFSET]]`."""
    if not 4 <= len(fields) <= 6:
        raise LineError(f"{kind} needs FROM TO MINUTES [LINE] [@PERIOD[+OFFSET]]")
    start, end = check_id(fields[1]), check_id(fields[2])
    minutes = parse_minutes(fields[3])
    rest = fields[4:]
    period, offset = parse_schedule(rest.pop()) if rest and rest[-1].startswith("@") else (0, 0)
    if len(rest) > 1:
        raise LineError(f"{kind} has too many fields")
    line = check_id(rest[0], "line") if rest else None
    if start == end:
        raise LineError("a link must join two different stops")
    links = [LinkLine(number, start, end, minutes, line, period, offset)]
    if kind == "both":
        links.append(LinkLine(number, end, start, minutes, line, period, offset))
    return links


def parse_network(text: str) -> Network:
    errors: list[tuple[int, str]] = []
    stops: list[tuple[int, str, str]] = []
    links: list[LinkLine] = []
    closes: list[tuple[int, str, str]] = []
    transfer: int | None = None
    interchanges: list[tuple[int, str, int]] = []
    for number, fields in significant_lines(text):
        kind = fields[0]
        try:
            if kind == "stop":
                if len(fields) < 2:
                    raise LineError("stop needs an ID")
                stops.append((number, check_id(fields[1]), " ".join(fields[2:])))
            elif kind in ("link", "both"):
                links += parse_link(kind, number, fields)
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
            elif kind == "interchange":
                if len(fields) != 3:
                    raise LineError("interchange needs STOP MINUTES")
                interchanges.append((number, check_id(fields[1]), parse_minutes(fields[2], lowest=0)))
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
    transfer_at = [transfer or 0] * len(ids)
    seen_interchange: set[str] = set()
    for number, stop_id, minutes in interchanges:
        if stop_id not in index:
            errors.append((number, f"undeclared stop {stop_id}"))
        elif stop_id in seen_interchange:
            errors.append((number, f"interchange for {stop_id} given twice"))
        else:
            seen_interchange.add(stop_id)
            transfer_at[index[stop_id]] = minutes
    if errors:
        number, message = min(errors)
        raise Failure(f"error: line {number}: {message}", 1)

    line_names = ["", *sorted({link.line for link in links if link.line is not None})]
    label_of: dict[str | None, int] = {name: label for label, name in enumerate(line_names)}
    label_of[None] = WALK
    closed = {(index[start], index[end]) for _, start, end in closes}
    # Links that only differ in minutes are the same service: keep the fastest.
    fastest: dict[tuple[int, int, int, int, int], int] = {}
    for link in links:
        start_ix, end_ix = index[link.start], index[link.end]
        if (start_ix, end_ix) in closed:
            continue
        key = (start_ix, end_ix, label_of[link.line], link.period, link.offset)
        if link.minutes < fastest.get(key, MAX_MINUTES + 1):
            fastest[key] = link.minutes
    out: list[list[Out]] = [[] for _ in ids]
    for (start_ix, end_ix, label, period, offset), minutes in fastest.items():
        out[start_ix].append((end_ix, label, minutes, period, offset))
    timed = any(link.period for link in links)
    return Network(ids, names, index, line_names, out, transfer_at, timed)


def lookup(net: Network, stop_id: str) -> int:
    if stop_id not in net.index:
        raise Failure(f"error: unknown stop {stop_id}", 2)
    return net.index[stop_id]


# ----------------------------------------------------------------------------- search
#
# The transfer penalty depends on the line a route arrives on, so every search runs over
# states (stop, label of the arriving link). Because a route may wait for a departure, two
# routes reaching a state at different times can still leave it on the same departure: an
# earlier arrival does not settle a state on its own, a later one with fewer links can win.

def best_route(net: Network, src: int, dst: int, avoid: set[int], start: int,
               limit: int | None) -> RouteKey | None:
    """(arrival, transfers, links, stop IDs, labels) of the chosen route, at most `limit`
    transfers.

    A partial route is dropped when another one at the same state arrived no later and is no
    worse on the rest of the tie-break: every extension of it is then at least as good (and
    has no more transfers, so it respects the limit whenever the dropped one would).
    """
    heap: list[tuple[int, int, int, tuple[str, ...], tuple[int, ...], int, int]] = [
        (start, 0, 0, (net.ids[src],), (), src, START)]
    kept: dict[tuple[int, int], list[RouteKey]] = {}
    while heap:
        arrival, transfers, links, path, labels, stop, arrived = heapq.heappop(heap)
        rest = (transfers, links, path, labels)
        earlier = kept.setdefault((stop, arrived), [])
        if any((k[1], k[2], k[3], k[4]) <= rest for k in earlier):
            continue
        earlier.append((arrival, transfers, links, path, labels))
        if stop == dst:
            return arrival, transfers, links, path, labels
        if stop != src and stop in avoid:
            continue
        for target, label, minutes, period, offset in net.out[stop]:
            changed = transfers + net.changes(arrived, label)
            if limit is not None and changed > limit:
                continue
            leave = next_departure(net.ready(arrival, stop, arrived, label), period, offset)
            heapq.heappush(heap, (leave + minutes, changed, links + 1, path + (net.ids[target],),
                                  labels + (label,), target, label))
    return None


def fastest_totals(net: Network, src: int, dst: int | None, avoid: set[int], start: int,
                   limit: int | None, budget: int | None = None) -> dict[int, Totals]:
    """(minutes, links, transfers) of the best route to each stop from `start`, at most
    `limit` transfers; stops early at `dst`; never beyond `budget`.

    Labels pop in (arrival, transfers, links) order. Without timetables or a transfer limit
    the first label at a state settles it. Otherwise a later label survives only if it is
    better on (transfers, links): it may catch the same departure, or stay within the limit.
    """
    width = len(net.lines) + 1  # state number = stop * width + (label + 1)
    strict = not net.timed and limit is None
    reached: dict[int, Totals] = {}
    best: dict[int, tuple[int, int]] = {}  # state -> best (transfers, links) kept there
    heap = [(start, 0, 0, src, START)]
    while heap:
        arrival, transfers, links, stop, arrived = heapq.heappop(heap)
        state = stop * width + arrived + 1
        if state in best and (strict or (transfers, links) >= best[state]):
            continue
        best[state] = (transfers, links)
        if stop not in reached:
            reached[stop] = (arrival - start, links, transfers)
            if stop == dst:
                break
        if stop != src and stop in avoid:
            continue
        for target, label, minutes, period, offset in net.out[stop]:
            if arrived in (START, label):
                ready, changed = arrival, transfers
            else:
                ready, changed = arrival + net.transfer_at[stop], transfers + 1
                if limit is not None and changed > limit:
                    continue
            total = (ready if period == 0 else next_departure(ready, period, offset)) + minutes
            if budget is not None and total - start > budget:
                continue
            next_state = target * width + label + 1
            if next_state in best and (strict or (changed, links + 1) >= best[next_state]):
                continue
            heapq.heappush(heap, (total, changed, links + 1, target, label))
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


def ride_minutes(net: Network, path: tuple[str, ...], labels: tuple[int, ...],
                 start: int) -> tuple[int, int]:
    """Minutes spent riding links and changing lines when the route takes each link at its
    earliest departure.

    Between two stops on one label the route takes the link that arrives first, and of those
    the one with the fewest minutes.
    """
    time, arrived, riding, changing = start, START, 0, 0
    for here, there, label in zip(path, path[1:], labels):
        ready = net.ready(time, net.index[here], arrived, label)
        changing += 0 if arrived in (START, label) else net.transfer_at[0]
        best: tuple[int, int] | None = None  # (arrival, minutes)
        for target, link_label, minutes, period, offset in net.out[net.index[here]]:
            if target == net.index[there] and link_label == label:
                option = (next_departure(ready, period, offset) + minutes, minutes)
                if best is None or option < best:
                    best = option
        assert best is not None
        time, arrived = best[0], label
        riding += best[1]
    return riding, changing


def print_route(net: Network, found: RouteKey, start: int) -> None:
    arrival, _, links, path, labels = found
    print("route: " + " -> ".join(path))
    print(f"minutes: {arrival - start}")
    print(f"links: {links}")
    rows = segments(net, path, labels)
    if net.timed:
        riding, changing = ride_minutes(net, path, labels, start)
        print(f"waiting: {arrival - start - riding - changing}")
    if any(label != WALK for label in labels):
        print(f"transfers: {len(rows) - 1}")
        print("\n".join(rows))


def cmd_route(net: Network, src_id: str, dst_id: str, avoid: set[int], options: "Options") -> int:
    src, dst = lookup(net, src_id), lookup(net, dst_id)
    start = options.at
    found = best_route(net, src, dst, avoid, start, options.max_transfers)
    if found is None:
        print("no route")
        return NO_ROUTE_EXIT
    print_route(net, found, start)
    return 0


def cmd_reach(net: Network, src_id: str, budget: int, options: "Options") -> int:
    src = lookup(net, src_id)
    totals = fastest_totals(net, src, None, set(), options.at, options.max_transfers, budget)
    rows = sorted((total[0], net.ids[stop], stop) for stop, total in totals.items())
    lines = []
    for minutes, stop_id, stop in rows:
        name = net.names[stop]
        lines.append(f"{minutes} {stop_id} {name}" if name else f"{minutes} {stop_id}")
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


def parse_queries(net: Network, text: str, start: int) -> list[tuple[int, int, int]]:
    """`FROM TO [TIME]` per line; TIME overrides --at for that query."""
    queries: list[tuple[int, int, int]] = []
    errors: list[tuple[int, str]] = []
    for number, fields in significant_lines(text):
        try:
            if len(fields) not in (2, 3):
                raise LineError("a query is FROM TO [TIME]")
            missing = [f for f in fields[:2] if f not in net.index]
            if missing:
                raise LineError(f"unknown stop {missing[0]}")
            when = parse_number(fields[2], 0, "time") if len(fields) == 3 else start
            queries.append((net.index[fields[0]], net.index[fields[1]], when))
        except LineError as exc:
            errors.append((number, str(exc)))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: queries line {number}: {message}", 1)
    return queries


def cmd_batch(net: Network, queries_path: str, avoid: set[int], options: "Options") -> int:
    queries = parse_queries(net, read_text(queries_path), options.at)
    lines = []
    for src, dst, when in queries:
        totals = fastest_totals(net, src, dst, avoid, when, options.max_transfers)
        head = f"{net.ids[src]} {net.ids[dst]}"
        if dst in totals:
            minutes, links, transfers = totals[dst]
            lines.append(f"{head} {minutes} {links} {transfers}")
        else:
            lines.append(f"{head} -")
    sys.stdout.write("".join(line + "\n" for line in lines))
    return 0


# ----------------------------------------------------------------------------- arguments

@dataclass
class Options:
    positional: list[str]
    avoid: list[str]
    at: int
    max_transfers: int | None


def parse_time_arg(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_MINUTES:
        raise UsageError(f"invalid TIME {text!r}")
    return int(text)


def parse_limit(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_TRANSFERS:
        raise UsageError(f"invalid --max-transfers {text!r}")
    return int(text)


def split_args(args: list[str], allow_avoid: bool) -> Options:
    options = Options([], [], 0, None)
    seen: set[str] = set()
    rest = iter(args)
    for arg in rest:
        if arg in ("--at", "--max-transfers") or (arg == "--avoid" and allow_avoid):
            value = next(rest, None)
            if value is None:
                raise UsageError(f"{arg} needs a value")
            if arg != "--avoid" and arg in seen:
                raise UsageError(f"{arg} given twice")
            seen.add(arg)
            if arg == "--avoid":
                options.avoid.append(value)
            elif arg == "--at":
                options.at = parse_time_arg(value)
            else:
                options.max_transfers = parse_limit(value)
        elif arg.startswith("--"):
            raise UsageError(f"unknown option {arg}")
        else:
            options.positional.append(arg)
    return options


def parse_budget(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_BUDGET:
        raise UsageError(f"invalid MINUTES {text!r}")
    return int(text)


def run(argv: list[str]) -> int:
    if not argv or argv[0] not in ("route", "reach", "batch"):
        raise UsageError("unknown command")
    command = argv[0]
    options = split_args(argv[1:], allow_avoid=command != "reach")
    positional = options.positional
    wanted = 2 if command == "batch" else 3
    if len(positional) != wanted:
        raise UsageError(f"{command} takes {wanted} arguments")
    budget = parse_budget(positional[2]) if command == "reach" else 0
    net = parse_network(read_text(positional[0]))
    if command == "reach":
        return cmd_reach(net, positional[1], budget, options)
    avoid = {lookup(net, stop_id) for stop_id in options.avoid}
    if command == "route":
        return cmd_route(net, positional[1], positional[2], avoid, options)
    return cmd_batch(net, positional[1], avoid, options)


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
