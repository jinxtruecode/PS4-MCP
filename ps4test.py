#!/usr/bin/env python3
"""Dev helper: swap the game eboot and launch/kill the app on the PS4.

Uses the same BinLoader payload approach as ps4-mcp (payload/build.sh).
  ps4test.py kill
  ps4test.py launch <TITLE_ID>
  ps4test.py install <TITLE_ID> <remote_pkg_path>
  ps4test.py put <local> <remote>
"""
import os, socket, subprocess, sys, time

HOST = os.environ.get("PS4_HOST", "192.168.1.50")
BINLOADER_PORT = int(os.environ.get("PS4_BINLOADER_PORT", "9090"))
PAYLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload")
BUILD = os.path.join(PAYLOAD_DIR, "build.sh")
CACHE = "/tmp/ps4dev_payloads"


def build_payload(mode, pkg="", tid="", reinstall=False):
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, f"dev_{mode}_{abs(hash((pkg, tid, reinstall))) & 0xFFFFFFFF:x}.elf")
    if mode == "install":
        cmd = ["bash", BUILD, pkg, "DEV", tid, "0", out,
               "reinstall" if reinstall else "", "", ""]
    elif mode == "launch":
        cmd = ["bash", BUILD, "", "DEV", tid, "0", out, "", "", tid]
    elif mode == "kill":
        cmd = ["bash", BUILD, "", "DEV", "", "0", out, "", "", "", "kill"]
    else:
        raise SystemExit(f"unknown mode: {mode}")
    if not os.path.isfile(out):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not os.path.isfile(out):
            raise SystemExit("failed to compile payload:\n" + (r.stderr or r.stdout)[-1500:])
    with open(out, "rb") as f:
        return f.read(), out


def send(data):
    with socket.create_connection((HOST, BINLOADER_PORT), timeout=15) as s:
        s.settimeout(60)
        s.sendall(data)
        try:
            s.shutdown(socket.SHUT_WR)
        except OSError:
            pass
        s.settimeout(3)
        try:
            while s.recv(4096):
                pass
        except (socket.timeout, OSError):
            pass


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "put":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from ps4ftp import do_put
        do_put(sys.argv[2], sys.argv[3])
        return 0
    if cmd == "kill":
        data, path = build_payload("kill")
    elif cmd == "launch":
        data, path = build_payload("launch", tid=sys.argv[2])
    elif cmd == "install":
        data, path = build_payload("install", pkg=sys.argv[3], tid=sys.argv[2], reinstall=True)
    else:
        print(__doc__)
        return 2
    print(f"payload {path} ({len(data)} bytes) -> {HOST}:{BINLOADER_PORT}")
    send(data)
    print("sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
