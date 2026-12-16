"""Read-only assertions for a local Compose project. Run on the Docker host."""
import json
import re
import subprocess
import sys

SOCKETS = {
    "entry": {"/run/range": False},
    "range": {"/run/range": True, "/run/desk": False},
    "judge": {"/run/desk": True, "/run/receipt": False},
    "receipt": {"/run/receipt": True},
}


def docker(*argv):
    return subprocess.check_output(["docker", *argv], text=True).strip()


def check(project):
    target = re.fullmatch(r"lansu-lab-(0[1-9]|[12][0-9]|3[0-6])", project)
    port = 8800 + int(target[1]) if target else 7799
    sockets = ({"entry": {"/run/desk": False}, "judge": SOCKETS["judge"],
                "receipt": SOCKETS["receipt"]} if target else SOCKETS)
    ids = docker("ps", "--filter", "label=com.docker.compose.project=" + project, "--quiet").splitlines()
    if not ids:
        raise RuntimeError("No running services for this Compose project")
    found = set()
    for row in json.loads(docker("inspect", *ids)):
        config, host = row["Config"], row["HostConfig"]
        service = config["Labels"]["com.docker.compose.service"]
        assert service in sockets and service not in found
        found.add(service)
        assert host["ReadonlyRootfs"] and not host["Privileged"]
        assert not host["CapAdd"] and set(host["CapDrop"]) == {"ALL"}
        assert not host.get("Devices") and not host.get("DeviceRequests")
        assert 0 < host["PidsLimit"] <= 64 and 0 < host["Memory"] <= 192 * 1024**2
        assert host["CpuQuota"] > 0 and host["CpuQuota"] <= host["CpuPeriod"]
        assert host["PidMode"] != "host" and host["IpcMode"] != "host"
        assert not host.get("Binds") or all("docker.sock" not in b for b in host["Binds"])
        mounts = {m["Destination"]: m["RW"] for m in row["Mounts"] if m["Type"]=="volume"}
        assert mounts == sockets[service]
        assert all(m["Type"] in {"tmpfs", "volume"} for m in row["Mounts"])
        if service == "entry":
            assert host["PortBindings"] == {"7799/tcp":[{"HostIp":"127.0.0.1","HostPort":str(port)}]}
        else:
            assert host["NetworkMode"]=="none" and not host["PortBindings"]
        if service == "range":
            options=host["Tmpfs"]["/app/range_files"].split(",")
            assert {"noexec","nodev","nosuid"} <= set(options)
        status = docker("exec", row["Id"], "cat", "/proc/1/status")
        fields = dict(line.split(":",1) for line in status.splitlines() if ":" in line)
        assert all(int(x)>0 for x in fields["Uid"].split())
        assert int(fields["CapEff"],16)==0 and int(fields["CapBnd"],16)==0
        assert int(fields["NoNewPrivs"])==1 and int(fields["Seccomp"])==2
        print(service,"uid",fields["Uid"].split()[0], "network",host["NetworkMode"],
              "read-only, no-new-privileges, seccomp filter, empty capabilities")
    assert found == set(sockets)


if __name__=="__main__":
    if len(sys.argv)!=2 or not __debug__:
        raise SystemExit("Usage: python3 tests/check_isolation.py COMPOSE_PROJECT")
    check(sys.argv[1])
