import random
import unittest
from reference.cim import Broker, Capability, Rejected, Ticket, matvec
from reference.demo import main


class CimTests(unittest.TestCase):
    def test_golden(self):
        self.assertEqual(matvec(((1, 2), (-1, 1)), (3, 4)), (11, 1))

    def test_bounds(self):
        self.assertEqual(matvec(((-128,) * 256,), (-128,) * 256), (4194304,))
        for weights, x in [([], [1]), ([[1], [2, 3]], [1]), ([[128]], [1]), ([[1]], [True]), ([[1]], [1, 2]), ([[1] * 257], [1] * 257)]:
            with self.assertRaises(Rejected):
                matvec(weights, x)

    def test_random(self):
        rng = random.Random(20261211)
        for _ in range(250):
            n, m = rng.randint(1, 16), rng.randint(1, 16)
            w = [[rng.randint(-128, 127) for _ in range(n)] for _ in range(m)]
            x = [rng.randint(-128, 127) for _ in range(n)]
            self.assertEqual(matvec(w, x), tuple(sum(w[i][j] * x[j] for j in range(n)) for i in range(m)))

    def test_generation_and_isolation(self):
        b = Broker(1, 2)
        a = b.allocate("a", [[2]])
        old = b.submit("a", a, [3])
        with self.assertRaises(Rejected):
            b.submit("b", a, [3])
        with self.assertRaises(Rejected):
            b.allocate("b", [[9]])
        with self.assertRaises(Rejected):
            b.upgrade("a", a, [[1, 2]])
        newer = b.upgrade("a", a, [[4]])
        with self.assertRaises(Rejected):
            b.submit("a", a, [3])
        new = b.submit("a", newer, [3])
        with self.assertRaises(Rejected):
            b.submit("a", newer, [3])
        with self.assertRaises(Rejected):
            b.release("a", newer)
        with self.assertRaises(Rejected):
            b.finish("b", old)
        with self.assertRaises(Rejected):
            b.finish("a", Ticket(old.serial, old.capability))
        self.assertEqual(b.finish("a", new), (12,))
        self.assertEqual(b.finish("a", old), (6,))
        with self.assertRaises(Rejected):
            b.finish("a", old)
        b.release("a", newer)
        other = b.allocate("b", [[7]])
        with self.assertRaises(Rejected):
            b.submit("a", newer, [3])
        self.assertEqual(b.finish("b", b.submit("b", other, [3])), (21,))

    def test_immutable_snapshots(self):
        b = Broker(1)
        w, x = [[2]], [3]
        a = b.allocate("a", w)
        t = b.submit("a", a, x)
        w[0][0] = 99
        x[0] = 99
        self.assertEqual(b.finish("a", t), (6,))

    def test_invalid_capabilities(self):
        b = Broker(1)
        a = b.allocate("a", [[1]])
        for bad in [Capability(-1, a.generation, "a"), Capability(True, a.generation, "a"), Capability(0, True, "a")]:
            with self.assertRaises(Rejected):
                b.submit("a", bad, [1])
        self.assertEqual(len(b.pending), 0)

    def test_demo(self):
        main()
