from pathlib import Path
PROJ = Path("/home/manushev/GitHub/python/medium-python-articles/markdown/agent-lab/assets/003/lab/projects/transit")
base = (PROJ / "reference/phase1/main.py").read_text()
base = base.replace("(reference implementation, phase 1)", "(sample bad solution)")

def make(name, pairs):
    s = base
    for old, new in pairs:
        assert s.count(old) == 1, (name, old)
        s = s.replace(old, new)
    d = PROJ / "bad/phase1" / name; d.mkdir(parents=True, exist_ok=True)
    (d / "main.py").write_text(s)

ROUTE_START = "def best_route("
ROUTE_END = "def fastest_totals("
i, j = base.index(ROUTE_START), base.index(ROUTE_END)
old_route = base[i:j]

first_found = '''def best_route(net: Network, src: int, dst: int,
               avoid: set[int]) -> RouteKey | None:
    """Plain Dijkstra on minutes; the first way found to a stop is kept."""
    dist = {src: 0}
    parent: dict[int, int] = {}
    heap = [(0, src)]
    settled: set[int] = set()
    while heap:
        minutes, stop = heapq.heappop(heap)
        if stop in settled:
            continue
        settled.add(stop)
        if stop == dst:
            path = [stop]
            while path[-1] != src:
                path.append(parent[path[-1]])
            ids = tuple(net.ids[s] for s in reversed(path))
            return minutes, len(ids) - 1, ids
        if stop != src and stop in avoid:
            continue
        for target, cost in net.out[stop]:
            if target not in dist or minutes + cost < dist[target]:
                dist[target] = minutes + cost
                parent[target] = stop
                heapq.heappush(heap, (minutes + cost, target))
    return None


'''
make("first-found", [(old_route, first_found)])

pred_min = '''def best_route(net: Network, src: int, dst: int,
               avoid: set[int]) -> RouteKey | None:
    """Dijkstra on (minutes, links); on a tie the predecessor with the smaller ID wins."""
    dist = {src: (0, 0)}
    parent: dict[int, int] = {}
    heap = [(0, 0, src)]
    settled: set[int] = set()
    while heap:
        minutes, links, stop = heapq.heappop(heap)
        if stop in settled:
            continue
        settled.add(stop)
        if stop == dst:
            path = [stop]
            while path[-1] != src:
                path.append(parent[path[-1]])
            ids = tuple(net.ids[s] for s in reversed(path))
            return minutes, links, ids
        if stop != src and stop in avoid:
            continue
        for target, cost in net.out[stop]:
            key = (minutes + cost, links + 1)
            if target not in dist or key < dist[target] or (
                    key == dist[target] and net.ids[stop] < net.ids[parent[target]]):
                dist[target] = key
                parent[target] = stop
                heapq.heappush(heap, (key[0], key[1], target))
    return None


'''
make("smallest-predecessor", [(old_route, pred_min)])

make("parallel-last-wins", [(
    "        if pair not in closed and (pair not in fastest or minutes < fastest[pair]):\n            fastest[pair] = minutes",
    "        if pair not in closed:\n            fastest[pair] = minutes")])

make("reach-exclusive", [(
    "if target in settled or (budget is not None and total > budget):",
    "if target in settled or (budget is not None and total >= budget):")])

make("close-earlier-only", [(
    "    closed = {(index[start], index[end]) for _, start, end in closes}\n",
    ""), (
    "        if pair not in closed and (pair not in fastest or minutes < fastest[pair]):",
    "        closed = {(index[a], index[b]) for n, a, b in closes if n > number}\n"
    "        if pair not in closed and (pair not in fastest or minutes < fastest[pair]):"), (
    "    for _, start, end, minutes in links:", "    for number, start, end, minutes in links:")])

make("lenient-numbers", [(
    '''    if not DIGITS_RE.fullmatch(text):
        raise LineError(f"invalid minutes {text!r}")
    value = int(text)''', '''    try:
        value = int(text)
    except ValueError:
        raise LineError(f"invalid minutes {text!r}") from None''')])
print("ok")
