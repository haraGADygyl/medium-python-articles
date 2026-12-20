"""How often do 50 pods end up with the same worker ID when the ID is derived
from something the pod already has? 100,000 simulated deployments each.

  hash: crc32 of a Deployment-style pod name, mod 1024
  ip:   the low 10 bits of the pod IP, pods spread over 12 nodes of a
        20-node cluster, each node handing out addresses from its own /24,
        starting at .2 (what most CNI plugins do)
"""
import random
import string
import zlib

PODS = 50
TRIALS = 100_000
rng = random.Random(14)
ALPHABET = string.ascii_lowercase + string.digits


def pod_name() -> str:
    """idgen-<replicaset hash>-<5 random chars>, like a Deployment's pods."""
    rs = "".join(rng.choices(ALPHABET, k=10))
    suffix = "".join(rng.choices(ALPHABET, k=5))

    return f"idgen-{rs}-{suffix}"


def by_hash() -> list[int]:
    return [zlib.crc32(pod_name().encode()) % 1024 for _ in range(PODS)]


def by_ip() -> list[int]:
    """10.244.<node>.<host>: each node hands out .2, .3, ... in order, and
    already runs between 5 and 40 other pods."""
    nodes = rng.sample(range(20), 12)
    next_host = {n: 2 + rng.randint(5, 40) for n in nodes}
    ids = []

    for _ in range(PODS):
        node = rng.choice(nodes)
        host = next_host[node]
        next_host[node] += 1
        ids.append(((node & 0b11) << 8) | host)   # low 10 bits of the IP

    return ids


for name, scheme in (("crc32(pod name) % 1024", by_hash),
                     ("low 10 bits of pod IP", by_ip)):
    clashed = sum(len(set(ids)) < PODS
                  for ids in (scheme() for _ in range(TRIALS)))
    print(f"{name:<24} {PODS} pods: {clashed / TRIALS:6.1%} of "
          f"{TRIALS:,} deployments have two pods on one worker ID")
