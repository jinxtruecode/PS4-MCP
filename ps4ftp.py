#!/usr/bin/env python3
"""Small FTP helper for the PS4 (ftpsrv on 2121) with retry/backoff.

Usage:
  ps4ftp.py ls <path>
  ps4ftp.py get <remote> <local>
  ps4ftp.py put <local> <remote>
  ps4ftp.py rm <remote>
  ps4ftp.py size <remote>
"""
import sys, os, time
from ftplib import FTP, all_errors

FTP_ERRORS = (OSError,) + tuple(all_errors)

HOST = os.environ.get("PS4_HOST", "192.168.1.50")
PORT = int(os.environ.get("PS4_FTP_PORT", "2121"))
TRIES = int(os.environ.get("PS4_FTP_TRIES", "6"))


def conn():
    last = None
    for i in range(TRIES):
        try:
            f = FTP()
            f.encoding = "utf-8"
            f.connect(HOST, PORT, timeout=25)
            f.login()
            f.set_pasv(True)
            return f
        except FTP_ERRORS as e:
            last = e
            time.sleep(2 + i * 2)
    raise last


def with_retry(fn):
    last = None
    for i in range(TRIES):
        f = None
        try:
            f = conn()
            return fn(f)
        except FTP_ERRORS as e:
            last = e
            time.sleep(2 + i * 2)
        finally:
            if f is not None:
                try:
                    f.quit()
                except FTP_ERRORS:
                    pass
    raise last


def list_dir(f, path):
    out = []
    for name, facts in f.mlsd(path):
        if name in (".", ".."):
            continue
        out.append((facts.get("type", "?"), int(facts.get("size", 0)), facts.get("modify", ""), name))
    out.sort(key=lambda r: r[3].lower())
    return out


def do_put(local, remote):
    size = os.path.getsize(local)
    st = {"sent": 0, "last": -1}

    def attempt(f):
        st["sent"] = 0
        st["last"] = -1

        def cb(chunk):
            st["sent"] += len(chunk)
            pct = st["sent"] * 100 // size if size else 100
            if pct // 5 != st["last"] // 5:
                st["last"] = pct
                print(f"  {pct}% ({st['sent']}/{size})", flush=True)

        with open(local, "rb") as fh:
            f.storbinary(f"STOR {remote}", fh, blocksize=1 << 18, callback=cb)
        got = f.size(remote)
        if got != size:
            raise IOError(f"remote size {got} != local {size}")

    with_retry(attempt)
    print(f"put OK: {local} -> {remote} ({size} bytes)")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "ls":
        rows = with_retry(lambda f: list_dir(f, sys.argv[2]))
        for t, s, m, n in rows:
            print(f"{t:4s} {s:>12d} {m} {n}")
    elif cmd == "get":
        remote, local = sys.argv[2], sys.argv[3]

        def _get(f):
            with open(local, "wb") as fh:
                f.retrbinary(f"RETR {remote}", fh.write, blocksize=1 << 20)
            return os.path.getsize(local)

        n = with_retry(_get)
        print(f"got {remote} -> {local} ({n} bytes)")
    elif cmd == "put":
        do_put(sys.argv[2], sys.argv[3])
    elif cmd == "rm":
        print(with_retry(lambda f: f.delete(sys.argv[2])))
    elif cmd == "size":
        print(with_retry(lambda f: f.size(sys.argv[2])))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
