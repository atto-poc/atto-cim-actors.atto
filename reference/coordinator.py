"""Serialized POSIX host coordinator for the actual native C broker.
Not a guest FFI, sandbox, persistent mailbox, or hardware driver.
"""
import ctypes as C
from dataclasses import dataclass
import fcntl
from threading import RLock
from .persistence import MAX_GENERATION, StoreError, WeightStore, encode, read_json, weights


class Cap(C.Structure):
    _fields_ = [("epoch", C.c_uint64), ("generation", C.c_uint64), ("owner", C.c_uint64), ("tile", C.c_size_t)]


class NativeTicket(C.Structure):
    _fields_ = [("epoch", C.c_uint64), ("serial", C.c_uint64)]


@dataclass(frozen=True)
class Ticket:
    epoch: int
    serial: int
    generation: int


def bind(path):
    lib = C.CDLL(str(path))
    p, u, z, i8, i32 = C.c_void_p, C.c_uint64, C.c_size_t, C.POINTER(C.c_int8), C.POINTER(C.c_int32)
    signatures = {
        "create": (p, [u]), "destroy": (C.c_int, [p]),
        "allocate": (C.c_int, [p, u, z, z, i8, z, C.POINTER(Cap)]),
        "upgrade": (C.c_int, [p, u, Cap, i8, z, C.POINTER(Cap)]),
        "submit": (C.c_int, [p, u, Cap, i8, z, C.POINTER(NativeTicket)]),
        "execute": (C.c_int, [p, u, NativeTicket, i32, z]),
        "cancel": (C.c_int, [p, u, NativeTicket]),
        "release": (C.c_int, [p, u, Cap]),
    }
    for name, (result, args) in signatures.items():
        f = getattr(lib, "cim_" + name)
        f.restype, f.argtypes = result, args
    return lib


def checked(status):
    if status != 0:
        raise StoreError(f"native CIM status {status}")


def flat(w):
    return (C.c_int8 * (len(w) * len(w[0])))(*(v for row in w for v in row))


class Coordinator:
    """One live coordinator per trusted directory; never fork an open instance.

    Hold the existing store flock for the whole lifetime. Direct WeightStore
    access blocks while open; callers must close first. Fixed trusted principal
    1; no untrusted source receives this object or native pointer. Public calls
    are serialized. A fenced instance can only close, discarding queued work.
    """
    def __init__(self, directory, library):
        self.store = WeightStore(directory)
        self.lib = bind(library)
        self.mu = RLock()
        self.pending = {}
        self.fenced = False
        self.broker = None
        self.lock = (self.store.path / "lock").open("a+b")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            state = self.store._load()
            if state is None:
                raise StoreError("initialize committed weights first")
            manifest, w = state
            self.generation = manifest["generation"]
            self.rows, self.cols = len(w), len(w[0])
            epoch_file = self.store.path / "epoch"
            previous = read_json(epoch_file)[0] if epoch_file.exists() else 0
            if type(previous) is not int or not 0 <= previous < MAX_GENERATION:
                raise StoreError("invalid or exhausted epoch")
            self.epoch = previous + 1
            # Reserve the epoch durably BEFORE making native handles available.
            self.store._replace("epoch", encode(self.epoch), lambda _: None)
            self.broker = self.lib.cim_create(self.epoch)
            if not self.broker:
                raise StoreError("native allocation failed")
            self.cap = Cap()
            data = flat(w)
            checked(self.lib.cim_allocate(self.broker, 1, self.rows, self.cols, data, len(data), C.byref(self.cap)))
        except BaseException:
            if self.broker:
                self.lib.cim_destroy(self.broker)
            self.lock.close()
            raise

    def _ready(self):
        if self.lock.closed or self.fenced:
            raise StoreError("coordinator closed or fenced; recover before admission")

    def submit(self, activation):
        with self.mu:
            self._ready()
            if not isinstance(activation, (list, tuple)) or len(activation) != self.cols or any(type(v) is not int or not -128 <= v <= 127 for v in activation):
                raise StoreError("invalid activation")
            x = (C.c_int8 * self.cols)(*activation)
            t = NativeTicket()
            checked(self.lib.cim_submit(self.broker, 1, self.cap, x, len(x), C.byref(t)))
            ticket = Ticket(t.epoch, t.serial, self.generation)
            self.pending[t.serial] = ticket
            return ticket

    def finish(self, ticket):
        with self.mu:
            self._ready()
            if type(ticket) is not Ticket or self.pending.get(ticket.serial) is not ticket:
                raise StoreError("unknown, stale or replayed ticket")
            output = (C.c_int32 * self.rows)()
            checked(self.lib.cim_execute(self.broker, 1, NativeTicket(ticket.epoch, ticket.serial), output, len(output)))
            del self.pending[ticket.serial]
            return ticket.generation, tuple(output)

    def upgrade(self, expected, replacement, *, hook=lambda _: None):
        with self.mu:
            self._ready()
            w = weights(replacement)
            if type(expected) is not int or expected != self.generation or expected == MAX_GENERATION:
                raise StoreError("stale or exhausted generation")
            if (len(w), len(w[0])) != (self.rows, self.cols):
                raise StoreError("incompatible shape")
            data, cap = flat(w), Cap()
            # Once I/O starts, any failure may mean durable publication won.
            # Never keep admitting old-generation work on an ambiguous outcome.
            self.fenced = True
            generation = self.store._commit_locked(expected, w, hook)
            hook("durable_before_native")
            checked(self.lib.cim_upgrade(self.broker, 1, self.cap, data, len(data), C.byref(cap)))
            self.cap = cap
            hook("native_before_ack")
            self.generation = generation
            self.fenced = False
            return generation

    def close(self):
        with self.mu:
            if self.lock.closed:
                return
            self.fenced = True
            for serial, t in list(self.pending.items()):
                checked(self.lib.cim_cancel(self.broker, 1, NativeTicket(t.epoch, serial)))
                del self.pending[serial]
            checked(self.lib.cim_release(self.broker, 1, self.cap))
            checked(self.lib.cim_destroy(self.broker))
            self.broker = None
            self.lock.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
