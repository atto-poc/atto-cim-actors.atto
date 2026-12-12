# Atto CIM actors

An actor-oriented compute-in-memory proof of concept, starting with MRAM crossbars and a portable reference model. No physical MRAM device or analog accuracy is claimed.

## Run
From the repository root with Python 3.11+:
```sh
python -m unittest discover -s tests -v
python -m formal.check
python -m reference.demo
```
The Python implementation is a **host reference**, not Atto guest execution. The Atto package contains a fixed-size arithmetic fixture and an isolated actor sketch; compile/run qualification is pending. CI independently runs the host tests and bounded lifecycle exploration.

## Contract
A trusted broker grants a tile to one actor principal. Signed int8 weights and activations produce exact int32 outputs in the digital model (at most 256 columns); no implicit saturation or approximate substitution. Generation capabilities become stale on release or publication. Submitted commands lease immutable weight snapshots; upgrades may publish new weights while old commands remain valid. Release is denied while any command remains in flight. Finishing a command consumes its one-shot ticket. Rejected operations leave state unchanged.

Actor identities in the host model are trusted caller labels, not authenticated identities. The broker is single-threaded: its calls are serialized mailbox turns. Python introspection is not a security boundary. No real DMA, NVM durability, secure physical erasure, or nonblocking driver is implemented.

## Layout
- `reference/`: runnable serialized broker and two-stage inference example.
- `src/`: Atto exact integer kernel and prospective isolated actor integration.
- `tests/`: arithmetic, ownership, invalid input, generation and replay tests.
- `formal/`: bounded exhaustive lifecycle exploration using the executable reference.
- `docs/architecture.md`: hardware abstraction, fault model and next milestones.
- `BACKENDS.json`: explicit execution status per compiler.

## Qualification
Host CI is a reference check only. Native Atto, HDL, ASIC, FPGA and physical MRAM must be qualified independently. A successful host test does not certify hardware isolation or compiler/runtime parity.

## Native reference adapter

The C17 broker in `native/` adds thread-safe generation snapshots, one-shot command settlement and bounded resources. See [native ABI and qualification](docs/native.md). This remains CPU software, not MRAM hardware or compiled Atto guest execution.

## Guest and forced-overlap qualification

See [guest qualification](docs/guest.md) for the independent scalar Atto actor fixture and fail-closed LLVM runner. The native C test now forces actual generation overlap between output rows. The abstract concurrent model is executable via `python -m formal.concurrent_lifecycle`.

## Persistent weight reference

The POSIX [two-bank weight store](docs/persistence.md) validates committed generations and rejects stale publishers. It is exercised by process-exit injection and competing-writer tests in the existing reference workflow; physical MRAM, durable actor mailboxes and native broker integration remain separate work.

## Persistent native coordinator

The POSIX host coordinator loads committed weights into the real C17 broker, holds the store lock, reserves a durable per-store runtime epoch and fences admission on ambiguous publication. See [integration contract and executed evidence](docs/coordinator.md). It is not an Atto guest adapter or persistent mailbox.
