"""Explicitly invoked guest qualification; never substitutes a host emulator."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(args):
    return subprocess.run([str(x) for x in args], capture_output=True, timeout=60, check=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--compiler-sha256", required=True)
    args = parser.parse_args()
    compiler = args.compiler.resolve(strict=True)
    digest = hashlib.sha256(compiler.read_bytes()).hexdigest()
    require(digest == args.compiler_sha256.lower(), "compiler SHA-256 mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        ir, exe, bad = (Path(tmp) / name for name in ("guest.ll", "guest.exe", "reject.exe"))
        src = ROOT / "crossbar_actor.atto"
        result = run([compiler, src, "-o", ir, "--emit-llvm"])
        require(result.returncode == 0 and ir.is_file(), f"IR compile failed: {result.stderr!r}")
        text = ir.read_text()
        for marker in ("define void @atto_actor_init", "define void @atto_actor_receive", "declare i32 @atto_actor_spawn", "call void @atto_actor_finish()"):
            require(marker in text, f"missing actual actor lowering: {marker}")
        result = run([compiler, src, "-o", exe])
        require(result.returncode == 0 and exe.is_file(), f"native compile failed: {result.stderr!r}")
        require(exe.read_bytes()[:5] == b"\x7fELF\x02", "not an ELF64 native executable")
        for _ in range(20):
            result = run([exe])
            require(result.returncode == 0, f"guest failed: {result.stderr!r}")
            lines = result.stdout.decode().splitlines()
            require(sorted(lines) == sorted(["9", "20", "-999", "21"]), f"guest values: {lines}")
            require(lines.index("9") < lines.index("20") < lines.index("-999"), "FIFO violation")
        result = run([compiler, ROOT / "direct_state.reject.atto", "-o", bad])
        require(result.returncode != 0 and not bad.exists(), "sealed-state rejection failed")
        require(b"E_SEALED" in result.stdout + result.stderr, "wrong rejection diagnostic")
    print(f"CIM_LLVM_GUEST_OK compiler_sha256={digest} source_sha256={hashlib.sha256(src.read_bytes()).hexdigest()} executions=20 negative=1 scope=scalar_actor_only")


if __name__ == "__main__":
    main()
