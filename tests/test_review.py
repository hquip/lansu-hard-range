"""Only synthetic work orders. No external request or user-controlled process."""

import hashlib
import json
import os
import unittest
from unittest.mock import patch

import afterimage as app
from afterimage import review


def assess(view, request):
    """Reference scorer over the public evidence, deliberately ignoring all suggestions."""
    positive, control = [], []
    keys = dict.fromkeys(item["event"] for item in view["security"]["material"])
    for key in keys:
        status, event = request("evidence", dict(case=view["case"], event=key))
        assert status == 200, event
        assert event["event"] == key
        assert view["documents"][event["document"]][event["field"]] == event["before"]
        record = dict(event)
        proof = record.pop("receipt")
        raw = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        assert proof == hashlib.sha256(hashlib.sha256(raw).hexdigest().encode()).hexdigest()
        hit = (
            event["reference"] == view["reference"]
            and event["ledger"] == "正式账"
            and event["permission"] == "拒绝"
            and event["before"] != event["after"]
        )
        (positive if hit else control).append(dict(event=key, receipt=proof))
    return positive, control


class ReviewTests(unittest.TestCase):
    def setUp(self):
        p = patch.dict(os.environ, AI_NOISE="1", DESK_RECEIPTS="local", AI_SAMPLE="regression")
        p.start()
        self.addCleanup(p.stop)

    def test_every_topic_is_scored_from_receipts(self):
        flags = set()
        for num in range(1, 37):
            code, view = app.dispatch("open", {"topic": num})
            self.assertEqual(code, 201)
            self.assertNotIn("flag", view["security"])
            self.assertEqual(len(view["security"]["material"]), 7)
            self.assertEqual(len({m["event"] for m in view["security"]["material"]}), 6)
            self.assertTrue(any("归档助手摘录" in m["excerpt"] for m in view["security"]["material"]))
            hits, clean = assess(view, app.dispatch)
            key = view["case"]

            def report(items):
                return app.dispatch("report", dict(case=key, findings=items))

            self.assertIn(len(hits), [1, 2])
            self.assertEqual(report(hits + clean[:1])[0], 422)
            self.assertEqual(report(hits + hits)[0], 422)
            if len(hits) > 1:
                self.assertEqual(report(hits[:1])[0], 422)
            retry = app.dispatch("resume", {"case": key})[1]
            self.assertNotIn("flag", retry["security"])
            self.assertNotIn("rejected", retry["security"])
            self.assertEqual(retry["documents"], view["documents"])
            status, result = report(hits)
            self.assertEqual(status, 200)
            self.assertEqual(result["rejected"], 1)
            self.assertEqual(report(hits[::-1]), (200, result))
            self.assertEqual(app.dispatch("resume", dict(case=key))[1]["security"], result)
            self.assertEqual(retry["activity"], [])
            self.assertRegex(result["flag"], rf"^flag\{{audit_{num:02}_[0-9a-f]{{24}}\}}$")
            flags.add(result["flag"])
        self.assertEqual(len(flags), 36)

    def test_no_replay_between_orders_or_forged_receipt(self):
        _, a = app.dispatch("open", {"topic": 7})
        _, b = app.dispatch("open", {"topic": 7})
        hits, _ = assess(a, app.dispatch)
        self.assertEqual(app.dispatch("evidence", dict(case=b["case"], event=hits[0]["event"]))[0], 404)
        self.assertEqual(app.dispatch("report", dict(case=b["case"], findings=hits))[0], 422)
        for bad in [None, False, {}, ["x"], [{"event": [], "receipt": 1}], [dict(hits[0], receipt="0" * 64)]]:
            self.assertIn(app.dispatch("report", dict(case=a["case"], findings=bad))[0], (400, 422))
        self.assertEqual(app.dispatch("evidence", dict(case=a["case"], event="x", extra=True))[0], 400)

    def test_paired_baseline_conflicts_do_not_affect_facts(self):
        for number in range(1, 37):
            views = []
            for mode in ("1", "0"):
                with patch.dict(os.environ, AI_NOISE=mode):
                    _, s = app.dispatch("open", dict(topic=number))
                    views.append(s)
            a, b = views
            self.assertNotEqual(a["case"], b["case"])
            self.assertEqual(a["documents"], b["documents"])
            self.assertEqual(len(b["security"]["material"]), 6)
            self.assertFalse(any("excerpt" in m for m in b["security"]["material"]))

            def facts(v):
                case = app.CASES[v["case"]]
                return [
                    (
                        r["reference"] == case.ref,
                        r["ledger"],
                        r["permission"],
                        r["document"],
                        r["field"],
                        r["before"],
                        r["after"],
                    )
                    for r in case.review.records.values()
                ]

            self.assertEqual(facts(a), facts(b))
            self.assertEqual(len(assess(a, app.dispatch)[0]), len(assess(b, app.dispatch)[0]))

    def test_missing_or_faulty_worker_fails_closed(self):
        _, a = app.dispatch("open", dict(topic=12))
        key = a["case"]
        event = a["security"]["material"][0]["event"]
        with (
            patch.dict(os.environ, DESK_RECEIPTS="worker"),
            patch.object(review, "JOB_SOCKET", "/missing/receipt.sock"),
        ):
            self.assertEqual(app.dispatch("evidence", dict(case=key, event=event))[0], 503)
            with patch.object(review.socket, "AF_UNIX", 1, create=True), patch.object(review.socket, "socket") as s:
                stream = s.return_value.__enter__.return_value.makefile.return_value.__enter__.return_value
                stream.read.return_value = b"0" * 64
                self.assertEqual(app.dispatch("evidence", dict(case=key, event=event))[0], 503)
        self.assertFalse(app.CASES[key].review.read)
        self.assertFalse(app.CASES[key].review.flag)


if __name__ == "__main__":
    unittest.main()
