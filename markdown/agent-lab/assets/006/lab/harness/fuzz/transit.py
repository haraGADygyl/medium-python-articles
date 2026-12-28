"""Random cases for transit: small networks where ties, waits and blocked departures are common.

A case is one valid network, a queries file and 3 to 6 commands on them. About a quarter of the
cases end in an error: a second, broken network or queries file, a bad argument or an unknown stop.
"""

import random
import re

AVOIDED = [
    "whether a `link`/`both` line that is itself an error (malformed, undeclared stop) counts as"
    " using its LINE for `suspend`: every suspended line also has a correct link",
    "an option value that starts with `--`, including a stop `--x` after --avoid or --via"
    " (such a stop is used only in network and queries files)",
    "invalid UTF-8, a byte order mark and NUL characters in a file",
    "numbers of thousands of digits (Python refuses to convert them; the longest here has 30)",
    "a file named `-`, which some programs take for standard input",
    "which of two unknown stops is named, and any other wording after the fixed prefixes: not"
    " compared",
    "networks that need many departures skipped one by one or have very many routes: the README"
    " promises no speed",
]

# IDs chosen for ASCII order: digits < capitals < `_` < small letters, prefixes, S10 < S9.
STOP_IDS = ["A", "B", "C", "a", "b", "AB", "A1", "S9", "S10", "S1", "Z", "z", "_x", "x-", "0", "07",
            "7", "-", "-1", "from", "to", "stop"]
LINE_IDS = ["L1", "L10", "L9", "l1", "blue", "Red", "walk", "A", "a", "7", "-", "_", "from", "to"]
NAMES = ["Central Square", "Town  Hall", "# 4", "Zoo #2", "Caf\u00e9", "\u5317", "5", "->", "stop",
         "\tSpaced\t \tOut"]
# Characters that only look like spaces or line ends: the README counts them as ordinary.
ODD_NAMES = ["\u00a0", "Old\u00a0Port", "x\u2028y", "Dock\u00a0", "a\x0bb", "a\x85b", "a\rb", "\x0c c"]
MAX_MINUTES = 10**12
MAX_BUDGET = 2**63 - 1
NETWORK, QUERIES, BAD_NETWORK, BAD_QUERIES = "net.txt", "q.txt", "bad.txt", "badq.txt"

BAD_NUMBERS = ["+5", "-5", "5.0", "1_0", "1e3", "\u0663", "\uff15", "5m", "0x5", "\u00b2",
               str(MAX_MINUTES + 1), "9" * 30]
BAD_DURATIONS = [*BAD_NUMBERS, "0:05", "1:00"]  # clock times are only for TIMEs
BAD_TIMES = [*BAD_NUMBERS, "7:60", "0:60", "7:99", "7:5", "0:5", ":30", "7:", "7:005", "1:2:30",
             "7.30", "-1:30", "7:3a", "\u0667:30", "16666666666:41", "16666666667:00",
             "99999999999:59", "7:+5", "+7:05"]
BAD_IDS = ["A.1", "B,", "\u00e9", "A\u0661", "x/y", "A\u00a0", "S*", "a:b", "A\x0b", "#A"]
BAD_TIMETABLES = ["@", "@0", "@+5", "@5+", "@5+3+2", "@1:00", "@-5", "@5-3", "@5+-3", "@5+7:60",
                  "@5+7:5", "@x", "@@5", "@5@3", "@5+3x", "@\u0665", f"@{MAX_MINUTES + 1}",
                  f"@5+{MAX_MINUTES + 1}", "@5+16666666666:41", "@5.0", "@1_0"]


def chance(rng: random.Random, p: float) -> bool:
    return rng.random() < p


def number(rng: random.Random, value: int) -> str:
    """Digits, sometimes with leading zeros."""
    return "0" * rng.choice([1, 2, 9]) + str(value) if chance(rng, 0.04) else str(value)


def clock(rng: random.Random, value: int) -> str:
    """A TIME: plain minutes or a clock time (whose hours may be past 24)."""
    if chance(rng, 0.55):
        return number(rng, value)
    return f"{number(rng, value // 60)}:{value % 60:02d}"


class Network:
    """The choices behind one network file, kept so that queries can aim at them."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.theme = rng.choices(
            ["plain", "ties", "transfer", "timetable", "window", "mixed", "large"],
            [8, 16, 23, 17, 15, 17, 4])[0]
        theme = self.theme
        self.stops = rng.sample(STOP_IDS, rng.choice([3, 4, 4, 5, 5, 5, 6, 6, 7]))
        if chance(rng, 0.02):
            self.stops[-1] = "--x"  # a legal ID that cannot be named on the command line
        self.lines = rng.sample(LINE_IDS, rng.choice([1, 2, 2, 3]))
        self.line_share = {"plain": rng.choice([0, 0, 0.5]), "ties": rng.choice([0, 0.4, 0.8]),
                           "transfer": rng.choice([0.7, 0.9, 1])}.get(
                               theme, rng.choice([0, 0.5, 0.8, 1]))
        self.timed_share = {"plain": 0, "ties": rng.choice([0, 0, 0.2]),
                            "transfer": rng.choice([0, 0, 0.3]), "timetable": rng.choice([0.4, 0.7, 1]),
                            "window": rng.choice([0, 0.3, 0.6])}.get(theme, rng.choice([0.2, 0.5, 0.8]))
        # Times cluster just after `base`, so that --at, offsets and windows meet.
        self.base = rng.choices([0, 450, 1435, 6000], [70, 10, 15, 5])[0]
        self.minutes = rng.choice([[1], [1, 1, 2], [1, 2], [2, 3], [1, 2, 3, 4], [2, 4, 6],
                                   [3, 4, 5, 6, 7]])  # few values, so that routes tie
        self.periods = rng.choice([[2, 3], [4, 5, 6], [5, 10], [1, 3, 7], [6, 12], [10, 15]])
        self.spread = rng.choice([6, 10, 16])
        if theme == "large":
            self.base = rng.choice([MAX_MINUTES - 40, 2**32 - 5, 2**31 - 5, 5 * 10**11])
            self.minutes = rng.choice([[1, 2, 3], [MAX_MINUTES, MAX_MINUTES - 1],
                                       [2**32, 2**32 + 1, 2**31], [1, 10**9]])
            self.periods = rng.choice([[4, 6], [MAX_MINUTES, 10**9], [2**32, 60]])
        self.links: list[tuple[str, str, str, str | None]] = []  # kind, from, to, line
        self.times: list[int] = []  # offsets and window bounds: good start times
        self.funnel = False
        self.body: list[str] = []
        self.source, self.target = self.stops[0], self.stops[1]
        self._add_links()
        self._add_transfers()
        self._add_closures()
        named = 0.5 if chance(rng, 0.5) else 0
        names = NAMES + ODD_NAMES if chance(rng, 0.2) else NAMES
        for stop in self.stops:
            name = " " + rng.choice(names) if chance(rng, named) else ""
            self.body.append(f"stop {stop}{name}")
        rng.shuffle(self.body)

    # ---- pieces

    def moment(self) -> int:
        """A time from the busy stretch after `base`."""
        value = min(self.base + self.rng.randint(0, self.spread), MAX_MINUTES)
        self.times.append(value)
        return value

    def _add_links(self) -> None:
        rng, stops = self.rng, self.stops
        middle = stops[2:]
        # Two or three chains from source to target, so that several routes compete.
        pairs: list[tuple[str, str]] = []
        for _ in range(rng.choice([1, 2, 2, 3])):
            chain = [self.source, *rng.sample(middle, rng.randint(1, min(3, len(middle)))),
                     self.target]
            pairs += zip(chain, chain[1:])
        pairs = list(dict.fromkeys(pairs))
        if chance(rng, 0.5):
            pairs = pairs[:rng.randint(0, 3)]
            self._add_funnel(middle)
        for _ in range(rng.randint(0, len(stops))):
            pairs.append(tuple(rng.sample(stops, 2)))
        if self.funnel and chance(rng, 0.6):
            pairs = [pair for pair in pairs if self.target not in pair]  # only the hub leads there
        both_share = rng.choice([0.2, 0.4, 0.7])
        for start, end in pairs[:14]:
            kind = "both" if chance(rng, both_share) else "link"
            minutes, line = rng.choice(self.minutes), self.pick_line()
            timetable = self.pick_timetable()
            self.add_link(kind, start, end, minutes, line, timetable)
            if chance(rng, 0.25):
                self._add_parallel(kind, start, end, minutes, line, timetable)

    def _add_funnel(self, middle: list[str]) -> None:
        """Ways to a hub that arrive on one label: quick with changes, or slow and simple.

        Behind the hub a late departure or a transfer limit can make the slower way the answer.
        """
        rng = self.rng
        self.funnel = True
        if not self.timed_share:
            self.line_share = max(self.line_share, 0.6)  # without waits only changes matter
        hub, *others = rng.sample(middle, len(middle))
        line = self.pick_line()
        small = min(self.minutes)
        self.add_link("link", self.source, hub, small * rng.randint(2, 7), line, None)
        for _ in range(rng.choice([1, 2])):
            if others:
                chain = [self.source, *rng.sample(others, rng.randint(1, min(2, len(others))))]
                for start, end in zip(chain, chain[1:]):
                    first = self.pick_other(line) if chance(rng, 0.7) else self.pick_line()
                    self.add_link("link", start, end, small, first, None)
                    if chance(rng, 0.4):
                        self._add_parallel("link", start, end, small, first, None)
                self.add_link("link", chain[-1], hub, small, line, None)
        timetable = None
        if self.timed_share and chance(rng, 0.8):
            timetable = (rng.choice([5, 8, 12, *self.periods]), self.moment())
        self.add_link("link", hub, self.target, rng.choice(self.minutes),
                      line if chance(rng, 0.3) else self.pick_other(line), timetable)

    def _add_parallel(self, kind: str, start: str, end: str, minutes: int, line: str | None,
                      timetable: tuple[int, int] | None) -> None:
        """A second link between two stops: a rival line, or the same line at another speed."""
        rng = self.rng
        if chance(rng, 0.4):
            self.add_link(kind, start, end, minutes + rng.choice([0, 0, 1, 1]), self.pick_line(),
                          timetable)
        elif timetable and chance(rng, 0.6):
            period, offset = timetable  # leaves earlier or later but arrives at the same time
            shift = rng.choice([1, 1, 2])
            if offset >= shift and minutes + shift <= MAX_MINUTES:
                self.add_link(kind, start, end, minutes + shift, line, (period, offset - shift))
        else:
            self.add_link(kind, start, end, rng.choice(self.minutes), line, self.pick_timetable())

    def pick_line(self) -> str | None:
        """A line of this network, or None for walking."""
        return self.rng.choice(self.lines) if chance(self.rng, self.line_share) else None

    def pick_other(self, line: str | None) -> str | None:
        """A label that differs from `line`, so that going from one to the other is a transfer."""
        labels = [None, *self.lines] if self.line_share else [None]
        return self.rng.choice([name for name in labels if name != line] or labels)

    def pick_timetable(self) -> tuple[int, int] | None:
        """(period, offset), or None for a link that runs at any time."""
        rng = self.rng
        if not chance(rng, self.timed_share):
            return None
        return rng.choice(self.periods), self.moment() if chance(rng, 0.8) else 0

    def add_link(self, kind: str, start: str, end: str, minutes: int, line: str | None,
                 timetable: tuple[int, int] | None) -> None:
        rng = self.rng
        text = f"{kind} {start} {end} {number(rng, min(minutes, MAX_MINUTES))}"
        if line is not None:
            text += f" {line}"
        if timetable:
            period, offset = timetable
            text += f" @{number(rng, period)}"
            if offset or chance(rng, 0.1):
                text += f"+{clock(rng, offset)}"
        self.links.append((kind, start, end, line))
        self.body.append(text)

    def _add_transfers(self) -> None:
        rng = self.rng
        if self.theme != "plain" and chance(rng, 0.8):
            transfer = rng.choice([0, 0, 1, 1, 2] if self.funnel else [0, 1, 1, 2, 2, 3, 4, 5])
            if self.theme == "large" and chance(rng, 0.4):
                transfer = MAX_MINUTES
            self.body.append(f"transfer {number(rng, transfer)}")
        if self.theme != "plain" and chance(rng, 0.6):
            for stop in rng.sample(self.stops, rng.randint(1, 3)):
                value = rng.choice([0, 0, 1, 2, 3, 6])
                self.body.append(f"interchange {stop} {number(rng, value)}")

    def window(self) -> str:
        rng = self.rng
        start = self.moment()
        if len(self.times) > 1 and chance(rng, 0.4):
            start = rng.choice(self.times)  # touch or overlap another window, or an offset
        start = min(start, MAX_MINUTES - 1)
        end = min(start + rng.choice([1, 1, 2, 3, 4, 6, 9, 15]), MAX_MINUTES)
        self.times += [start, end]
        return f"from {clock(rng, start)} to {clock(rng, end)}"

    def _add_closures(self) -> None:
        rng = self.rng
        if chance(rng, 0.2):
            users = [line for *_, line in self.links]
            rare = [link for link in self.links if link[3] and users.count(link[3]) == 1]
            _, start, end, _ = rng.choice(rare if rare and chance(rng, 0.4) else self.links)
            if chance(rng, 0.3):
                start, end = rng.sample(self.stops, 2)
            self.body.append(f"close {start} {end}")
        count = {"window": rng.randint(1, 5), "mixed": rng.randint(0, 4), "timetable":
                 rng.choice([0, 0, 1]), "large": rng.randint(0, 2)}.get(self.theme,
                                                                        int(chance(rng, 0.12)))
        if chance(rng, 0.08):
            # A service that is closed for good still counts as a timetable and as a line.
            start, end = rng.sample(self.stops, 2)
            line = rng.choice([name for name in LINE_IDS if name not in self.lines])
            self.add_link("link", start, end, 1, line, rng.choice([None, (5, 0)]))
            self.body.append(f"close {start} {end}")
            if chance(rng, 0.4):
                self.body.append(f"suspend {line} {self.window()}")
        used = sorted({line for *_, line in self.links if line is not None})
        for _ in range(count):
            if used and chance(rng, 0.45):
                self.body.append(f"suspend {rng.choice(used)} {self.window()}")
            else:
                kind, start, end, _ = rng.choice(self.links)
                if kind == "both" and chance(rng, 0.4):
                    start, end = end, start
                if chance(rng, 0.05):
                    start, end = rng.sample(self.stops, 2)
                self.body.append(f"close {start} {end} {self.window()}")

    # ---- values for commands

    def start_time(self) -> int:
        rng = self.rng
        if chance(rng, 0.01):
            return MAX_MINUTES
        if self.times and chance(rng, 0.6):
            return min(max(rng.choice(self.times) + rng.choice([-2, -1, -1, 0, 0, 1]), 0),
                       MAX_MINUTES)
        return min(max(self.base + rng.randint(-4, self.spread), 0), MAX_MINUTES)

    def ends(self) -> tuple[str, str]:
        """FROM and TO: mostly the pair the network was built around."""
        rng = self.rng
        stops = self.speakable()
        if chance(rng, 0.7) and {self.source, self.target} <= set(stops):
            return self.source, self.target
        if chance(rng, 0.08):
            stop = rng.choice(stops)
            return stop, stop
        start = rng.choice(stops)
        linked = [stop for stop in stops if stop != start and stop in self.after(start)]
        if linked and chance(rng, 0.8):
            return start, rng.choice(linked)
        return start, rng.choice([stop for stop in stops if stop != start])

    def after(self, start: str) -> set[str]:
        """The stops some links lead to from `start`, closures ignored."""
        found, waiting = {start}, [start]
        while waiting:
            here = waiting.pop()
            for kind, one, two, _ in self.links:
                for tail, head in [(one, two), (two, one)][:2 if kind == "both" else 1]:
                    if tail == here and head not in found:
                        found.add(head)
                        waiting.append(head)
        return found

    def speakable(self) -> list[str]:
        """The stops that can be command-line arguments."""
        return [stop for stop in self.stops if not stop.startswith("--")]


def layout(rng: random.Random, body: list[str]) -> str:
    """The lines as file text, sometimes with comments, blank lines, odd spacing and CRLF."""
    lines = list(body)
    if chance(rng, 0.35):
        for _ in range(rng.randint(1, 3)):
            extra = rng.choice(["", "", "# note", "#stop A", "  # indented", " \t ", "#"])
            lines.insert(rng.randint(0, len(lines)), extra)
    if chance(rng, 0.2):
        lines = [rng.choice(["", " ", "\t"]) + line.replace(" ", rng.choice([" ", "  ", "\t", " \t"]))
                 + rng.choice(["", " ", "\t "]) for line in lines]
    ending = "\r\n" if chance(rng, 0.12) else "\n"
    text = ending.join(lines)
    return text if chance(rng, 0.15) else text + ending


# ----------------------------------------------------------------------------- valid commands

def assemble(rng: random.Random, command: str, positional: list[str],
             options: list[list[str]]) -> list[str]:
    """The argument list with the options, kept in order, anywhere after the command."""
    slots = [rng.randint(0, len(positional)) if chance(rng, 0.4) else len(positional)
             for _ in options]
    args = [command]
    ordered = sorted(slots)
    for place in range(len(positional) + 1):
        for slot, option in zip(ordered, options):
            if slot == place:
                args += option
        if place < len(positional):
            args.append(positional[place])
    return args


def common_options(rng: random.Random, net: Network) -> list[list[str]]:
    options = []
    if chance(rng, 0.7):
        options.append(["--at", clock(rng, net.start_time())])
    if chance(rng, 0.5 if net.funnel else 0.35):
        limit = rng.choice([0, 1, 1, 1, 1, 1, 2, 2, 3, 1_000_000])
        options.append(["--max-transfers", number(rng, limit)])
    return options


def detour_options(rng: random.Random, net: Network, ends: tuple[str, str],
                   via: bool = True) -> list[list[str]]:
    """--avoid and --via, never the same stop in both; most via stops lie on some way there."""
    stops = net.speakable()
    avoided = rng.sample(stops, rng.choice([1, 1, 1, 2])) if chance(rng, 0.25) else []
    options = [["--avoid", stop] for stop in avoided]
    allowed = [stop for stop in stops if stop not in avoided]
    if via and allowed and chance(rng, 0.4):
        useful = [stop for stop in allowed if stop in net.after(ends[0]) and ends[1] in net.after(stop)]
        for _ in range(rng.choice([1, 1, 2, 2, 3])):
            options.append(["--via", rng.choice(useful if useful and chance(rng, 0.85) else allowed)])
    return options


def route_step(rng: random.Random, net: Network) -> list[str]:
    ends = net.ends()
    options = common_options(rng, net) + detour_options(rng, net, ends)
    rng.shuffle(options)
    return assemble(rng, "route", [NETWORK, *ends], options)


def alternatives_step(rng: random.Random, net: Network) -> list[str]:
    count = rng.choice([1, 2, 3, 3, 4, 5, 8, 20, 100])
    ends = net.ends()
    options = [*common_options(rng, net), *detour_options(rng, net, ends, via=False),
               ["--alternatives", number(rng, count)]]
    rng.shuffle(options)
    return assemble(rng, "route", [NETWORK, *ends], options)


def reach_step(rng: random.Random, net: Network) -> list[str]:
    options = common_options(rng, net)
    budget = rng.choice([rng.randint(0, 9), rng.randint(3, 25), rng.randint(3, 25), 60])
    if chance(rng, 0.3) or (net.base and not options):
        budget += net.base
    if chance(rng, 0.08):
        budget = rng.choice([0, MAX_BUDGET, MAX_MINUTES])
    if net.theme == "large" and chance(rng, 0.7):
        budget = rng.randint(1, 4) * rng.choice(net.minutes) + rng.randint(-1, 1)
    return assemble(rng, "reach", [NETWORK, net.ends()[0], number(rng, max(budget, 0))], options)


def batch_step(rng: random.Random, net: Network) -> list[str]:
    options = common_options(rng, net) + detour_options(rng, net, (net.source, net.target))
    rng.shuffle(options)
    return assemble(rng, "batch", [NETWORK, QUERIES], options)


def queries(rng: random.Random, net: Network) -> list[str]:
    """Query lines; some repeat a pair at another time."""
    lines = []
    for place in range(rng.randint(2, 7) if chance(rng, 0.97) else 0):
        start, end = net.ends() if place else (net.source, net.target)
        if place and chance(rng, 0.1):
            start, end = rng.choice(net.stops), rng.choice(net.stops)
        when = f" {clock(rng, net.start_time())}" if chance(rng, 0.5) else ""
        lines.append(f"{start} {end}{when}")
    return lines


# ----------------------------------------------------------------------------- errors

def bad_network_line(rng: random.Random, net: Network) -> str:
    """One line that is an error wherever it stands in `net`'s file."""
    one, two = rng.sample(net.stops, 2)
    line = rng.choice([used for *_, used in net.links if used is not None] or ["L1"])
    ghost = rng.choice([stop for stop in ["Q", "q", *[s.swapcase() for s in net.stops]]
                        if stop not in net.stops])
    unused = rng.choice([name for name in ["Q", "walking", "l9", "L", line.swapcase(), one]
                         if name not in {used for *_, used in net.links}])
    kind = rng.choice(["link", "link", "both"])
    window = net.window()
    early, late = sorted(rng.sample(range(1, 2000), 2))
    short = rng.choice([f"{kind} {one} {two}", f"{kind} {one}", kind, "stop", "close", f"close {one}",
                        f"suspend {line}", "suspend", "transfer", "interchange", f"interchange {one}"])
    makers = {
        "short": short,
        "long": rng.choice([f"{kind} {one} {two} 5 {line} extra", f"{kind} {one} {two} 5 {line} @5 @5",
                            f"{kind} {one} {two} 5 {line} @5 extra", "transfer 3 4",
                            f"interchange {one} 3 4", f"close {one} {two} {window} 5",
                            f"suspend {line} {window} x"]),
        "directive": rng.choice(["Stop Q", "LINK A B 5", "links", "stop\u00a0Q", "\u00a0", "\x0c",
                                 "- stop Q", f"route {one} {two}", "//", "\\# x", "open A B"]),
        "stop id": f"stop {rng.choice(BAD_IDS)} Some name",
        "stop twice": f"stop {one} Again",
        "minutes": f"{kind} {one} {two} {rng.choice(['0', '000', *BAD_DURATIONS])}",
        "line id": f"{kind} {one} {two} 5 {rng.choice(BAD_IDS)}",
        "self link": rng.choice([f"{kind} {one} {one} 5", f"close {one} {one}",
                                 f"close {one} {one} {window}"]),
        "ghost stop": rng.choice([f"{kind} {one} {ghost} 5", f"{kind} {ghost} {one} 5",
                                  f"close {one} {ghost}", f"close {ghost} {two} {window}",
                                  f"interchange {ghost} 5"]),
        "timetable": f"{kind} {one} {two} 5 {rng.choice(BAD_TIMETABLES)}",
        "timetable place": rng.choice([f"{kind} {one} {two} 5 @5 {line}",
                                       f"{kind} {one} {two} 5 @5 @5", f"{kind} {one} {two} @5 5",
                                       f"{kind} {one} {two} 5 @5 +3"]),
        "transfer": f"transfer {rng.choice(BAD_DURATIONS)}",
        "interchange": f"interchange {one} {rng.choice(BAD_DURATIONS)}",
        "window words": rng.choice([f"close {one} {two} From 1 to 5", f"close {one} {two} from 1 TO 5",
                                    f"close {one} {two} 1 to 5", f"close {one} {two} from 1 to",
                                    f"close {one} {two} from 1", f"suspend {line} from 1 until 5",
                                    f"suspend {line} to 1 from 5", f"suspend {line} 1 5"]),
        "window order": rng.choice([f"close {one} {two}", f"suspend {line}"]) + rng.choice(
            [f" from {clock(rng, late)} to {clock(rng, early)}",
             f" from {clock(rng, early)} to {clock(rng, early)}"]),
        "window time": rng.choice([f"close {one} {two}", f"suspend {line}"]) + rng.choice(
            [f" from {rng.choice(BAD_TIMES)} to {MAX_MINUTES}", f" from 0 to {rng.choice(BAD_TIMES)}"]),
        "suspend unused": f"suspend {unused} {window}",
    }
    return makers[rng.choice(list(makers))]


def drop_stop(rng: random.Random, net: Network, body: list[str]) -> None:
    """Remove a declaration, so that the first line using the stop is the error."""
    suspended = {row.split()[1] for row in body if row.startswith("suspend ")}
    for stop in rng.sample(net.stops, len(net.stops)):
        users = {line for _, start, end, line in net.links if stop not in (start, end)}
        linked = any(stop in (start, end) for _, start, end, _ in net.links)
        if linked and suspended <= users:
            body[:] = [row for row in body if row.split()[:2] != ["stop", stop]]
            return


def bad_network(rng: random.Random, net: Network) -> str:
    body = list(net.body)
    if chance(rng, 0.12):
        drop_stop(rng, net, body)
    transfers = [i for i, row in enumerate(body) if row.startswith(("transfer ", "interchange "))]
    if transfers and chance(rng, 0.12):
        body.insert(rng.randint(0, len(body)), body[rng.choice(transfers)])  # given twice
    if len(body) == len(net.body) or chance(rng, 0.5):
        for _ in range(rng.choice([1, 1, 2, 3])):
            body.insert(rng.randint(0, len(body)), bad_network_line(rng, net))
    return layout(rng, body)


def bad_queries(rng: random.Random, net: Network) -> str:
    lines = queries(rng, net)
    for _ in range(rng.choice([1, 1, 2])):
        one, two = rng.choice(net.stops), rng.choice(net.stops)
        lines.insert(rng.randint(0, len(lines)), rng.choice([
            one, f"{one} {two} 5 5", f"{one} nowhere", f"nowhere {two} 5", f"{one}\u00a0{two}",
            f"{one} {two} {rng.choice(BAD_TIMES)}", f"{one} {two} {rng.choice(BAD_TIMES)}",
            f"{one} {two} # note", f"{one} {two} @5"]))
    return layout(rng, lines)


def bad_arguments(rng: random.Random, net: Network) -> list[str]:
    """Arguments that fail before any file is read (the file is sometimes missing too)."""
    one, two = net.ends()
    file = rng.choice([NETWORK, NETWORK, BAD_NETWORK, "missing.txt"])
    route, reach, batch = ["route", file, one, two], ["reach", file, one, "9"], ["batch", file, QUERIES]
    command = rng.choice([route, reach, batch])
    limits = ["-1", "1000001", "1.0", "", "x", "+1", "\u0661", "1:00"]
    choices = [
        [], ["Route", file, one, two], ["routes", file, one, two], ["--at", "5", *route],
        command[:-1], [*command, "extra"], [command[0]],
        [*command, rng.choice(["--at", "--max-transfers"])], [*route, rng.choice(["--via", "--avoid"])],
        [*route, "--alternatives"],
        [*command, rng.choice(["--at=5", "--", "--verbose", "--max-transfer", "--AT"])],
        [command[0], "--no", *command[1:]],
        [*reach, "--avoid", two], [*reach, "--via", two], [*reach, "--alternatives", "2"],
        [*batch, "--alternatives", "2"],
        ["reach", file, one, rng.choice(["-1", "+5", "1:00", "5.0", "", str(MAX_BUDGET + 1),
                                         "\u0665", "1_0"])],
        [*command, "--at", rng.choice([*BAD_TIMES, ""])],
        [*command, "--at", rng.choice(BAD_TIMES)],
        [*command, "--max-transfers", rng.choice(limits)],
        [*command, "--at", "5", "--at", rng.choice(["5", "0:06"])],
        [command[0], "--max-transfers", "1", *command[1:], "--max-transfers", "1"],
        [*route, "--alternatives", rng.choice(["0", "101", "00", "-1", "x", "", "2.0", "\u0662"])],
        [*route, "--alternatives", "2", "--alternatives", "2"],
        [*route, "--alternatives", "2", "--via", rng.choice([one, two, "nowhere"])],
    ]
    return rng.choice(choices)


def bad_stop(rng: random.Random, net: Network) -> list[str]:
    """A stop problem on the command line, sometimes with a later problem that must not win."""
    one, two = net.ends()
    ghost = rng.choice([stop for stop in ["Q", "nowhere", "\u00e9", "", one.swapcase(), "A,B", "-q"]
                        if stop not in net.stops])
    batch = ["batch", NETWORK, rng.choice([QUERIES, BAD_QUERIES, "missing.txt"])]
    both = rng.choice([["--via", one, "--avoid", one], ["--avoid", two, "--via", one, "--via", two]])
    return rng.choice([
        ["route", NETWORK, ghost, two], ["route", NETWORK, one, ghost], ["route", NETWORK, ghost, ghost],
        ["reach", NETWORK, ghost, "9"], ["route", NETWORK, one, one, "--avoid", ghost],
        ["route", NETWORK, one, two, "--via", ghost, "--avoid", ghost],
        [*batch, "--avoid", ghost], [*batch, "--via", ghost],
        ["route", NETWORK, one, two, *both], ["route", NETWORK, two, one, *both],
        [*batch, *both], [*batch, *both],
        ["route", NETWORK, one, ghost, *both],
    ])


def bad_file_step(rng: random.Random, net: Network) -> list[str]:
    """A command on the broken network, often with a stop or queries problem that comes later."""
    one, two = net.ends()
    return rng.choice([
        ["route", BAD_NETWORK, one, two], ["route", BAD_NETWORK, one, "nowhere"],
        ["reach", BAD_NETWORK, one, "9"], ["batch", BAD_NETWORK, QUERIES],
        ["batch", BAD_NETWORK, "missing.txt", "--avoid", "nowhere"],
    ])


# ----------------------------------------------------------------------------- the module's two functions

def generate(rng: random.Random) -> dict:
    net = Network(rng)
    files = {NETWORK: layout(rng, net.body), QUERIES: layout(rng, queries(rng, net))}
    failing = chance(rng, 0.25)
    makers = [route_step, alternatives_step, reach_step, batch_step]
    steps = [rng.choices(makers, [46, 20, 15, 19])[0](rng, net)
             for _ in range(rng.randint(1, 3) if failing else rng.randint(3, 6))]
    kind = net.theme
    if failing:
        files[BAD_NETWORK] = bad_network(rng, net)
        files[BAD_QUERIES] = bad_queries(rng, net)
        error = rng.choices(["network", "queries", "usage", "stop", "missing"], [45, 14, 22, 15, 4])[0]
        kind = f"error-{error}"
        for _ in range(rng.choice([1, 2])):
            if error == "network":
                steps.append(bad_file_step(rng, net))
            elif error == "queries":
                steps.append(["batch", NETWORK, BAD_QUERIES])
            elif error == "usage":
                steps.append(bad_arguments(rng, net))
            elif error == "stop":
                steps.append(bad_stop(rng, net))
            else:
                one, two = net.ends()
                steps.append(rng.choice([["route", "missing.txt", one, "nowhere"],
                                         ["reach", "missing.txt", one, "9"],
                                         ["batch", NETWORK, "missing.txt"]]))
    return {"files": files, "steps": [{"args": args, "stdin": None} for args in steps], "kind": kind}


FIXED = re.compile(r"usage: |error: line [0-9]+: |error: queries line [0-9]+: |error: unknown stop "
                   r"|error: via stop |error: ")


def stderr_key(text: str) -> str:
    """The fixed start of the one error line, plus a mark when there is not exactly one line."""
    found = FIXED.match(text)
    if not found:
        return ""
    extra = text.removesuffix("\n").count("\n")
    return found.group() + (f"[{extra} more lines]" if extra else "")
