"""Compare the compiled C ABI with the independent Python integer oracle."""
import ctypes as C
import random
import sys
from reference.cim import matvec


class Cap(C.Structure):
    _fields_ = [("epoch", C.c_uint64), ("generation", C.c_uint64), ("owner", C.c_uint64), ("tile", C.c_size_t)]


class Ticket(C.Structure):
    _fields_ = [("epoch", C.c_uint64), ("serial", C.c_uint64)]


def require(condition):
    if not condition:
        raise AssertionError("native differential mismatch")


def main(path):
    lib = C.CDLL(path)
    p, u, z, i8, i32 = C.c_void_p, C.c_uint64, C.c_size_t, C.POINTER(C.c_int8), C.POINTER(C.c_int32)
    signatures = {
        "create": (p, [u]), "destroy": (C.c_int, [p]),
        "allocate": (C.c_int, [p, u, z, z, i8, z, C.POINTER(Cap)]),
        "upgrade": (C.c_int, [p, u, Cap, i8, z, C.POINTER(Cap)]),
        "submit": (C.c_int, [p, u, Cap, i8, z, C.POINTER(Ticket)]),
        "execute": (C.c_int, [p, u, Ticket, i32, z]),
        "release": (C.c_int, [p, u, Cap]),
    }
    for name, (result, args) in signatures.items():
        f = getattr(lib, "cim_" + name)
        f.restype, f.argtypes = result, args
    b = lib.cim_create(123)
    require(b)
    rng = random.Random(20261212)
    outputs = 0
    for k in range(512):
        rows, cols = (256, 256) if k == 0 else (rng.randint(1, 32), rng.randint(1, 32))
        w = [[rng.randint(-128, 127) for _ in range(cols)] for _ in range(rows)]
        new = [[rng.randint(-128, 127) for _ in range(cols)] for _ in range(rows)]
        x = [rng.randint(-128, 127) for _ in range(cols)]
        flat = (C.c_int8 * (rows * cols))(*(v for row in w for v in row))
        replacement = (C.c_int8 * (rows * cols))(*(v for row in new for v in row))
        inputs = (C.c_int8 * cols)(*x)
        cap, next_cap, old, fresh = Cap(), Cap(), Ticket(), Ticket()
        require(lib.cim_allocate(b, 1, rows, cols, flat, len(flat), C.byref(cap)) == 0)
        require(lib.cim_submit(b, 1, cap, inputs, cols, C.byref(old)) == 0)
        require(lib.cim_upgrade(b, 1, cap, replacement, len(replacement), C.byref(next_cap)) == 0)
        require(lib.cim_submit(b, 1, next_cap, inputs, cols, C.byref(fresh)) == 0)
        for ticket, weights in ((fresh, new), (old, w)):
            out = (C.c_int32 * rows)()
            require(lib.cim_execute(b, 1, ticket, out, rows) == 0)
            require(tuple(out) == matvec(weights, x))
            outputs += rows
        require(lib.cim_release(b, 1, next_cap) == 0)
    require(lib.cim_destroy(b) == 0)
    print(f"CIM_DIFFERENTIAL_OK 512 upgrades; 1024 jobs; {outputs} exact output values")


if __name__ == "__main__":
    main(sys.argv[1])
