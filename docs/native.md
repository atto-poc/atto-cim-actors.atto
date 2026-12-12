# Native CIM reference ABI

A bounded C17/POSIX pthread broker implements four tiles, eight jobs, and up to 256x256 signed int8 weights per tile. Each command copies its immutable input and weight generation at submission. The RUNNING state pins its slot while multiplication executes outside the mutex. Upgrade publishes new weights under the mutex without changing old commands. Release checks every slot, cancellation only settles QUEUED commands, and duplicate execution cannot claim a RUNNING or consumed ticket. Counter wraparound is rejected; exhausted tiles retire. Cross-broker rejection requires a non-reused epoch supplied by the trusted runtime.

## Trust and limitations

This is a CPU software adapter, not a physical MRAM driver, not a sandbox, and not yet bound to Atto actors. The trusted caller supplies principal identities, epoch uniqueness and valid, non-overlapping caller buffers. The broker cannot authenticate identities itself. Destruction requires external quiescence. Thread cancellation while executing is unsupported; callers must not kill a worker mid-command. Zeroing arrays is logical cleanup, not certified physical erasure. A real driver needs IOMMU/MPU enforcement, hardware fences, hardware completion reconciliation and an async Atto adapter.

## Test

Run the GCC optimized and Clang address/undefined sanitizer commands in the native workflow. The stress test creates two competing execution threads and publishes an upgrade on the main thread; it verifies exactly one completion and all 256 old-generation outputs each round. OS scheduling does not guarantee the publication occurs during arithmetic on every iteration. ThreadSanitizer is a separate required check; do not equate sanitizer compilation with execution.

Local initial qualification: GCC optimized and Clang ASan/UBSan with leak detection passed 128 upgrade/duplicate races, 32,768 snapshot outputs per configuration, plus negative cases and 256 maximum-accumulator outputs. Guest and physical hardware remain unqualified.
