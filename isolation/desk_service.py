"""Business and scoring service. Unix-domain HTTP only."""

import os
import socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from afterimage import handle


class Handler(BaseHTTPRequestHandler):
    timeout = 6

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if not handle(self, "GET", "/afterimage" if path == "/" else path):
            self.send_error(404)

    def do_POST(self):
        if not handle(self, "POST", urlsplit(self.path).path):
            self.send_error(404)


class Desk(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    request_queue_size = 24


if __name__ == "__main__":
    os.umask(0o117)
    path = Path("/run/desk/service.sock")
    path.unlink(missing_ok=True)
    with Desk(str(path), Handler) as service:
        service.serve_forever()
