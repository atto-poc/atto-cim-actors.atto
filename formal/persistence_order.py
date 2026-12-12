"""Finite crash-order model, not a proof of the filesystem or implementation.

A synced file has complete contents. A rename before directory fsync may
survive a power loss or disappear; once directory fsync succeeds it survives.
One writer; no corruption, rollback attack, or concurrent hardware access.
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Disk:
    banks: tuple = (None, None)
    manifest: tuple | None = None


def put(disk, bank, generation):
    banks = list(disk.banks)
    banks[bank] = generation
    return replace(disk, banks=tuple(banks))


def recover(disk):
    if disk.manifest is None:
        return 0
    bank, generation = disk.manifest
    if disk.banks[bank] != generation:
        raise ValueError("manifest points to incomplete bank")
    return generation


def cuts(disk, unsafe=False):
    generation = recover(disk) + 1
    bank = 0 if disk.manifest is None else 1 - disk.manifest[0]
    staged = put(disk, bank, generation)
    committed = replace(staged, manifest=(bank, generation))
    yield "bank file synced", disk, False
    yield "bank rename not directory-synced", disk, False
    yield "bank rename not directory-synced", staged, False
    yield "bank directory synced", staged, False
    yield "manifest file synced", staged, False
    yield "manifest rename not directory-synced", staged, False
    yield "manifest rename not directory-synced", committed, False
    if unsafe:
        # If the manifest can persist before the replacement bank, the two
        # directory entries can disagree after a power failure.
        yield "missing bank barrier", replace(disk, manifest=(bank, generation)), False
    yield "manifest directory synced", committed, True


def explore(rounds=5):
    states = {Disk()}
    cases = 0
    for _ in range(rounds):
        following = set()
        for disk in states:
            old = recover(disk)
            for stage, after, acknowledged in cuts(disk):
                actual = recover(after)
                assert actual in (old, old + 1), (stage, disk, after)
                assert not acknowledged or actual == old + 1, (stage, disk, after)
                following.add(after)
                cases += 1
        states = following
    counterexample = None
    for stage, after, _ in cuts(Disk(), unsafe=True):
        try:
            recover(after)
        except ValueError:
            counterexample = stage
    assert counterexample == "missing bank barrier", "mutation test not sensitive"
    print(f"PERSISTENCE_MODEL_OK rounds={rounds} cases={cases} final_states={len(states)} mutation_counterexample={counterexample!r}")
    return cases, len(states)


if __name__ == "__main__":
    explore()
