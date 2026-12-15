"""Run the synthetic case library on loopback, including the original two puzzles."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import handle


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        path = urlsplit(self.path).path
        if not handle(self, "GET", "/afterimage" if path == "/" else path):
            self.send_error(404)

    def do_POST(self):
        if not handle(self, "POST", urlsplit(self.path).path):
            self.send_error(404)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7801)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Afterimage   http://127.0.0.1:{server.server_port}/afterimage/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
