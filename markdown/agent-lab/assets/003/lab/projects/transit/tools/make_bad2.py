from pathlib import Path
PROJ = Path("/home/manushev/GitHub/python/medium-python-articles/markdown/agent-lab/assets/003/lab/projects/transit")
base = (PROJ / "reference/phase2/main.py").read_text()
base = base.replace("(reference implementation, phase 2: lines)", "(sample bad solution, phase 2)")

def make(name, pairs):
    s = base
    for old, new in pairs:
        assert s.count(old) == 1, (name, old)
        s = s.replace(old, new)
    d = PROJ / "bad/phase2" / name; d.mkdir(parents=True, exist_ok=True)
    (d / "main.py").write_text(s)

# 1. Searches over stops only: the arriving line is whatever reached the stop first.
make("stop-only-state", [
    ("    best: dict[tuple[int, int], RouteKey] = {(src, START): start}",
     "    best: dict[int, RouteKey] = {src: start}"),
    ("    settled: set[tuple[int, int]] = set()\n    while heap:\n        minutes, links, path, labels, stop, arrived = heapq.heappop(heap)\n        if (stop, arrived) in settled:\n            continue\n        settled.add((stop, arrived))",
     "    settled: set[int] = set()\n    while heap:\n        minutes, links, path, labels, stop, arrived = heapq.heappop(heap)\n        if stop in settled:\n            continue\n        settled.add(stop)"),
    ("            state = (target, label)\n            if state in settled:",
     "            state = target\n            if state in settled:"),
    ("    width = len(net.lines) + 1  # state number = stop * width + (label + 1)",
     "    width = 1"),
    ("        state = stop * width + arrived + 1\n", "        state = stop\n"),
    ("            next_state = target * width + label + 1\n", "            next_state = target\n"),
    ("    best = {src * width: (0, 0)}", "    best = {src: (0, 0)}"),
])

# 2. close only removes walking links (the closed set was built before lines existed).
make("close-walking-only", [(
    "        if pair in closed:\n            continue",
    "        if pair in closed and link.line is None:\n            continue")])

# 3. Regression: the parser now applies close only to links declared before it.
make("close-earlier-only", [(
    "    closed = {(index[start], index[end]) for _, start, end in closes}\n", ""), (
    "        if pair in closed:\n            continue",
    "        closed = {(index[a], index[b]) for n, a, b in closes if n > link.number}\n"
    "        if pair in closed:\n            continue")])

# 4. Uses the line name "walk" for walking links.
make("walk-as-line-name", [(
    '    line_names = ["", *sorted({link.line for link in links if link.line is not None})]',
    '    for link in links:\n        if link.line is None:\n            link.line = "walk"\n'
    '    line_names = ["", *sorted({link.line for link in links if link.line is not None})]'), (
    '            rows.append(f"walk: {stops}" if label == WALK else f"ride {net.lines[label]}: {stops}")',
    '            name = net.lines[label]\n'
    '            rows.append(f"walk: {stops}" if name == "walk" else f"ride {name}: {stops}")'), (
    "    if any(label != WALK for label in labels):",
    '    if any(net.lines[label] != "walk" for label in labels):')])

# 5. Regression: keeps phase 1's "one fastest link per pair", dropping the other lines.
make("one-link-per-pair", [(
    "        key = (*pair, WALK if link.line is None else label_of[link.line])\n"
    "        if key not in fastest or link.minutes < fastest[key]:\n"
    "            fastest[key] = link.minutes",
    "        label = WALK if link.line is None else label_of[link.line]\n"
    "        same = [k for k in fastest if k[:2] == pair]\n"
    "        if not same:\n"
    "            fastest[(*pair, label)] = link.minutes\n"
    "        elif link.minutes < fastest[same[0]]:\n"
    "            del fastest[same[0]]\n"
    "            fastest[(*pair, label)] = link.minutes")])

# 6. Tie-break rule 2 counts transfers before links.
make("fewest-transfers", [(
    "            key: RouteKey = (minutes + cost + net.penalty(arrived, label), links + 1,\n"
    "                             path + (net.ids[target],), labels + (label,))",
    "            changes = links + (1 if arrived not in (START, label) else 0) * 1000\n"
    "            key: RouteKey = (minutes + cost + net.penalty(arrived, label), changes + 1,\n"
    "                             path + (net.ids[target],), labels + (label,))"), (
    "        if stop == dst:\n            return minutes, links, path, labels",
    "        if stop == dst:\n            return minutes, len(labels), path, labels")])
print("ok")
