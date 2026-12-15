#!/usr/bin/env python3
"""Single test suite for ps4-mcp: offline preflight + REAL PS4 phases.

Usage (from any cwd; the repo root is resolved from __file__):

    .venv/bin/python dev/run_all_tests.py                 # so offline (padrao)
    .venv/bin/python dev/run_all_tests.py --fast --json /tmp/r.json
    .venv/bin/python dev/run_all_tests.py --real          # fases reais SEGURAS
    .venv/bin/python dev/run_all_tests.py --real --install --reinstall-again \
        --launch --kill --uninstall --cleanup --retry-test --yes --pkg <pkg>

Offline phases (never touch the console network):
  0. preflight_offline — import of server (no port probing), list of 16
     MCP tools + signatures, py_compile of project files and
     toolchain gcc/as/ld/bash. --fast does not change this phase (except that a
     missing toolchain is not a FAIL).
  1. unit_* — dev/test_queue_retry.py, dev/test_install_launch_user.py e
     dev/test_edge_cases.py em subprocessos (sys.executable), tudo mockado.
  2. payload_build — compiles all 7 variants FRESH via server._build_payload
     with its own temporary PAYLOAD_CACHE_DIR (never the shared cache
     /tmp/ps4mcp_payloads); confere magic \\x7fELF, tamanho > 10000 e a
     matriz de marcadores derivada de payload/dpi_install.c (ver
     _payload_marker_matrix). --fast pula as fases 1 e 2.

Real phases (opt-in; fixed execution order: 3,4,5,12,6,7,8,9,10,11 — the
closed-port retry runs BEFORE install because it is independent of
console state and validates retry/backoff logic without sending payloads):
  3. real_preflight  (--real) status passivo + list_apps/list_pkgs + header
     do pkg + concordancia _app_installed x list_apps (reutiliza
     real_validation.phase_preflight).
  4. real_probe_user (--real) payload "probe" via fila do BinLoader;
     snapshot of /data/mcp_payload.log BEFORE sending and FRESH evidence
     AFTER (new block with probe-only marker, "MCP: probe ...");
     extrai fgUser/loginList/initialUser e o user_id/user_source resolvido.
     No fresh append = FAIL ("sendall ok != executed"); a stale block
     is never read as current. Rule: foreground|login_list = PASS;
     initial = WARN (works, but fg/list failed); fallback = diagnostic FAIL
     diagnostic FAIL (a launch would try the 0x10000000 fallback on hardware).
  5. real_klog       (--real) concorrencia de Klog (real_validation).
  12. real_retry     (--retry-test; no --yes needed) closed port 9099.
  6. real_install    (--install+--yes) real_validation.phase_install
     (reinstall=True) + block-marker asserts per (previously_installed, reinstall_effective) tuple
     (previously_installed, reinstall_effective) — ver
     _install_marker_verdict (prior=False+effective=False: install limpo
     no marker; prior=True: real uninstall without marker; prior=None:
     either path).
  7. real_reinstall_again (--reinstall-again+--yes, requires --install)
     second install over an already installed app: no "reinstall skipped" and
     a real uninstall ("AppUnInstall rv=") in the log.
  8. real_launch     (--launch+--yes) ps4_launch_app; asserts appId 0x6...
     FRESH from this run: pre-launch snapshot of the payload log AND
     /data/mcp_appid.txt (read failure = None sentinel, never ""
     as proven absence); payload_log.app_id only counts if the log block
     is new in this run, and the file only counts if proven and
     changed. No freshness = FAIL; app_started=false or busy klog become
     WARN only with a fresh appId. payload_user_source follows phase-4 rule
     (fallback = FAIL); console_responsive checked.
  9. real_kill       (--kill+--yes, requires --launch PASS/WARN in this run;
     launch SKIP/FAIL => kill SKIP) real_validation.phase_kill
     + check console responsiveness via FTP (freeze = FAIL).
  10. real_uninstall (--uninstall+--yes) ps4_uninstall_app + poll ate
     _app_installed == False + SECOND call must return
     installed=False with no error and no new queued payload.
  11. real_cleanup   (--cleanup+--yes) ps4_delete_pkg + confirmar ausencia
     em ps4_list_pkgs.

SAFETY: no real phase runs by default. Destructive phases
(install/reinstall/launch/kill/uninstall/cleanup) require --yes; without it
they are SKIP with instructions (never execute). Missing dependencies
(--kill without --launch, --reinstall-again without --install) are also SKIP
with a reason. Exit code != 0 only if an EXECUTED phase FAILs
(WARN and SKIP do not fail the process).

Report: per-phase table (OFFLINE and REAL sections separate) with
PASS/FAIL/SKIP/WARN, duration and a 1-line detail; --json writes
{started_at, duration_s, verdict, offline:[...], real:[...], phases:[...]}.
"""

import argparse
import asyncio
import importlib
import importlib.util
import inspect
import json
import os
import py_compile
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / "dev"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EXPECTED_TOOLS = {
    "ps4_status", "ps4_list_directory", "ps4_list_apps", "ps4_upload_pkg",
    "ps4_list_pkgs", "ps4_delete_pkg", "ps4_rpi_status", "ps4_rpi_install",
    "ps4_rpi_jobs", "ps4_delete_app", "ps4_install_pkg", "ps4_launch_app",
    "ps4_uninstall_app", "ps4_kill_app", "ps4_send_payload", "ps4_klog",
}
EXPECTED_SIGS = {
    "ps4_install_pkg": ["local_path", "reinstall"],
    "ps4_launch_app": ["title_id", "watch_seconds"],
    "ps4_uninstall_app": ["title_id"],
    "ps4_klog": ["duration", "max_lines"],
    "ps4_send_payload": ["local_path"],
}
USER_SOURCES = ("foreground", "login_list", "initial", "fallback")
REAL_PHASE_NAMES = ("real_preflight", "real_probe_user", "real_klog", "real_retry",
                    "real_install", "real_reinstall_again", "real_launch",
                    "real_kill", "real_uninstall", "real_cleanup")
NO_REAL_RATIONALE = "not selected (use --real / --install / --launch ...)"

UNIT_TIMEOUT = 180
BANNER = "=" * 72


# ---------------------------------------------------------------------------
# Execution/report utilities
# ---------------------------------------------------------------------------

def _one_line(text):
    return " ".join(str(text).split())


def _next_step_hint(name, detail):
    """Suggested manual next step for a FAIL phase (when applicable)."""
    d = detail.lower()
    if "fallback" in d:
        return ("user_source=fallback: no logged-in user was resolved "
                "(foreground + login list failed). Log in on the console and "
                "try again; confirm the primary user in the PS4 profile.")
    if "responsive" in d or "console_responsive" in d or name in ("real_launch", "real_kill"):
        return ("BinLoader down or console not answering: GoldHEN > Server "
                "Settings > desmarque e marque de novo o BinLoader Server; "
                "if FTP does not come back, hold POWER ~7s (power cycle), "
                "recarregue o GoldHEN e reexecute a fase.")
    if "binloader" in d:
        return ("BinLoader caiu? GoldHEN > Server Settings > desmarque e marque "
                "the BinLoader Server again (or reboot the console) and re-run.")
    if "ftp" in d:
        return ("FTP inacessivel: GoldHEN > Server Settings > Enable FTP Server; "
                "check PS4_HOST and the console network.")
    return None


def _result(name, status, detail, duration, output=None):
    return {
        "name": name,
        "status": status,
        "duration_s": round(float(duration), 3),
        "detail": _one_line(detail),
        "_output": output,
    }


def _emit(result, verbose):
    print(f"[{result['status']:<4}] {result['name']:<26} "
          f"{result['duration_s']:6.2f}s  {result['detail']}", flush=True)
    if result["status"] == "FAIL":
        hint = _next_step_hint(result["name"], result["detail"])
        if hint:
            print(f"       proximo passo manual: {hint}", flush=True)
        if result.get("_output") and not verbose:
            tail = result["_output"].splitlines()[-25:]
            print("       | --- tail da saida ---", flush=True)
            for line in tail:
                print(f"       | {line}", flush=True)


def run_subprocess(cmd, timeout, verbose, cwd=ROOT):
    """Runs a subprocess capturing output; --verbose streams it live.

    Returns (returncode, output_text, timed_out).
    """
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    q = queue.Queue()

    def _reader():
        try:
            for line in proc.stdout:
                q.put(line)
        except Exception:
            pass
        q.put(None)

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()
    out = []
    start = time.monotonic()
    timed_out = False
    while True:
        try:
            item = q.get(timeout=0.2)
        except queue.Empty:
            if time.monotonic() - start > timeout:
                timed_out = True
                proc.kill()
                break
            if proc.poll() is not None and not thread.is_alive():
                break
            continue
        if item is None:
            break
        out.append(item)
        if verbose:
            print(item, end="", flush=True)
    try:
        proc.wait(timeout=15)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    return proc.returncode, "".join(out), timed_out


def _load_real_validation():
    """Imports dev/real_validation.py as a module (without running phases)."""
    path = DEV / "real_validation.py"
    spec = importlib.util.spec_from_file_location("real_validation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rv_call(rv, fn):
    before = len(rv.RESULTS)
    result = fn()
    return result, rv.RESULTS[before:]


# ---------------------------------------------------------------------------
# Fase 0: preflight_offline (nunca sonda portas nem executa helpers)
# ---------------------------------------------------------------------------

def phase_preflight_offline(ctx):
    errors, notes = [], []
    if sys.version_info < (3, 10):
        errors.append(f"python {sys.version.split()[0]} < 3.10")
    else:
        notes.append(f"python {sys.version.split()[0]}")
    try:
        server = importlib.import_module("server")
    except Exception as e:  # noqa: BLE001 - preflight must report, not explode
        errors.append(f"server import failed: {type(e).__name__}: {e}")
        return ("FAIL", "; ".join(errors)), None
    ctx["server"] = server

    try:
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        if names != EXPECTED_TOOLS:
            errors.append(
                f"tools diverge: missing={sorted(EXPECTED_TOOLS - names)} "
                f"extras={sorted(names - EXPECTED_TOOLS)} total={len(tools)}")
        else:
            notes.append("16 tools OK")
    except Exception as e:  # noqa: BLE001
        errors.append(f"list_tools failed: {type(e).__name__}: {e}")

    sig_ok = True
    for name, params in EXPECTED_SIGS.items():
        try:
            got = list(inspect.signature(getattr(server, name)).parameters)
        except Exception as e:  # noqa: BLE001
            sig_ok = False
            errors.append(f"signature {name}: {type(e).__name__}: {e}")
            continue
        if got != params:
            sig_ok = False
            errors.append(f"signature {name}={got} (expected {params})")
    if sig_ok:
        notes.append("signatures OK")

    targets = [ROOT / "server.py", DEV / "run_all_tests.py",
               DEV / "real_validation.py"]
    targets += sorted(DEV.glob("test_*.py"))
    targets += sorted(p for p in ROOT.glob("*.py") if p.name != "server.py")
    seen, unique = set(), []
    for p in targets:
        if str(p) not in seen:
            seen.add(str(p))
            unique.append(p)
    bad = []
    for path in unique:
        try:
            py_compile.compile(str(path), doraise=True)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{path.name}: {type(e).__name__}")
    if bad:
        errors.append("py_compile failed on " + ", ".join(bad))
    else:
        notes.append(f"py_compile {len(unique)} files OK")

    payload_ok = True
    for rel in ("payload/dpi_install.c", "payload/build.sh"):
        if not (ROOT / rel).is_file():
            payload_ok = False
            errors.append(f"missing: {rel}")
    if payload_ok:
        notes.append("payload source OK")

    missing = [t for t in ("gcc", "as", "ld", "bash") if shutil.which(t) is None]
    if missing:
        msg = "toolchain missing: " + ",".join(missing)
        if ctx["args"].fast:
            notes.append(msg + " (ignored with --fast)")
        else:
            errors.append(msg)
    else:
        notes.append("toolchain gcc/as/ld/bash OK")

    status = "FAIL" if errors else "PASS"
    detail = "; ".join(errors + notes) if errors else "; ".join(notes)
    return (status, detail), server


# ---------------------------------------------------------------------------
# Fase 1: suites unitarias (subprocessos, tudo mockado)
# ---------------------------------------------------------------------------

def phase_unit(ctx, name, script_name):
    script = DEV / script_name
    rc, output, timed_out = run_subprocess(
        [sys.executable, str(script)], UNIT_TIMEOUT, ctx["args"].verbose)
    m = re.search(r"Ran (\d+) tests", output)
    count = m.group(1) if m else "?"
    if timed_out:
        return "FAIL", f"timeout of {UNIT_TIMEOUT}s (did not finish; {count} tests?)", output
    if rc == 0:
        return "PASS", f"{count} tests OK", output
    return "FAIL", f"rc={rc} after {count} tests (see tail)", output


# ---------------------------------------------------------------------------
# Phase 2: payload_build (fresh build in its own temporary cache)
# ---------------------------------------------------------------------------

def _payload_marker_matrix(ctx):
    server = ctx["server"]
    """Deriva a matriz de marcadores de payload/dpi_install.c + build.sh.

    Variants of server._build_payload and defines (build.sh):
      install/reinstall=False: PKG_INSTALL_PATH (+PKG_TID), no PKG_REINSTALL
      install+reinstall       : idem + -DPKG_REINSTALL
      uninstall               : -DPKG_UNINSTALL_TID (no PKG_INSTALL_PATH)
      launch                  : -DPKG_LAUNCH_TID
      kill/progress/probe     : -DPKG_KILL / -DPKG_PROGRESS / -DPKG_PROBE_LAUNCH

    Marcadores (strings no ELF compilado):
      "uninstall timeout" — em uninstall_and_wait() (helper comum):
        referenced by install and uninstall; in other variants
        o bloco final `if (PKG_UNINSTALL_TID[0])` e compilado sem
        optimization (build.sh has no -O), keeping the function and its strings.
        => present in ALL.
      "uninstall skipped" — same common function => present in ALL.
      "reinstall skipped" — sob #ifdef PKG_REINSTALL dentro de
        INSTALL_MODE => only in install+reinstall.
      "user_source=" — log_user_resolution() e chamado SEMPRE em main(),
        before per-mode dispatch (launch and probe call it again):
        present in ALL (launch/probe included, per the briefing;
        ABSENCE in other variants would be a misreading of the #if).
      "AppInstUtil init skipped" — ramo #else de
        `#if !LAUNCH && !KILL && !PROGRESS && !PROBE` => launch, kill,
        progress, probe; ABSENT in install/install+reinstall/uninstall.
      "AppInstUtilInitialize failed" — complementary #if branch =>
        install, install+reinstall, uninstall; absent elsewhere.
      Round 1 (pad): LncUtil names looked up via dlsym live
        in the #if LAUNCH_MODE and #if PROBE_MODE blocks => "sceLncUtilInitialize",
        "sceLncUtilSetAppFocus" e "sceLncUtilStartLaunchAppByTitleId"
        ONLY in launch/probe; "param check_flag=" ONLY in launch.
    """
    tmp = tempfile.mkdtemp(prefix="ps4mcp_runall_payloads_")
    original = server.PAYLOAD_CACHE_DIR
    variants = [
        # (label, mode, tid, remote_pkg_path, reinstall)
        ("install", "install", "BREW00083", "/user/data/pkg/x.pkg", False),
        ("install+reinstall", "install", "BREW00083", "/user/data/pkg/x.pkg", True),
        ("uninstall", "uninstall", "BREW00083", "", False),
        ("launch", "launch", "BREW00083", "", False),
        ("kill", "kill", "", "", False),
        ("progress", "progress", "", "", False),
        ("probe", "probe", "", "", False),
    ]
    # marker -> variants where it MUST be present
    expected_present = {
        b"uninstall timeout": {v[0] for v in variants},
        b"uninstall skipped": {v[0] for v in variants},
        b"user_source=": {v[0] for v in variants},
        b"reinstall skipped": {"install+reinstall"},
        b"AppInstUtil init skipped": {"launch", "kill", "progress", "probe"},
        b"AppInstUtilInitialize failed": {"install", "install+reinstall", "uninstall"},
        # Round 1 (pad): LncUtil dlsym by name in LAUNCH/PROBE blocks.
        b"sceLncUtilInitialize": {"launch", "probe"},
        b"sceLncUtilSetAppFocus": {"launch", "probe"},
        b"sceLncUtilStartLaunchAppByTitleId": {"launch", "probe"},
        b"param check_flag=": {"launch"},
        # Round 2a: NID resolver by file parsing (probe-only).
        b"probe NID": {"probe"},
        # Round 2b-prep: offset-candidate validation (probe-only;
        # test builds pass no offsets -> runtime sentinel -1).
        b"probe cand": {"probe"},
        # Round 2c: LncUtil calls by offset (LAUNCH block only;
        # probe must not contain call strings, only "probe cand").
        b"sceLncUtilLaunchApp (offset)": {"launch"},
        b"LaunchApp(off) rv=": {"launch"},
        b"LncUtilInitialize(off) rv=": {"launch"},
        b"LncUtilSetAppFocus(off) rv=": {"launch"},
    }
    server.PAYLOAD_CACHE_DIR = tmp
    try:
        problems, sizes = [], []
        for label, mode, tid, remote_pkg, reinstall in variants:
            try:
                data = server._build_payload(
                    mode, tid, remote_pkg, reinstall=reinstall)
            except Exception as e:  # noqa: BLE001
                problems.append(f"{label}: compilation failed ({type(e).__name__}: {e})")
                continue
            sizes.append(len(data))
            if not data.startswith(b"\x7fELF"):
                problems.append(f"{label}: magic != ELF ({data[:4]!r})")
            if len(data) <= 10000:
                problems.append(f"{label}: tamanho {len(data)} <= 10000")
            for marker, present_in in expected_present.items():
                should = label in present_in
                got = marker in data
                if got != should:
                    problems.append(
                        f"{label}: marcador {marker.decode()!r} "
                        f"{'absent (expected present)' if should else 'present (expected absent)'}")
            if ctx["args"].verbose:
                print(f"  [payload_build] {label}: {len(data)} bytes ELF OK", flush=True)
        if problems:
            return "FAIL", "; ".join(problems)
        return ("PASS", f"7 variants freshly compiled (temporary cache); "
                        f"sizes {min(sizes)}-{max(sizes)} bytes; markers OK")
    finally:
        server.PAYLOAD_CACHE_DIR = original
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# Real phases: executors (gates resolved by the orchestrator)
# ---------------------------------------------------------------------------

def _get_pkg_info(ctx):
    """(tid, size, content_id) of the local pkg; reads the file only (no network)."""
    if ctx.get("tid") is not None:
        return ctx["tid"], ctx["size"], ctx["content_id"]
    server = ctx["server"]
    content_id, tid = server._read_pkg_header_info(ctx["pkg"])
    size = os.path.getsize(ctx["pkg"])
    ctx["tid"], ctx["size"], ctx["content_id"] = tid, size, content_id
    return tid, size, content_id


def _last_payload_block(text):
    idx = text.rfind("MCP: main() entered")
    return text[idx:] if idx >= 0 else text


def _install_marker_state(ctx):
    """Reads the last payload-log block; returns (present, uninstall_performed, error)."""
    try:
        text = ctx["server"]._read_remote_text("/data/mcp_payload.log")
    except Exception as e:  # noqa: BLE001
        return None, None, f"failed to read /data/mcp_payload.log: {type(e).__name__}: {e}"
    block = _last_payload_block(text)
    return "reinstall skipped" in block, "AppUnInstall rv=" in block, ""


def exec_real_preflight(ctx):
    rv = ctx["rv"]
    result, records = _rv_call(rv, lambda: rv.phase_preflight(ctx["pkg"]))
    failed = [f"{p} FAILED ({d})" for p, ok, d in records if not ok]
    if result is None:
        return "FAIL", "phase_preflight aborted: " + ("; ".join(failed) or "no detail")
    tid, size = result
    ctx["tid"], ctx["size"] = tid, size
    content_id = None
    try:
        content_id, tid_hdr = ctx["server"]._read_pkg_header_info(ctx["pkg"])
        ctx["content_id"] = content_id
        if tid_hdr != tid:
            return "FAIL", f"tid divergiu entre header ({tid_hdr}) e preflight ({tid})"
    except Exception as e:  # noqa: BLE001
        return "FAIL", f"header do pkg ilegivel: {type(e).__name__}: {e}"
    apps = rv.call(ctx["server"].ps4_list_apps)
    presence = tid in {a.get("title_id") for a in apps.get("apps", [])}
    installed = ctx["server"]._app_installed(tid)
    ctx["prior_installed"] = installed
    ctx["prior_determined"] = True
    if installed is None:
        return ("FAIL", f"tid={tid} size={size} present_in_list_apps={presence} "
                        f"_app_installed=None (unknown) — divergence")
    if installed != presence:
        return ("FAIL", f"tid={tid} size={size} present_in_list_apps={presence} "
                        f"_app_installed={installed} — DIVERGENCIA")
    return ("PASS", f"tid={tid} size={size} content_id={content_id} "
                    f"installed={installed} (list_apps and _app_installed agree)")


PROBE_ONLY_MARKER = "MCP: probe "
_PAYLOAD_MAIN = "MCP: main() entered"


def _probe_fresh_evidence(before_text, after_text):
    """FRESH probe-block evidence in after_text (pure function; F-01).

    before_text: snapshot of /data/mcp_payload.log read BEFORE sending the
    probe ("" if the file did not exist/could not be read). after_text:
    read after sending (last-64KB window of _read_remote_text).

    The last block of after_text only counts as this run's probe if:
      - it contains a PROBE_MODE-only marker ("MCP: probe ...",
        dlopen/sizeof/offsetof lines that only the #if PROBE_MODE block of
        dpi_install.c emits — launch also logs fgUser/loginList/
        initialUser/user_source, so those strings alone are not enough);
      - it is NEW relative to the snapshot: the count of
        "MCP: main() entered" increased, OR the last block text changed
        (covers 64KB window rotation, where an old block leaves
        the window without the count necessarily growing).
    Known limitation: if the window rotates exactly one block
    probe identico (mesmos valores) por outro identico, a evidencia e
    rejected (conservative false negative — never accepts a stale block).

    Returns dict {fresh, complete, has_fg, has_login, has_initial,
    has_probe_marker, block_is_new, user_id, user_source, reason}.
    """
    before = before_text or ""
    after = after_text or ""
    before_block = before[before.rfind(_PAYLOAD_MAIN):] if _PAYLOAD_MAIN in before else ""
    idx = after.rfind(_PAYLOAD_MAIN)
    block = after[idx:] if idx >= 0 else ""
    has_probe_marker = PROBE_ONLY_MARKER in block
    block_is_new = bool(block) and (
        after.count(_PAYLOAD_MAIN) > before.count(_PAYLOAD_MAIN)
        or block != before_block
    )
    matches = list(re.finditer(
        r"LaunchApp user_id=(0x[0-9A-Fa-f]+|-?\d+)\s+user_source=([A-Za-z_]+)", block))
    source = matches[-1].group(2) if matches else None
    uid = matches[-1].group(1) if matches else None
    has_fg = "fgUser" in block
    has_login = "loginList" in block
    has_initial = "initialUser" in block
    missing = []
    if not has_fg:
        missing.append("fgUser absent")
    if not has_login:
        missing.append("loginList absent")
    if not has_initial:
        missing.append("initialUser absent")
    if source is None:
        missing.append("linha user_id/user_source absent")
    elif source not in USER_SOURCES:
        missing.append(f"unexpected source {source!r}")
    complete = not missing
    if not block:
        reason = "no 'main() entered' block in the log after sending"
    elif not has_probe_marker:
        reason = "last block has no probe-only marker (looks like launch/other mode)"
    elif not block_is_new:
        reason = "no new block after the snapshot (only a pre-existing old block)"
    elif not complete:
        reason = "cadeia incompleta: " + "; ".join(missing)
    else:
        reason = "ok"
    return {
        "fresh": bool(block and has_probe_marker and block_is_new),
        "complete": complete,
        "has_fg": has_fg, "has_login": has_login, "has_initial": has_initial,
        "has_probe_marker": has_probe_marker, "block_is_new": block_is_new,
        "user_id": uid, "user_source": source, "reason": reason,
    }


def _probe_user_verdict(ev, attempts):
    """Decides probe PASS/WARN/FAIL from the evidence (pure function)."""
    if not ev["fresh"]:
        return ("FAIL", "probe did not append to the log (sendall ok != executed); "
                        f"stale block ignored; reason: {ev['reason']}")
    if not ev["complete"]:
        return "FAIL", f"fresh probe evidence, but {ev['reason']}"
    source, uid = ev["user_source"], ev["user_id"]
    if source in ("foreground", "login_list"):
        return ("PASS", f"fresh+complete chain; user_id={uid} "
                        f"user_source={source} (attempts={attempts})")
    if source == "initial":
        return ("WARN", f"fresh+complete chain; user_id={uid} user_source=initial "
                        f"(foreground/login_list failed; launch would use initial)")
    return ("FAIL", f"fresh+complete chain, but user_id={uid} user_source=fallback "
                    f"(diagnostic: a launch now would try the 0x10000000 fallback)")


def exec_real_probe_user(ctx):
    server = ctx["server"]
    try:
        before_text = server._read_remote_text("/data/mcp_payload.log")
    except Exception:  # noqa: BLE001 - file may not exist yet; the probe creates it
        before_text = ""
    data = server._build_payload("probe", "")
    with server._binloader_queue.operation("probe", "probe user chain") as op:
        attempts = server._send_binloader(data, op)
        op.status = "accepted"
    time.sleep(4)
    text = server._read_remote_text("/data/mcp_payload.log")
    ev = _probe_fresh_evidence(before_text, text)
    ctx["probe_user_source"] = ev["user_source"]
    return _probe_user_verdict(ev, attempts)


def exec_real_klog(ctx):
    rv = ctx["rv"]
    _, records = _rv_call(rv, rv.phase_klog_concurrency)
    bad = [f"{p} FAILED ({d})" for p, ok, d in records if not ok]
    if bad or not records:
        return "FAIL", "; ".join(bad) or "no check recorded"
    detail = "; ".join(f"{p}: {d}" for p, _ok, d in records)
    return "PASS", detail


def exec_real_retry(ctx):
    rv = ctx["rv"]
    ok = rv.phase_retry(ctx["args"].retry_fast)
    if ok:
        return "PASS", "closed port 9099: attempt limit + GoldHEN message OK"
    return "FAIL", "closed-port retry did not reach BinLoaderUnavailable with instructions"


def _install_marker_verdict(prior, effective, skipped_present, uninstall_present):
    """Install/reinstall marker assert (pure function; bug fix).

    The Python layer builds the payload WITHOUT the reinstall define when the
    app is provably absent (previously=False ->
    effective=False): in that branch the payload has no marker path at all,
    so an ABSENT "reinstall skipped" with no real uninstall is the
    expected outcome (the BGFT copy is the main assert). With prior=True the
    real uninstall happens on the console (AppUnInstall in block) and the
    marker stays absent. With prior=None (unknown) the payload runs
    with reinstall=True and the console decides: either path is valid
    (marker OR real uninstall present). reinstall_again calls with
    prior=True (installed by the previous phase).
    """
    if prior is False and effective is False:
        return not skipped_present and not uninstall_present
    if prior is True:
        return not skipped_present and uninstall_present
    return bool(skipped_present or uninstall_present)


def _run_install_with_marker_assert(ctx, reinstall_again):
    rv = ctx["rv"]
    tid, size, _cid = _get_pkg_info(ctx)
    if not ctx.get("prior_determined"):
        ctx["prior_installed"] = ctx["server"]._app_installed(tid)
        ctx["prior_determined"] = True
    prior = ctx["prior_installed"]
    installed_ok, _records = _rv_call(
        rv, lambda: rv.phase_install(ctx["pkg"], tid, size, ctx["args"].wait_timeout))
    if not installed_ok:
        ctx["install_failed"] = True
        return ("FAIL", f"install/BGFT copy did not finish (tid={tid} size={size} "
                        f"previously_installed={prior}); see output above")
    present, uninstall_real, err = _install_marker_state(ctx)
    label = "reinstall_again" if reinstall_again else "install"
    if err:
        ctx["install_failed"] = True
        return "FAIL", f"copia BGFT ok, mas {err}"
    # previously_installed da fase anterior vale p/ o reinstall_again
    # (installed by the 1st install); effective follows the server rule:
    # reinstall efetivo sse previously is not False.
    prior_assert = True if reinstall_again else prior
    effective = prior_assert is not False
    if not _install_marker_verdict(prior_assert, effective, present, uninstall_real):
        ctx["install_failed"] = True
        return ("FAIL", f"copy ok (tid={tid}); markers diverge from expected "
                        f"for (previously={prior_assert}, effective={effective}): "
                        f"'reinstall skipped'={'present' if present else 'absent'}, "
                        f"'AppUnInstall rv='={'present' if uninstall_real else 'absent'}")
    ctx["installed"] = True
    return ("PASS", f"BGFT copy ok (tid={tid}); previously_installed={prior}; "
                    f"'reinstall skipped'={'present' if present else 'absent'} "
                    f"(expected, {label})")


def exec_real_install(ctx):
    return _run_install_with_marker_assert(ctx, reinstall_again=False)


def exec_real_reinstall_again(ctx):
    return _run_install_with_marker_assert(ctx, reinstall_again=True)


def _is_valid_appid(v):
    return bool(v) and str(v).strip().lower().startswith("0x6")


def _snapshot_text(server, path):
    """Best-effort read with failure sentinel (R-01).

    Success -> text read ("" only when the file exists and is
    empty); ANY exception (FTP down, RETR 550 missing file,
    timeout) -> None ("unproven"). Basis: server._read_remote_text
    RAISES on those errors (only the final quit is tolerant), unlike
    real_validation._ftp_read_text, which returns "" for both an empty
    file and a failure. An error "" is never treated here as
    proven absence.
    """
    try:
        return server._read_remote_text(path)
    except Exception:  # noqa: BLE001 - snapshot is best-effort; None = unproven
        return None


def _log_block_fresh(before, after):
    """Is the last payload-log block NEW in this run? (pure; R-01).

    Same criterion as _probe_fresh_evidence, without requiring a probe marker:
    count of "MCP: main() entered" increased OR the last block text
    block changed (covers 64KB window rotation). before/after None
    (unproven read) or empty -> False (conservative: without
    a proven read on both sides freshness cannot be asserted).
    Limitation identical to the probe's: a block identical to the previous one
    rotated in for an identical one (same values) is rejected —
    conservative false negative, never accepts a stale block. Without this
    check, _last_launch_from_payload_log would return the PREVIOUS block
    whole when the current payload never even logs.
    """
    if not before or not after:
        return False
    if after.count(_PAYLOAD_MAIN) > before.count(_PAYLOAD_MAIN):
        return True
    before_block = before[before.rfind(_PAYLOAD_MAIN):] if _PAYLOAD_MAIN in before else ""
    after_block = after[after.rfind(_PAYLOAD_MAIN):] if _PAYLOAD_MAIN in after else ""
    return bool(after_block) and after_block != before_block


def _fresh_appid(before_file, after_file, payload_log, payload_log_fresh):
    """FRESH appId from this run or None (pure function; F-02 + R-01).

    Accepts (a) a valid 0x6... payload_log.app_id ONLY if
    payload_log_fresh (the log block is new in this run — otherwise the
    parser returns the previous block whole), or (b) value of
    /data/mcp_appid.txt different from the pre-launch snapshot, provided the
    snapshot is PROVEN: before_file None = failed pre-launch read
    failed -> the file is no evidence (only branch (a) saves it);
    before_file == "" proven (successful read of an empty file; a missing
    absent raises in the snapshot and becomes None) + valid after -> accepted,
    since it changed from proven-empty. No fresh evidence -> None.
    """
    plog_appid = payload_log.get("app_id") if isinstance(payload_log, dict) else None
    if payload_log_fresh and _is_valid_appid(plog_appid):
        return str(plog_appid).strip()
    if before_file is None:
        return None
    after = str(after_file).strip() if after_file else ""
    before = str(before_file).strip()
    if _is_valid_appid(after) and after != before:
        return after
    return None


def exec_real_launch(ctx):
    rv, server = ctx["rv"], ctx["server"]
    tid, _size, _cid = _get_pkg_info(ctx)
    # PRE-launch snapshots (R-01): read failure = None (unproven),
    # nunca "" disfarcado de ausencia. O payload_log do retorno de
    # ps4_launch_app may be the PREVIOUS block if this payload never logs.
    appid_before = _snapshot_text(server, "/data/mcp_appid.txt")
    log_before = _snapshot_text(server, "/data/mcp_payload.log")
    result = rv.call(server.ps4_launch_app, tid, watch_seconds=ctx["args"].launch_seconds)
    transmission = result.get("transmission")
    log_after = _snapshot_text(server, "/data/mcp_payload.log")
    appid_file = _snapshot_text(server, "/data/mcp_appid.txt")
    payload_log_fresh = _log_block_fresh(log_before, log_after)
    plog = result.get("payload_log") if isinstance(result.get("payload_log"), dict) else {}
    appid_payload = plog.get("app_id")
    fresh_appid = _fresh_appid(appid_before, appid_file, plog, payload_log_fresh)
    appid_ok = fresh_appid is not None
    appid_show = fresh_appid or appid_file or appid_payload or "-"
    appid_source = None
    if fresh_appid is not None:
        if (payload_log_fresh and _is_valid_appid(appid_payload)
                and str(appid_payload).strip() == fresh_appid):
            appid_source = "fresh payload_log"
        else:
            appid_source = "file changed"
    source = result.get("payload_user_source")
    app_started = result.get("app_started")
    responsive = result.get("console_responsive")
    klog_cap = result.get("klog_capture")

    fails, warns = [], []
    if transmission != "sent":
        fails.append(f"transmission={transmission}")
    if not appid_ok:
        fails.append(
            f"no fresh appId from this run (file before={appid_before!r} "
            f"after={appid_file!r}, payload_log.app_id={appid_payload or '-'}, "
            f"payload_log_fresh={payload_log_fresh})")
    if source is None:
        fails.append("payload_user_source absent")
    elif source == "fallback":
        fails.append("user_source=fallback (diagnostic: fg/login list failed on hardware)")
    elif source not in USER_SOURCES:
        fails.append(f"unexpected user_source {source!r}")
    if responsive is False:
        fails.append("console_responsive=false (FTP did not answer after launch)")
    if source == "initial":
        warns.append("user_source=initial")
    if app_started is False:
        warns.append(f"app_started=false (klog_capture={klog_cap})")
    if klog_cap is False and "app_started=false" not in " ".join(warns):
        warns.append("klog_capture=false (klog busy)")

    ctx["launch_failed"] = bool(fails)
    detail = (f"tid={tid} transmission={transmission} appId={appid_show} "
              f"{'(source: ' + appid_source + ') ' if appid_source else ''}"
              f"user_source={source} app_started={app_started} "
              f"console_responsive={responsive}")
    if fails:
        return "FAIL", detail + "; FAIL: " + "; ".join(fails)
    if warns:
        return "WARN", detail + "; warning: " + "; ".join(warns)
    return "PASS", detail


def exec_real_kill(ctx):
    rv, server = ctx["rv"], ctx["server"]
    killed, records = _rv_call(rv, rv.phase_kill)
    transmission_ok = bool(records) and all(ok for _p, ok, _d in records)
    try:
        ftp = server.connect_ftp()
        responsive = True
        try:
            ftp.quit()
        except Exception:  # noqa: BLE001 - already answered; quit does not invalidate the probe
            pass
    except Exception:  # noqa: BLE001 - sonda de responsividade pos-kill
        responsive = False
    if not transmission_ok:
        bad = "; ".join(f"{p} FAILED ({d})" for p, ok, d in records if not ok)
        return "FAIL", f"kill without confirmed transmission: {bad or 'no record'}"
    if not responsive:
        return ("FAIL", "kill transmitted, but console does NOT answer FTP after the kill "
                        "(possible freeze — power cycle)")
    if not killed:
        return ("WARN", "transmission=sent and console responsive; KillApp rv!=0 "
                        "(known limitation, see README)")
    return "PASS", "transmission=sent, KillApp rv=0x00000000, console responsive over FTP"


def _queue_op_ids(server):
    """Ids of recent BinLoader queue operations (F-04 snapshot).

    recent_operations exposes Operation snapshots with a unique stable "id"
    estavel (server.Operation.snapshot). Comparar a LISTA de ids
    before/after detects a new enqueue even with the deque
    _history full (maxlen=25), where len(_history) would not change. The
    [-5:] window suffices here: between the two reads, only the 2nd call
    de uninstall pode enfileirar (no maximo 1 operacao), e acrescentar
    1 id always changes the last-5 list.
    """
    ops = server._binloader_queue.status()["recent_operations"] or []
    return [op.get("id") for op in ops]


def exec_real_uninstall(ctx):
    rv, server = ctx["rv"], ctx["server"]
    tid, _size, _cid = _get_pkg_info(ctx)
    pre_note = ""
    if not ctx["args"].install:
        pre_note = (f"WARNING without --install in this run: target = pkg tid "
                    f"({tid}) anyway (documented); ")
    r1 = rv.call(server.ps4_uninstall_app, tid)
    already_absent = isinstance(r1, dict) and r1.get("installed") is False
    deadline = time.monotonic() + max(ctx["args"].wait_timeout, 1)
    last = None
    while True:
        last = server._app_installed(tid)
        if last is False:
            break
        if time.monotonic() >= deadline:
            break
        time.sleep(5)
    if last is not False:
        return ("FAIL", pre_note + f"uninstall did not confirm absence of {tid} within "
                                   f"{ctx['args'].wait_timeout}s (_app_installed={last})")
    ids_before = _queue_op_ids(server)
    r2 = rv.call(server.ps4_uninstall_app, tid)
    ids_after = _queue_op_ids(server)
    if not (isinstance(r2, dict) and r2.get("installed") is False):
        return "FAIL", pre_note + f"second call did not return installed=False: {r2!r}"
    if ids_after != ids_before:
        return ("FAIL", pre_note + "second call enqueued a new payload "
                                   f"(operation history changed: {ids_before} -> {ids_after})")
    ctx["installed"] = False
    base = ("app already absent at 1st call; " if already_absent else "absence confirmed via FTP; ")
    return ("PASS", pre_note + base +
            "2nd call: installed=False, no error and no new payload in the queue")


def exec_real_cleanup(ctx):
    rv, server = ctx["rv"], ctx["server"]
    name = os.path.basename(ctx["pkg"])
    note = ""
    try:
        res = rv.call(server.ps4_delete_pkg, name, confirm=True)
        note = f"delete_pkg count={res.get('count')}"
    except Exception as e:  # noqa: BLE001 - confirm via listing below
        note = f"delete_pkg levantou {type(e).__name__} (confirmando via listagem)"
    listing = rv.call(server.ps4_list_pkgs)
    names = {e.get("name") for e in listing.get("entries", [])}
    if name in names:
        return "FAIL", f"{name} still present in /data/pkg ({note})"
    return "PASS", f"{note}; ausencia de {name} confirmada em ps4_list_pkgs"


# ---------------------------------------------------------------------------
# Real-phase orchestration (SKIP gates with reasons, never a traceback)
# ---------------------------------------------------------------------------

def _skip_detail_yes(phase_label):
    return (f"destructive phase '{phase_label}' selected without --yes: SKIP "
            f"(add --yes to really execute)")


def _kill_block_reason(launch_status):
    """Reason to skip real_kill, or None if it may run (F-05).

    Kill only runs if this run's real_launch ended PASS or WARN
    (executed, not failed). Launch SKIP (dependency, install failed)
    or FAIL => kill = SKIP with this reason. (The no---yes gate is
    checked earlier, in the orchestrator.)
    """
    if launch_status in ("PASS", "WARN"):
        return None
    return (f"SKIP: real_launch ended {launch_status or 'not executed'} "
            f"in this run (kill requires launch PASS or WARN)")


def _failed_import_outcomes(error_detail, is_selected):
    """Outcomes when importing real_validation fails (F-03; pure function).

    SELECTED real phases become FAIL — broken infra is not SKIP,
    otherwise a "no FAIL" verdict would give a false PASS with exit 0. Unselected
    phases stay SKIP with the standard reason.
    """
    outcomes = []
    for name in REAL_PHASE_NAMES:
        if is_selected(name):
            outcomes.append((name, "FAIL",
                             f"import of dev/real_validation.py failed "
                             f"({error_detail}); real phase not executed"))
        else:
            outcomes.append((name, "SKIP", NO_REAL_RATIONALE))
    return outcomes


def _compute_verdict(statuses):
    """FAIL iff any status is FAIL; WARN/SKIP do not fail (F-03)."""
    return "FAIL" if any(s == "FAIL" for s in statuses) else "PASS"


def run_real_phases(ctx, emit_into):
    args = ctx["args"]
    rv = ctx["rv"]
    state = {"preflight_failed": False, "install_failed": False, "launch_failed": False}

    def run(name, gate_detail, executor, on_fail=None):
        start = time.monotonic()
        if gate_detail is not None:
            result = _result(name, "SKIP", gate_detail, time.monotonic() - start)
        else:
            try:
                status, detail = executor()
            except Exception as e:  # noqa: BLE001 - fase real vira FAIL legivel
                status, detail = "FAIL", f"{type(e).__name__}: {e}"
            result = _result(name, status, detail, time.monotonic() - start)
            if status == "FAIL" and on_fail:
                state[on_fail] = True
        emit_into(result)
        return result["status"]

    def dep_preflight():
        return ("SKIP: depends on real_preflight, which failed (fix FTP/pkg "
                "e reexecute)")

    NO_REAL = "not selected (use --real / --install / --launch ...)"
    # 3. real_preflight
    if not args.real:
        run("real_preflight", NO_REAL, None)
    else:
        run("real_preflight", None, lambda: exec_real_preflight(ctx),
            on_fail="preflight_failed")
    # 4. real_probe_user
    if not args.real:
        run("real_probe_user", NO_REAL, None)
    elif state["preflight_failed"]:
        run("real_probe_user", dep_preflight(), None)
    else:
        run("real_probe_user", None, lambda: exec_real_probe_user(ctx))
    # 5. real_klog
    if not args.real:
        run("real_klog", NO_REAL, None)
    elif state["preflight_failed"]:
        run("real_klog", dep_preflight(), None)
    else:
        run("real_klog", None, lambda: exec_real_klog(ctx))
    # 12. real_retry (before install: console-independent)
    if not args.retry_test:
        run("real_retry", "not selected (use --retry-test)", None)
    else:
        run("real_retry", None, lambda: exec_real_retry(ctx))
    # 6. real_install
    if not args.install:
        run("real_install", NO_REAL, None)
    elif not args.yes:
        run("real_install", _skip_detail_yes("install"), None)
    elif state["preflight_failed"]:
        run("real_install", dep_preflight(), None)
    else:
        run("real_install", None, lambda: exec_real_install(ctx),
            on_fail="install_failed")
    if ctx.get("install_failed"):
        state["install_failed"] = True
    # 7. real_reinstall_again
    if not args.reinstall_again:
        run("real_reinstall_again", "not selected (use --reinstall-again)", None)
    elif not args.install:
        run("real_reinstall_again",
            "SKIP: --reinstall-again requires --install (installs once and reinstalls)", None)
    elif not args.yes:
        run("real_reinstall_again", _skip_detail_yes("reinstall-again"), None)
    elif state["preflight_failed"]:
        run("real_reinstall_again", dep_preflight(), None)
    elif state["install_failed"]:
        run("real_reinstall_again",
            "SKIP: real_install failed in this run (nothing to reinstall)", None)
    else:
        run("real_reinstall_again", None, lambda: exec_real_reinstall_again(ctx),
            on_fail="install_failed")
    # 8. real_launch (status capturado p/ o gate do kill — F-05)
    state["launch_status"] = None
    if not args.launch:
        state["launch_status"] = run("real_launch", NO_REAL, None)
    elif not args.yes:
        state["launch_status"] = run("real_launch", _skip_detail_yes("launch"), None)
    elif state["preflight_failed"]:
        state["launch_status"] = run("real_launch", dep_preflight(), None)
    elif state["install_failed"]:
        state["launch_status"] = run(
            "real_launch",
            "SKIP: real_install failed in this run (app may be partial)", None)
    else:
        state["launch_status"] = run("real_launch", None, lambda: exec_real_launch(ctx))
        if state["launch_status"] == "FAIL":
            state["launch_failed"] = True
    if ctx.get("launch_failed"):
        state["launch_failed"] = True
    # 9. real_kill
    if not args.kill:
        run("real_kill", "not selected (use --kill)", None)
    elif not args.launch:
        run("real_kill", "SKIP: --kill requires --launch in this run", None)
    elif not args.yes:
        run("real_kill", _skip_detail_yes("kill"), None)
    elif state["preflight_failed"]:
        run("real_kill", dep_preflight(), None)
    elif _kill_block_reason(state.get("launch_status")):
        run("real_kill", _kill_block_reason(state.get("launch_status")), None)
    else:
        run("real_kill", None, lambda: exec_real_kill(ctx))
    # 10. real_uninstall
    if not args.uninstall:
        run("real_uninstall", "not selected (use --uninstall)", None)
    elif not args.yes:
        run("real_uninstall", _skip_detail_yes("uninstall"), None)
    elif state["preflight_failed"]:
        run("real_uninstall", dep_preflight(), None)
    elif state["install_failed"]:
        run("real_uninstall",
            "SKIP: real_install failed in this run (manual uninstall if needed)", None)
    else:
        run("real_uninstall", None, lambda: exec_real_uninstall(ctx))
    # 11. real_cleanup (independent: runs even after install failure)
    if not args.cleanup:
        run("real_cleanup", "not selected (use --cleanup)", None)
    elif not args.yes:
        run("real_cleanup", _skip_detail_yes("cleanup"), None)
    else:
        run("real_cleanup", None, lambda: exec_real_cleanup(ctx))


# ---------------------------------------------------------------------------
# CLI / main
# ---------------------------------------------------------------------------

def build_parser():
    p = argparse.ArgumentParser(
        description="Testes do ps4-mcp: preflight/unitarios offline + fases "
                    "reais opt-in no PS4 (reutiliza dev/real_validation.py).",
        epilog="Examples:\n"
               "  seguro:    run_all_tests.py --real\n"
               "  completo:  run_all_tests.py --real --install --reinstall-again "
               "--launch --kill --uninstall --cleanup --retry-test --yes "
               "--pkg <pkg de teste>\n"
               "  destructive without --yes = SKIP (never executes, exit stays 0).",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pkg", default=None,
                   help="pkg de teste (default: DEFAULT_PKG do real_validation)")
    p.add_argument("--fast", action="store_true",
                   help="skips unit suites and the payload batch build; "
                        "preflight minimo sempre roda")
    p.add_argument("--verbose", action="store_true",
                   help="live-stream subprocess/suite output")
    p.add_argument("--json", default=None, metavar="PATH",
                   help="write the JSON report (offline/real) to this path")
    p.add_argument("--wait-timeout", type=int, default=300, metavar="S",
                   help="timeout (s) da copia BGFT e do poll de uninstall (default 300)")
    p.add_argument("--launch-seconds", type=float, default=20.0,
                   help="klog capture seconds for launch (default 20)")
    p.add_argument("--retry-fast", action="store_true",
                   help="short backoff in the real_retry phase (closed port)")
    real = p.add_argument_group("real phases (opt-in; destructive ones require --yes)")
    real.add_argument("--real", action="store_true",
                      help="SAFE real phases (preflight/probe/klog, read-only)")
    real.add_argument("--install", action="store_true",
                      help="installs with reinstall=True and waits for the BGFT copy")
    real.add_argument("--reinstall-again", action="store_true",
                      help="second reinstall=True install (requires --install)")
    real.add_argument("--launch", action="store_true",
                      help="launches the app via ps4_launch_app and checks user/appId")
    real.add_argument("--kill", action="store_true",
                      help="terminates the app via ps4_kill_app (requires --launch)")
    real.add_argument("--uninstall", action="store_true",
                      help="uninstalls at the end and calls uninstall again (no-op)")
    real.add_argument("--cleanup", action="store_true",
                      help="deletes the pkg from /data/pkg at the end (ps4_delete_pkg)")
    real.add_argument("--retry-test", action="store_true",
                      help="retry against closed port 9099 (safe, no --yes needed)")
    real.add_argument("--yes", action="store_true",
                      help="SINGLE CONFIRMATION for everything destructive "
                           "(install/reinstall/launch/kill/uninstall/cleanup)")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    started_at = datetime.now(timezone.utc).isoformat()
    t0 = time.monotonic()

    any_real = (args.real or args.install or args.reinstall_again or args.launch
                or args.kill or args.uninstall or args.cleanup or args.retry_test)

    print("ps4-mcp run_all_tests — preflight offline + fases reais opt-in", flush=True)
    if not any_real:
        print(BANNER, flush=True)
        print("WARNING: no real phase selected — only offline preflight and "
              "unit tests will run (no console network).", flush=True)
        print("To test on the real PS4 (console on, GoldHEN with FTP + "
              "BinLoader + Klog em Server Settings):", flush=True)
        print("  seguro:   .venv/bin/python dev/run_all_tests.py --real", flush=True)
        print("  completo: .venv/bin/python dev/run_all_tests.py --real --install "
              "--reinstall-again --launch --kill --uninstall --cleanup "
              "--retry-test --yes --pkg <pkg de teste>", flush=True)
        print("Destructive phases without --yes become SKIP (never execute).", flush=True)
        print(BANNER, flush=True)

    ctx = {"args": args, "server": None, "rv": None, "rv_error": None,
           "pkg": args.pkg,
           "tid": None, "size": None, "content_id": None,
           "prior_installed": None, "prior_determined": False,
           "installed": False, "install_failed": False, "launch_failed": False}
    if any_real:
        try:
            ctx["rv"] = _load_real_validation()
            if ctx["pkg"] is None:
                ctx["pkg"] = ctx["rv"].DEFAULT_PKG
        except Exception as e:  # noqa: BLE001
            ctx["rv_error"] = f"{type(e).__name__}: {e}"
            print(f"[ERROR] importing dev/real_validation.py: {ctx['rv_error']}",
                  flush=True)
            ctx["rv"] = None

    offline, real_results = [], []

    def emit(bucket):
        # Prints the phase line (with tail/hint on FAIL) and stores it in the bucket.
        def _once(result):
            _emit(result, args.verbose)
            bucket.append(result)
        return _once

    print("\n== OFFLINE ==", flush=True)
    # 0. preflight_offline
    start = time.monotonic()
    try:
        (status, detail), _server = phase_preflight_offline(ctx)
    except Exception as e:  # noqa: BLE001
        status, detail = "FAIL", f"{type(e).__name__}: {e}"
    emit(offline)(_result("preflight_offline", status, detail, time.monotonic() - start))

    # 1. unit (salvo --fast)
    for name, script in (("unit_queue_retry", "test_queue_retry.py"),
                         ("unit_install_launch_user", "test_install_launch_user.py"),
                         ("unit_edge_cases", "test_edge_cases.py")):
        start = time.monotonic()
        if args.fast:
            emit(offline)(_result(name, "SKIP", "--fast: unit suites skipped",
                                  time.monotonic() - start))
            continue
        try:
            status, detail, output = phase_unit(ctx, name, script)
        except Exception as e:  # noqa: BLE001
            status, detail, output = "FAIL", f"{type(e).__name__}: {e}", None
        emit(offline)(_result(name, status, detail, time.monotonic() - start, output))

    # 2. payload_build (salvo --fast)
    start = time.monotonic()
    if args.fast:
        emit(offline)(_result("payload_build", "SKIP",
                              "--fast: batch build skipped",
                              time.monotonic() - start))
    elif ctx["server"] is None:
        emit(offline)(_result("payload_build", "FAIL",
                              "server not imported in preflight (see preflight_offline)",
                              time.monotonic() - start))
    else:
        try:
            status, detail = _payload_marker_matrix(ctx)
        except Exception as e:  # noqa: BLE001
            status, detail = "FAIL", f"{type(e).__name__}: {e}"
        emit(offline)(_result("payload_build", status, detail, time.monotonic() - start))

    # Real phases (REAL section in the report)
    print("\n== REAL (PS4) ==", flush=True)
    if ctx["rv"] is None and any_real:
        # F-03: SELECTED real phase without the import = FAIL (never a false PASS).
        for name, status, detail in _failed_import_outcomes(
                ctx.get("rv_error") or "unknown error",
                lambda n: _phase_selected(n, args)):
            start = time.monotonic()
            emit(real_results)(_result(name, status, detail,
                                        time.monotonic() - start))
    else:
        run_real_phases(ctx, emit(real_results))

    total = time.monotonic() - t0
    all_phases = offline + real_results
    verdict = _compute_verdict([p["status"] for p in all_phases])

    def _counts(bucket):
        c = {"PASS": 0, "FAIL": 0, "SKIP": 0, "WARN": 0}
        for p in bucket:
            c[p["status"]] = c.get(p["status"], 0) + 1
        return c

    off_c, real_c = _counts(offline), _counts(real_results)
    print(BANNER, flush=True)
    print(f"SUMMARY  offline: {off_c['PASS']} PASS, {off_c['FAIL']} FAIL, "
          f"{off_c['SKIP']} SKIP, {off_c['WARN']} WARN", flush=True)
    print(f"        real:    {real_c['PASS']} PASS, {real_c['FAIL']} FAIL, "
          f"{real_c['SKIP']} SKIP, {real_c['WARN']} WARN", flush=True)
    print(f"VERDICT: {verdict}  ({total:.2f}s)", flush=True)
    if not any_real:
        print("No real phase was selected/executed in this invocation.", flush=True)
    print(BANNER, flush=True)

    if args.json:
        def _pub(bucket):
            return [{"name": p["name"], "status": p["status"],
                     "duration_s": p["duration_s"], "detail": p["detail"]}
                    for p in bucket]
        report = {
            "started_at": started_at,
            "duration_s": round(total, 3),
            "verdict": verdict,
            "offline": _pub(offline),
            "real": _pub(real_results),
            "phases": _pub(offline) + _pub(real_results),
        }
        json_path = Path(args.json)
        try:
            if json_path.parent and str(json_path.parent) not in ("", "."):
                json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                 encoding="utf-8")
            print(f"JSON report: {json_path}", flush=True)
        except OSError as e:
            print(f"[ERROR] could not write --json {json_path}: {e}", flush=True)
            return 1
    return 0 if verdict == "PASS" else 1


def _phase_selected(name, args):
    return {
        "real_preflight": args.real,
        "real_probe_user": args.real,
        "real_klog": args.real,
        "real_retry": args.retry_test,
        "real_install": args.install,
        "real_reinstall_again": args.reinstall_again,
        "real_launch": args.launch,
        "real_kill": args.kill,
        "real_uninstall": args.uninstall,
        "real_cleanup": args.cleanup,
    }[name]


if __name__ == "__main__":
    sys.exit(main())
