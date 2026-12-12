"""POSIX file-backed weight store; trusted directory, not physical MRAM."""
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path


class StoreError(ValueError):
    pass


MAX_GENERATION = (1 << 64) - 1
MAX_BYTES = 1 << 20


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def weights(value):
    if not isinstance(value, (tuple, list)) or not 1 <= len(value) <= 256:
        raise StoreError("invalid rows")
    out = []
    for row in value:
        if not isinstance(row, (tuple, list)) or not 1 <= len(row) <= 256:
            raise StoreError("invalid columns")
        if any(type(v) is not int or not -128 <= v <= 127 for v in row):
            raise StoreError("invalid signed int8")
        out.append(tuple(row))
    if any(len(row) != len(out[0]) for row in out):
        raise StoreError("ragged weights")
    return tuple(out)


def read_json(path):
    try:
        with path.open("rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise StoreError("oversized record")
        data = json.loads(raw)
        if encode(data) != raw:
            raise StoreError("noncanonical record")
        return data, raw
    except (OSError, ValueError, TypeError, RecursionError) as e:
        raise StoreError(f"invalid record: {path.name}") from e


class WeightStore:
    """All callers cooperate via flock; directory must already exist and be trusted.

    Commit is acknowledged only after directory fsync. An I/O error after
    manifest replacement is ambiguous: reopen and compare generation, do not
    blindly retry. No protection against malicious rollback or directory deletion.
    """
    def __init__(self, directory):
        self.path = Path(directory)
        if not self.path.is_dir():
            raise StoreError("existing store directory required")

    @contextmanager
    def _lock(self):
        with (self.path / "lock").open("a+b") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def _sync_directory(self):
        fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def _load(self):
        path = self.path / "manifest"
        if not path.exists():
            return None
        m, _ = read_json(path)
        if (type(m) is not dict or set(m) != {"version", "bank", "generation", "sha256"}
                or type(m["version"]) is not int or m["version"] != 1
                or type(m["bank"]) is not int or m["bank"] not in (0, 1)
                or type(m["generation"]) is not int or not 1 <= m["generation"] <= MAX_GENERATION
                or type(m["sha256"]) is not str):
            raise StoreError("invalid manifest")
        record, raw = read_json(self.path / f"bank{m['bank']}")
        if hashlib.sha256(raw).hexdigest() != m["sha256"]:
            raise StoreError("committed bank digest mismatch")
        if (type(record) is not dict or set(record) != {"generation", "weights"}
                or type(record["generation"]) is not int or record["generation"] != m["generation"]):
            raise StoreError("invalid committed bank")
        return m, weights(record["weights"])

    def recover(self):
        with self._lock():
            state = self._load()
            if state is None:
                raise StoreError("no committed generation")
            m, w = state
            return m["generation"], w

    def _replace(self, name, data, hook):
        tmp = self.path / (name + ".tmp")
        with tmp.open("wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        hook(name + "_file_synced")
        os.replace(tmp, self.path / name)
        hook(name + "_renamed")
        self._sync_directory()
        hook(name + "_directory_synced")

    def commit(self, expected_generation, new_weights, *, hook=lambda stage: None):
        """CAS publication; expected_generation=0 initializes an empty store."""
        if type(expected_generation) is not int or not 0 <= expected_generation < MAX_GENERATION:
            raise StoreError("invalid or exhausted generation")
        new_weights = weights(new_weights)
        with self._lock():
            return self._commit_locked(expected_generation, new_weights, hook)

    def _commit_locked(self, expected_generation, new_weights, hook):
        # Internal only: caller owns the store's exclusive flock.
        if type(expected_generation) is not int or not 0 <= expected_generation < MAX_GENERATION:
            raise StoreError("invalid or exhausted generation")
        new_weights = weights(new_weights)
        state = self._load()
        if state is None:
            current, bank = 0, 0
        else:
            m, old = state
            current, bank = m["generation"], 1 - m["bank"]
            if (len(old), len(old[0])) != (len(new_weights), len(new_weights[0])):
                raise StoreError("incompatible shape")
        if current != expected_generation:
            raise StoreError("stale generation")
        generation = current + 1
        data = encode({"generation": generation, "weights": new_weights})
        self._replace(f"bank{bank}", data, hook)
        manifest = encode({"version": 1, "bank": bank, "generation": generation,
                           "sha256": hashlib.sha256(data).hexdigest()})
        self._replace("manifest", manifest, hook)
        return generation
