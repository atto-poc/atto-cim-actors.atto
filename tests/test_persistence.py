import multiprocessing as mp
import os
import tempfile
import unittest
from pathlib import Path

from reference.persistence import StoreError, WeightStore

OLD = ((1, 2), (-1, 1))
NEW = ((2, 2), (3, -1))


def crash_at(directory, expected, stage):
    def hook(actual):
        if actual == stage:
            os._exit(73)
    WeightStore(directory).commit(expected, NEW, hook=hook)
    os._exit(74)


def race(directory, barrier, results):
    barrier.wait()
    try:
        results.put(WeightStore(directory).commit(1, NEW))
    except StoreError:
        results.put("rejected")


class PersistenceTests(unittest.TestCase):
    def test_reopen_and_cas(self):
        with tempfile.TemporaryDirectory() as d:
            s = WeightStore(d)
            with self.assertRaises(StoreError):
                s.recover()
            self.assertEqual(s.commit(0, OLD), 1)
            self.assertEqual(WeightStore(d).recover(), (1, OLD))
            self.assertEqual(s.commit(1, NEW), 2)
            for expected, w in [(1, OLD), (2, [[1]]), (2, [[True, 1], [2, 3]]), (True, OLD)]:
                with self.assertRaises(StoreError):
                    s.commit(expected, w)
            self.assertEqual(s.recover(), (2, NEW))
            self.assertEqual(s.commit(2, OLD), 3)
            self.assertEqual(s.recover(), (3, OLD))

    def test_process_death_at_all_publication_boundaries(self):
        ctx = mp.get_context("spawn")
        for expected in (0, 1):
            bank = f"bank{expected}"
            for stage in (bank + "_file_synced", bank + "_renamed", bank + "_directory_synced",
                          "manifest_file_synced", "manifest_renamed", "manifest_directory_synced"):
                with self.subTest(expected=expected, stage=stage), tempfile.TemporaryDirectory() as d:
                    s = WeightStore(d)
                    if expected:
                        s.commit(0, OLD)
                    p = ctx.Process(target=crash_at, args=(d, expected, stage))
                    p.start()
                    p.join(5)
                    if p.is_alive():
                        p.kill(); p.join(); self.fail("child hung")
                    self.assertEqual(p.exitcode, 73)
                    if stage in ("manifest_renamed", "manifest_directory_synced"):
                        self.assertEqual(s.recover(), (expected + 1, NEW))
                    elif expected:
                        self.assertEqual(s.recover(), (1, OLD))
                    else:
                        with self.assertRaises(StoreError):
                            s.recover()
                    # After recovery, a fresh CAS succeeds and stale temp files do not matter.
                    current = expected + int(stage in ("manifest_renamed", "manifest_directory_synced"))
                    self.assertEqual(s.commit(current, OLD), current + 1)
                    self.assertEqual(s.recover(), (current + 1, OLD))

    def test_corruption_fails_closed(self):
        for name in ("manifest", "bank1"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                s = WeightStore(d)
                s.commit(0, OLD); s.commit(1, NEW)
                (Path(d) / name).write_bytes(b"{}")
                with self.assertRaises(StoreError):
                    s.recover()
                with self.assertRaises(StoreError):
                    s.commit(2, OLD)

    def test_concurrent_publishers(self):
        ctx = mp.get_context("spawn")
        for _ in range(16):
            with tempfile.TemporaryDirectory() as d:
                s = WeightStore(d); s.commit(0, OLD)
                barrier, results = ctx.Barrier(2), ctx.Queue()
                procs = [ctx.Process(target=race, args=(d, barrier, results)) for _ in range(2)]
                try:
                    for p in procs: p.start()
                    for p in procs:
                        p.join(5)
                        self.assertEqual(p.exitcode, 0)
                    self.assertCountEqual([results.get(timeout=2), results.get(timeout=2)], [2, "rejected"])
                    self.assertEqual(s.recover(), (2, NEW))
                finally:
                    for p in procs:
                        if p.is_alive(): p.kill(); p.join()
                    results.close(); results.join_thread()


if __name__ == "__main__":
    unittest.main()
