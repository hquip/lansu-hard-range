"""Two linked forensics puzzles. Only integer indices into a small, invented graph."""
from dataclasses import dataclass
from random import Random
from secrets import randbits

NAMES = "ABCDEFGHIJKL"
TONES = "237"
LANES = "XYZ"
N = len(NAMES)
STEPS = 18


@dataclass
class Archive:
    edges: list
    tones: str
    versions: list
    lost: list
    probes: list
    stale: int

    def records(self, masked):
        rows = []
        for i, (pair, v) in enumerate(zip(self.edges, self.versions)):
            raw = [None if masked and (i, side) in self.lost else NAMES[t]
                   for side, t in enumerate(pair)]
            rows.append(dict(id=NAMES[i], version=v, tone=self.tones[i],
                             raw=raw[::-1] if v == 1 else raw))
        return rows

    def evidence(self):
        return dict(format="FOLD/2", records=self.records(True),
                    bag=sorted(NAMES[self.edges[i][d]] for i, d in self.lost),
                    probes=[dict(id=f"P{n+1:02}", start=NAMES[s], path=path,
                                 tones=tones, distinct=unique)
                            for n, (s, path, tones, unique) in enumerate(self.probes)])

    def repair(self):
        return {NAMES[i]: NAMES[self.edges[i][d]] for i, d in self.lost}


def walk(edges, tones, start, path):
    pos, parity, seen, audio = start, 0, 1 << start, ""
    for direction in path:
        side = (direction == "R") ^ ((parity >> pos) & 1)
        parity ^= 1 << pos
        pos = edges[pos][side]
        seen |= 1 << pos
        audio += tones[pos]
    return audio, seen.bit_count()


def repairs(archive, budget=12000):
    """Solve only the visible data. A pruned search, branching on first use of a hole."""
    edges = [row[:] for row in archive.edges]
    free = set()
    for i, side in archive.lost:
        free.add(edges[i][side])
        edges[i][side] = None
    probes = archive.probes

    def search(index, skipped, pos, step, parity, seen):
        nonlocal budget
        budget -= 1
        if budget < 0:
            raise TimeoutError("archive branching limit")
        if index == len(probes):
            if len(free) > 1:
                # Every permutation of the unseen targets remains possible.
                yield False
            else:
                yield ({NAMES[i]: NAMES[edges[i][side] if edges[i][side] is not None
                                        else next(iter(free))] for i, side in archive.lost},
                       skipped)
            return
        start, path, tones, count = probes[index]
        if step == 0:
            if skipped is None:
                yield from search(index + 1, index, 0, 0, 0, 0)
            pos, seen = start, 1 << start
        while step < len(path):
            side = (path[step] == "R") ^ ((parity >> pos) & 1)
            dest = edges[pos][side]
            parity ^= 1 << pos
            if dest is None:
                for target in tuple(free):
                    if tones[step] in ("?", archive.tones[target]):
                        free.remove(target)
                        edges[pos][side] = target
                        yield from search(index, skipped, target, step + 1, parity,
                                          seen | (1 << target))
                        edges[pos][side] = None
                        free.add(target)
                return
            if tones[step] not in ("?", archive.tones[dest]):
                return
            seen |= 1 << dest
            pos = dest
            step += 1
        if seen.bit_count() == count:
            yield from search(index + 1, skipped, 0, 0, 0, 0)

    yield from search(0, None, 0, 0, 0, 0)


def unique(stream, target):
    return next(stream, None) == target and next(stream, None) is None


def make_archive(rng):
    tones = "".join(rng.sample(TONES * 4, N))
    edges = [rng.sample(range(N), 2) for _ in range(N)]
    lost = [(i, rng.randrange(2)) for i in rng.sample(range(N), 9)]
    for (i, side), target in zip(lost, rng.sample(range(N), 9)):
        edges[i][side] = target
    probes = []
    stale = rng.randrange(9)
    for n, (start, side) in enumerate(lost):
        path = "LR"[side] + "".join(rng.choices("LR", k=rng.randrange(4, 8)))
        gaps = set(rng.sample(range(1, len(path) - 1), 2))
        if n % 3:
            gaps.add(0)

        def sample(graph):
            audio, count = walk(graph, tones, start, path)
            return "".join("?" if i in gaps else tone for i, tone in enumerate(audio)), count

        trace = sample(edges)
        if n == stale:
            # An earlier revision is a genuine alternative permutation.
            old = [row[:] for row in edges]
            similar = [(i, d) for i, d in lost if i != start
                       and tones[edges[i][d]] == tones[edges[start][side]]]
            if not similar:
                return None
            i, d = rng.choice(similar)
            old[i][d], old[start][side] = old[start][side], old[i][d]
            trace = sample(old)
            if trace == sample(edges):
                return None
        probes.append((start, path, *trace))
    versions = rng.sample([1, 2] * 6, N)
    a = Archive(edges, tones, versions, lost, probes, stale)
    if unique(repairs(a), (a.repair(), stale)):
        return a


@dataclass
class Reel:
    start: int
    cards: list
    tape: list
    order: str
    proof: dict

    def evidence(self):
        return dict(start=NAMES[self.start],
                    lanes={name: [dict(id=f"{name}{j+1}", move=move, op=op)
                                  for j, (move, op) in enumerate(lane)]
                           for name, lane in zip(LANES, self.cards)},
                    tape=[dict(tick=i+1, tone=t, busy=b, depth=d)
                          for i, (t, b, d) in enumerate(self.tape)])


def transition(a, pos, parity, occupied, card):
    move, op = card
    side = (move == "R") ^ ((parity >> pos) & 1)
    parity ^= 1 << pos
    dest = a.edges[pos][side]
    busy = (occupied >> dest) & 1
    if op in ("IN", "SYS"):
        occupied |= 1 << dest
    elif op in ("RUN", "CLR"):
        occupied &= ~(1 << dest)
    return dest, parity, occupied, (a.tones[dest], busy, occupied.bit_count())


def replay(a, start, cards, order):
    pos, parity, occupied = start, 0, 0
    counts, pending, tape, events = [0] * 3, {}, [], []
    for name in order:
        lane = LANES.index(name)
        card = cards[lane][counts[lane]]
        counts[lane] += 1
        cid = name + str(counts[lane])
        pos, parity, occupied, observed = transition(a, pos, parity, occupied, card)
        tape.append(observed)
        op = card[1]
        if pos in pending:
            kind, source = pending[pos]
            events.append((kind, op, dict(source=source, run=cid, slot=NAMES[pos])))
        if op in ("IN", "SYS"):
            pending[pos] = (op, cid)
        elif op in ("RUN", "CLR"):
            pending.pop(pos, None)
    return tape, events


def schedules(a, reel, budget=30000):
    """Enumerate compatible FIFO merges, pruning at each observation."""
    counts = [0] * 3

    def search(pos, parity, occupied, prefix):
        nonlocal budget
        budget -= 1
        if budget < 0:
            raise TimeoutError("reel branching limit")
        if len(prefix) == STEPS:
            yield prefix
            return
        t, b, d = reel.tape[len(prefix)]
        for lane, name in enumerate(LANES):
            if counts[lane] == len(reel.cards[lane]):
                continue
            card = reel.cards[lane][counts[lane]]
            dest, mask, slots, (tone, busy, depth) = transition(a, pos, parity, occupied, card)
            if ((t is None or t == tone) and (b is None or busy == b)
                    and (d is None or depth == d)):
                counts[lane] += 1
                yield from search(dest, mask, slots, prefix + name)
                counts[lane] -= 1

    yield from search(reel.start, 0, 0, "")


def make_reel(rng, a):
    start = rng.randrange(N)
    order = "".join(rng.sample(LANES * 6, STEPS))
    moves = rng.choices("LR", k=STEPS)
    # Reserve four disjoint return visits. This guarantees both real and
    # misleading receipts without repeatedly guessing rare event combinations.
    last, pairs, eligible = {}, [], set()
    restored, reversals = set(), 0
    pos, parity = start, 0
    for tick, move in enumerate(moves):
        reverse = (parity >> pos) & 1
        reversals += reverse
        edge = (pos, (move == "R") ^ reverse)
        if edge in a.lost:
            restored.add(edge)
        pos, parity, _, _ = transition(a, pos, parity, 0, (move, "SIM"))
        if pos in last:
            pairs.append((last[pos], tick))
            # Keep the external receipt late and dependent on the restored graph.
            if (tick >= 9 and tick - last[pos] >= 3 and order[last[pos]] != order[tick]
                    and len(restored) >= 3 and reversals >= 2):
                eligible.add(tick)
        last[pos] = tick
    if not eligible:
        return None
    rng.shuffle(pairs)
    ops = [None] * STEPS
    for before, after in (("IN", "RUN"), ("IN", "SIM"), ("SYS", "RUN"), ("IN", "SYS")):
        for i, j in pairs:
            if ops[i] or ops[j] or (before == "IN" and after == "RUN" and j not in eligible):
                continue
            ops[i], ops[j] = before, after
            break
        else:
            return None
    rest = ["IN", "SYS", "SYS", "SIM", "SIM", "RUN", "RUN", "RUN", "CLR", "CLR"]
    rng.shuffle(rest)
    cards = [[] for _ in LANES]
    for lane, move, op in zip(order, moves, ops):
        cards[LANES.index(lane)].append((move, op or rest.pop()))
    tape, events = replay(a, start, cards, order)
    confirmed = [ev for k, op, ev in events if k == "IN" and op == "RUN"]
    if len(confirmed) != 1:
        return None
    proof = confirmed[0]
    # Keep only periodic depth checkpoints and partial audio / occupancy channels.
    tape = [[t, b, d if i % 3 == 2 else None] for i, (t, b, d) in enumerate(tape)]
    reel = Reel(start, cards, tape, order, proof)
    if not unique(schedules(a, reel), order):
        return None
    removed = 0
    for i, j in rng.sample([(i, j) for i in range(STEPS) for j in (0, 1)], STEPS * 2):
        old, tape[i][j] = tape[i][j], None
        try:
            ok = unique(schedules(a, reel, 3200), order)
        except TimeoutError:
            ok = False
        if not ok:
            tape[i][j] = old
        else:
            removed += 1
            if removed >= 26:
                break
    # Reject exceptionally verbose tapes when the search cap prevented thinning.
    return reel if removed >= 23 else None


def create(seed=None):
    rng = Random(randbits(128) if seed is None else seed)
    for _ in range(100):
        try:
            archive = make_archive(rng)
            if archive:
                for _ in range(400):
                    reel = make_reel(rng, archive)
                    if reel:
                        return archive, reel
        except TimeoutError:
            continue
    raise RuntimeError("case generation budget exhausted")
