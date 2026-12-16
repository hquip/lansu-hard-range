"""Manage isolated LANSU business instances. Run on the operator's Docker host."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from http.client import HTTPConnection, HTTPException

ROOT = Path(__file__).resolve().parent


def compose_command():
    if shutil.which("docker") and subprocess.run(
        ["docker", "compose", "version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode == 0:
        return ["docker", "compose"]
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    raise SystemExit("Docker Compose is required.")


def topic(text):
    if not text.isascii() or not text.isdecimal() or len(text) > 2 or not 1 <= int(text) <= 36:
        raise argparse.ArgumentTypeError("Select one or more topic numbers in 1..36.")
    return int(text)


def endpoint(number):
    return f"lansu-lab-{number:02}", 8800+number


def wait_ready(number, port):
    for _ in range(25):
        conn = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            conn.request("GET", "/api/afterimage")
            res = conn.getresponse()
            body = json.loads(res.read(65536))
            if (res.status == 200 and body.get("mode") == "target"
                and [t["id"] for t in body.get("topics", [])] == [number]):
                return body["instance"]
        except (OSError, HTTPException, ValueError):
            pass
        finally:
            conn.close()
        time.sleep(0.4)
    raise SystemExit(f"Could not confirm the expected instance on port {port}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down", "ps", "reset", "config"))
    parser.add_argument("topics", nargs="+", type=topic, help="for example, 7 11 12")
    args = parser.parse_args()
    cli = compose_command()
    for i, n in enumerate(dict.fromkeys(args.topics)):
        project, port = endpoint(n)
        env = dict(os.environ, LAB_TOPIC=str(n), LAB_PORT=str(port))
        command = cli + ["-p",project,"-f","compose.target.yml"]
        if args.action in ("up","reset"):
            options = ["up","-d","--build" if i==0 else "--no-build"]
            if args.action=="reset":
                options.append("--force-recreate")
        elif args.action == "down":
            options = ["down","--timeout","3","-v"]
        else:
            options = [args.action]
        print(project, args.action, flush=True)
        rc = subprocess.run(command+options, cwd=ROOT, env=env).returncode
        if rc:
            return rc
        if args.action in ("up","reset"):
            instance=wait_ready(n, port)
            print(f"{project}  {instance}  http://127.0.0.1:{port}/afterimage/",flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
