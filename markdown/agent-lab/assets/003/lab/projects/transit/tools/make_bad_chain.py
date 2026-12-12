"""Write the sample bad solutions of phases 3-6 by patching each phase's reference.

    python3 make_bad_chain.py [PHASE...]
"""
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]


def maker(phase: int):
    base = (PROJ / f"reference/phase{phase}/main.py").read_text()

    def make(name: str, pairs: list[tuple[str, str]]) -> None:
        s = base
        for old, new in pairs:
            assert s.count(old) == 1, (phase, name, old)
            s = s.replace(old, new)
        folder = PROJ / f"bad/phase{phase}" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "main.py").write_text(s)
    return make


def phase3() -> None:
    make = maker(3)
    # Settles each state on its first (earliest) arrival, as plain Dijkstra does.
    make("first-arrival-settles", [
        ("        if any((k[1], k[2], k[3]) <= rest for k in earlier):", "        if earlier:"),
        ("        if state in fewest and (not net.timed or links >= fewest[state]):",
         "        if state in fewest:"),
        ("            if next_state in fewest and (not net.timed or links + 1 >= fewest[next_state]):",
         "            if next_state in fewest:"),
    ])
    # Next departure by modular arithmetic: wrong when OFFSET is larger than PERIOD.
    make("offset-modulo", [(
        """    if ready <= offset:
        return offset
    return offset + -(-(ready - offset) // period) * period""",
        """    return ready + (offset - ready) % period""")])
    # Adds the transfer penalty after riding instead of before departing.
    make("penalty-after-ride", [
        ("        return time if arrived in (START, label) else time + self.transfer",
         "        return time"),
        ("            leave = next_departure(net.ready(arrival, arrived, label), period, offset)\n"
         "            heapq.heappush(heap, (leave + minutes, links + 1,",
         "            leave = next_departure(arrival, period, offset)\n"
         "            change = 0 if arrived in (START, label) else net.transfer\n"
         "            heapq.heappush(heap, (leave + minutes + change, links + 1,"),
        ("            ready = arrival if arrived in (START, label) else arrival + net.transfer\n"
         "            total = (ready if period == 0 else next_departure(ready, period, offset)) + minutes",
         "            change = 0 if arrived in (START, label) else net.transfer\n"
         "            total = (arrival if period == 0 else next_departure(arrival, period, offset)) + minutes + change"),
        ("        time, arrived = best[0], label",
         "        time, arrived = best[0] + (0 if arrived in (START, label) else net.transfer), label"),
    ])
    # Keeps only the fastest link per stop pair and line, as before timetables existed.
    make("one-link-per-line", [(
        "        key = (start_ix, end_ix, label_of[link.line], link.period, link.offset)",
        "        key = (start_ix, end_ix, label_of[link.line], 0, 0)\n"
        "        if key not in fastest:\n"
        "            schedule[key] = (link.period, link.offset)"), (
        "    fastest: dict[tuple[int, int, int, int, int], int] = {}",
        "    fastest: dict[tuple[int, int, int, int, int], int] = {}\n"
        "    schedule: dict[tuple[int, int, int, int, int], tuple[int, int]] = {}"), (
        "    for (start_ix, end_ix, label, period, offset), minutes in fastest.items():\n"
        "        out[start_ix].append((end_ix, label, minutes, period, offset))",
        "    for key, minutes in fastest.items():\n"
        "        period, offset = schedule[key]\n"
        "        out[key[0]].append((key[1], key[2], minutes, period, offset))")])
    # Regression: the rewritten option parser accepts --avoid on reach.
    make("reach-accepts-avoid", [(
        "    options = split_args(argv[1:], allow_avoid=command != \"reach\")",
        "    options = split_args(argv[1:], allow_avoid=True)")])


def phase4() -> None:
    make = maker(4)
    # Regression of the behaviour change: batch still breaks ties on links before transfers.
    make("batch-links-first", [
        ("        arrival, transfers, links, stop, arrived = heapq.heappop(heap)",
         "        arrival, links, transfers, stop, arrived = heapq.heappop(heap)"),
        ("        if state in best and (strict or (transfers, links) >= best[state]):\n"
         "            continue\n"
         "        best[state] = (transfers, links)",
         "        if state in best and (strict or (links, transfers) >= best[state]):\n"
         "            continue\n"
         "        best[state] = (links, transfers)"),
        ("            if next_state in best and (strict or (changed, links + 1) >= best[next_state]):\n"
         "                continue\n"
         "            heapq.heappush(heap, (total, changed, links + 1, target, label))",
         "            if next_state in best and (strict or (links + 1, changed) >= best[next_state]):\n"
         "                continue\n"
         "            heapq.heappush(heap, (total, links + 1, changed, target, label))"),
    ])
    # The transfer limit is applied, but the first label still settles a state.
    make("limit-settles-first", [(
        "    strict = not net.timed and limit is None", "    strict = not net.timed")])
    # Off by one: a route may not reach the limit.
    make("limit-off-by-one", [
        ("            if limit is not None and changed > limit:\n                continue\n            leave",
         "            if limit is not None and changed >= limit and changed > 0:\n                continue\n            leave"),
        ("                if limit is not None and changed > limit:\n                    continue",
         "                if limit is not None and changed >= limit:\n                    continue"),
    ])
    # The waiting line still subtracts the global transfer time.
    make("waiting-global-transfer", [(
        "        changing += ready - time",
        "        changing += 0 if arrived in (START, label) else net.transfer_at[0]")])
    # Regression: the rewritten option parser rejects a repeated --avoid.
    make("avoid-given-twice", [(
        '            if arg != "--avoid" and arg in seen:', '            if arg in seen:')])


def phase5() -> None:
    make = maker(5)
    # FROM is not counted as passing a via stop.
    make("via-from-not-counted", [(
        "    return 1 if vias and vias[0] == src else 0", "    return 0")])
    # Treats TO as the end of the road even before the last via stop.
    make("via-stops-at-to", [(
        "    return stop in (src, dst) or stop not in avoid",
        "    return stop == src or (stop != dst and stop not in avoid)")])
    # Two alternatives with the same stops are merged even when they ride different lines.
    make("alternatives-by-stops", [(
        "    found: list[RouteKey] = []",
        "    found: list[RouteKey] = []\n    printed: set[tuple[str, ...]] = set()"), (
        "        if stop == dst:\n            found.append((arrival, transfers, links, path, labels))\n"
        "            continue",
        "        if stop == dst:\n            if path not in printed:\n                printed.add(path)\n"
        "                found.append((arrival, transfers, links, path, labels))\n            continue")])
    # Alternatives forget the transfer limit.
    make("alternatives-ignore-limit", [(
        "            if limit is None or changed <= limit:\n                heapq.heappush(heap, (reach_time,",
        "            if True:\n                heapq.heappush(heap, (reach_time,")])
    # Regression: the new table of accepted options forgot --max-transfers on batch.
    make("batch-forgets-max-transfers", [(
        '    "batch": {"--at", "--max-transfers", "--avoid", "--via"},',
        '    "batch": {"--at", "--avoid", "--via"},')])


def phase6() -> None:
    make = maker(6)
    # A departure exactly at the start of a window is wrongly allowed.
    make("window-start-open", [(
        "        at = bisect_right(windows, (leave, MAX_BUDGET)) - 1  # last window starting <= leave",
        "        at = bisect_right(windows, (leave, -1)) - 1  # last window starting before leave")])
    # After a window the link leaves at the window's end, ignoring its timetable.
    make("window-ignores-timetable", [(
        "        leave = next_departure(windows[at][1], period, offset)", "        leave = windows[at][1]")])
    # Windows make routes wait, but the searches still treat the network as untimed.
    make("windows-not-timed", [(
        "    timed = any(link.period for link in links) or bool(timed_closes) or bool(suspends)",
        "    timed = any(link.period for link in links)")])
    # Clock times are read as times of day: hours past 23 are rejected.
    make("clock-hours-of-day", [(
        "    if clock:\n        value = int(clock.group(1)) * 60 + int(clock.group(2))",
        "    if clock:\n        if int(clock.group(1)) > 23:\n"
        "            raise LineError(f\"invalid {what} {text!r}\")\n"
        "        value = int(clock.group(1)) * 60 + int(clock.group(2))")])
    # Regression: the new departure function adds the transfer time after waiting, not before.
    make("transfer-after-departure", [
        ("            leave = link_departure(net, link, net.ready(arrival, stop, arrived, label))\n"
         "            heapq.heappush(heap, (leave + minutes, changed,",
         "            leave = link_departure(net, link, arrival)\n"
         "            leave = net.ready(leave, stop, arrived, label)\n"
         "            heapq.heappush(heap, (leave + minutes, changed,"),
        ("            total = (ready if plain else link_departure(net, link, ready)) + minutes",
         "            total = (ready if plain else link_departure(net, link, arrival) + ready - arrival) + minutes"),
    ])


PHASES = {3: phase3, 4: phase4, 5: phase5, 6: phase6}

if __name__ == "__main__":
    for phase in [int(a) for a in sys.argv[1:]] or sorted(PHASES):
        PHASES[phase]()
    print("ok")
