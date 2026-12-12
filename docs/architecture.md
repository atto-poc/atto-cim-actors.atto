# CIM actor architecture

The actor is the unit of authority; the broker owns device registers, command IDs and tile metadata. CPU actors issue typed operations, not arbitrary register or DMA writes. A physical device adapter must authenticate actor principals and derive the caller from runtime context rather than from untrusted payloads.

## Digital versus analog
The exact signed-int8 contract uses at most 256 columns, with worst-case absolute accumulation 4,194,304. A physical analog adapter must advertise quantization, ADC/DAC limits, calibration version, temperature range, drift, saturation and error envelope. Approximate output requires a separate explicit type and must never silently satisfy exact arithmetic. MRAM storage is not necessarily MRAM compute capability. STT and SOT implementations are distinct device profiles; ReRAM, PCM and SRAM-CIM can share the protocol but not assumed electrical properties.

## Lifecycle
Allocate -> submit (immutable snapshot lease) -> complete (consume ticket). Upgrade validates shape before publishing a new generation; old tickets can finish without accessing newly published weights. Release fails while any generation has pending tickets. In physical implementation, never overwrite an in-use tile: use shadow tiles or quiescence, and fence DMA before reclaiming. Host snapshots are Python tuples, not physical tiles. Hot loading of weights is distinct from hot swapping actor code.

## Persistence and recovery (planned)
Use an authenticated/checksummed versioned manifest, two durable weight banks, ordered device flushes and a commit marker. Recovery selects the last completely committed generation; ambiguous hardware completion must be reconciled or failed, never blindly replayed. Require durable fencing epochs, reset-safe ticket identities and verified device erase before transfer. No power-failure guarantees in the present emulator.

## Verification scope
The bounded checker explores actual broker calls under serialized turns, checking queue bounds, lease identity, snapshot stability and rejection atomicity. It does not cover concurrent implementation interleavings, unbounded epochs, physical faults, authorization at the OS boundary or compiler refinement. Follow with TLA+/SMT transition model, concurrent native adapter tests, DMA fault injection and real silicon qualification.

## Delivery
1. Compile and run the exact fixture across applicable Atto backends, checking the precise success marker and exit status.
2. Implement typed request/reply actor broker, explicit suspension for device completions, mandatory error settlement and runtime-owned caller identities.
3. Add native driver ABI, hardware capability discovery, IOMMU/MPU and DMA bounds checks; prototype controller on FPGA.
4. Add persistence, calibration and approximate numerical contracts; test actual MRAM separately.
5. Benchmark fixed workloads with raw latency, throughput, energy and error distributions, exact toolchain and device revisions. No estimated data presented as measured.
