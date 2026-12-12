# Native CIM reference ABI

A bounded C17/POSIX pthread broker implements four tiles, eight jobs, and up to 256x256 signed int8 weights per tile. Each command copies its immutable input and weight generation at submission. The RUNNING state pins its slot while multiplication executes outside the mutex. Upgrade publishes new weights under the mutex without changing old commands. Release checks every slot, cancellation only settles QUEUED commands, and duplicate execution cannot claim a RUNNING or consumed ticket. Counter wraparound is rejected; exhausted tiles retire. Cross-broker rejection requires a non-reused epoch supplied by the trusted runtime.

## Trust and limitations

This is a CPU software adapter, not a physical MRAM driver, not a sandbox, and not yet bound to Atto actors. The trusted caller supplies principal identities, epoch uniqueness and valid, non-overlapping caller buffers. The broker cannot authenticate identities itself. Destruction requires external quiescence. Thread cancellation while executing is unsupported; callers must not kill a worker mid-command. Zeroing arrays is logical cleanup, not certified physical erasure. A real driver needs IOMMU/MPU enforcement, hardware fences, hardware completion reconciliation and an async Atto adapter.

## Test

Run the GCC optimized and Clang address/undefined sanitizer commands in the native workflow. The stress test creates two competing execution threads and publishes an upgrade on the main thread; it verifies exactly one completion and all 256 old-generation outputs each round. OS scheduling does not guarantee the publication occurs during arithmetic on every iteration. ThreadSanitizer is a separate required check; do not equate sanitizer compilation with execution.

Local initial qualification: GCC optimized and Clang ASan/UBSan with leak detection passed 128 upgrade/duplicate races, 32,768 snapshot outputs per configuration, plus negative cases and 256 maximum-accumulator outputs. Guest and physical hardware remain unqualified.

Local GCC ThreadSanitizer execution also passed the same 128-race test. The deterministic differential test (seed 20261212) passed 512 upgrades, 1024 jobs and 17,404 exact scalar comparisons including a full 256x256 case. Tested native source blobs: `3e04c2bfb67d105e5b509040721a74b6af3e559a` (header), `aea23a9603a38263dd1c906459d3d2df842225d5` (implementation), `1c69208a2ea71cb4ead64b6b60e5cab5d654b16c` (stress test). These are local executed results, not a CI or physical-device result.

## Deterministic overlapping execution

The test-only `CIM_TEST_GATE` hook stops an old job after computing its first row. The replacement weights are published and a new job completes before the old job resumes; cancel, duplicate execution and release are denied while its lease is live. Reallocation to a different principal invalidates stale capabilities. The hook is absent from production builds. Local execution on GCC O2, Clang ASan/UBSan with leak detection, and GCC TSan passed 64 forced cutovers and 256 outputs each. The model in `formal/concurrent_lifecycle.py` exhaustively explored 5,266 states and 200,108 transitions (9,370 admitted, 190,738 rejected), including a nonvacuous overlapping-generation witness. This bounded abstract model does not establish implementation refinement or physical MRAM behavior.
