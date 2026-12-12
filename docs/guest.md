# Atto guest integration status

The candidate source `guest/crossbar_actor.atto` follows the existing LLVM sealed-state actor bootstrap in `tests/actors/pass/188-critical-read-write.atto`. It targets a 1x1 digital scalar kernel, not a real crossbar resource. Two actors keep separate state, one updates its weight from 3 to 5, input 128 is explicitly rejected, and FIFO outputs are checked. The reserved integer 256 is a fixture control command, not a production message protocol. Legacy void send in this narrow bootstrap is not a claim that production mandatory Result settlement is available.

Run with a reviewed exact compiler binary:
```sh
python guest/qualify_llvm.py --compiler /absolute/path/to/atto-llvm --compiler-sha256 <expected-digest>
```

The harness requires actual actor LLVM IR markers, an ELF64 executable, exact output and FIFO order in 20 independent executions, and direct-state rejection with E_SEALED and no artifact. It fails rather than substituting Python/C. No guest execution has occurred in this change: the local compiler is absent. The harness's missing-compiler failure was tested, not the guest.

## Foreign boundary

The current LLVM normal FFI milestone explicitly restricts the approved symbol to `atto_add_i64` with a literal main call. The candidate Atto FFI v1 specification denies pointers, slices, actor refs and callbacks. See [current LLVM FFI status](https://github.com/atto-lang/atto-source.llvm/blob/main/docs/NORMAL_FFI_I64_AOT_M1.md) and [FFI boundary contract](https://github.com/atto-lang/atto-spec/blob/main/language/ffi-boundary-v1.md). This project must not bypass those restrictions using numeric pointer casts, arbitrary native library paths or counterfeit supervisor grants.

Next dependency: authenticated runtime-derived principals and reviewed symbol manifests, copy-only bounded buffers, typed requests and Result replies, asynchronous scheduler completion and cancellation, and generation/retirement fences. A suspended guest must hold no mutable state borrow. No claim of compiled native ABI downcalls, suspending driver execution, physical MRAM access or backend parity is made here.
