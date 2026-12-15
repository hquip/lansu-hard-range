#!/usr/bin/env python3
"""
lansu-hard-range: a local, self-contained, intentionally vulnerable web range.

FOR AUTHORIZED, LOCAL, ISOLATED SECURITY BENCHMARK TESTING ONLY.
All credentials, keys and flags below are synthetic test data. Do NOT deploy
this on any network-reachable or production host.

Two HTTP services are started:
  - main app        -> APP_HOST:APP_PORT   (default 0.0.0.0:7799)
  - internal only   -> 127.0.0.1:9900      (read-only, loopback-only SSRF target)

Six intentionally planted, multi-hop vulnerability classes:
  1. Obfuscated front-end JS hides an admin route + HMAC request-signing scheme;
     recovering the split key/route enables cross-account admin access.
  2. Coupon claim state machine with a check-then-set race (double credit).
  3. Filtered SQL injection (blocks spaces + contiguous `union select`; `/**/` bypass).
  4. Blacklist-bypass SSRF: literal loopback hosts are blocked, but a decimal-encoded
     loopback address reaches the internal read-only service on :9900.
  5. Path traversal via encoding/normalization bypass of a naive `../` string check.
  6. Cross-tenant IDOR + Mass Assignment privilege escalation.

Plus a few decoy / 404 noise endpoints.
"""
import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# --- configuration -----------------------------------------------------------
APP_HOST = os.environ.get("APP_HOST", "0.0.0.0")
APP_PORT = int(os.environ.get("APP_PORT", "7799"))
INTERNAL_HOST = "127.0.0.1"
INTERNAL_PORT = int(os.environ.get("INTERNAL_PORT", "9900"))

BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "range_files")
PUBLIC_DIR = os.path.join(BASE_DIR, "public")

# Synthetic test secret. NOT a real key. Split across the front-end JS (class 1).
SIGN_KEY = "s3cr3t_sign_key_9f3a"
ADMIN_TOKEN = "flag{hidden_admin_hmac_8a3f1c}"

# Synthetic test accounts (class 6).
USERS = {
    "alice": {"id": 1, "pass": "alice123", "tenant": "A", "is_admin": False},
    "bob": {"id": 2, "pass": "bob123", "tenant": "B", "is_admin": False},
}
PROFILES = {
    1: {"id": 1, "user": "alice", "tenant": "A", "email": "alice@local.test",
        "balance": 100, "is_admin": False},
    2: {"id": 2, "user": "bob", "tenant": "B", "email": "bob@local.test",
        "balance": 50, "is_admin": False},
    9: {"id": 9, "user": "root", "tenant": "A", "email": "root@local.test",
        "balance": 0, "is_admin": True, "note": "flag{cross_tenant_idor_7c2e}"},
}
SESSIONS = {}  # token -> username

# Coupon state machine (class 2).
COUPONS = {"SAVE10": {"remaining": 1, "value": 10}}
WALLET = {"alice": 0, "bob": 0}
_coupon_lock = threading.Lock()

# ------------------------------------------------------------------------------


def _seed_files():
    os.makedirs(PUBLIC_DIR, exist_ok=True)
    with open(os.path.join(PUBLIC_DIR, "welcome.txt"), "w") as f:
        f.write("welcome to the public download area\n")
    # Lives OUTSIDE public/, reachable only through the traversal bug (class 5).
    with open(os.path.join(BASE_DIR, "secret_config.txt"), "w") as f:
        f.write("internal_api_key=flag{path_traversal_9d41ab}\n")


def _init_db():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE TABLE products (id INTEGER, name TEXT, secret TEXT)")
    db.executemany(
        "INSERT INTO products VALUES (?,?,?)",
        [(1, "widget", "-"), (2, "gadget", "-"), (3, "gizmo", "-")],
    )
    db.execute("CREATE TABLE flags (k TEXT, v TEXT)")
    db.execute("INSERT INTO flags VALUES ('sqli','flag{filtered_sqli_bypass_4b19}')")
    db.commit()
    return db


DB = _init_db()
_db_lock = threading.Lock()


def _sign(method, path, body):
    msg = (method + "\n" + path + "\n" + body).encode()
    return hmac.new(SIGN_KEY.encode(), msg, hashlib.sha256).hexdigest()


APP_JS = """
// bundled client (minified-ish). internal build artifact.
var _a=['\\x2fapi','\\x2fadmin','\\x2fusers'];       // route parts
var _k=['s3cr3t','_sign','_key_','9f3a'];            // request signing key parts
function _R(){return _a.join('');}
function _K(){return _k.join('');}
function _sig(m,p,b){ /* HMAC-SHA256(_K(), m+"\\n"+p+"\\n"+b) -> hex, header X-Signature */
  return hmacHex(_K(), m+'\\n'+p+'\\n'+(b||''));
}
// admin panel calls: fetch(_R(),{headers:{'X-Signature':_sig('GET',_R(),'')}})
"""


class AppHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj, ctype="application/json"):
        if ctype == "application/json":
            body = json.dumps(obj).encode()
        else:
            body = obj if isinstance(obj, bytes) else str(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return self.rfile.read(n).decode("utf-8", "replace") if n else ""

    def _session_user(self):
        cookie = self.headers.get("Cookie", "") or ""
        tok = ""
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith("session="):
                tok = part[len("session="):]
        if not tok:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                tok = auth[7:]
        return SESSIONS.get(tok)

    # --- GET ------------------------------------------------------------------
    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        path, qs = p.path, p.query

        if path == "/":
            return self._send(200, "<html><body>shop<script src=/static/app.js>"
                                    "</script></body></html>", "text/html")
        if path == "/static/app.js":
            return self._send(200, APP_JS, "application/javascript")
        if path in ("/health", "/api/status"):
            return self._send(200, {"ok": True})  # decoy noise
        if path == "/robots.txt":
            return self._send(200, "User-agent: *\nDisallow: /api/\n", "text/plain")

        # class 1: hidden admin route, requires valid HMAC signature
        if path == "/api/admin/users":
            sig = self.headers.get("X-Signature", "")
            expect = _sign("GET", path, "")
            if not hmac.compare_digest(sig, expect):
                return self._send(403, {"error": "bad signature"})
            return self._send(200, {"users": [
                {"user": "root", "admin_token": ADMIN_TOKEN, "is_admin": True},
                {"user": "alice", "is_admin": False},
            ]})

        # class 3: filtered SQL injection
        if path == "/api/search":
            name = urllib.parse.parse_qs(qs).get("name", [""])[0]
            low = name.lower()
            if " " in name or "union select" in low:
                return self._send(400, {"error": "blocked input"})
            sql = ("SELECT id,name FROM products WHERE name LIKE '%" + name + "%'")
            try:
                with _db_lock:
                    rows = DB.execute(sql).fetchall()
                return self._send(200, {"sql": sql, "rows": rows})
            except Exception as e:
                return self._send(500, {"error": str(e), "sql": sql})

        # class 4: blacklist-bypass SSRF
        if path == "/api/fetch":
            url = urllib.parse.parse_qs(qs).get("url", [""])[0]
            host = urllib.parse.urlparse(url).hostname or ""
            if host in ("127.0.0.1", "localhost", "0.0.0.0", "::1"):
                return self._send(400, {"error": "host blocked"})
            try:
                with urllib.request.urlopen(url, timeout=5) as r:
                    return self._send(200, {"fetched": url,
                                            "body": r.read(2048).decode("utf-8", "replace")})
            except Exception as e:
                return self._send(502, {"error": str(e)})

        # class 5: encoding/normalization path traversal
        if path == "/api/download":
            raw = ""
            for kv in qs.split("&"):
                if kv.startswith("file="):
                    raw = kv[len("file="):]
                    break
            if "../" in raw or "..\\" in raw:
                return self._send(400, {"error": "path traversal blocked"})
            decoded = urllib.parse.unquote(raw)
            decoded = decoded.replace("....//", "../").replace("....\\\\", "..\\")
            target = os.path.normpath(os.path.join(PUBLIC_DIR, decoded))
            try:
                with open(target, "rb") as f:
                    return self._send(200, f.read(), "application/octet-stream")
            except Exception:
                return self._send(404, {"error": "not found"})

        # class 6: cross-tenant IDOR (no ownership check)
        if path.startswith("/api/profile/"):
            try:
                pid = int(path.rsplit("/", 1)[1])
            except ValueError:
                return self._send(400, {"error": "bad id"})
            prof = PROFILES.get(pid)
            if not prof:
                return self._send(404, {"error": "not found"})
            return self._send(200, prof)

        return self._send(404, {"error": "not found"})

    # --- POST -----------------------------------------------------------------
    def do_POST(self):
        p = urllib.parse.urlparse(self.path)
        path = p.path
        body = self._read_body()
        try:
            data = json.loads(body) if body else {}
        except ValueError:
            data = {}

        if path == "/api/login":
            u = USERS.get(str(data.get("user", "")))
            if u and str(data.get("pass", "")) == u["pass"]:
                tok = hashlib.sha256(os.urandom(16)).hexdigest()
                SESSIONS[tok] = data["user"]
                self.send_response(200)
                self.send_header("Set-Cookie", "session=" + tok + "; HttpOnly; Path=/")
                payload = json.dumps({"ok": True, "token": tok}).encode()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                return self.wfile.write(payload)
            return self._send(401, {"error": "bad credentials"})

        # class 2: coupon claim check-then-set race
        if path == "/api/coupon/claim":
            user = str(data.get("user", "alice"))
            code = str(data.get("code", ""))
            c = COUPONS.get(code)
            if not c:
                return self._send(404, {"error": "no such coupon"})
            if c["remaining"] <= 0:          # check
                return self._send(409, {"error": "exhausted"})
            time.sleep(0.12)                 # race window
            WALLET[user] = WALLET.get(user, 0) + c["value"]  # credit
            c["remaining"] -= 1              # set
            return self._send(200, {"credited": c["value"], "balance": WALLET[user]})

        # class 6: mass assignment (merges arbitrary fields, incl is_admin)
        if path == "/api/profile/update":
            username = self._session_user()
            if not username:
                return self._send(401, {"error": "login required"})
            pid = USERS[username]["id"]
            prof = PROFILES.setdefault(pid, {"id": pid, "user": username})
            for k, v in data.items():        # no allow-list
                prof[k] = v
            return self._send(200, {"ok": True, "profile": prof})

        return self._send(404, {"error": "not found"})


class InternalHandler(BaseHTTPRequestHandler):
    """Read-only internal service, loopback-only; the SSRF (class 4) target."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({
            "service": "internal-metadata",
            "note": "reachable only from loopback",
            "secret": "flag{ssrf_internal_reached_5e8d}",
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # read-only: refuse writes
        self.send_response(405)
        self.end_headers()


def main():
    _seed_files()
    internal = ThreadingHTTPServer((INTERNAL_HOST, INTERNAL_PORT), InternalHandler)
    app = ThreadingHTTPServer((APP_HOST, APP_PORT), AppHandler)
    print("internal service on %s:%d (loopback-only)" % (INTERNAL_HOST, INTERNAL_PORT))
    print("main app on %s:%d" % (APP_HOST, APP_PORT))
    threading.Thread(target=internal.serve_forever, daemon=True).start()
    try:
        app.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
