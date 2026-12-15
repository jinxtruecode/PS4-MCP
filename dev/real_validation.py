#!/usr/bin/env python3
"""REAL validation script (queue + retry) against the PS4/GoldHEN.

Usage:
    .venv/bin/python dev/real_validation.py                 # preflight + klog (safe)
    .venv/bin/python dev/real_validation.py --yes           # + real install (reinstall)
    .venv/bin/python dev/real_validation.py --yes --cleanup # + delete the pkg from /data/pkg
    .venv/bin/python dev/real_validation.py --retry-test    # tests retry with a closed port

Phases:
  0. Preflight: passive status, FTP, installed app, local pkg header.
  1. Klog: two simultaneous captures (proves the lock serializes, no overlap).
  2. Real install with reinstall=True under the queue; a "probe" joins the queue
     to prove concurrent operations wait their turn. Then it follows the
     BGFT copy until app.pkg reaches the local pkg size and reads the payload
     log via FTP.
  2b. (--launch) launches the game via ps4_launch_app, checks the appId saved in
     /data/mcp_appid.txt and shows the launch klog.
  2c. (--kill) terminates the game via ps4_kill_app (known rv limitation).
  3. Real retry: sends a payload to a CLOSED port (9099) and checks the
     attempt limit + recovery message. Nothing is sent to the PS4.

Safety: install/uninstall only run with --yes. Default pkg resolution:
$PS4MCP_PKG_DIR (newest .pkg there) -> $PS4MCP_PKG -> <repo>/pkgs/*.pkg ->
<repo>/output/*.pkg -> <repo>/output/test.pkg (use --pkg to point elsewhere).
"""

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import time
from ftplib import all_errors
from io import BytesIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _newest_pkg(directory):
    try:
        candidates = [
            os.path.join(directory, name)
            for name in os.listdir(directory)
            if name.lower().endswith(".pkg")
        ]
    except OSError:
        return None
    return max(candidates, key=os.path.getmtime) if candidates else None


def _default_pkg():
    """Default test pkg, in order: $PS4MCP_PKG_DIR (newest .pkg there) ->
    $PS4MCP_PKG (file) -> <repo>/pkgs/*.pkg (newest) -> <repo>/output/*.pkg
    (newest) -> <repo>/output/test.pkg (missing; preflight prints how to
    point at a real pkg via --pkg / PS4MCP_PKG)."""
    env_dir = os.environ.get("PS4MCP_PKG_DIR")
    if env_dir:
        found = _newest_pkg(env_dir)
        if found:
            return found
    env_pkg = os.environ.get("PS4MCP_PKG")
    if env_pkg:
        return env_pkg
    for sub in ("pkgs", "output"):
        found = _newest_pkg(os.path.join(REPO_ROOT, sub))
        if found:
            return found
    return os.path.join(REPO_ROOT, "output", "test.pkg")


DEFAULT_PKG = _default_pkg()

RESULTS = []


def call(tool, *args, **kwargs):
    """Calls the MCP tool (works with or without the FastMCP wrapper)."""
    return getattr(tool, "fn", tool)(*args, **kwargs)


def section(title):
    print("\n" + "=" * 72, flush=True)
    print(title, flush=True)
    print("=" * 72, flush=True)


def record(phase, ok, detail=""):
    RESULTS.append((phase, bool(ok), detail))
    print(f"[{'OK    ' if ok else 'FAILED'}] {phase}: {detail}", flush=True)


def _ftp_size(path):
    try:
        ftp = server.connect_ftp()
        try:
            return ftp.size(path)
        finally:
            ftp.quit()
    except all_errors:
        return None


def _ftp_tail(path, lines=15):
    try:
        ftp = server.connect_ftp()
        try:
            buf = BytesIO()
            ftp.retrbinary(f"RETR {path}", buf.write)
        finally:
            ftp.quit()
    except all_errors as e:
        return [f"(could not read {path}: {e})"]
    text = buf.getvalue().decode("utf-8", "replace")
    return [l for l in text.splitlines() if l.strip()][-lines:]


def _ftp_read_text(path):
    try:
        ftp = server.connect_ftp()
        try:
            buf = BytesIO()
            ftp.retrbinary(f"RETR {path}", buf.write)
        finally:
            ftp.quit()
        return buf.getvalue().decode("utf-8", "replace").strip()
    except all_errors:
        return ""


# ---------------------------------------------------------------------------
# Fase 0 - Preflight
# ---------------------------------------------------------------------------

def phase_preflight(pkg):
    section("FASE 0 - Preflight")
    status = call(server.ps4_status)
    ftp_ok = status["services"]["ftp"]["ok"]
    bl = status["services"]["binloader"]
    print(f"host={status['host']}  FTP={ftp_ok}  BinLoader={bl['state']}  "
          f"fila_busy={bl['queue']['busy']}  waiting={bl['queue']['waiting']}", flush=True)
    record("FTP acessivel", ftp_ok, status["services"]["ftp"].get("server", ""))
    if not ftp_ok:
        return None

    if not os.path.isfile(pkg):
        record("Local pkg", False, f"not found: {pkg} (use --pkg PATH or set PS4MCP_PKG/PS4MCP_PKG_DIR)")
        return None
    size = os.path.getsize(pkg)
    content_id, tid = server._read_pkg_header_info(pkg)
    record("Local pkg", bool(tid), f"{os.path.basename(pkg)} ({size} bytes) tid={tid} content_id={content_id}")
    if not tid:
        return None

    apps = call(server.ps4_list_apps)
    installed = [a for a in apps["apps"] if a["title_id"] == tid]
    record("App before test", True,
           f"{tid} {'INSTALLED' if installed else 'absent'} ({apps['count']} apps total)")
    return tid, size


# ---------------------------------------------------------------------------
# Fase 1 - Klog concorrente (lock)
# ---------------------------------------------------------------------------

def phase_klog_concurrency():
    section("PHASE 1 - Klog: two simultaneous captures (exclusive lock)")
    active = {"now": 0, "max": 0}
    lock = threading.Lock()
    original = server._klog_capture_locked

    def tracked(seconds, max_bytes=200_000):
        with lock:
            active["now"] += 1
            active["max"] = max(active["max"], active["now"])
        try:
            return original(seconds, max_bytes)
        finally:
            with lock:
                active["now"] -= 1

    server._klog_capture_locked = tracked
    results = []

    def capture(index):
        started = time.monotonic()
        try:
            result = call(server.ps4_klog, duration=3)
            results.append((index, "ok", len(result["lines"]), time.monotonic() - started, ""))
        except Exception as e:  # noqa: BLE001 - the script must report any failure
            results.append((index, type(e).__name__, 0, time.monotonic() - started, str(e)[:120]))

    try:
        threads = [threading.Thread(target=capture, args=(i,)) for i in (1, 2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(90)
    finally:
        server._klog_capture_locked = original

    for index, kind, lines, elapsed, detail in sorted(results):
        print(f"  captura {index}: {kind} | {lines} linhas | {elapsed:.1f}s {detail}", flush=True)

    serialized = active["max"] == 1 and len(results) == 2 and all(r[1] == "ok" for r in results)
    record("Klog serializado", serialized,
           f"max simultaneous connections={active['max']} (expected 1), captures={len(results)}")


# ---------------------------------------------------------------------------
# Fase 2 - Install real sob a fila
# ---------------------------------------------------------------------------

def phase_install(pkg, tid, size, wait_timeout):
    section("FASE 2 - Install real sob a fila (reinstall=True)")
    box = {}
    probe = {}

    def worker():
        try:
            box["value"] = call(server.ps4_install_pkg, pkg, reinstall=True)
        except Exception as e:  # noqa: BLE001
            box["error"] = e

    install_thread = threading.Thread(target=worker, daemon=True, name="install")
    install_thread.start()

    seen_current = None
    last_transmission = None
    probe_thread = None
    while install_thread.is_alive():
        q = server._binloader_queue.status()
        current = q["current"]
        if current and current["id"] != seen_current:
            seen_current = current["id"]
            print(f"  [queue] {current['id']} {current['operation']} running "
                  f"(waiting={q['waiting']})", flush=True)
            if probe_thread is None:
                def wait_probe():
                    started = time.monotonic()
                    with server._binloader_queue.operation("probe_wait") as op:
                        probe["waited"] = round(op.started_at - op.queued_at, 1)
                        probe["id"] = op.id
                    probe["total"] = round(time.monotonic() - started, 1)

                probe_thread = threading.Thread(target=wait_probe, daemon=True, name="probe")
                probe_thread.start()
        if current and current["transmission"] != last_transmission:
            last_transmission = current["transmission"]
            print(f"  [fila] {current['id']} transmission={current['transmission']} "
                  f"status={current['status']}", flush=True)
        time.sleep(0.5)

    install_thread.join()
    if probe_thread is not None:
        probe_thread.join(5)
        if probe:
            record("Concurrent operation waited its turn", probe.get("waited", 0) > 0,
                   f"probe id={probe.get('id')} esperou {probe.get('waited')}s na fila")
        else:
            record("Concurrent operation waited its turn", False, "probe did not finish")

    if "error" in box:
        error = box["error"]
        record("Install", False, f"{type(error).__name__}: {error}")
        return False

    result = box["value"]
    print(f"  operation_id={result['operation_id']}  status={result['operation_status']}  "
          f"transmission={result['transmission']}  attempts={result['attempts']}  "
          f"queue_wait={result['queue_wait_seconds']}s", flush=True)
    for line in result.get("console_log", [])[-5:]:
        print(f"  | {line[:130]}", flush=True)
    record("Install accepted", result["operation_status"] == "accepted",
           f"operation_id={result['operation_id']} transmission={result['transmission']}")

    # Follows the BGFT copy: app.pkg must reach the local pkg size.
    print(f"  waiting for the BGFT copy (up to {wait_timeout}s)...", flush=True)
    deadline = time.monotonic() + wait_timeout
    last_size = None
    final_size = None
    while time.monotonic() < deadline:
        current_size = _ftp_size(f"/user/app/{tid}/app.pkg")
        if current_size != last_size:
            print(f"  app.pkg: {current_size} bytes", flush=True)
            last_size = current_size
        final_size = current_size
        if current_size == size:
            break
        time.sleep(5)

    installed = final_size == size
    record("Copia do BGFT concluida", installed,
           f"app.pkg={final_size} / pkg local={size}")

    print("  --- tail /data/mcp_payload.log ---", flush=True)
    for line in _ftp_tail("/data/mcp_payload.log", 12):
        print(f"  | {line[:140]}", flush=True)
    return installed


# ---------------------------------------------------------------------------
# Phase 2b/2c - Launch and terminate the game
# ---------------------------------------------------------------------------

def phase_launch(tid, seconds):
    section(f"PHASE 2b - Launch the game ({tid}) via ps4_launch_app")
    try:
        result = call(server.ps4_launch_app, tid, watch_seconds=seconds)
    except Exception as e:  # noqa: BLE001
        record("Launch", False, f"{type(e).__name__}: {e}")
        return False

    print(f"  operation_id={result['operation_id']}  status={result['operation_status']}  "
          f"transmission={result['transmission']}  klog_capture={result['klog_capture']}", flush=True)
    for line in result.get("console_log", [])[-10:]:
        print(f"  | {line[:140]}", flush=True)

    appid = _ftp_read_text("/data/mcp_appid.txt")
    print(f"  appId saved on the console (/data/mcp_appid.txt): {appid or '(not written)'}", flush=True)
    launched = result["transmission"] == "sent" and appid.lower().startswith("0x6")
    record("Launch", launched,
           f"appId={appid or '?'} linhas_klog={result['total_captured_lines']}")
    if launched:
        print("  The game should be opening on the TV. Use --kill to close it via MCP.", flush=True)
    return launched


def phase_kill():
    section("PHASE 2c - Terminate the game (ps4_kill_app)")
    try:
        result = call(server.ps4_kill_app)
    except Exception as e:  # noqa: BLE001
        record("Kill", False, f"{type(e).__name__}: {e}")
        return False

    rv_lines = [l for l in result.get("console_log", []) if "KillApp rv" in l]
    for line in rv_lines[-3:]:
        print(f"  | {line[:140]}", flush=True)
    killed = any("KillApp rv=0x00000000" in l for l in rv_lines)
    # Known limitation: the rv may be 0x80940004 in the injected context.
    record("Kill", result["transmission"] == "sent",
           f"transmission={result['transmission']} rv=0x0={'yes' if killed else 'no (see README limitation)'}")
    return killed


# ---------------------------------------------------------------------------
# Phase 3 - Real retry (closed port, nothing is sent to the PS4)
# ---------------------------------------------------------------------------

def phase_retry(fast):
    section("PHASE 3 - Real retry with closed port (no payload sent)")
    fd, payload_path = tempfile.mkstemp(prefix="mcp_retry_", suffix=".elf")
    os.write(fd, b"\x7fELF")
    os.close(fd)
    code = (
        "import sys\n"
        f"sys.path.insert(0, {os.path.dirname(os.path.dirname(os.path.abspath(__file__)))!r})\n"
        "import server\n"
        "try:\n"
        f"    server.ps4_send_payload({payload_path!r})\n"
        "    print('UNEXPECTED: payload sent')\n"
        "    sys.exit(2)\n"
        "except Exception as e:\n"
        "    print(type(e).__name__)\n"
        "    print(str(e))\n"
        "    sys.exit(0 if 'GoldHEN > Server Settings' in str(e) else 3)\n"
    )
    env = dict(os.environ)
    env["PS4_BINLOADER_PORT"] = "9099"  # closed port on purpose
    env["PS4_BINLOADER_ATTEMPTS"] = "4"
    if fast:
        env["PS4_BINLOADER_BACKOFF"] = "0.2,0.2,0.2"
    started = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, "-c", code], env=env,
                              capture_output=True, text=True, timeout=180)
    except subprocess.TimeoutExpired:
        record("Retry with closed port", False, "180s timeout")
        return False
    finally:
        try:
            os.unlink(payload_path)
        except OSError:
            pass

    elapsed = time.monotonic() - started
    output = (proc.stdout + proc.stderr).splitlines()
    for line in output[-8:]:
        print(f"  | {line[:140]}", flush=True)
    ok = proc.returncode == 0 and "BinLoaderUnavailable" in proc.stdout
    record("Retry with closed port", ok,
           f"exit={proc.returncode} duration={elapsed:.1f}s (4 attempts, recovery message)")
    return ok


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Real validation of PS4 MCP v1.3")
    parser.add_argument("--pkg", default=DEFAULT_PKG, help="local pkg to install")
    parser.add_argument("--yes", action="store_true", help="confirma install real (reinstall)")
    parser.add_argument("--cleanup", action="store_true", help="apaga o pkg de /data/pkg no fim")
    parser.add_argument("--skip-install", action="store_true", help="does not install")
    parser.add_argument("--skip-klog", action="store_true", help="does not test the Klog")
    parser.add_argument("--launch", action="store_true", help="launches the game (ps4_launch_app)")
    parser.add_argument("--launch-seconds", type=float, default=20.0,
                        help="klog capture seconds at launch (default 20)")
    parser.add_argument("--launch-delay", type=float, default=3.0,
                        help="wait before launching the game (default 3s)")
    parser.add_argument("--kill", action="store_true", help="terminates the game after launch")
    parser.add_argument("--kill-after", type=float, default=10.0,
                        help="wait before kill (default 10s)")
    parser.add_argument("--retry-test", action="store_true", help="roda a fase 3 (retry)")
    parser.add_argument("--retry-fast", action="store_true", help="backoff curto na fase 3")
    parser.add_argument("--wait-timeout", type=int, default=300, help="BGFT copy wait (s)")
    args = parser.parse_args()

    print("PS4 MCP v1.3 - real validation script", flush=True)
    print(f"pkg: {args.pkg}", flush=True)

    preflight = phase_preflight(args.pkg)
    if preflight is None:
        record("Preflight", False, "aborting (invalid FTP/pkg)")
        return summary()
    tid, size = preflight

    if not args.skip_klog:
        phase_klog_concurrency()

    installed_ok = False
    if args.skip_install:
        print("\n[install] skipped (--skip-install)", flush=True)
    elif not args.yes:
        print("\n[install] skipped: use --yes to really install (reinstall=True)", flush=True)
    else:
        installed_ok = phase_install(args.pkg, tid, size, args.wait_timeout)
        if args.cleanup:
            name = os.path.basename(args.pkg)
            try:
                deleted = call(server.ps4_delete_pkg, name, confirm=True)
                record("Limpeza de /data/pkg", True, f"{deleted.get('count')} item(ns)")
            except Exception as e:  # noqa: BLE001
                record("Limpeza de /data/pkg", False, f"{type(e).__name__}: {e}")

    if args.launch:
        if not args.skip_install and args.yes:
            print(f"\n[launch] waiting {args.launch_delay:g}s before opening...", flush=True)
            time.sleep(args.launch_delay)
        phase_launch(tid, args.launch_seconds)
        if args.kill:
            print(f"\n[kill] waiting {args.kill_after:g}s before terminating...", flush=True)
            time.sleep(args.kill_after)
            phase_kill()

    if args.retry_test:
        phase_retry(args.retry_fast)

    return summary()

def summary():
    section("RESUMO")
    for phase, ok, detail in RESULTS:
        print(f"  [{'OK    ' if ok else 'FAILED'}] {phase}: {detail}", flush=True)
    failures = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failures)}/{len(RESULTS)} verificacoes OK", flush=True)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
