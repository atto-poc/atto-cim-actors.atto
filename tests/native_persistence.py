"""Actual shared-library/native execution, with process exit injection."""
import multiprocessing as mp
import os
from pathlib import Path
import sys
import tempfile
import unittest

from reference.coordinator import Coordinator, Ticket
from reference.persistence import StoreError, WeightStore

OLD = ((1, 2), (-1, 1))
NEW = ((2, 2), (3, -1))
LIB = None


def die(directory, library, stage):
    with Coordinator(directory, library) as c:
        c.submit((3, 4))  # deliberately uncertain; never persisted/replayed
        def hook(actual):
            if actual == stage:
                os._exit(73)
        c.upgrade(1, NEW, hook=hook)
    os._exit(74)


class NativePersistenceTests(unittest.TestCase):
    def test_native_generation_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            store = WeightStore(d)
            store.commit(0, OLD)
            with Coordinator(d, LIB) as c:
                epoch = c.epoch
                old = c.submit((3, 4))
                with self.assertRaises(BlockingIOError):
                    Coordinator(d, LIB)
                with self.assertRaises(StoreError):
                    c.upgrade(0, NEW)
                self.assertEqual(c.upgrade(1, NEW), 2)
                fresh = c.submit((3, 4))
                with self.assertRaises(StoreError):
                    c.finish(Ticket(fresh.epoch, fresh.serial, fresh.generation))
                self.assertEqual(c.finish(fresh), (2, (14, 5)))
                self.assertEqual(c.finish(old), (1, (11, 1)))
                with self.assertRaises(StoreError):
                    c.finish(old)
                uncertain = c.submit((3, 4))
            self.assertEqual(store.recover(), (2, NEW))
            with Coordinator(d, LIB) as c:
                self.assertEqual(c.epoch, epoch + 1)
                self.assertFalse(c.pending)
                for stale in (old, uncertain):
                    with self.assertRaises(StoreError):
                        c.finish(stale)
                self.assertEqual(c.finish(c.submit((3, 4))), (2, (14, 5)))

    def test_fence_on_ambiguous_publication(self):
        for stage in ("bank1_file_synced", "manifest_renamed", "durable_before_native", "native_before_ack"):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as d:
                store = WeightStore(d)
                store.commit(0, OLD)
                with Coordinator(d, LIB) as c:
                    old = c.submit((3, 4))
                    def hook(actual):
                        if actual == stage:
                            raise OSError("injected fault")
                    with self.assertRaises(OSError):
                        c.upgrade(1, NEW, hook=hook)
                    for operation in (lambda: c.submit((3, 4)), lambda: c.finish(old), lambda: c.upgrade(1, NEW)):
                        with self.assertRaises(StoreError):
                            operation()
                expected = 1 if stage == "bank1_file_synced" else 2
                with Coordinator(d, LIB) as c:
                    self.assertEqual(c.finish(c.submit((3, 4))), (expected, (11, 1) if expected == 1 else (14, 5)))

    def test_process_restart_cutovers(self):
        ctx = mp.get_context("spawn")
        stages = ("bank1_file_synced", "bank1_renamed", "bank1_directory_synced", "manifest_file_synced", "manifest_renamed", "manifest_directory_synced", "durable_before_native", "native_before_ack")
        for i, stage in enumerate(stages):
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as d:
                WeightStore(d).commit(0, OLD)
                p = ctx.Process(target=die, args=(d, LIB, stage))
                p.start(); p.join(10)
                if p.is_alive():
                    p.kill(); p.join(); self.fail("child hung")
                self.assertEqual(p.exitcode, 73)
                with Coordinator(d, LIB) as c:
                    self.assertEqual(c.epoch, 2)
                    self.assertFalse(c.pending)
                    expected = 1 if i < 4 else 2
                    self.assertEqual(c.finish(c.submit((3, 4))), (expected, (11, 1) if expected == 1 else (14, 5)))

    def test_epoch_corruption_and_input_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            WeightStore(d).commit(0, OLD)
            with Coordinator(d, LIB) as c:
                for value in ((True, 0), (128, 0), (0,), (0, 0, 0)):
                    with self.assertRaises(StoreError):
                        c.submit(value)
                self.assertFalse(c.pending)
            for bad in (b"{}", b"18446744073709551615", b"-1"):
                (Path(d) / "epoch").write_bytes(bad)
                with self.assertRaises(StoreError):
                    Coordinator(d, LIB)


if __name__ == "__main__":
    LIB = str(Path(sys.argv.pop(1)).resolve(strict=True))
    unittest.main()
