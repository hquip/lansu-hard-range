"""HTTP regression tests for the business desk. Only loopback and in-memory fixtures."""
import json
import threading
import unittest
from pathlib import Path
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import afterimage as app
from afterimage.__main__ import Handler


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join()

    def setUp(self):
        with app.LOCK:
            app.CASES.clear()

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

    def test_business_assets_and_catalog(self):
        self.assertEqual(self.request("/afterimage")[0], 302)
        for path in app.ASSETS:
            self.assertEqual(self.request(path)[0], 200)
        status, catalog = self.request(app.BASE)
        self.assertEqual(status, 200)
        self.assertEqual([t["id"] for t in catalog["topics"]], list(range(1, 37)))
        for number in (11, 12):
            code, ticket = self.request("open", {"topic": number})
            self.assertEqual(code, 201)
            self.assertEqual(ticket["topic"]["id"], number)
            self.assertTrue(ticket["documents"])
            self.assertTrue(ticket["actions"])

    def test_removed_routes_are_unavailable(self):
        for topic in (None, 11, 12):
            with self.subTest(topic=topic), patch.object(
                app, "TARGET", app.target_for(str(topic)) if topic else None
            ):
                catalog = self.request(app.BASE)[1]
                self.assertFalse(catalog.get("rules"))
                for path in ("classic", "index.html", "ui.js", "ui.css", "engine.py"):
                    self.assertEqual(self.request("/afterimage/" + path)[0], 404)
                for action in ("new", "restore", "verify"):
                    self.assertNotIn(app.BASE + "/" + action, catalog["post"])
                    self.assertEqual(self.request(action, {})[0], 404)
                self.assertEqual(app.BASE + "/verify-flag" in catalog["post"], topic is not None)
        self.assertFalse(app.CASES)

    def test_bounded_history(self):
        with patch.object(app, "MAX_CASES", 2):
            first, second = [self.request("open", {"topic": 11})[1]["case"] for _ in range(2)]
            self.request("resume", {"case": first})
            self.request("open", {"topic": 11})
            self.assertEqual(self.request("resume", {"case": second})[0], 404)
            self.assertEqual(self.request("resume", {"case": first})[0], 200)

    def test_malformed_inputs(self):
        for bad in ([], b"\xff", b"{", b'{"a":1,"a":1}', b"["*1500 + b"]"*1500, {"extra":1}):
            self.assertEqual(self.request("open", bad)[0], 400)
        self.assertEqual(self.request("open", b"x"*4097)[0], 413)
        self.assertEqual(self.request("open", {}, "text/plain")[0], 415)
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
                                     ("/afterimage/", b"desk.js"), (app.BASE, b'"topics"')]:
                    conn.request("GET", path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(needle, response.read())
                conn.request("POST", app.BASE + "/open", b'{"topic":12}', {"Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, 201)
                self.assertEqual(json.loads(response.read())["stage"], 1)
            finally:
                conn.close()
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
