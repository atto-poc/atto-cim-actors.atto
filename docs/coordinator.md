# Persistent native coordinator

The host adapter binds the actual compiled C17 ABI via ctypes. One coordinator owns the existing store flock for its lifetime; direct WeightStore operations must not be called until it closes, and a second coordinator fails immediately. The library path, directory and principal are trusted supervisor inputs. Calls are serialized, so this does not introduce asynchronous guest scheduling. Do not fork with an open coordinator. Test-only fault hooks are trusted and must not reenter the coordinator.

Startup reads and validates committed weights, durably reserves a new monotonically increasing per-store runtime epoch, then allocates a native tile. Epochs are scoped to the trusted store; deleting or rolling back its files is outside the model. Native tickets stay inside the host adapter; the public Python ticket is matched by object identity, not serialized or trusted as remote authority. An old ticket cannot be used after restart. Persisted weights and native generation counters are separate; each output is labelled with its persistent weight generation at admission.

An upgrade validates the expected generation and dimensions, fences calls, commits the inactive bank/manifest, publishes weights to the native broker and only then unfences and acknowledges. If any exception occurs after starting publication, the instance remains fenced even if the manifest was not replaced. Closing discards queued jobs; reopening reloads the durable authority. A successful upgrade preserves already-admitted native snapshots. Uncertain queued work is not durable and is never silently replayed. No exactly-once durable execution claim.

## Executed local evidence

GCC C17 O2 shared library built from native/cim.c (3231074810fe78fb9cc6efbc5b20f46bca0c5929) and native/cim.h (3e04c2bfb67d105e5b509040721a74b6af3e559a).
Four native-persistence tests passed: eight forced child exits, four injected ambiguous exceptions, old/new generation outputs, restart/epoch and replay rejection, second coordinator refusal, malformed/exhausted epoch and input bounds. Eleven pre-existing host tests passed after the store refactor. Run:

```sh
gcc -std=c17 -O2 -Wall -Wextra -Werror -pthread -shared -fPIC native/cim.c -o /tmp/libcim.so
PYTHONPATH=. python3 tests/native_persistence.py /tmp/libcim.so -v
python3 -m unittest discover -s tests -v
```

No physical power-loss tests, durable mailbox, multi-process distributed lease, authenticated Atto principal or real device DMA. The host integration is synchronous and single-tile. The disk lock is advisory and assumes cooperating processes, trusted directory/library, atomic rename, successful fsync and no external rollback. A process crash does not test physical media durability.
