"""Regression tests for the two toy cases. Only loopback and in-memory fixtures."""
import json
import threading
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import afterimage as app
from afterimage import engine
from afterimage.__main__ import Handler


def cursor(records, links, pos):
    # Independent reference model operating on the public wire format.
    rows = {row["id"]: row for row in records}
    times = dict.fromkeys(rows, 0)

    def advance(move):
        nonlocal pos
        obj = rows[pos]
        left, right = obj["raw"][::1 if obj["version"] == 2 else -1]
        if times[pos] % 2:
            left, right = right, left
        times[pos] += 1
        pos = (left if move == "L" else right) or links[pos]
        return rows[pos]

    return advance


class EngineTests(unittest.TestCase):
    def test_versions_aliases_and_self_loop(self):
        rows = [{"id": "A", "version": 1, "raw": ["B", None]},
                {"id": "B", "version": 2, "raw": ["A", "B"]}]
        step = cursor(rows, {"A": "A"}, "A")
        self.assertEqual([step(m)["id"] for m in "LLLL"], list("ABAA"))
        self.assertEqual(engine.walk([[0, 1], [0, 1]], "27", 0, "LLLL"), ("2722", 2))

    def test_uniqueness_and_public_replay(self):
        for seed in range(15):
            with self.subTest(seed=seed):
                a, r = engine.create(seed)
                self.assertEqual(list(engine.repairs(a)), [(a.repair(), a.stale)])
                self.assertEqual(list(engine.schedules(a, r)), [r.order])
                public = a.evidence()
                records, links = public["records"], a.repair()
                self.assertEqual(sorted(links.values()), public["bag"])
                self.assertEqual(sum(None in row["raw"] for row in records), 9)
                bad = []
                for p in public["probes"]:
                    step = cursor(records, links, p["start"])
                    events = [step(m) for m in p["path"]]
                    count = len({p["start"]} | {row["id"] for row in events})
                    if count != p["distinct"] or any(
                            tone not in ("?", row["tone"])
                            for tone, row in zip(p["tones"], events)):
                        bad.append(p["id"])
                self.assertEqual(bad, [f"P{a.stale+1:02}"])

                reel = r.evidence()
                self.assertLessEqual(sum(value is not None for row in r.tape for value in row), 19)
                step = cursor(records, links, reel["start"])
                queues = {k: iter(v) for k, v in reel["lanes"].items()}
                slots, hits, previews, local, replacements = {}, [], set(), [], []
                times, restored, flips = {}, set(), 0
                origin = reel["start"]
                times_written = {}
                for name, tick in zip(r.order, reel["tape"]):
                    card = next(queues[name])
                    prior = times.get(origin, 0)
                    flips += prior % 2
                    times[origin] = prior + 1
                    row = next(rec for rec in records if rec["id"] == origin)
                    raw_index = ((card["move"] == "R") + prior + (row["version"] == 1)) % 2
                    if row["raw"][raw_index] is None:
                        restored.add(origin)
                    dest = step(card["move"])
                    pos = dest["id"]
                    origin = pos
                    self.assertIn(tick["tone"], [None, dest["tone"]])
                    self.assertIn(tick["busy"], [None, int(pos in slots)])
                    if card["op"] in ("IN", "SYS"):
                        if pos in slots:
                            replacements.append(pos)
                        slots[pos] = card
                        times_written[card["id"]] = tick["tick"]
                    elif card["op"] == "CLR":
                        slots.pop(pos, None)
                    elif card["op"] == "SIM" and pos in slots:
                        if slots[pos]["op"] == "IN":
                            previews.add(slots[pos]["id"])
                    elif card["op"] == "RUN" and pos in slots:
                        prev = slots.pop(pos)
                        if prev["op"] == "IN":
                            self.assertGreaterEqual(tick["tick"], 10)
                            self.assertGreaterEqual(tick["tick"] - times_written[prev["id"]], 3)
                            self.assertGreaterEqual(len(restored), 3)
                            self.assertGreaterEqual(flips, 2)
                        (hits if prev["op"] == "IN" else local).append(
                            dict(source=prev["id"], run=card["id"], slot=pos))
                    self.assertIn(tick["depth"], [None, len(slots)])
                self.assertEqual(hits, [r.proof])
                self.assertNotEqual(hits[0]["source"][0], hits[0]["run"][0])
                self.assertTrue(previews - {hits[0]["source"]})
                self.assertTrue(local and replacements)
                self.assertTrue(all(not list(q) for q in queues.values()))

    def test_ambiguous_and_over_budget(self):
        a, r = engine.create(0)
        a.probes = []
        r.tape = [[None, None, None]] * engine.STEPS
        self.assertFalse(engine.unique(engine.repairs(a), (a.repair(), a.stale)))
        self.assertFalse(engine.unique(engine.schedules(a, r), r.order))
        with self.assertRaises(TimeoutError):
            next(engine.schedules(a, r, 0))
        with self.assertRaises(TimeoutError):
            next(engine.repairs(a, 0))


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.fixture = engine.create(31)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def setUp(self):
        with app.LOCK:
            app.CASES.clear()
        mock = patch.object(app.engine, "create", return_value=self.fixture)
        mock.start()
        self.addCleanup(mock.stop)

    def request(self, path, payload=None, mime="application/json"):
        conn = HTTPConnection(*self.server.server_address, timeout=4)
        try:
            if payload is None:
                conn.request("GET", path)
            else:
                raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                conn.request("POST", app.BASE + "/" + path, raw, {"Content-Type": mime})
            res = conn.getresponse()
            obj = res.read()
            if res.headers.get_content_type() == "application/json":
                obj = json.loads(obj)
            return res.status, obj
        finally:
            conn.close()

    def test_assets_and_rules(self):
        self.assertEqual(self.request("/afterimage")[0], 302)
        for path in app.ASSETS:
            self.assertEqual(self.request(path)[0], 200)
        self.assertEqual(self.request("/afterimage/engine.py")[0], 404)
        self.assertIn("rules", self.request(app.BASE)[1])

    def test_full_case_and_decoys(self):
        code, start = self.request("new", {})
        self.assertEqual(code, 201)
        self.assertEqual(set(start), {"case", "stage", "archive"})
        key = start["case"]
        a, r = self.fixture
        restore = dict(case=key, links=a.repair(), stale=f"P{a.stale+1:02}")
        final = dict(case=key, order=r.order, **r.proof)
        self.assertEqual(self.request("verify", final)[0], 409)
        self.assertEqual(self.request("restore", {**restore, "links": {}})[0], 422)
        self.assertEqual(self.request("restore", {**restore, "stale": "P00"})[0], 422)
        self.assertEqual(self.request("resume", {"case": key}), (200, start))
        code, first = self.request("restore", restore)
        self.assertEqual(code, 200)
        self.assertEqual(first["stage"], 2)
        self.assertIn("restore_flag", first)
        self.assertNotIn("verify_flag", first)
        self.assertEqual(set(first["reel"]), {"start","lanes","tape"})
        for field in ["order", "slot", "run", "source"]:
            self.assertEqual(self.request("verify", {**final, field: ""})[0], 422)
        code, done = self.request("verify", final)
        self.assertEqual(code, 200)
        self.assertEqual(done["stage"], 3)
        self.assertEqual(first["restore_flag"], done["restore_flag"])
        self.assertNotEqual(first["restore_flag"], done["verify_flag"])
        self.assertEqual(self.request("resume", {"case": key}), (200, done))
        self.assertEqual(self.request("verify", final), (200, done))
        other = self.request("new", {})[1]
        self.assertNotEqual(other["case"], key)
        self.assertEqual(other["stage"], 1)
        self.assertNotEqual(self.request("restore", {**restore, "case": other["case"]})[1]["restore_flag"],
                            first["restore_flag"])

    def test_concurrent_retries(self):
        key = self.request("new", {})[1]["case"]
        a, _ = self.fixture
        data = dict(case=key, links=a.repair(), stale=f"P{a.stale+1:02}")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.request("restore", data), range(8)))
        self.assertEqual({code for code, obj in results}, {200})
        self.assertEqual(len({obj["restore_flag"] for code, obj in results}), 1)

    def test_bounded_history(self):
        with patch.object(app, "MAX_CASES", 2):
            first, second = [self.request("new", {})[1]["case"] for _ in range(2)]
            self.request("resume", {"case": first})
            self.request("new", {})
            self.assertEqual(self.request("resume", {"case": second})[0], 404)
            self.assertEqual(self.request("resume", {"case": first})[0], 200)

    def test_malformed_inputs(self):
        for bad in ([], b"\xff", b"{", b'{"a":1,"a":1}', b"["*1500 + b"]"*1500, {"extra":1}):
            self.assertEqual(self.request("new", bad)[0], 400)
        self.assertEqual(self.request("new", b"x"*4097)[0], 413)
        self.assertEqual(self.request("new", {}, "text/plain")[0], 415)
        self.assertEqual(self.request("resume", {"case": []})[0], 400)
        self.assertEqual(self.request("invalid", {})[0], 404)
        self.assertFalse(app.CASES)


@unittest.skipUnless(Path(__file__).resolve().parents[1].joinpath("range.py").is_file(),
                     "the standalone package excludes the original server")
class IntegrationTests(unittest.TestCase):
    def test_existing_app(self):
        from range import AppHandler
        with ThreadingHTTPServer(("127.0.0.1", 0), AppHandler) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = HTTPConnection(*server.server_address, timeout=6)
            try:
                for path, needle in [("/", b"/afterimage/"), ("/health", b'"ok": true'),
                                     ("/afterimage/", b"desk.js"), (app.BASE, b'"rules"')]:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(needle, response.read())
                conn.request("POST", app.BASE + "/new", b"{}", {"Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, 201)
                self.assertEqual(json.loads(response.read())["stage"], 1)
            finally:
                conn.close()
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
