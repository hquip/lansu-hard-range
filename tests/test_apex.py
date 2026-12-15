"""Contract checks for all synthetic topics, using a separate public-data replay."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from itertools import combinations, product
import json
import threading
import unittest

import afterimage as app
from afterimage.__main__ import Handler
from afterimage import extreme


def allowed(rule, values):
    lookup = dict(zip("abcdef", values))
    lookup.update({str(i): i for i in range(1, 5)})
    for group in rule.split(" & "):
        for test in group.strip("()").split(" / "):
            a, b = lookup[test[0]], lookup[test[-1]]
            if {"=": a == b, "!=": a != b, ">": a > b, "<": a < b,
                    ">=": a >= b, "<=": a <= b}[test[1:-1]]:
                break
        else:
            return False
    return True


def replay(rows, modes, rule):
    stacks = {k: [] for k in "KMRS"}
    alarms, seen = [], []
    for row in rows:
        if row["src"]:
            options = stacks[row["src"]]
            pick = modes[row["role"]-1]
            n = 0 if pick == "尾" else len(options)-1
            if pick == "次" and n:
                n -= 1
            group = options.pop(n) + [row]
        else:
            group = [row]
        if row["dst"]:
            stacks[row["dst"]].insert(0, group)
        else:
            values = sum([r["values"] for r in group], [])
            chain = "-".join(r["id"] for r in group)
            seen.append(chain)
            if not allowed(rule, values) and row["live"]:
                alarms.append(chain)
    assert not any(stacks.values()) and len(seen) == 8
    return alarms, seen


class GeneratorTests(unittest.TestCase):
    def test_36_independent_rules(self):
        self.assertEqual(list(extreme.TOPICS), list(range(1, 37)))
        truth = set()
        for topic in extreme.TOPICS.values():
            expected = tuple(v for v in product(range(1,5), repeat=6) if allowed(topic.card["rule"], v))
            self.assertTrue(expected)
            self.assertEqual(expected, tuple(topic.accepted()))
            truth.add(expected)
        self.assertEqual(len(truth), 36)

    def test_variants_unique_and_replayable(self):
        for n in extreme.TOPICS:
            with self.subTest(topic=n):
                # Includes the previous budget regression at topic 17, seed 76.
                case = extreme.create(n, 76)
                clock = case.view()["clock"]
                a = case.answer
                expected = (a["order"], a["band"], a["total"])
                self.assertEqual(list(extreme.histories(clock,case.topic.weights)), [expected])
                offsets = dict.fromkeys("ABCD", 0)
                mismatch, wrong_sum, ids = [], [], []
                acc = 0
                for i, key in enumerate(a["order"]):
                    event = clock["lanes"][key][offsets[key]]
                    ids.append(event["id"])
                    offsets[key] += 1
                    acc += event["pulse"] * case.topic.weights[i%3]
                    tick = clock["tape"][i]
                    if tick["band"] not in (None, event["band"]):
                        mismatch.append(i+1)
                    if (i+1)%3 == 0:
                        if acc != tick["total"]:
                            wrong_sum.append(i+1)
                        acc = 0
                self.assertEqual(sum(t["band"] is None for t in clock["tape"]), 4)
                self.assertEqual(mismatch, [a["band"]])
                self.assertEqual(wrong_sum, [a["total"]])
                self.assertEqual(ids, [r["id"] for r in case.rows])
                required = set()
                views, ends = [], set()
                for j, mode in enumerate(case.modes):
                    alarms, chains = replay(case.rows, mode, case.topic.card["rule"])
                    self.assertEqual(alarms, ["-".join(group) for group in case.reports[j]])
                    self.assertTrue(all(len(set(chains)-set(old))>=4 for old in views))
                    views.append(chains)
                    ends.add(tuple(item[-2:] for item in alarms))
                    required.update("OXY"[j]+s[-2:] for s in alarms)
                self.assertEqual(len(ends),3)
                self.assertEqual(sum(r.get("live") is False for r in case.rows),2)
                self.assertEqual(len(case.switches),12)
                found = []
                for k in range(1, len(case.best)+1):
                    for comb in combinations(case.switches, k):
                        if {v for code in comb for v in case.switches[code]} == required:
                            found.append(list(comb))
                self.assertEqual(found,[case.best])


class LocalHandler(Handler):
    def log_message(self,*args):
        pass


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def post(self, action, status, **data):
        conn = HTTPConnection(*self.server.server_address, timeout=6)
        try:
            conn.request("POST", app.BASE+"/"+action, json.dumps(data),
                         {"Content-Type": "application/json"})
            response = conn.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, status, body.get("error"))
            if status >= 400:
                self.assertEqual(set(body), {"error"})
            return body
        finally:
            conn.close()

    def test_invalid_topic(self):
        for topic in (True, False, 0, 37, "01", [], {}, None):
            self.post("open", 400, topic=topic)

    def test_all_topics_over_http(self):
        flags = set()
        for n in extreme.TOPICS:
            with self.subTest(topic=n):
                start = self.post("open",201,topic=n)
                self.assertEqual(start["topic"]["id"],n)
                self.assertEqual(set(start), {"case","stage","clock","topic"})
                key = start["case"]
                with app.LOCK:
                    mission = app.CASES[key]
                self.post("trace",409,case=key,chains=[])
                self.post("restore",409,case=key,links={},stale="P01")
                self.post("clock",422,case=key,**dict(mission.answer,band=0))
                second = self.post("clock",200,case=key,**mission.answer)
                self.assertEqual(second["stage"],2)
                self.assertNotIn("chains",second)
                self.assertNotIn("modes",second)
                alarms = replay(second["rows"],second["topic"]["modes"],second["topic"]["rule"])[0]
                self.post("trace",422,case=key,chains=alarms[:-1])
                self.post("trace",422,case=key,chains=alarms[::-1])
                third = self.post("trace",200,case=key,chains=alarms)
                self.assertEqual(third["stage"],3)
                self.assertNotIn("best",third)
                self.assertNotIn("reports",third)
                self.assertNotIn("flag",third)
                left, right = [[x[-2:] for x in replay(third["rows"],mode,third["topic"]["rule"])[0]]
                               for mode in third["modes"][1:]]
                proof = dict(case=key,left=left,right=right,switches=mission.best[::-1])
                self.post("audit",422,**dict(proof,left=right,right=left))
                self.post("audit",422,**dict(proof,switches=mission.best[:-1]))
                self.post("audit",422,**dict(proof,switches=list(mission.switches)))
                self.post("audit",422,**dict(proof,switches=mission.best*2))
                result = self.post("audit",200,**proof)
                self.assertEqual(result["stage"],4)
                self.assertEqual(result,self.post("audit",200,**proof))
                self.assertEqual(result,self.post("resume",200,case=key))
                self.assertRegex(result["flag"],rf"^flag\{{apex_{n:02}_[0-9a-f]{{24}}\}}$")
                flags.add(result["flag"])
        self.assertEqual(len(flags),36)


if __name__ == "__main__":
    unittest.main()
