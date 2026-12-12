"""Bounded exhaustive trace exploration of the real serialized broker.
Depth 5, one tile, two principals, two weight versions, queue bound 2.
No fairness, concurrency, real persistence or unbounded proof is claimed.
"""
from copy import deepcopy
from reference.cim import Broker, Rejected


def snapshot(b):
    return repr((b.tiles, b.pending, b.serial))


def check(depth=5):
    visits = transitions = rejected = 0

    def walk(b, caps, tickets, expected, remaining):
        nonlocal visits, transitions, rejected
        visits += 1
        if len(b.pending) > 2:
            raise AssertionError("queue bound")
        for serial, (ticket, weights, inputs) in b.pending.items():
            if serial != ticket.serial or b.tiles[0].owner != ticket.capability.owner:
                raise AssertionError("lease owner changed")
            if weights[0][0] * inputs[0] != expected[serial]:
                raise AssertionError("snapshot changed")
        if b.tiles[0].owner is None and (b.pending or b.tiles[0].weights):
            raise AssertionError("free tile retains live resources")
        if not remaining:
            return
        actions = [("allocate", p, w) for p in ("a", "b") for w in (1, 2)]
        for i in range(len(caps)):
            for p in ("a", "b"):
                actions.extend([("submit", p, i), ("release", p, i), ("upgrade", p, i)])
        for i in range(len(tickets)):
            for p in ("a", "b"):
                actions.append(("finish", p, i))
        for op, p, arg in actions:
            n, c, t, e = deepcopy((b, caps, tickets, expected))
            before = snapshot(n)
            transitions += 1
            try:
                if op == "allocate":
                    c.append(n.allocate(p, [[arg]]))
                elif op == "submit":
                    new = n.submit(p, c[arg], [3])
                    t.append(new)
                    e[new.serial] = n.tiles[0].weights[0][0] * 3
                elif op == "release":
                    n.release(p, c[arg])
                elif op == "upgrade":
                    c.append(n.upgrade(p, c[arg], [[3 - n.tiles[0].weights[0][0]]] if n.tiles[0].weights else [[1]]))
                else:
                    result = n.finish(p, t[arg])
                    if result != (e.pop(t[arg].serial),):
                        raise AssertionError("wrong generation result")
            except Rejected:
                rejected += 1
                if snapshot(n) != before:
                    raise AssertionError("rejection mutated broker")
                continue
            walk(n, c, t, e, remaining - 1)

    walk(Broker(1, 2), [], [], {}, depth)
    print(f"BOUNDED_REFERENCE_OK depth={depth} states={visits} transitions={transitions} rejected={rejected}")
    return visits, transitions, rejected


if __name__ == "__main__":
    check()
