"""Serialized reference broker, not a hardware or security boundary."""
from dataclasses import dataclass


class Rejected(ValueError):
    pass


def vector(values):
    values = tuple(values)
    if not 1 <= len(values) <= 256 or any(type(x) is not int or not -128 <= x <= 127 for x in values):
        raise Rejected("expected 1..256 signed int8 values")
    return values


def matrix(rows):
    rows = tuple(vector(row) for row in rows)
    if not 1 <= len(rows) <= 256 or any(len(row) != len(rows[0]) for row in rows):
        raise Rejected("expected rectangular 1..256 by 1..256 matrix")
    return rows


def matvec(weights, inputs):
    weights, inputs = matrix(weights), vector(inputs)
    if len(weights[0]) != len(inputs):
        raise Rejected("shape mismatch")
    return tuple(sum(w * x for w, x in zip(row, inputs)) for row in weights)


@dataclass(frozen=True)
class Capability:
    tile: int
    generation: int
    owner: str


@dataclass(frozen=True)
class Ticket:
    serial: int
    capability: Capability


@dataclass
class Tile:
    generation: int = 0
    owner: str | None = None
    weights: tuple = ()


class Broker:
    """All methods must run as serialized turns on one trusted broker."""
    def __init__(self, tiles=2, max_pending=8):
        if type(tiles) is not int or not 1 <= tiles <= 256 or type(max_pending) is not int or not 1 <= max_pending <= 4096:
            raise Rejected("invalid resource limits")
        self.tiles = [Tile() for _ in range(tiles)]
        self.max_pending = max_pending
        self.pending = {}
        self.serial = 0

    def allocate(self, owner, weights):
        if type(owner) is not str or not owner:
            raise Rejected("invalid principal")
        weights = matrix(weights)
        for i, tile in enumerate(self.tiles):
            if tile.owner is None:
                tile.generation += 1
                tile.owner, tile.weights = owner, weights
                return Capability(i, tile.generation, owner)
        raise Rejected("no free tile")

    def _check(self, caller, cap):
        if (type(cap) is not Capability or type(cap.tile) is not int
                or type(cap.generation) is not int or type(cap.owner) is not str
                or not 0 <= cap.tile < len(self.tiles)):
            raise Rejected("invalid capability")
        tile = self.tiles[cap.tile]
        if tile.owner is None or caller != cap.owner or tile.owner != cap.owner or tile.generation != cap.generation:
            raise Rejected("stale or unauthorized capability")
        return tile

    def submit(self, caller, cap, inputs):
        tile = self._check(caller, cap)
        inputs = vector(inputs)
        if len(inputs) != len(tile.weights[0]):
            raise Rejected("shape mismatch")
        if len(self.pending) >= self.max_pending:
            raise Rejected("queue full")
        self.serial += 1
        ticket = Ticket(self.serial, cap)
        self.pending[ticket.serial] = (ticket, tile.weights, inputs)
        return ticket

    def finish(self, caller, ticket):
        if type(ticket) is not Ticket or type(ticket.serial) is not int:
            raise Rejected("invalid ticket")
        entry = self.pending.get(ticket.serial)
        if entry is None or ticket is not entry[0] or caller != entry[0].capability.owner:
            raise Rejected("unknown, replayed or unauthorized ticket")
        result = matvec(entry[1], entry[2])
        del self.pending[ticket.serial]
        return result

    def upgrade(self, caller, cap, weights):
        tile = self._check(caller, cap)
        weights = matrix(weights)
        if (len(weights), len(weights[0])) != (len(tile.weights), len(tile.weights[0])):
            raise Rejected("incompatible tile shape")
        tile.generation += 1
        tile.weights = weights
        return Capability(cap.tile, tile.generation, caller)

    def release(self, caller, cap):
        tile = self._check(caller, cap)
        if any(t.capability.tile == cap.tile for t, _, _ in self.pending.values()):
            raise Rejected("live command lease")
        tile.weights = ()
        tile.owner = None
        tile.generation += 1
