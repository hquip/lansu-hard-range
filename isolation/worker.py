"""Offline receipt worker. The only input is a fixed-width digest, never command text."""

import os
import re
import socketserver
import subprocess
from pathlib import Path

SOCKET = "/run/receipt/worker.sock"


class Receipt(socketserver.StreamRequestHandler):
    timeout = 2

    def handle(self):
        try:
            digest = self.rfile.read(65)
            if not re.fullmatch(rb"[0-9a-f]{64}", digest):
                return
            # Constant executable, no arguments, no shell and no inherited credentials.
            job = subprocess.run(
                ["/usr/bin/sha256sum"],
                input=digest,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={},
                check=True,
                timeout=1,
                shell=False,
                close_fds=True,
                cwd="/",
            )
            if re.fullmatch(rb"[0-9a-f]{64}  -\n", job.stdout):
                self.wfile.write(job.stdout[:64])
        except (OSError, subprocess.SubprocessError):
            return


def main():
    if os.geteuid() == 0 or not Path("/.dockerenv").exists():
        raise SystemExit("Start the isolated service through Docker Compose.")
    os.umask(0o117)
    path = Path(SOCKET)
    path.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(SOCKET, Receipt) as service:
        service.serve_forever()


if __name__ == "__main__":
    main()
