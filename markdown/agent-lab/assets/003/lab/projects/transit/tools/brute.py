"""Cross-check the transit references against brute-force path enumeration."""
import importlib.util, random, sys
L = "/home/manushev/GitHub/python/medium-python-articles/markdown/agent-lab/assets/003/lab/projects/transit/reference/"
def load(phase):
    spec = importlib.util.spec_from_file_location("m"+phase, L+phase+"/main.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
p1, p2 = load("phase1"), load("phase2")

def gen(rng, labeled):
    n = rng.randint(2, 7)
    pool = ["a","B","b","S9","S10","Z","_x","a-1","A"]
    ids = rng.sample(pool, n)
    lines = [f"stop {i}" for i in ids]
    lab = ["L1","L2","M","walk"]
    for _ in range(rng.randint(0, 14)):
        a, b = rng.sample(ids, 2)
        kind = rng.choice(["link","link","both"])
        m = rng.choice([1,2,3,4,5,10**12]) if rng.random()<0.1 else rng.randint(1,6)
        extra = f" {rng.choice(lab)}" if labeled and rng.random() < 0.6 else ""
        lines.append(f"{kind} {a} {b} {m}{extra}")
    for _ in range(rng.randint(0,2)):
        a, b = rng.sample(ids, 2); lines.insert(rng.randint(0,len(lines)), f"close {a} {b}")
    if labeled and rng.random()<0.8:
        lines.append(f"transfer {rng.randint(0,4)}")
    rng.shuffle(lines)
    return ids, "\n".join(lines)+"\n"

def brute(net, src, dst, avoid, phase2):
    best = None
    def dfs(u, path, labels, cost, arrived, seen):
        nonlocal best
        if u == dst:
            key = (cost, len(labels), tuple(net.ids[x] for x in path), tuple(labels)) if phase2 else (cost, len(labels), tuple(net.ids[x] for x in path))
            if best is None or key < best: best = key
            return
        if u != src and u in avoid: return
        for e in net.out[u]:
            if phase2: v, lab, w = e; pen = net.penalty(arrived, lab)
            else: v, w = e; lab = 0; pen = 0
            if v in seen: continue
            seen.add(v); path.append(v); labels.append(lab)
            dfs(v, path, labels, cost+w+pen, lab, seen)
            seen.discard(v); path.pop(); labels.pop()
    dfs(src, [src], [], 0, -1, {src})
    return best

rng = random.Random(int(sys.argv[1]) if len(sys.argv)>1 else 1)
checked = 0
for it in range(4000):
    phase2 = it % 2 == 1
    mod = p2 if phase2 else p1
    ids, text = gen(rng, phase2)
    try: net = mod.parse_network(text)
    except mod.Failure: continue
    for _ in range(4):
        src, dst = rng.choice(range(len(ids))), rng.choice(range(len(ids)))
        avoid = set(rng.sample(range(len(ids)), rng.randint(0,2)))
        b = brute(net, src, dst, avoid, phase2)
        r = mod.best_route(net, src, dst, avoid)
        assert b == r, (text, src, dst, avoid, b, r)
        t = mod.fastest_totals(net, src, dst, avoid)
        assert (b is None) == (dst not in t), (text,)
        if b: assert t[dst] == (b[0], b[1]), (text, t[dst], b)
        # reach: brute over all targets without avoid
        tot = mod.fastest_totals(net, src, None, set(), 7)
        for d in range(len(ids)):
            bb = brute(net, src, d, set(), phase2)
            exp = bb[0] if bb and bb[0] <= 7 else None
            got = tot[d][0] if d in tot else None
            assert exp == got, (text, src, d, exp, got)
        checked += 1
print("checked", checked)
