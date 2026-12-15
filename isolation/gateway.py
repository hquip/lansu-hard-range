"""Small fixed-destination adapter for the Docker entry service."""

import http.client
import re
import socket

DESK = "/run/desk/service.sock"
MAX_RESPONSE = 512 * 1024


class LocalConnection(http.client.HTTPConnection):
    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(8)
        self.sock = sock
        sock.connect(DESK)


def handle(handler, method, path):
    if not (
        path in ("/afterimage", "/api/afterimage") or path.startswith(("/afterimage/", "/api/afterimage/"))
    ):
        return False
    handler.close_connection = True
    if len(path) > 128 or not re.fullmatch(r"/[a-z0-9./_-]+", path) or ".." in path:
        handler.send_error(400)
        return True
    payload = None
    if method == "POST":
        lengths = handler.headers.get_all("Content-Length", [])
        if (
            len(lengths) != 1
            or not re.fullmatch("[0-9]{1,10}", lengths[0])
            or handler.headers.get("Transfer-Encoding") is not None
        ):
            handler.send_error(400)
            return True
        if handler.headers.get_content_type() != "application/json":
            handler.send_error(415)
            return True
        size = int(lengths[0])
        if size > 4096:
            handler.send_error(413)
            return True
        payload = handler.rfile.read(size)
        if len(payload) != size:
            handler.send_error(400)
            return True

    # Never relay arbitrary URLs, cookies, incoming headers or query strings.
    conn = LocalConnection("localhost")
    try:
        conn.request(method, path, payload, {"Content-Type": "application/json", "Connection": "close"})
        res = conn.getresponse()
        body = res.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise ValueError("oversize response")
    except (OSError, http.client.HTTPException, ValueError):
        handler.send_error(503)
        return True
    finally:
        conn.close()
    handler.send_response(res.status)
    for name in ("Content-Type", "Cache-Control", "X-Content-Type-Options", "Content-Security-Policy"):
        if res.getheader(name):
            handler.send_header(name, res.getheader(name))
    if res.status == 302 and res.getheader("Location") == "/afterimage/":
        handler.send_header("Location", "/afterimage/")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Connection", "close")
    handler.end_headers()
    handler.wfile.write(body)
    return True
