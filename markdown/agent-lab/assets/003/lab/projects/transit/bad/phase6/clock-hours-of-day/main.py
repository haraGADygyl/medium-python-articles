"""transit: fastest routes on a network file (reference implementation, phase 6: closures in time)."""

import heapq
import re
from bisect import bisect_right
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ID_RE = re.compile(r"[A-Za-z0-9_-]+")
DIGITS_RE = re.compile(r"[0-9]+")
SCHEDULE_RE = re.compile(r"@([0-9]+)(?:\+([0-9:]+))?")
CLOCK_RE = re.compile(r"([0-9]+):([0-5][0-9])")
FIELD_SEP = re.compile(r"[ \t]+")
MAX_MINUTES = 10**12
MAX_BUDGET = 2**63 - 1
MAX_TRANSFERS = 1_000_000
MAX_ALTERNATIVES = 100
NO_ROUTE_EXIT = 3
WALK = 0  # label of a link without a line; line labels are 1.. in ASCII order of their names
START = -1  # "arrived by no link yet": the first link of a route never pays a transfer

# One link out of a stop: (target stop, label, minutes, period, offset, windows), where
# period 0 = runs whenever and windows is an index into Network.windows, or -1 for none.
Out = tuple[int, int, int, int, int, int]
NO_WINDOWS = -1
Window = tuple[int, int]  # no departures at times t with start <= t < end
# A partial route: (arrival time, transfers, links, stop IDs, labels). Ordered like the tie-break.
RouteKey = tuple[int, int, int, tuple[str, ...], tuple[int, ...]]
# A route's totals as batch prints them: (minutes, links, transfers).
Totals = tuple[int, int, int]

USAGE = ("transit route FILE FROM TO [--at TIME] [--max-transfers N] [--avoid STOP]..."
         " [--via STOP]... [--alternatives K]"
         " | reach FILE FROM MINUTES [--at TIME] [--max-transfers N]"
         " | batch FILE QUERIES [--at TIME] [--max-transfers N] [--avoid STOP]... [--via STOP]...")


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
    timed: bool  # can a route ever wait: any timetable, timed close or suspend in the file?
    windows: list[list[Window]]  # sorted, disjoint closure windows shared by links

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


def link_departure(net: Network, link: Out, ready: int) -> int:
    """First time at or after `ready` that `link` departs outside its closure windows."""
    _, _, _, period, offset, windows_id = link
    leave = next_departure(ready, period, offset)
    if windows_id == NO_WINDOWS:
        return leave
    windows = net.windows[windows_id]
    while True:
        at = bisect_right(windows, (leave, MAX_BUDGET)) - 1  # last window starting <= leave
        if at < 0 or leave >= windows[at][1]:
            return leave
        leave = next_departure(windows[at][1], period, offset)


def merge_windows(windows: list[Window]) -> list[Window]:
    """Sorted, disjoint windows covering the same times."""
    merged: list[Window] = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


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


def parse_time(text: str, what: str = "time") -> int:
    """A TIME: minutes (digits) or a clock time H:MM, from 0 to 10^12."""
    clock = CLOCK_RE.fullmatch(text)
    if clock:
        if int(clock.group(1)) > 23:
            raise LineError(f"invalid {what} {text!r}")
        value = int(clock.group(1)) * 60 + int(clock.group(2))
        if value > MAX_MINUTES:
            raise LineError(f"{what} {text} out of range")
        return value
    return parse_number(text, 0, what)


def parse_window(fields: list[str]) -> Window:
    """`from T1 to T2` -> (T1, T2), with T1 < T2."""
    if fields[0] != "from" or fields[2] != "to":
        raise LineError("a closure window is written: from TIME to TIME")
    start, end = parse_time(fields[1]), parse_time(fields[3])
    if start >= end:
        raise LineError("a closure window must end after it starts")
    return start, end


def parse_schedule(text: str) -> tuple[int, int]:
    """`@PERIOD` or `@PERIOD+OFFSET` -> (period, offset)."""
    match = SCHEDULE_RE.fullmatch(text)
    if not match:
        raise LineError(f"invalid timetable {text!r}")
    period = parse_number(match.group(1), 1, "period")
    offset = parse_time(match.group(2) or "0", "offset")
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
    timed_closes: list[tuple[int, str, str, Window]] = []
    suspends: list[tuple[int, str, Window]] = []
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
                if len(fields) not in (3, 7):
                    raise LineError("close needs FROM TO [from TIME to TIME]")
                start, end = check_id(fields[1]), check_id(fields[2])
                window = parse_window(fields[3:]) if len(fields) == 7 else None
                if start == end:
                    raise LineError("close must name two different stops")
                if window is None:
                    closes.append((number, start, end))
                else:
                    timed_closes.append((number, start, end, window))
            elif kind == "suspend":
                if len(fields) != 6:
                    raise LineError("suspend needs LINE from TIME to TIME")
                suspends.append((number, check_id(fields[1], "line"), parse_window(fields[2:])))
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
    references += [(number, start, end) for number, start, end, _ in timed_closes]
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
    used_lines = {link.line for link in links if link.line is not None}
    for number, line, _ in suspends:
        if line not in used_lines:
            errors.append((number, f"no link runs on line {line}"))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: line {number}: {message}", 1)

    line_names = ["", *sorted(used_lines)]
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
    # Closure windows: a link may not depart during its pair's windows or its line's windows.
    pair_windows: dict[tuple[int, int], list[Window]] = {}
    for _, start, end, window in timed_closes:
        pair_windows.setdefault((index[start], index[end]), []).append(window)
    line_windows: dict[int, list[Window]] = {}
    for _, line, window in suspends:
        line_windows.setdefault(label_of[line], []).append(window)
    windows: list[list[Window]] = []
    windows_of: dict[tuple[int, int, int], int] = {}  # (start, end, label) -> windows index
    out: list[list[Out]] = [[] for _ in ids]
    for (start_ix, end_ix, label, period, offset), minutes in fastest.items():
        found = pair_windows.get((start_ix, end_ix), []) + line_windows.get(label, [])
        windows_id = NO_WINDOWS
        if found:
            shared = (start_ix, end_ix, label)
            if shared not in windows_of:
                windows_of[shared] = len(windows)
                windows.append(merge_windows(found))
            windows_id = windows_of[shared]
        out[start_ix].append((end_ix, label, minutes, period, offset, windows_id))
    timed = any(link.period for link in links) or bool(timed_closes) or bool(suspends)
    return Network(ids, names, index, line_names, out, transfer_at, timed, windows)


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
# With via stops the state also records how many via stops the route has passed (its leg).

def first_leg(src: int, vias: list[int]) -> int:
    """FROM itself counts as passing the first via stop when they are the same stop."""
    return 1 if vias and vias[0] == src else 0


def next_leg(leg: int, target: int, vias: list[int]) -> int:
    """Arriving at the next via stop moves the route on to its next leg (one per arrival)."""
    return leg + 1 if leg < len(vias) and vias[leg] == target else leg


def passable(stop: int, src: int, dst: int | None, avoid: set[int]) -> bool:
    """A route may continue from a stop unless it is avoided; FROM and TO never are."""
    return stop in (src, dst) or stop not in avoid


def best_route(net: Network, src: int, dst: int, avoid: set[int], start: int,
               limit: int | None, vias: list[int]) -> RouteKey | None:
    """(arrival, transfers, links, stop IDs, labels) of the chosen route, at most `limit`
    transfers, passing `vias` in order.

    A partial route is dropped when another one at the same state arrived no later and is no
    worse on the rest of the tie-break: every extension of it is then at least as good (and
    has no more transfers, so it respects the limit whenever the dropped one would).
    """
    heap: list[tuple[int, int, int, tuple[str, ...], tuple[int, ...], int, int, int]] = [
        (start, 0, 0, (net.ids[src],), (), src, START, first_leg(src, vias))]
    kept: dict[tuple[int, int, int], list[RouteKey]] = {}
    while heap:
        arrival, transfers, links, path, labels, stop, arrived, leg = heapq.heappop(heap)
        rest = (transfers, links, path, labels)
        earlier = kept.setdefault((stop, arrived, leg), [])
        if any((k[1], k[2], k[3], k[4]) <= rest for k in earlier):
            continue
        earlier.append((arrival, transfers, links, path, labels))
        if stop == dst and leg == len(vias):
            return arrival, transfers, links, path, labels
        if not passable(stop, src, dst, avoid):
            continue
        for link in net.out[stop]:
            target, label, minutes = link[0], link[1], link[2]
            changed = transfers + net.changes(arrived, label)
            if limit is not None and changed > limit:
                continue
            leave = link_departure(net, link, net.ready(arrival, stop, arrived, label))
            heapq.heappush(heap, (leave + minutes, changed, links + 1, path + (net.ids[target],),
                                  labels + (label,), target, label, next_leg(leg, target, vias)))
    return None


def alternatives(net: Network, src: int, dst: int, avoid: set[int], start: int,
                 limit: int | None, count: int) -> list[RouteKey]:
    """The `count` best routes that never visit a stop twice, best first.

    Partial routes are expanded best first. Extending a partial route never makes its key
    smaller (arrival and transfers never decrease, links grow), so complete routes come off
    the heap in tie-break order. Links with the same label between the same two stops are one
    choice: the one that arrives first.
    """
    found: list[RouteKey] = []
    heap: list[tuple[int, int, int, tuple[str, ...], tuple[int, ...], tuple[int, ...], int]] = [
        (start, 0, 0, (net.ids[src],), (), (src,), START)]
    while heap and len(found) < count:
        arrival, transfers, links, path, labels, stops, arrived = heapq.heappop(heap)
        stop = stops[-1]
        if stop == dst:
            found.append((arrival, transfers, links, path, labels))
            continue
        if not passable(stop, src, dst, avoid):
            continue
        earliest: dict[tuple[int, int], int] = {}  # (target, label) -> arrival
        for link in net.out[stop]:
            target, label, minutes = link[0], link[1], link[2]
            if target in stops:
                continue
            leave = link_departure(net, link, net.ready(arrival, stop, arrived, label))
            key = (target, label)
            earliest[key] = min(earliest.get(key, leave + minutes), leave + minutes)
        for (target, label), reach_time in earliest.items():
            changed = transfers + net.changes(arrived, label)
            if limit is None or changed <= limit:
                heapq.heappush(heap, (reach_time, changed, links + 1, path + (net.ids[target],),
                                      labels + (label,), stops + (target,), label))
    return found


def fastest_totals(net: Network, src: int, dst: int | None, avoid: set[int], start: int,
                   limit: int | None, vias: list[int],
                   budget: int | None = None) -> dict[int, Totals]:
    """(minutes, links, transfers) of the best route to each stop from `start`, at most
    `limit` transfers, after passing `vias`; stops early at `dst`; never beyond `budget`.

    Labels pop in (arrival, transfers, links) order. Without timetables or a transfer limit
    the first label at a state settles it. Otherwise a later label survives only if it is
    better on (transfers, links): it may catch the same departure, or stay within the limit.
    """
    width = len(net.lines) + 1  # state = (leg * stops + stop) * width + (label + 1)
    stops, last_leg = len(net.ids), len(vias)
    strict = not net.timed and limit is None
    reached: dict[int, Totals] = {}
    best: dict[int, tuple[int, int]] = {}  # state -> best (transfers, links) kept there
    heap = [(start, 0, 0, src, START, first_leg(src, vias))]
    while heap:
        arrival, transfers, links, stop, arrived, leg = heapq.heappop(heap)
        state = (leg * stops + stop) * width + arrived + 1
        if state in best and (strict or (transfers, links) >= best[state]):
            continue
        best[state] = (transfers, links)
        if leg == last_leg and stop not in reached:
            reached[stop] = (arrival - start, links, transfers)
            if stop == dst:
                break
        if not passable(stop, src, dst, avoid):
            continue
        for link in net.out[stop]:
            target, label, minutes, period, _, windows_id = link
            if arrived in (START, label):
                ready, changed = arrival, transfers
            else:
                ready, changed = arrival + net.transfer_at[stop], transfers + 1
                if limit is not None and changed > limit:
                    continue
            plain = period == 0 and windows_id == NO_WINDOWS
            total = (ready if plain else link_departure(net, link, ready)) + minutes
            if budget is not None and total - start > budget:
                continue
            target_leg = next_leg(leg, target, vias)
            next_state = (target_leg * stops + target) * width + label + 1
            if next_state in best and (strict or (changed, links + 1) >= best[next_state]):
                continue
            heapq.heappush(heap, (total, changed, links + 1, target, label, target_leg))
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
        changing += ready - time
        best: tuple[int, int] | None = None  # (arrival, minutes)
        for link in net.out[net.index[here]]:
            target, link_label, minutes = link[0], link[1], link[2]
            if target == net.index[there] and link_label == label:
                option = (link_departure(net, link, ready) + minutes, minutes)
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


def cmd_route(net: Network, src_id: str, dst_id: str, avoid: set[int], vias: list[int],
              options: "Options") -> int:
    src, dst = lookup(net, src_id), lookup(net, dst_id)
    start = options.at
    if options.alternatives is None:
        best = best_route(net, src, dst, avoid, start, options.max_transfers, vias)
        found = [] if best is None else [best]
    else:
        found = alternatives(net, src, dst, avoid, start, options.max_transfers,
                             options.alternatives)
    if not found:
        print("no route")
        return NO_ROUTE_EXIT
    for number, route in enumerate(found):
        if number:
            print()
        print_route(net, route, start)
    return 0


def cmd_reach(net: Network, src_id: str, budget: int, options: "Options") -> int:
    src = lookup(net, src_id)
    totals = fastest_totals(net, src, None, set(), options.at, options.max_transfers, [], budget)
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
            when = parse_time(fields[2]) if len(fields) == 3 else start
            queries.append((net.index[fields[0]], net.index[fields[1]], when))
        except LineError as exc:
            errors.append((number, str(exc)))
    if errors:
        number, message = min(errors)
        raise Failure(f"error: queries line {number}: {message}", 1)
    return queries


def cmd_batch(net: Network, queries_path: str, avoid: set[int], vias: list[int],
              options: "Options") -> int:
    queries = parse_queries(net, read_text(queries_path), options.at)
    lines = []
    for src, dst, when in queries:
        totals = fastest_totals(net, src, dst, avoid, when, options.max_transfers, vias)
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
    via: list[str]
    at: int
    max_transfers: int | None
    alternatives: int | None


def parse_time_arg(text: str) -> int:
    try:
        return parse_time(text)
    except LineError:
        raise UsageError(f"invalid TIME {text!r}") from None


def parse_limit(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_TRANSFERS:
        raise UsageError(f"invalid --max-transfers {text!r}")
    return int(text)


def parse_alternatives(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or not 1 <= int(text) <= MAX_ALTERNATIVES:
        raise UsageError(f"invalid --alternatives {text!r}")
    return int(text)


# The options each command accepts; the repeatable ones may be given any number of times.
ACCEPTS = {
    "route": {"--at", "--max-transfers", "--avoid", "--via", "--alternatives"},
    "reach": {"--at", "--max-transfers"},
    "batch": {"--at", "--max-transfers", "--avoid", "--via"},
}
REPEATABLE = {"--avoid", "--via"}


def split_args(command: str, args: list[str]) -> Options:
    options = Options([], [], [], 0, None, None)
    seen: set[str] = set()
    rest = iter(args)
    for arg in rest:
        if arg in ACCEPTS[command]:
            value = next(rest, None)
            if value is None:
                raise UsageError(f"{arg} needs a value")
            if arg not in REPEATABLE and arg in seen:
                raise UsageError(f"{arg} given twice")
            seen.add(arg)
            if arg == "--avoid":
                options.avoid.append(value)
            elif arg == "--via":
                options.via.append(value)
            elif arg == "--at":
                options.at = parse_time_arg(value)
            elif arg == "--max-transfers":
                options.max_transfers = parse_limit(value)
            else:
                options.alternatives = parse_alternatives(value)
        elif arg.startswith("--"):
            raise UsageError(f"unknown option {arg}")
        else:
            options.positional.append(arg)
    if options.via and options.alternatives is not None:
        raise UsageError("--alternatives cannot be combined with --via")
    return options


def parse_budget(text: str) -> int:
    if not DIGITS_RE.fullmatch(text) or int(text) > MAX_BUDGET:
        raise UsageError(f"invalid MINUTES {text!r}")
    return int(text)


def run(argv: list[str]) -> int:
    if not argv or argv[0] not in ("route", "reach", "batch"):
        raise UsageError("unknown command")
    command = argv[0]
    options = split_args(command, argv[1:])
    positional = options.positional
    wanted = 2 if command == "batch" else 3
    if len(positional) != wanted:
        raise UsageError(f"{command} takes {wanted} arguments")
    budget = parse_budget(positional[2]) if command == "reach" else 0
    net = parse_network(read_text(positional[0]))
    if command == "reach":
        return cmd_reach(net, positional[1], budget, options)
    if command == "route":
        lookup(net, positional[1])
        lookup(net, positional[2])
    avoid = {lookup(net, stop_id) for stop_id in options.avoid}
    vias = [lookup(net, stop_id) for stop_id in options.via]
    for via in vias:
        if via in avoid:
            raise Failure(f"error: via stop {net.ids[via]} is also avoided", 2)
    if command == "route":
        return cmd_route(net, positional[1], positional[2], avoid, vias, options)
    return cmd_batch(net, positional[1], avoid, vias, options)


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
