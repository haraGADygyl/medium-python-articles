"""Cross-check the phase 3+ transit references against brute-force route enumeration.

    python3 brute_chain.py PHASE [SEED]

Enumerates every route that never repeats a state (stop, arriving label) within one via leg,
with every choice of label per step, times each by taking every link at its earliest departure, and compares the
best one (and reach/batch totals, and alternatives) with the reference's search.
"""
import importlib.util
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(phase: int):
    spec = importlib.util.spec_from_file_location(f"ref{phase}", ROOT / f"reference/phase{phase}/main.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gen(rng: random.Random, phase: int) -> tuple[list[str], str]:
    n = rng.randint(2, 6)
    ids = rng.sample(["a", "B", "b", "S9", "S10", "Z", "_x", "A"], n)
    lines = [f"stop {i}" for i in ids]
    for _ in range(rng.randint(0, 12)):
        a, b = rng.sample(ids, 2)
        kind = rng.choice(["link", "link", "both"])
        extra = ""
        if rng.random() < 0.6:
            extra += f" {rng.choice(['L1', 'L2', 'M'])}"
        if rng.random() < 0.5:
            extra += f" @{rng.randint(1, 6)}" + (f"+{rng.randint(0, 12)}" if rng.random() < 0.7 else "")
        lines.append(f"{kind} {a} {b} {rng.randint(1, 6)}{extra}")
    for _ in range(rng.randint(0, 1)):
        a, b = rng.sample(ids, 2)
        lines.append(f"close {a} {b}")
    if phase >= 6:
        for _ in range(rng.randint(0, 3)):
            t1 = rng.randint(0, 15)
            t2 = t1 + rng.randint(1, 8)
            if rng.random() < 0.6:
                a, b = rng.sample(ids, 2)
                lines.append(f"close {a} {b} from {t1} to {t2}")
            elif any(" L1" in line for line in lines):
                lines.append(f"suspend L1 from {t1} to {t2}")
    if rng.random() < 0.8:
        lines.append(f"transfer {rng.randint(0, 4)}")
    if phase >= 4:
        for stop in rng.sample(ids, rng.randint(0, 2)):
            lines.append(f"interchange {stop} {rng.randint(0, 6)}")
    rng.shuffle(lines)
    return ids, "\n".join(lines) + "\n"


class Brute:
    def __init__(self, mod, net, phase: int) -> None:
        self.mod, self.net, self.phase = mod, net, phase

    def step(self, here: int, label: int, time: int, arrived: int) -> dict[int, int]:
        """Earliest arrival at each neighbour on `label`."""
        best: dict[int, int] = {}
        if self.phase >= 4:
            ready = self.net.ready(time, here, arrived, label)
        else:
            ready = self.net.ready(time, arrived, label)
        for link in self.net.out[here]:
            if link[1] != label:
                continue
            got = arrive_by(self.mod, self.net, here, link, ready)
            if link[0] not in best or got < best[link[0]]:
                best[link[0]] = got
        return best

    def routes(self, src: int, dst: int, avoid: set[int], start: int, vias: list[int] | None = None):
        """Yield (arrival, transfers, links, stops, labels) of every candidate route."""
        vias = vias or []
        labels_all = sorted({link[1] for out in self.net.out for link in out})
        first_layer = 1 if vias and vias[0] == src else 0
        out = []

        def dfs(stop, layer, time, arrived, path, labels, seen, transfers):
            if stop == dst and layer == len(vias):
                out.append((time, transfers, len(labels), tuple(self.net.ids[s] for s in path), tuple(labels)))
                return
            if stop in avoid and stop not in (src, dst):
                return
            for label in labels_all:
                for target, got in self.step(stop, label, time, arrived).items():
                    new_layer = layer + (1 if layer < len(vias) and vias[layer] == target else 0)
                    # A route may revisit a stop (per-stop transfer times can make that pay),
                    # but never a state (stop, arriving label, leg): that is always worse.
                    state = (target, label)
                    if new_layer == layer and state in seen:
                        continue
                    new_seen = {state} if new_layer != layer else seen | {state}
                    change = 0 if arrived in (-1, label) else 1
                    dfs(target, new_layer, got, label, path + [target], labels + [label], new_seen,
                        transfers + change)

        dfs(src, first_layer, start, -1, [src], [], {(src, -1)}, 0)
        return out


def arrive_by(mod, net, here, link, ready):
    """Arrival over `link` (an entry of net.out[here]) leaving no earlier than `ready`."""
    if hasattr(mod, "link_departure"):
        return mod.link_departure(net, link, ready) + link[2]
    return mod.next_departure(ready, link[3], link[4]) + link[2]


def check_best_route(mod, phase, net, src, dst, avoid, start, limit, vias):
    if phase == 3:
        return mod.best_route(net, src, dst, avoid, start)
    if phase == 4:
        return mod.best_route(net, src, dst, avoid, start, limit)
    return mod.best_route(net, src, dst, avoid, start, limit, vias)


def check_totals(mod, phase, net, src, dst, avoid, start, limit, vias):
    if phase == 3:
        got = mod.fastest_totals(net, src, dst, avoid, start)
    elif phase == 4:
        got = mod.fastest_totals(net, src, dst, avoid, start, limit)
    else:
        got = mod.fastest_totals(net, src, dst, avoid, start, limit, vias)
    return got.get(dst)


def check_reach(mod, phase, net, src, start, budget, limit):
    if phase == 3:
        got = mod.fastest_totals(net, src, None, set(), start, budget=budget)
    elif phase == 4:
        got = mod.fastest_totals(net, src, None, set(), start, limit, budget=budget)
    else:
        got = mod.fastest_totals(net, src, None, set(), start, limit, [], budget=budget)
    return {stop: total[0] for stop, total in got.items()}


def key(phase: int, r):
    arrival, transfers, links, stops, labels = r
    return (arrival, transfers, links, stops, labels) if phase >= 4 else (arrival, links, stops, labels)


def main() -> None:
    phase = int(sys.argv[1])
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    mod = load(phase)
    checked = 0
    for _ in range(int(sys.argv[3]) if len(sys.argv) > 3 else 1500):
        ids, text = gen(rng, phase)
        try:
            net = mod.parse_network(text)
        except mod.Failure:
            continue
        brute = Brute(mod, net, phase)
        for _ in range(3):
            src, dst = rng.randrange(len(ids)), rng.randrange(len(ids))
            avoid = set(rng.sample(range(len(ids)), rng.randint(0, 1)))
            start = rng.randint(0, 9)
            limit = rng.choice([None, None, 0, 1]) if phase >= 4 else None
            vias = [rng.randrange(len(ids)) for _ in range(rng.randint(0, 2))] if phase >= 5 else []
            vias = [v for v in vias if v not in avoid]
            cands = [r for r in brute.routes(src, dst, avoid, start, vias)
                     if limit is None or r[1] <= limit]
            best = min((key(phase, r) for r in cands), default=None)
            got = check_best_route(mod, phase, net, src, dst, avoid, start, limit, vias)
            assert best == got, (text, ids[src], ids[dst], avoid, start, limit, vias, best, got)
            totals = check_totals(mod, phase, net, src, dst, avoid, start, limit, vias)
            if best is None:
                assert totals is None, (text, totals)
            else:
                expect = (best[0] - start, best[2], best[1]) if phase >= 4 else (best[0] - start, best[1])
                assert totals == expect, (text, ids[src], ids[dst], avoid, start, limit, vias, totals, expect)
            if phase >= 5 and not vias:
                k = rng.randint(1, 5)
                seen = {}
                for r in cands:
                    if len(set(r[3])) != len(r[3]):
                        continue  # alternatives never visit a stop twice
                    kk = key(phase, r)
                    ident = (r[3], r[4])
                    if ident not in seen or kk < seen[ident]:
                        seen[ident] = kk
                expect_alt = sorted(seen.values())[:k]
                got_alt = mod.alternatives(net, src, dst, avoid, start, limit, k)
                assert expect_alt == got_alt, (text, ids[src], ids[dst], avoid, start, limit, k, expect_alt, got_alt)
            # reach: earliest arrival per stop within budget (no avoid)
            reach_cands = {}
            for d in range(len(ids)):
                rs = [r for r in brute.routes(src, d, set(), start) if limit is None or r[1] <= limit]
                if rs:
                    reach_cands[d] = min(r[0] for r in rs) - start
            budget = rng.randint(0, 12)
            expect_reach = {d: m for d, m in reach_cands.items() if m <= budget}
            got_reach = check_reach(mod, phase, net, src, start, budget, limit)
            assert got_reach == expect_reach, (text, ids[src], start, budget, limit, got_reach, expect_reach)
            checked += 1
    print(f"phase {phase}: checked {checked}")


if __name__ == "__main__":
    main()
