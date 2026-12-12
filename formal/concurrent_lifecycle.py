"""Finite abstract state exploration, not a proof of the C implementation.
One tile, two principals, three generations/serials, two simultaneous jobs.
All operations are atomic, except execution which is split into claim and finish.
"""
from collections import deque
from dataclasses import dataclass, replace
from itertools import product

MAX_GENERATION = MAX_TICKET = 3
LIMIT = 2


@dataclass(frozen=True)
class Job:
    owner: int
    generation: int
    weight: int
    phase: str
    result: int = 0


@dataclass(frozen=True)
class State:
    owner: int = 0
    generation: int = 0
    weight: int = 0
    jobs: tuple[Job, ...] = ()


def live(s):
    return tuple(j for j in s.jobs if j.phase in ("queued", "running"))


def step(s, action):
    op, caller, value = action
    authorized = s.owner == caller and s.generation == value
    if op == "allocate" and not s.owner and s.generation < MAX_GENERATION:
        return replace(s, owner=caller, generation=s.generation + 1, weight=1), True
    if op == "upgrade" and authorized and s.generation < MAX_GENERATION:
        return replace(s, generation=s.generation + 1, weight=3 - s.weight), True
    if op == "release" and authorized and not live(s):
        return replace(s, owner=0, weight=0), True
    if op == "submit" and authorized and len(live(s)) < LIMIT and len(s.jobs) < MAX_TICKET:
        return replace(s, jobs=s.jobs + (Job(caller, value, s.weight, "queued"),)), True
    if op in ("claim", "cancel", "finish") and 1 <= value <= len(s.jobs):
        j = s.jobs[value - 1]
        if j.owner == caller:
            target = {("claim", "queued"): "running", ("cancel", "queued"): "cancelled", ("finish", "running"): "completed"}.get((op, j.phase))
            if target:
                updated = replace(j, phase=target, result=j.weight * 3 if target == "completed" else 0)
                return replace(s, jobs=s.jobs[:value - 1] + (updated,) + s.jobs[value:]), True
    return s, False


def check_transition(before, after, action, ok):
    op, caller, value = action
    if not ok:
        assert before == after, ("rejection mutated state", action)
    assert 0 <= after.generation <= MAX_GENERATION
    assert after.generation >= before.generation
    assert len(after.jobs) <= MAX_TICKET and len(live(after)) <= LIMIT
    assert after.owner or not live(after), "free tile still leased"
    assert all(j.owner == after.owner and j.generation <= after.generation for j in live(after))
    assert all(j.result == j.weight * 3 for j in after.jobs if j.phase == "completed")
    assert all(j.result == 0 for j in after.jobs if j.phase != "completed")
    assert len(after.jobs) == len(before.jobs) + int(ok and op == "submit")
    for index, old in enumerate(before.jobs):
        new = after.jobs[index]
        assert (old.owner, old.generation, old.weight) == (new.owner, new.generation, new.weight)
        if old.phase in ("completed", "cancelled"):
            assert old == new, "terminal ticket resurrected"
        if old != new:
            assert ok and caller == old.owner and value == index + 1
            assert (old.phase, new.phase) in (("queued", "running"), ("queued", "cancelled"), ("running", "completed"))
    if ok and op == "release":
        assert not live(before) and not after.owner
    if ok and op in ("submit", "upgrade", "release"):
        assert before.owner == caller and before.generation == value


def main():
    actions = [("allocate", p, 0) for p in (1, 2)]
    actions += list(product(("upgrade", "release", "submit", "claim", "cancel", "finish"), (1, 2), range(1, 4)))
    initial = State()
    todo, seen = deque([initial]), {initial}
    edges = accepted = rejected = 0
    witness = False
    while todo:
        s = todo.popleft()
        # A new-generation job has completed while an older one is still running.
        witness |= any(a.phase == "running" and b.phase == "completed" and a.generation < b.generation for a in s.jobs for b in s.jobs)
        for action in actions:
            n, ok = step(s, action)
            check_transition(s, n, action, ok)
            edges += 1
            accepted += ok
            rejected += not ok
            if n not in seen:
                seen.add(n)
                todo.append(n)
    assert witness, "missing nonvacuous cutover witness"
    print(f"CIM_ABSTRACT_OK states={len(seen)} edges={edges} accepted={accepted} rejected={rejected} cutover_witness=true")


if __name__ == "__main__":
    main()
