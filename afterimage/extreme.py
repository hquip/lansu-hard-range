"""Closed-world evidence reconstruction. All records are inert and synthetic."""
from dataclasses import dataclass
from itertools import combinations
from random import Random
from secrets import randbits, token_hex

from .topics import MODES, TOPICS

LANES = "ABCD"
BEATS = 24
SCHEMA = {
    "open": {"topic": "integer 1..36"},
    "clock": {"case": "string", "order": "24 lane letters", "band": "tick", "total": "tick"},
    "trace": {"case": "string", "chains": ["A1-B2-C3"]},
    "audit": {"case": "string", "left": ["A1"], "right": ["B2"], "switches": ["W01"]},
}
RULES = [
    "每轨六张卡，依序各取一次。每拍记录卡的色号。每三拍把三张卡的脉冲按本卷权重相乘再相加，每组独立计算。四个缺色不作约束。有且只有一个可见色号和一个组末合计不正确。填两个读数所在的拍号。",
    "按复原顺序读卡。起点卡进入出槽。中继卡按第一条取卡规则从入槽取走起点卡，再将这对卡投入出槽。终点卡按第二条规则从入槽取走整对卡。首取最早，尾取最新，次取第二早，只有一张就取它。预演也消耗卡，但不计入异常。只提交未满足约定的实记链，按终点拍号从早到晚排列。",
    "左、右两轮都从原始空槽重新开始，只更改取卡规则。分别找出异常实记终点。选择数量最少的开关，覆盖原、左、右三轮全部异常，不能命中任何正常实记或预演。开关只作用于最终结果，不改变取卡顺序。"
]


def timeline(lanes, order):
    it = {key: iter(lane) for key, lane in lanes.items()}
    return [next(it[k]) for k in order]


def histories(clock, weights, budget=45000):
    """Bounded search using just the public journal. Stop once a second history exists."""
    lanes, tape = clock["lanes"], clock["tape"]
    counts = dict.fromkeys(LANES, 0)

    def visit(prefix, band, total, acc):
        nonlocal budget
        budget -= 1
        if budget < 0:
            raise TimeoutError
        i = len(prefix)
        if i == BEATS:
            if band and total:
                yield prefix, band, total
            return
        row = tape[i]
        for lane in LANES:
            index = counts[lane]
            if index == 6:
                continue
            card = lanes[lane][index]
            wrong = row["band"] is not None and row["band"] != card["band"]
            if wrong and band:
                continue
            value = acc + card["pulse"] * weights[i % 3]
            end = i % 3 == 2
            wrong_sum = end and row["total"] != value
            if wrong_sum and total:
                continue
            counts[lane] += 1
            yield from visit(prefix+lane, i+1 if wrong else band, i+1 if wrong_sum else total,
                             0 if end else value)
            counts[lane] -= 1

    yield from visit("", 0, 0, 0)


def journal(rng, topic):
    for _ in range(80):
        lanes = {k: [dict(id=k+str(i+1), band=rng.randint(1, 4), pulse=rng.randint(1, 9))
                     for i in range(6)] for k in LANES}
        order = "".join(rng.sample(LANES*6, BEATS))
        gaps = set(rng.sample(range(BEATS), 4))
        bad = rng.choice(sorted(set(range(4, 23))-gaps))
        miscount = rng.choice([i for i in range(5, 24, 3) if i//3 != bad//3])
        tape, value = [], 0
        for i, card in enumerate(timeline(lanes, order)):
            value += card["pulse"] * topic.weights[i % 3]
            tone = None if i in gaps else card["band"]
            if i == bad:
                tone = 1 + (tone + rng.randrange(3)) % 4
            total = None
            if i % 3 == 2:
                total = value
                if i == miscount:
                    total += rng.choice([d for d in (-3, -2, -1, 1, 2, 3) if 6 <= total+d <= 54])
                value = 0
            tape.append(dict(tick=i+1, band=tone, total=total))
        clock = dict(lanes=lanes, tape=tape)
        try:
            answers = histories(clock, topic.weights)
            if next(answers, None) == (order, bad+1, miscount+1) and next(answers, None) is None:
                return clock, dict(order=order, band=bad+1, total=miscount+1)
        except TimeoutError:
            continue
    raise RuntimeError("journal budget")


def match(rows, modes):
    queues = {k: [] for k in "KMRS"}
    for row in rows:
        role = row["role"]
        path = []
        if role:
            pool = queues[row["src"]]
            mode = modes[role-1]
            index = {"首": 0, "尾": -1, "次": min(len(pool)-1, 1)}[mode]
            path = pool.pop(index)
        path = path + [row]
        if role == 2:
            yield path
        else:
            queues[row["dst"]].append(path)


def violations(rows, topic, modes):
    return [[item["id"] for item in chain] for chain in match(rows, modes)
            if chain[-1]["live"] and not topic.legal([x for row in chain for x in row["values"]])]


def weave(rng, keys):
    # Queue depth is independent of the discipline. The same cards admit alternative histories.
    pending = dict.fromkeys("KMRS", 0)
    remaining = [8, 8, 8]
    rows = []
    for key in keys:
        choices = [0] * remaining[0]
        if pending["K"] + pending["M"]:
            choices += [1] * remaining[1]
        if pending["R"] + pending["S"]:
            choices += [2] * remaining[2]
        role = rng.choice(choices)
        remaining[role] -= 1
        src = dst = None
        if role:
            src = rng.choice([s for s in ("KM" if role == 1 else "RS") if pending[s]])
            pending[src] -= 1
        if role != 2:
            dst = rng.choice("KM" if role == 0 else "RS")
            pending[dst] += 1
        rows.append(dict(id=key, role=role, src=src, dst=dst))
    return rows


def corrupt(rng, topic, good):
    # A bad chain differs from a legal one by exactly one field.
    candidates = []
    for i in range(6):
        for num in range(1, 5):
            values = good[:i] + (num,) + good[i+1:]
            if not topic.legal(values):
                candidates.append(values)
    return rng.choice(candidates)


def trace(rng, topic, keys):
    for _ in range(100):
        rows = weave(rng, keys)
        branches = [m+n for m in MODES for n in MODES if m+n != topic.modes]
        rng.shuffle(branches)
        original = list(match(rows, topic.modes))
        variants = {mode: list(match(rows, mode)) for mode in branches}
        variants = {m: chains for m, chains in variants.items()
                    if sum(x != y for x, y in zip(chains, original)) >= 4}
        if len(variants) < 2:
            continue
        bad = set(rng.sample(range(8), rng.choice([5, 6])))
        preview = set(rng.sample(sorted(bad), 2))
        for i, chain in enumerate(original):
            values = rng.choice(topic.accepted())
            if i in bad:
                values = corrupt(rng, topic, values)
            chain[2]["live"] = i not in preview
            for j, row in enumerate(chain):
                row["values"] = list(values[j*2:j*2+2])
        reports = {m: violations(rows, topic, m) for m in (topic.modes, *variants)}
        flags = {m: tuple(path[-1] for path in report) for m, report in reports.items()}
        candidates = [m for m in variants if 2 <= len(flags[m]) <= 5
                      and flags[m] != flags[topic.modes]]
        for x, y in combinations(candidates, 2):
            if flags[x] != flags[y] and sum(u != v for u, v in zip(variants[x], variants[y])) >= 4:
                modes = [topic.modes, x, y]
                return rows, modes, [reports[m] for m in modes]
    raise RuntimeError("trace budget")


def minima(switches, required):
    safe = [code for code, marks in switches.items() if set(marks) <= required]
    for size in range(1, len(safe)+1):
        found = []
        for group in combinations(safe, size):
            if set().union(*(switches[k] for k in group)) == required:
                found.append(list(group))
                if len(found) == 2:
                    return found
        if found:
            return found
    return []


def plan(rng, sinks, reports):
    required = {prefix + path[-1] for prefix, report in zip("OXY", reports) for path in report}
    valid = sorted(required)
    forbidden = sorted({p + t for p in "OXY" for t in sinks} - required)
    for _ in range(120):
        rng.shuffle(valid)
        marks = []
        for i in range(4):
            subset = set(valid[i::4])
            subset.update(rng.sample(sorted(required-subset), 1))
            marks.append(sorted(subset))
        for _ in range(5):
            marks.append(sorted(rng.sample(valid, rng.randint(2, 4))))
        for _ in range(3):
            marks.append(sorted(rng.sample(valid, 3) + [rng.choice(forbidden)]))
        if len({tuple(g) for g in marks}) != len(marks):
            continue
        rng.shuffle(marks)
        switches = {f"W{i+1:02}": m for i, m in enumerate(marks)}
        best = minima(switches, required)
        if len(best) == 1 and len(best[0]) == 4:
            return switches, best[0]
    raise RuntimeError("switch budget")


@dataclass
class Mission:
    key: str
    topic: object
    clock: dict
    answer: dict
    rows: list
    modes: list
    reports: list
    switches: dict
    best: list
    stage: int = 1
    flag: str = ""

    def view(self):
        out = dict(case=self.key, topic=self.topic.card, clock=self.clock, stage=self.stage)
        if self.stage >= 2:
            out.update(history=self.answer, rows=self.rows)
        if self.stage >= 3:
            out.update(chains=["-".join(chain) for chain in self.reports[0]],
                       modes=self.modes, switches=self.switches)
        if self.stage == 4:
            out.update(flag=self.flag, reports=self.reports, best=self.best)
        return out

    def grade(self, action, data):
        if action == "resume":
            return 200, self.view()
        if action not in ("clock", "trace", "audit"):
            return 409, {"error": "案卷类型不匹配。"}
        step = ("clock", "trace", "audit").index(action)+1
        if step > self.stage:
            return 409, {"error": "请先完成前一轮核验。"}
        if step == 1:
            ok = all(type(data[k]) is type(v) and data[k] == v for k, v in self.answer.items())
        elif step == 2:
            ok = data["chains"] == ["-".join(c) for c in self.reports[0]]
        else:
            picks = data["switches"]
            ok = (data["left"] == [c[-1] for c in self.reports[1]]
                  and data["right"] == [c[-1] for c in self.reports[2]]
                  and isinstance(picks, list) and all(isinstance(k, str) for k in picks)
                  and sorted(picks) == self.best)
        if not ok:
            return 422, {"error": "证据不一致。此轮不提供逐项正误，草稿已保留。"}
        if step == self.stage:
            self.stage += 1
            if self.stage == 4:
                self.flag = f"flag{{apex_{self.topic.num:02}_{token_hex(12)}}}"
        return 200, self.view()


def create(number, seed=None):
    rng = Random(randbits(128) if seed is None else seed)
    topic = TOPICS[number]
    clock, answer = journal(rng, topic)
    keys = [row["id"] for row in timeline(clock["lanes"], answer["order"])]
    for _ in range(4):
        try:
            rows, modes, reports = trace(rng, topic, keys)
            sinks = [row["id"] for row in rows if row["role"] == 2]
            switches, best = plan(rng, sinks, reports)
            return Mission(token_hex(16), topic, clock, answer, rows, modes,
                           reports, switches, best)
        except RuntimeError:
            continue
    raise RuntimeError("mission budget")
