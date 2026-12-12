# Crash-consistent weight publication: POSIX host reference

Each store uses two banks and one canonical versioned manifest. Under an exclusive cooperating-process flock, a writer validates shape and expected generation, writes and fsyncs the inactive bank, atomically renames it, fsyncs the directory, then writes/fsyncs/renames the manifest and fsyncs the directory again. The manifest is the only commit authority. Recovery validates the selected bank's generation, SHA-256 checksum and signed-int8 shape; a malformed committed bank fails closed rather than guessing from an older bank. A stale publisher fails without changing committed state. An acknowledgement is returned only after the final directory sync.

The store expects an existing trusted POSIX directory, local filesystem semantics, cooperating writers and a functioning storage stack. The checksum is integrity detection, not authentication. This is not a rollback-proof store or a sandbox; malicious file replacement, path attacks, deletion, real power cuts and hardware flush ordering are outside the tested model. An exception after manifest rename may indicate an ambiguous commit and requires reopening before retrying. No mailbox, actor identity, durable ticket, native broker linkage or physical MRAM is persisted by this module.

## Local qualification

Run `python -m unittest discover -s tests -p test_persistence.py -v` from the root. Four test methods passed on local Python 3.13: 12 forced process exits at six publication boundaries during initialization and upgrade, 16 simultaneous publisher races, two corruption cases and generation/shape/input rejection plus reopen checks. Test exits use os._exit and do not simulate loss of OS page cache or disk power. Exact locally tested Git blobs: persistence.py 0cd98f202cf70c0425c0ccc86d49366983cc6f38; test_persistence.py 1dd599632a8aa213324246719f0e2b220e0444e8.

## Next gate

Introduce a coordinator connecting committed generation to the native broker, with failure fencing between persistent publication and runtime activation. Test process restart with fresh runtime capability epochs, never replay uncertain in-flight commands, and add an MRAM-specific adapter with independently verified flush and power-fault semantics.

## Finite ordering model

`python -m formal.persistence_order` independently explores crash outcomes before and after each rename/directory-sync boundary under the stated atomic rename and durable fsync assumptions. Locally: five rounds, 200 crash outcomes, 11 final states; all recover the old or new committed version, and acknowledged publication survives. A deliberately removed bank durability barrier produces a manifest pointing to an incomplete bank, demonstrating nonvacuous sensitivity. This is a finite abstract ordering check, not filesystem refinement or power-cut evidence. Exact tested model blob: d1ed9aaa88496679df24972a905ea095d579a498.
