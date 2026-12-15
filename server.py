"""
PS4 GoldHEN Controller - MCP server to control a PS4 with GoldHEN over the network.

VERSION 1.3: app install/remove/launch + console logs (feedback and
debug), with a GLOBAL QUEUE and RETRY for the BinLoader.
  - ps4_install_pkg / ps4_uninstall_app: 100% remote installation and uninstallation
    via BinLoader (BGFT ByStorage payload), no app needs to be open on the console.
  - ps4_launch_app: launches an app/game via sceSystemServiceLaunchApp and captures the
    klog during startup (debug view; enable TTY Redirect in GoldHEN to
    see the app stdout).
  - ps4_rpi_*: alternative via the Remote Package Installer app (port 12801).

Concurrency (v1.3):
  - Every operation that uses port 9090 goes through a single global FIFO queue
    (threading.Condition). Concurrent calls wait their turn instead of
    contending for the listener.
  - Every operation gets a unique id and structured [QUEUE]/[BINLOADER]/
    [OPERATION] on stderr (never on stdout: stdout is the MCP protocol).
  - BinLoader retry only happens for failures BEFORE sending (connection
    refused). Failure during/after sending becomes an "unknown" result and is NOT
    automatically resent.
  - The Klog (single client) has its own lock, separate from the BinLoader queue.

GoldHEN services used (GoldHEN > Server Settings on the console):
  - FTP (port 2121)                    Navigation, PKG upload, deletion via FTP
  - BinLoader (port 9090)              Payload sending (.elf)
  - Klog (port 3232)                   Real-time console log (feedback)
  - Remote Package Installer (12801)    RPI app (Ari fork): installs a PKG
                                        directly from the PC, with task_id and title

Configure the console IP with the PS4_HOST environment variable (default 192.168.1.50).
"""

import contextlib
import hashlib
import http.client
import itertools
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from ftplib import FTP, all_errors
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import PurePosixPath
from urllib.parse import unquote

from fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration (can be overridden by environment variables)
# ---------------------------------------------------------------------------

PS4_HOST = os.environ.get("PS4_HOST", "192.168.1.50")
PS4_FTP_PORT = int(os.environ.get("PS4_FTP_PORT", "2121"))
BINLOADER_PORT = int(os.environ.get("PS4_BINLOADER_PORT", "9090"))
KLOG_PORT = int(os.environ.get("PS4_KLOG_PORT", "3232"))
RPI_PORT = int(os.environ.get("PS4_RPI_PORT", "12801"))
PC_HTTP_PORT = int(os.environ.get("PC_HTTP_PORT", "9898"))
FTP_TIMEOUT = 8

# --- Fila e retry do BinLoader (v1.3) --------------------------------------
# Total connection attempts (first try + retries). Configurable.
BINLOADER_ATTEMPTS = max(1, int(os.environ.get("PS4_BINLOADER_ATTEMPTS", "4")))
# Wait before each new attempt (progressive backoff). E.g.: 2,5,10,20
BINLOADER_BACKOFF = tuple(
    float(x) for x in os.environ.get("PS4_BINLOADER_BACKOFF", "2,5,10,20").split(",") if x.strip()
) or (2.0, 5.0, 10.0, 20.0)
BINLOADER_CONNECT_TIMEOUT = float(os.environ.get("PS4_BINLOADER_CONNECT_TIMEOUT", "8"))
BINLOADER_SEND_TIMEOUT = float(os.environ.get("PS4_BINLOADER_SEND_TIMEOUT", "20"))
# Maximum time an operation waits in the queue before giving up (anti-deadlock).
QUEUE_MAX_WAIT = float(os.environ.get("PS4_QUEUE_MAX_WAIT", "900"))
# Maximum wait for the Klog lock (one client at a time).
KLOG_LOCK_TIMEOUT = float(os.environ.get("PS4_KLOG_LOCK_TIMEOUT", "30"))

# --- BinLoader stability (port 9090) ----------------------------------
# Minimum interval between sends on 9090 (reduces pressure on the
# GoldHEN listener, which is experimental and often dies on back-to-back sends).
BINLOADER_MIN_INTERVAL = float(os.environ.get("PS4_BINLOADER_MIN_INTERVAL", "2.0"))
# Time to drain the BinLoader response after shutdown (usually nothing
# comes back; a timeout or error here does not count as failure).
BINLOADER_DRAIN_TIMEOUT = float(os.environ.get("PS4_BINLOADER_DRAIN_TIMEOUT", "3.0"))
# Number of consecutive (connect) failures before warning the user to
# alternar o BinLoader no menu GoldHEN > Server Settings.
BINLOADER_MAX_CONSECUTIVE_FAILURES = int(
    os.environ.get("PS4_BINLOADER_MAX_CONSECUTIVE_FAILURES", "4")
)

# Lock serializes BinLoader sends (beyond the operation queue).
_binloader_lock = threading.Lock()
_last_binloader_send_ts = 0.0
_binloader_consecutive_failures = 0

PKG_DIR = "/data/pkg"
IN_WSL = bool(os.environ.get("WSL_DISTRO_NAME"))

# Install payload via BinLoader (source in payload/ subdirectory)
PAYLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload")
PAYLOAD_BUILD = os.path.join(PAYLOAD_DIR, "build.sh")
PAYLOAD_CACHE_DIR = "/tmp/ps4mcp_payloads"

TITLE_ID_RE = re.compile(r"^[A-Z]{4}\d{5}$")

mcp = FastMCP("PS4 GoldHEN Controller")


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def connect_ftp():
    ftp = FTP()
    ftp.connect(PS4_HOST, PS4_FTP_PORT, timeout=FTP_TIMEOUT)
    ftp.login()
    return ftp


def _safe_path(path: str) -> str:
    requested = PurePosixPath(path)
    if not requested.is_absolute() or ".." in requested.parts:
        raise ValueError("Provide an absolute path without '..' segments.")
    return str(requested)


def _probe_port(port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((PS4_HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def _pc_lan_ip() -> str:
    """PC IP on the PS4 network (sends no packet: uses a fake UDP socket)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((PS4_HOST, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def parse_param_sfo(data: bytes) -> dict:
    """Parser minimo de param.sfo (mesmo formato do PS3/Vita)."""
    if len(data) < 20 or data[0:4] != b"\x00PSF":
        raise ValueError("File is not a valid param.sfo.")
    _magic, _version, key_off, data_off, count = struct.unpack_from("<4sIIII", data, 0)
    fields = {}
    for i in range(count):
        k_off, fmt, dlen, _dmax, d_off = struct.unpack_from("<HHIII", data, 16 + i * 16)
        start = key_off + k_off
        end = data.index(b"\x00", start)
        key = data[start:end].decode("utf-8", "replace")
        val_start = data_off + d_off
        if fmt == 0x0404:
            fields[key] = struct.unpack_from("<I", data, val_start)[0]
        else:
            fields[key] = data[val_start:val_start + dlen].split(b"\x00")[0].decode("utf-8", "replace")
    return fields


_SFO_CANDIDATES = (
    "/user/appmeta/{tid}/param.sfo",
    "/user/app/{tid}/sce_sys/param.sfo",
    "/user/app/{tid}/param.sfo",
)

# Game name lives in the appmeta pronunciation.xml (PS4 voice field).
_PRONUNCIATION_RE = re.compile(r'<text[^>]*display="1"[^>]*>([^<]+)</text>')


def _read_appmeta_info(ftp: FTP, tid: str, detailed: bool = False):
    """App name via pronunciation.xml and details via param.sfo, when present."""
    info = {}
    try:
        buf = BytesIO()
        ftp.retrbinary(f"RETR /user/appmeta/{tid}/pronunciation.xml", buf.write)
        m = _PRONUNCIATION_RE.search(buf.getvalue().decode("utf-8", "replace"))
        if m:
            info["title"] = m.group(1).strip()
    except all_errors:
        pass
    if not detailed:
        return info or None
    for template in _SFO_CANDIDATES:
        path = template.format(tid=tid)
        buf = BytesIO()
        try:
            ftp.retrbinary(f"RETR {path}", buf.write)
            fields = parse_param_sfo(buf.getvalue())
        except (all_errors, ValueError):
            continue
        info.setdefault("title", fields.get("TITLE"))
        info["title_id_sfo"] = fields.get("TITLE_ID")
        info["app_ver"] = fields.get("APP_VER")
        info["version"] = fields.get("VERSION")
        info["category"] = fields.get("CATEGORY")
        break
    return info or None


def _rmtree_ftp(ftp: FTP, path: str, deleted: list):
    """Recursively deletes a file or directory via FTP."""
    try:
        ftp.delete(path)
        deleted.append(path)
        return
    except all_errors:
        pass
    try:
        ftp.cwd(path)
    except all_errors:
        raise FileNotFoundError(path)
    names = []
    try:
        names = ftp.nlst()
    except all_errors:
        pass
    for name in names:
        name = name.strip()
        if name.startswith("./"):
            name = name[2:]
        if name in ("", ".", ".."):
            continue
        child = name if name.startswith("/") else f"{path}/{name}"
        if child == path:
            continue
        try:
            _rmtree_ftp(ftp, child, deleted)
        except FileNotFoundError:
            pass
    ftp.rmd(path)
    deleted.append(path)


_ALLOWED_DELETE_ROOTS = ("/data/pkg", "/user/app", "/user/appmeta")


# ---------------------------------------------------------------------------
# Infraestrutura de operacoes: log estruturado, fila do BinLoader, Klog lock
# ---------------------------------------------------------------------------

_LOG_LOCK = threading.Lock()
_LOG_RING = deque(maxlen=500)


def _iso(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _log(tag: str, message: str):
    """Structured log on stderr (stdout is reserved for the MCP protocol)."""
    line = f"[{tag}] {message}"
    with _LOG_LOCK:
        _LOG_RING.append(line)
    print(line, file=sys.stderr, flush=True)


_OP_COUNTER = itertools.count(1)


class Operation:
    """Trackable state of an operation that uses the BinLoader."""

    def __init__(self, name: str, detail: str = ""):
        self.id = f"{next(_OP_COUNTER):03d}"
        self.name = name
        self.detail = detail
        self.queued_at = time.time()
        self.started_at = None
        self.finished_at = None
        # queued -> running -> accepted/unknown/completed/failed
        self.status = "queued"
        # None -> sending -> sent | unknown | not_sent
        self.transmission = None
        self.attempts = 0
        self.error = None
        self.logs = deque(maxlen=80)

    def log(self, tag: str, message: str):
        line = f"[{tag}] id={self.id} operation={self.name} {message}"
        self.logs.append(f"{time.strftime('%H:%M:%S')} {line}")
        _log(tag, f"id={self.id} operation={self.name} {message}")
        return line

    def snapshot(self) -> dict:
        end = self.finished_at or time.time()
        start = self.started_at or self.queued_at
        return {
            "id": self.id,
            "operation": self.name,
            "detail": self.detail,
            "status": self.status,
            "transmission": self.transmission,
            "attempts": self.attempts,
            "queued_at": _iso(self.queued_at),
            "started_at": _iso(self.started_at),
            "finished_at": _iso(self.finished_at),
            "elapsed_seconds": round(end - start, 2),
            "error": self.error,
            "logs": list(self.logs),
        }


class BinLoaderQueue:
    """Global FIFO queue for operations that send payloads to port 9090.

    The lock covers the full operation cycle (upload/preparation, sending and
    initial follow-up), not just sendall. Release happens in
    finally, including when the operation raises.
    """

    def __init__(self):
        self._cond = threading.Condition()
        self._waiting = []      # ids, em ordem de chegada
        self._by_id = {}        # id -> Operation (waiting or running)
        self._current = None    # Operation running
        self._history = deque(maxlen=25)
        self._last_attempt = None  # {"ok", "at", "error", "operation_id"}
        self._last_error = None

    def reset(self):
        """Clears the state (used by tests and for diagnostics)."""
        with self._cond:
            self._waiting.clear()
            self._by_id.clear()
            self._current = None
            self._history.clear()
            self._last_attempt = None
            self._last_error = None

    def record_attempt(self, ok: bool, error: str | None, operation_id: str):
        with self._cond:
            self._last_attempt = {
                "ok": ok,
                "at": _iso(time.time()),
                "error": error,
                "operation_id": operation_id,
            }
            if not ok:
                self._last_error = {
                    "at": _iso(time.time()), "error": error, "operation_id": operation_id,
                }

    @contextlib.contextmanager
    def operation(self, name: str, detail: str = ""):
        op = Operation(name, detail)
        with self._cond:
            self._waiting.append(op.id)
            self._by_id[op.id] = op
            ahead = len(self._waiting) - 1 + (1 if self._current else 0)
        op.log("QUEUE", f"status=queued position={ahead + 1}")
        entered = False
        try:
            deadline = time.monotonic() + QUEUE_MAX_WAIT
            with self._cond:
                while self._current is not None or not self._waiting or self._waiting[0] != op.id:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        if op.id in self._waiting:
                            self._waiting.remove(op.id)
                        self._by_id.pop(op.id, None)
                        self._cond.notify_all()
                        op.status = "failed"
                        op.error = "timeout waiting for the BinLoader queue"
                        op.finished_at = time.time()
                        self._history.append(op.snapshot())
                        op.log("QUEUE", f"status=failed reason=queue_timeout wait={QUEUE_MAX_WAIT:g}s")
                        raise TimeoutError(
                            f"Operation {op.id} ({op.name}) waited {QUEUE_MAX_WAIT:g}s in the queue of the "
                            "BinLoader and gave up. No payload was sent by this operation. "
                            "Check with ps4_status whether another operation is stuck."
                        )
                    self._cond.wait(min(remaining, 1.0))
                self._waiting.pop(0)
                self._current = op
                entered = True
                op.started_at = time.time()
                op.status = "running"
            waited = op.started_at - op.queued_at
            op.log("QUEUE", f"status=running waited={waited:.2f}s")
            try:
                yield op
            except BaseException as e:
                if op.status not in ("accepted", "unknown"):
                    op.status = "failed"
                op.error = op.error or f"{type(e).__name__}: {e}"
                raise
            else:
                if op.status == "running":
                    op.status = "completed"
            finally:
                op.finished_at = time.time()
                with self._cond:
                    if self._current is op:
                        self._current = None
                    self._by_id.pop(op.id, None)
                    self._cond.notify_all()
                self._history.append(op.snapshot())
                op.log("QUEUE", f"status={op.status} duration={op.finished_at - op.started_at:.2f}s")
        finally:
            if not entered:
                with self._cond:
                    if op.id in self._waiting:
                        self._waiting.remove(op.id)
                    self._by_id.pop(op.id, None)
                    self._cond.notify_all()

    def status(self) -> dict:
        with self._cond:
            current = self._current.snapshot() if self._current else None
            waiting = [
                {"id": self._by_id[i].id, "operation": self._by_id[i].name,
                 "queued_at": _iso(self._by_id[i].queued_at)}
                for i in self._waiting if i in self._by_id
            ]
            last_attempt = dict(self._last_attempt) if self._last_attempt else None
            last_error = dict(self._last_error) if self._last_error else None
            history = list(self._history)[-5:]
        if last_attempt is None:
            state = "not_checked"
            state_reason = "no real operation has used the BinLoader since the server started"
        elif last_attempt["ok"]:
            state = "available"
            state_reason = "the last real connection to 9090 was accepted"
        else:
            state = "unavailable"
            state_reason = "the last real connection attempt to 9090 failed"
        return {
            "state": state,
            "state_reason": state_reason,
            "busy": current is not None,
            "waiting": len(waiting),
            "waiting_operations": waiting,
            "current": current,
            "last_attempt": last_attempt,
            "last_error": last_error,
            "recent_operations": history,
            "max_wait_seconds": QUEUE_MAX_WAIT,
        }


_binloader_queue = BinLoaderQueue()


class BinLoaderUnavailable(RuntimeError):
    """Failure provably BEFORE sending: no payload was transmitted."""


class BinLoaderUnknown(RuntimeError):
    """Failure during/after sending: the payload may have executed."""


class KlogBusy(RuntimeError):
    """Another operation is already reading the Klog (it accepts one client at a time)."""


def _classify_net_error(e: BaseException) -> str:
    if isinstance(e, ConnectionRefusedError):
        return "ConnectionRefused"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "Timeout"
    if isinstance(e, ConnectionResetError):
        return "ConnectionReset"
    if isinstance(e, OSError) and e.errno is not None:
        return f"{type(e).__name__}(errno={e.errno})"
    return type(e).__name__


def _backoff_delay(attempt: int) -> float:
    """Wait before the next attempt (attempt = number of the attempt that failed)."""
    if not BINLOADER_BACKOFF:
        return 0.0
    return BINLOADER_BACKOFF[min(attempt - 1, len(BINLOADER_BACKOFF) - 1)]


def _send_binloader(data: bytes, op: Operation | None = None) -> int:
    """Transmits bytes to the BinLoader with safe retry and gentle close.

    - Refuses an empty payload (never opens a 9090 connection without data).
    - Serializes sends with a lock and a minimum interval between operations.
    - Failure BEFORE sending (connect refused/timeout): retries with backoff.
      Counts as a consecutive failure; after BINLOADER_MAX_CONSECUTIVE_FAILURES
      consecutive failures, raises BinLoaderUnavailable without trying to connect.
    - Failure DURING/AFTER sendall: raises BinLoaderUnknown and does NOT resend.
      Does not count as a consecutive failure.
    """
    global _last_binloader_send_ts, _binloader_consecutive_failures

    op = op or Operation("payload")

    if not data:
        op.log("BINLOADER", "error=empty_payload")
        raise ValueError("empty payload; connection not opened")

    # If we already accumulated many consecutive failures, do not even try to connect.
    if _binloader_consecutive_failures >= BINLOADER_MAX_CONSECUTIVE_FAILURES:
        op.log(
            "BINLOADER",
            f"blocked: {_binloader_consecutive_failures} consecutive failures",
        )
        raise BinLoaderUnavailable(
            f"O BinLoader em {PS4_HOST}:{BINLOADER_PORT} acumulou "
            f"{_binloader_consecutive_failures} consecutive connection failure(s). "
            "NO payload was transmitted. On the console: GoldHEN > Server Settings > "
            "uncheck and re-check the BinLoader Server (or reboot the console). "
            f"(operation id={op.id})"
        )

    with _binloader_lock:
        # Minimum interval between sends so the listener is not pressured.
        wait = BINLOADER_MIN_INTERVAL - (time.monotonic() - _last_binloader_send_ts)
        if wait > 0:
            op.log("BINLOADER", f"intervalo_minimo={wait:.2f}s")
            time.sleep(wait)

        last_error = None
        for attempt in range(1, BINLOADER_ATTEMPTS + 1):
            op.log("BINLOADER", f"attempt={attempt}/{BINLOADER_ATTEMPTS} connecting")
            try:
                sock = socket.create_connection(
                    (PS4_HOST, BINLOADER_PORT), timeout=BINLOADER_CONNECT_TIMEOUT
                )
            except OSError as e:
                last_error = e
                op.attempts = attempt
                kind = _classify_net_error(e)
                _binloader_queue.record_attempt(False, f"{kind}: {e}", op.id)
                op.log("BINLOADER", f"attempt={attempt} error={kind}")
                if attempt >= BINLOADER_ATTEMPTS:
                    break
                delay = _backoff_delay(attempt)
                op.log("BINLOADER", f"retry_in={delay:g}s")
                time.sleep(delay)
                continue

            op.log("BINLOADER", f"attempt={attempt} connected")
            op.attempts = attempt
            op.transmission = "sending"
            op.log("BINLOADER", f"sending bytes={len(data)}")
            try:
                sock.settimeout(BINLOADER_SEND_TIMEOUT)
                sock.sendall(data)
            except OSError as e:
                op.transmission = "unknown"
                op.status = "unknown"
                op.error = f"failure during sending: {_classify_net_error(e)}: {e}"
                _binloader_queue.record_attempt(False, op.error, op.id)
                op.log("BINLOADER", f"error={_classify_net_error(e)} transmission=unknown retry=no")
                raise BinLoaderUnknown(
                    f"Sending the payload to the BinLoader ({PS4_HOST}:{BINLOADER_PORT}) failed "
                    f"AFTER it started ({_classify_net_error(e)}: {e}). O resultado e "
                    "UNKNOWN: the PS4 may have received the whole payload. Do not resend "
                    "automatically; check the console (ps4_list_apps, screen, "
                    f"/data/mcp_payload.log) before deciding. (operation id={op.id})"
                ) from e

            # Gentle close: signals no more data (SHUT_WR), drains until
            # EOF or a short timeout, then closes. Does not use SO_LINGER with timeout 0
            # (gera RST, o corte abrupto que estamos evitando).
            try:
                try:
                    getattr(sock, "shutdown", lambda *a: None)(socket.SHUT_WR)
                except OSError:
                    pass
                sock.settimeout(BINLOADER_DRAIN_TIMEOUT)
                try:
                    _recv = getattr(sock, "recv", None)
                    if _recv is not None:
                        while _recv(4096):
                            pass
                except (socket.timeout, OSError):
                    pass  # a drain timeout/error is not a failure: the BinLoader may not reply
            finally:
                try:
                    sock.close()
                except OSError:
                    pass
                _last_binloader_send_ts = time.monotonic()

            # Success: reset the consecutive-failure counter and return.
            _binloader_consecutive_failures = 0
            op.transmission = "sent"
            _binloader_queue.record_attempt(True, None, op.id)
            op.log("BINLOADER", "transmission=sent")
            return attempt

    # all connection attempts failed before transmitting a single byte
    _binloader_consecutive_failures += 1
    waited = sum(_backoff_delay(a) for a in range(1, BINLOADER_ATTEMPTS))
    op.transmission = "not_sent"
    op.status = "failed"
    op.error = f"BinLoader unavailable: {_classify_net_error(last_error)}: {last_error}"
    op.log("BINLOADER", f"status=failed transmission=not_sent attempts={BINLOADER_ATTEMPTS}")
    raise BinLoaderUnavailable(
        f"The BinLoader at {PS4_HOST}:{BINLOADER_PORT} did not accept a connection after "
        f"{BINLOADER_ATTEMPTS} attempt(s) (~{waited:.0f}s). NO payload was "
        "transmitted. On the console: GoldHEN > Server Settings > uncheck and re-check "
        f"the BinLoader Server (or reboot the console). (operation id={op.id})"
    ) from last_error



def _read_pkg_header_info(path: str):
    """Reads content_id and title_id from the pkg header (same layout for CNT and PKG)."""
    with open(path, "rb") as f:
        hdr = f.read(0x100)
    if hdr[:4] not in (b"\x7fCNT", b"\x7fPKG"):
        raise ValueError(f"File does not look like a PS4 pkg (magic {hdr[:4].hex()}).")
    content_id = hdr[0x40:0x70].split(b"\x00")[0].decode("ascii", "replace")
    m = re.search(r"[A-Z]{4}\d{5}", content_id)
    return content_id, (m.group(0) if m else None)


def _upload_to_pkg_dir(local_path: str, name: str) -> str:
    """Uploads a local file to /data/pkg on the console and returns the remote path."""
    size = os.path.getsize(local_path)
    uploaded = 0

    def _count(block):
        nonlocal uploaded
        uploaded += len(block)

    ftp = connect_ftp()
    try:
        try:
            ftp.mkd(PKG_DIR)
        except all_errors:
            pass
        with open(local_path, "rb") as f:
            ftp.storbinary(f"STOR {PKG_DIR}/{name}", f, blocksize=256 * 1024, callback=_count)
    finally:
        try:
            ftp.quit()
        except all_errors:
            pass
    if uploaded != size:
        raise RuntimeError(f"Upload incompleto: {uploaded}/{size} bytes.")
    return f"{PKG_DIR}/{name}"


def _read_remote_binary(path: str, max_bytes: int = 2_000_000) -> bytes:
    """Reads a binary file from the console via FTP (first max_bytes only)."""
    ftp = connect_ftp()
    try:
        buf = BytesIO()
        ftp.retrbinary(f"RETR {path}", buf.write)
    finally:
        try:
            ftp.quit()
        except OSError:
            ftp.close()
    return buf.getvalue()[:max_bytes]


# --- LncUtil offsets relative to the control symbol (round 2b-prep) -----------------
# The sceLncUtil* names do not resolve via dlsym on this FW (secondary library
# "libSceLncUtil" dentro de libSceSystemService.sprx; exports acessiveis
# by their NIDs in the module symbol table). GoldHEN FTP serves the
# decrypted module ELF, so we derive st_values at runtime here
# (nothing hard-coded) and pass the control-relative ones to the build of
# payload via env (MCP_LNC_*_OFF). Positive module-level cache after the 1st
# success; failure returns None (never raises) and is not cached.
_LNCUTIL_REL_CACHE = None
_LNCUTIL_CONTROL_NID = "l4FB3wNa-Ac"  # sceSystemServiceLaunchApp
_LNCUTIL_REQUIRED_NIDS = {
    "init": "f-Q8Nd33FBc",      # sceLncUtilInitialize
    "launch": "+nRJUD-7qCk",    # sceLncUtilLaunchApp
    "focus": "v7DYuX0G5TQ",     # sceLncUtilSetAppFocus
}
_LNCUTIL_OPTIONAL_NIDS = {
    "start": "r07vD4SP2sc",     # sceLncUtilStartLaunchAppByTitleId
    "setctrl": "X8gYbyLG1wk",   # sceLncUtilSetControllerFocus
    "setperm": "NJYAQeP3z7c",   # sceLncUtilSetControllerFocusPermission
    "killapp": "SZ2uH5Abws8",   # sceLncUtilKillApp
}
_DT_SCE_SYMTAB = 0x61000039
_DT_SCE_STRTAB = 0x61000035
_DT_SCE_STRSZ = 0x61000037
_DT_SCE_SYMTABSZ = 0x6100003F


def _lncutil_rel_offsets():
    """{init,launch,focus[,start,setctrl,setperm,killapp]} relative to the control symbol.

    Baixa libSceSystemService.sprx via FTP (ELF decriptado ~331KB), faz
    parses the SCE symbol table ELF64 and returns st_value(target) -
    st_value(sceSystemServiceLaunchApp) for the required ones only
    present (Initialize/LaunchApp/SetAppFocus) with sanity
    0 < rel < 0x100000 and distinct; optionals are included when present and
    valid. Any failure -> None (never raises). Positive cache in
    _LNCUTIL_REL_CACHE after the first success.
    """
    global _LNCUTIL_REL_CACHE
    if _LNCUTIL_REL_CACHE is not None:
        return dict(_LNCUTIL_REL_CACHE)
    try:
        result = _lncutil_rel_offsets_parse()
    except Exception:
        return None
    if result is not None:
        _LNCUTIL_REL_CACHE = dict(result)
    return result


def _lncutil_rel_offsets_parse():
    data = _read_remote_binary("/system/common/lib/libSceSystemService.sprx")
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phentsize = struct.unpack_from("<H", data, 54)[0]
    phnum = struct.unpack_from("<H", data, 56)[0]
    if phnum == 0xFFFF or phentsize < 56 or phoff > len(data):
        return None
    dyn_off = None
    dynlib_off = None
    for i in range(phnum):
        off = phoff + i * phentsize
        if off + 56 > len(data):
            return None
        p_type = struct.unpack_from("<I", data, off)[0]
        p_offset = struct.unpack_from("<Q", data, off + 8)[0]
        if p_type == 2 and dyn_off is None:  # PT_DYNAMIC
            dyn_off = p_offset
        elif p_type == 0x61000000 and dynlib_off is None:  # PT_SCE_DYNLIBDATA
            dynlib_off = p_offset
    if dyn_off is None:
        return None
    tags = {}
    for i in range(4096):
        eoff = dyn_off + i * 16
        if eoff + 16 > len(data):
            return None
        tag, val = struct.unpack_from("<qQ", data, eoff)
        if tag == 0:
            break
        tags[tag] = val
    else:
        return None
    if not all(t in tags for t in (_DT_SCE_SYMTAB, _DT_SCE_STRTAB,
                                   _DT_SCE_STRSZ, _DT_SCE_SYMTABSZ)):
        return None
    symtabsz = tags[_DT_SCE_SYMTABSZ]
    strsz = tags[_DT_SCE_STRSZ]
    if symtabsz == 0 or symtabsz % 24 != 0 or symtabsz // 24 > 200000:
        return None
    count = symtabsz // 24
    wanted = {_LNCUTIL_CONTROL_NID: "control"}
    wanted.update({nid: key for key, nid in _LNCUTIL_REQUIRED_NIDS.items()})
    wanted.update({nid: key for key, nid in _LNCUTIL_OPTIONAL_NIDS.items()})

    def _try_candidate(base):
        sym_off = base + tags[_DT_SCE_SYMTAB]
        str_off = base + tags[_DT_SCE_STRTAB]
        if sym_off + symtabsz > len(data) or str_off + strsz > len(data):
            return None
        if data[sym_off:sym_off + 24] != bytes(24):
            return None
        if data[str_off:str_off + 1] != b"\x00":
            return None
        found = {}
        pattern = False
        for j in range(count):
            st_name, _info, _other, _shndx, st_value, _sz = struct.unpack_from(
                "<IBBHQQ", data, sym_off + j * 24)
            if st_value == 0 or st_name + 12 > strsz:
                continue
            start = str_off + st_name
            end = data.find(b"\x00", start, str_off + strsz)
            if end < 0:
                continue
            name = data[start:end].decode("ascii", "replace")
            if "#" not in name:
                continue
            pattern = True
            key = wanted.get(name.split("#", 1)[0])
            if key is not None and key not in found:
                found[key] = st_value
        return found if pattern else None

    candidates = []
    if dynlib_off is not None:
        candidates.append(dynlib_off)
    candidates.append(0)
    found = None
    for base in candidates:
        found = _try_candidate(base)
        if found is not None:
            break
    if not found or "control" not in found:
        return None
    if any(k not in found for k in _LNCUTIL_REQUIRED_NIDS):
        return None
    control = found["control"]
    result = {}
    used = {0}
    for key in list(_LNCUTIL_REQUIRED_NIDS) + list(_LNCUTIL_OPTIONAL_NIDS):
        if key not in found:
            if key in _LNCUTIL_OPTIONAL_NIDS:
                continue
            return None
        rel = found[key] - control
        if not (0 < rel < 0x100000) or rel in used:
            if key in _LNCUTIL_OPTIONAL_NIDS:
                continue
            return None
        used.add(rel)
        result[key] = rel
    return result


def _build_payload(mode: str, tid: str, remote_pkg_path: str = "", reinstall: bool = False,
                   lnc_offsets=None) -> bytes:
    """Compiles (with cache) the ELF payload for a mode: install / uninstall / launch.

    lnc_offsets (dict from _lncutil_rel_offsets): launch/probe only
    recebem os defines MCP_LNC_*_OFF via env do build.sh e entram na
    cache key when present; without offsets behavior is
    identical to the previous one.
    """
    # The cache must change when the source/build.sh change; otherwise a fix in
    # the payload would keep reusing the old ELF compiled before the change.
    src_stamp = ""
    for src in (os.path.join(PAYLOAD_DIR, "dpi_install.c"), PAYLOAD_BUILD):
        try:
            src_stamp += f"{int(os.path.getmtime(src))}."
        except OSError:
            src_stamp += "0."
    env_extra = {}
    offs_segment = ""
    if lnc_offsets and mode in ("launch", "probe"):
        env_map = {
            "init": "MCP_LNC_INIT_OFF", "launch": "MCP_LNC_LAUNCH_OFF",
            "focus": "MCP_LNC_FOCUS_OFF", "start": "MCP_LNC_START_OFF",
            "setctrl": "MCP_LNC_SETCTRL_OFF", "setperm": "MCP_LNC_SETPERM_OFF",
            "killapp": "MCP_LNC_KILLAPP_OFF",
        }
        parts = []
        for k in sorted(lnc_offsets):
            env_name = env_map.get(k)
            if env_name:
                env_extra[env_name] = format(int(lnc_offsets[k]), "#x")
                parts.append(f"{k}={int(lnc_offsets[k])}")
        if parts:
            offs_segment = "|" + ",".join(parts)
    key = hashlib.md5(
        f"{mode}|{tid}|{remote_pkg_path}|{reinstall}|{src_stamp}{offs_segment}".encode()
    ).hexdigest()[:16]
    out = os.path.join(PAYLOAD_CACHE_DIR, f"payload_{key}.elf")
    if not os.path.isfile(out):
        os.makedirs(PAYLOAD_CACHE_DIR, exist_ok=True)
        if mode == "install":
            cmd = ["bash", PAYLOAD_BUILD, remote_pkg_path, "MCP", tid, "0", out,
                   "reinstall" if reinstall else "", "", ""]
        elif mode == "uninstall":
            cmd = ["bash", PAYLOAD_BUILD, "", "MCP", tid, "0", out, "", tid, ""]
        elif mode == "launch":
            cmd = ["bash", PAYLOAD_BUILD, "", "MCP", tid, "0", out, "", "", tid]
        elif mode == "kill":
            cmd = ["bash", PAYLOAD_BUILD, "", "MCP", "", "0", out, "", "", "", "kill"]
        elif mode == "progress":
            cmd = ["bash", PAYLOAD_BUILD, "", "MCP", "", "0", out, "", "", "", "", "progress"]
        elif mode == "probe":
            cmd = ["bash", PAYLOAD_BUILD, "", "MCP", "", "0", out, "", "", "", "", "", "probe"]
        else:
            raise ValueError(f"unknown mode: {mode}")
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                               env={**os.environ, **env_extra} if env_extra else None)
        except FileNotFoundError as e:
            raise RuntimeError(f"gcc/binutils missing on the host ({e}). Install with: sudo apt install build-essential") from e
        if r.returncode != 0 or not os.path.isfile(out):
            tail = (r.stderr or r.stdout or "")[-600:]
            raise RuntimeError(f"Failed to compile the payload:\n{tail}")
    with open(out, "rb") as f:
        return f.read()


def _app_installed(tid) -> bool | None:
    """Is the app installed? (True/False via FTP; None = unknown).

    Checks for /user/app/<tid> (same lightweight pattern as
    ps4_list_apps: cwd("/user/app") + nlst). Returns None on any exception
    from FTP or invalid/empty/None tid — NEVER raises: the caller
    decide (reinstall efetivo ou seguir o fluxo atual) a partir do None.
    """
    if not tid or not isinstance(tid, str):
        return None
    tid = tid.strip().upper()
    if not TITLE_ID_RE.match(tid):
        return None
    ftp = None
    try:
        ftp = connect_ftp()
        ftp.cwd("/user/app")
        names = {
            raw.strip().split("/")[-1].upper()
            for raw in ftp.nlst()
            if raw and raw.strip().split("/")[-1] not in ("", ".", "..")
        }
        return tid in names
    except Exception:
        return None
    finally:
        if ftp is not None:
            try:
                ftp.quit()
            except Exception:
                pass


def _delete_app_via_ftp(tid: str) -> dict:
    """Exclui /user/app/<tid> e /user/appmeta/<tid> via FTP (recursivo)."""
    deleted, errors = [], []
    ftp = connect_ftp()
    try:
        for target in (f"/user/app/{tid}", f"/user/appmeta/{tid}"):
            try:
                _guard_delete(target)
                _rmtree_ftp(ftp, target, deleted)
            except FileNotFoundError:
                if target.startswith("/user/app/"):
                    return {"title_id": tid, "error": f"App not found in /user/app ({tid})."}
            except all_errors as e:
                errors.append(f"{target}: {e}")
    finally:
        try:
            ftp.quit()
        except all_errors:
            pass
    return {"title_id": tid, "deleted_paths": deleted, "errors": errors}


def _guard_delete(path: str) -> str:
    p = _safe_path(path)
    if not any(p == root or p.startswith(root + "/") for root in _ALLOWED_DELETE_ROOTS):
        raise ValueError(
            "Deletion allowed only under: " + ", ".join(_ALLOWED_DELETE_ROOTS)
        )
    return p


# ---------------------------------------------------------------------------
# Local HTTP server (used by remote install via Remote PKG Installer)
# ---------------------------------------------------------------------------

_SERVED_FILES: dict = {}
# Note: OpenOrbis fPKGs use the \x7fCNT magic by default (Pkg.cs from
# LibOrbisPkg) and the Remote Package Installer parser EXPECTS that magic
# (pkg.c line 233). No magic conversion was needed.
_HTTP_SERVER = None


class _PkgFileHandler(BaseHTTPRequestHandler):
    """File server with Range support (the PS4 downloads in chunks)."""

    def _serve(self, head_only: bool):
        name = unquote(self.path.split("?")[0].lstrip("/"))
        real = _SERVED_FILES.get(name)
        if not real or not os.path.isfile(real):
            self.send_error(404)
            return
        size = os.path.getsize(real)
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = int(m.group(2))
                elif m.group(2):
                    start = size - int(m.group(2))
                if start >= size or start > end:
                    self.send_error(416)
                    return
                code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if head_only:
            return
        with open(real, "rb") as f:
            f.seek(start)
            remaining = length
            while remaining > 0:
                chunk = f.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                remaining -= len(chunk)

    def do_GET(self):
        self._serve(False)

    def do_HEAD(self):
        self._serve(True)

    def log_message(self, *args):
        pass


def _ensure_http_server():
    global _HTTP_SERVER
    if _HTTP_SERVER is not None:
        return
    try:
        _HTTP_SERVER = ThreadingHTTPServer(("0.0.0.0", PC_HTTP_PORT), _PkgFileHandler)
        _HTTP_SERVER.daemon_threads = True
    except OSError as e:
        _HTTP_SERVER = None
        raise RuntimeError(
            f"Could not open port {PC_HTTP_PORT} on the PC ({e}). "
            "Set the PC_HTTP_PORT variable to another port and restart the MCP."
        ) from e
    threading.Thread(target=_HTTP_SERVER.serve_forever, daemon=True).start()


# ---------------------------------------------------------------------------
# Tools: status and filesystem (FTP 2121)
# ---------------------------------------------------------------------------

@mcp.tool()
def ps4_status() -> dict:
    """Verifica o PS4: FTP, BinLoader, Klog e Remote PKG Installer.

    Always call this tool first to learn which GoldHEN services
    are reachable. FTP/BinLoader/Klog must be enabled in the
    GoldHEN (Server Settings); o Remote Package Installer e um app que precisa
    must be open in the foreground on the console.

    The BinLoader is NOT probed with an empty connection (that could disturb the
    listener). Its state comes from the last real operation: available (the last
    connection was accepted), unavailable (the last attempt failed) or not_checked
    (no operation has used the BinLoader yet). Includes the queue state.
    """
    services = {}
    ftp_ok = False
    welcome = None
    try:
        ftp = connect_ftp()
        try:
            welcome = ftp.getwelcome()
        finally:
            ftp.quit()
        ftp_ok = True
    except all_errors as e:
        welcome = str(e)
    services["ftp"] = {"port": PS4_FTP_PORT, "ok": ftp_ok, "server": welcome}

    bin_status = _binloader_queue.status()
    services["binloader"] = {
        "port": BINLOADER_PORT,
        "state": bin_status["state"],
        "state_reason": bin_status["state_reason"],
        "last_attempt": bin_status["last_attempt"],
        "queue": {
            "busy": bin_status["busy"],
            "waiting": bin_status["waiting"],
            "waiting_operations": bin_status["waiting_operations"],
            "current": bin_status["current"],
            "last_error": bin_status["last_error"],
            "recent_operations": bin_status["recent_operations"],
            "max_wait_seconds": bin_status["max_wait_seconds"],
        },
        "note": (
            "Passive status: no test connection is opened on 9090. "
            "'available' does not guarantee the listener is free or that a "
            "payload is running; only that the last real operation connected."
        ),
    }
    if _KLOG_LOCK.locked():
        services["klog"] = {
            "port": KLOG_PORT,
            "state": "busy",
            "note": "Klog capture in progress; the port was not probed to avoid contending the stream.",
        }
    else:
        services["klog"] = {"port": KLOG_PORT, "port_open": _probe_port(KLOG_PORT)}
    services["remote_pkg_installer"] = {"port": RPI_PORT, "port_open": _probe_port(RPI_PORT)}
    return {
        "connected": ftp_ok,
        "host": PS4_HOST,
        "services": services,
        "tips": [
            "FTP desligado: GoldHEN > Server Settings > Enable FTP Server.",
            "BinLoader unavailable: GoldHEN > Server Settings > desmarque e marque de novo o BinLoader Server.",
            "Klog port open but no data: it is a real-time stream, not history.",
            "Remote Package Installer: open the app on the PS4 and leave it in the foreground.",
        ],
    }


@mcp.tool()
def ps4_list_directory(path: str = "/") -> dict:
    """Lists files and directories on the PS4 via FTP. Read-only."""
    requested = _safe_path(path)
    ftp = connect_ftp()
    try:
        ftp.cwd(requested)
        entries = []
        ftp.retrlines("LIST", entries.append)
        return {"path": ftp.pwd(), "count": len(entries), "entries": entries}
    finally:
        ftp.quit()


@mcp.tool()
def ps4_list_apps() -> dict:
    """Lists installed apps/games on the PS4 (folders in /user/app).

    For each title ID, reads the appmeta pronunciation.xml for the name
    of the game. Names may be empty on homebrews without filled appmeta.
    Use detailed=True to include version and category via param.sfo (slower).
    """
    started = time.monotonic()
    ftp = connect_ftp()
    try:
        ftp.cwd("/user/app")
        tids = []
        for raw in ftp.nlst():
            name = raw.strip().split("/")[-1]
            if name in ("", ".", ".."):
                continue
            tids.append(name)
        apps = []
        for tid in sorted(tids):
            info = _read_appmeta_info(ftp, tid) or {}
            info["title_id"] = tid
            info["system_app"] = tid.startswith("NPXS")
            apps.append(info)
        return {
            "count": len(apps),
            "seconds": round(time.monotonic() - started, 1),
            "apps": apps,
        }
    finally:
        ftp.quit()


# ---------------------------------------------------------------------------
# Tools: PKG installation
# ---------------------------------------------------------------------------

@mcp.tool()
def ps4_upload_pkg(local_path: str, remote_name: str = "") -> dict:
    """Uploads a .pkg file from the PC to /data/pkg on the PS4 via FTP.

    After upload the pkg shows up in the GoldHEN Package Installer
    (Debug Settings > Package Installer, Package Source = Hdd).
    For 100% remote installation use ps4_rpi_install. Paths are Linux paths
    (WSL), e.g. ~/pkgs/game.pkg.
    """
    local_path = os.path.abspath(os.path.expanduser(local_path))
    if not os.path.isfile(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")
    name = os.path.basename(remote_name or local_path)
    if not name.lower().endswith(".pkg"):
        raise ValueError("The file uploaded to /data/pkg must have a .pkg extension.")
    size = os.path.getsize(local_path)

    uploaded = 0
    started = time.monotonic()

    def _count(block):
        nonlocal uploaded
        uploaded += len(block)

    ftp = connect_ftp()
    try:
        try:
            ftp.mkd(PKG_DIR)
        except all_errors:
            pass
        with open(local_path, "rb") as f:
            ftp.storbinary(f"STOR {PKG_DIR}/{name}", f, blocksize=256 * 1024, callback=_count)
    finally:
        try:
            ftp.quit()
        except all_errors:
            pass

    elapsed = max(time.monotonic() - started, 0.001)
    return {
        "uploaded": True,
        "remote_path": f"{PKG_DIR}/{name}",
        "bytes": uploaded,
        "expected_bytes": size,
        "seconds": round(elapsed, 1),
        "mb_per_second": round(uploaded / elapsed / (1024 * 1024), 1),
        "next_step": (
            "Install via the GoldHEN Package Installer on the console or, without touching the "
            "console, use ps4_rpi_install (needs the Remote Package Installer app "
            "open on the PS4). Delete the pkg afterwards with ps4_delete_pkg to free space."
        ),
    }


@mcp.tool()
def ps4_list_pkgs() -> dict:
    """Lists .pkg files available in /data/pkg on the PS4 (with size)."""
    ftp = connect_ftp()
    try:
        lines = []
        ftp.dir(PKG_DIR, lines.append)
        entries = []
        for line in lines:
            parts = line.split(maxsplit=8)
            if not parts:
                continue
            name = parts[-1]
            if name in (".", ".."):
                continue
            size = None
            if len(parts) >= 9 and parts[4].isdigit():
                size = int(parts[4])
            entries.append({
                "name": name,
                "size": size,
                "is_pkg": name.lower().endswith(".pkg"),
            })
        return {"path": PKG_DIR, "count": len(entries), "entries": entries}
    finally:
        ftp.quit()


@mcp.tool()
def ps4_delete_pkg(name: str, confirm: bool = False) -> dict:
    """Deletes a .pkg file from /data/pkg on the PS4 to free space.

    Use ps4_list_pkgs to see the names. Requires confirm=True to execute.
    """
    if not confirm:
        raise ValueError("Destructive operation: call again with confirm=True.")
    name = os.path.basename(name.strip())
    if not name:
        raise ValueError("Provide the file name.")
    path = _guard_delete(f"{PKG_DIR}/{name}")
    deleted = []
    ftp = connect_ftp()
    try:
        _rmtree_ftp(ftp, path, deleted)
    finally:
        try:
            ftp.quit()
        except all_errors:
            pass
    return {"deleted": deleted, "count": len(deleted)}


def _rpi_request(method: str, path: str, body: dict | None = None, timeout: float = 15.0):
    conn = http.client.HTTPConnection(PS4_HOST, RPI_PORT, timeout=timeout)
    try:
        headers = {}
        payload = None
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw[:500]
        return resp.status, data
    finally:
        conn.close()


@mcp.tool()
def ps4_rpi_status() -> dict:
    """Checks whether the Remote Package Installer app (port 12800) responds on the PS4.

    The app must be OPEN and in the foreground on the console (if the app is
    suspended the port stops responding).
    """
    result = {"host": PS4_HOST, "port": RPI_PORT, "port_open": _probe_port(RPI_PORT)}
    if not result["port_open"]:
        result["how_to_fix"] = (
            "Open the Remote Package Installer app on the PS4 (leave it in the foreground). "
            "If it is not installed, install the FLTZ00003 pkg (flatz) via the "
            "Package Installer do GoldHEN."
        )
        return result
    try:
        status, data = _rpi_request("GET", "/api/v2/system", timeout=5.0)
        result["app"] = data if status == 200 else None
        if status != 200:
            result["note"] = (
                "Port open with no v2 API response: it may be the original flatz RPI "
                "(legacy installation still works) or another service."
            )
    except (OSError, http.client.HTTPException) as e:
        result["app"] = None
        result["note"] = f"Port open but the app did not respond: {e}"
    return result


@mcp.tool()
def ps4_rpi_install(local_path: str, pc_ip: str = "") -> dict:
    """Installs a .pkg on the PS4 directly from the PC via Remote Package Installer.

    The PC serves the file via HTTP and the PS4 downloads and installs it by itself
    (does not use double space like the FTP method). Returns task_id and the
    title name as immediate feedback. Track progress with
    ps4_rpi_jobs. Requires the Remote Package Installer app open on the PS4.
    If pc_ip is omitted, the PC IP is detected automatically.
    """
    local_path = os.path.abspath(os.path.expanduser(local_path))
    if not os.path.isfile(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")
    name = os.path.basename(local_path)
    if not name.lower().endswith(".pkg"):
        raise ValueError("Only .pkg files can be installed.")

    detected_ip = pc_ip.strip() or _pc_lan_ip()
    url = f"http://{detected_ip}:{PC_HTTP_PORT}/{name}"

    _SERVED_FILES[name] = local_path
    _ensure_http_server()

    result = {
        "serving_url": url,
        "local_path": local_path,
        "size_bytes": os.path.getsize(local_path),
    }
    try:
        status, data = _rpi_request(
            "POST", "/api/install", {"type": "direct", "packages": [url]}
        )
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError(
            f"Remote Package Installer did not respond at {PS4_HOST}:{RPI_PORT} ({e}). "
            "Check with ps4_rpi_status whether the app is open in the foreground on the PS4."
        ) from e
    result["http_status"] = status
    result["response"] = data
    result["next_step"] = (
        "Use ps4_rpi_jobs to follow progress (RPI NextGen) and ps4_klog "
        "to see the console logs during installation."
    )
    if IN_WSL and not pc_ip.strip() and detected_ip.startswith("172."):
        result["wsl_warning"] = (
            f"The PC answers at IP {detected_ip} (typical of WSL2, behind the Windows NAT). "
            "The PS4 may not reach that IP. On Windows run as admin: "
            f"netsh interface portproxy add v4tov4 listenport={PC_HTTP_PORT} "
            f"listenaddress=0.0.0.0 connectport={PC_HTTP_PORT} connectaddress={detected_ip} "
            "and allow the port in the firewall; then pass pc_ip with the Windows IP "
            "(the Windows network-sharing adapter address, e.g. the PC's IP on the console network)."
        )
    return result


@mcp.tool()
def ps4_rpi_jobs() -> dict:
    """Queries install progress in the Remote Package Installer.

    Works with RPI NextGen (v2 API): returns jobs with speed, percent
    and ETA. The original flatz RPI has no progress API; follow along
    on the console screen or use ps4_klog.
    """
    try:
        status, data = _rpi_request("GET", "/api/v2/jobs", timeout=8.0)
    except (OSError, http.client.HTTPException) as e:
        raise RuntimeError(
            f"Remote Package Installer did not respond ({e}). The app must be "
            "aberto em primeiro plano no PS4."
        ) from e
    if status == 404:
        return {
            "note": "This RPI has no v2 API (it is the original flatz one). No progress endpoint: "
            "progress endpoint: follow along on the TV or use ps4_klog.",
            "http_status": status,
        }
    return {"http_status": status, "jobs": data}


# ---------------------------------------------------------------------------
# Tools: app deletion
# ---------------------------------------------------------------------------

@mcp.tool()
def ps4_delete_app(title_id: str, confirm: bool = False) -> dict:
    """Deletes an installed PS4 app/game (folders /user/app and /user/appmeta).

    Use ps4_list_apps to discover the title_id (e.g. CUSA12345). Operation
    destructive: requires confirm=True. Deletion happens via FTP; the tile may
    keep showing on the home screen until the PS4 rebuilds the
    database (Settings > System > Rebuild Database) or it may be removed
    automatically when the console starts.
    """
    tid = title_id.strip().upper()
    if not TITLE_ID_RE.match(tid):
        raise ValueError("invalid title_id. Expected format: 4 letters + 5 digits (ex.: CUSA12345).")
    if not confirm:
        raise ValueError("Destructive operation: call again with confirm=True.")

    result = _delete_app_via_ftp(tid)
    if "error" in result:
        return result
    result["note"] = "If the tile stays on the home screen, use Rebuild Database on the PS4."
    return result


# ---------------------------------------------------------------------------
# Tools: payloads (BinLoader 9090) and logs (Klog 3232)
# ---------------------------------------------------------------------------

_KLOG_LOCK = threading.Lock()


def _klog_capture_locked(seconds: float, max_bytes: int = 200_000) -> bytes:
    """Le o klog por alguns segundos. O chamador PRECISA segurar _KLOG_LOCK."""
    s = socket.create_connection((PS4_HOST, KLOG_PORT), timeout=5)
    buf = bytearray()
    deadline = time.monotonic() + seconds
    s.settimeout(0.5)
    try:
        while time.monotonic() < deadline and len(buf) < max_bytes:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            buf.extend(chunk)
    finally:
        try:
            s.close()
        except OSError:
            pass
    return bytes(buf)


def _klog_read(seconds: float, max_bytes: int = 200_000, wait: float | None = None,
               raise_on_busy: bool = False, raise_on_connect_error: bool = False) -> bytes:
    """Reads the klog with exclusive access (it accepts one client at a time)."""
    wait = KLOG_LOCK_TIMEOUT if wait is None else wait
    if not _KLOG_LOCK.acquire(timeout=max(wait, 0)):
        _log("KLOG", f"busy=true wait={wait:g}s capture=skipped")
        if raise_on_busy:
            raise KlogBusy(
                f"The Klog at {PS4_HOST}:{KLOG_PORT} is already being read by another operation "
                "(it accepts one client at a time). Try again in a moment."
            )
        return b""
    try:
        return _klog_capture_locked(seconds, max_bytes)
    except OSError as e:
        _log("KLOG", f"connect_error={_classify_net_error(e)}")
        if raise_on_connect_error:
            raise RuntimeError(
                f"Could not connect to the Klog at {PS4_HOST}:{KLOG_PORT} ({e}). "
                "Enable the Klog Server in the GoldHEN settings."
            ) from e
        return b""
    finally:
        _KLOG_LOCK.release()


def _klog_snapshot(seconds: float, max_bytes: int = 200_000) -> list:
    """Captures klog lines for a few seconds (quick feedback)."""
    data = _klog_read(seconds, max_bytes=max_bytes)
    return [l for l in data.decode("utf-8", "replace").splitlines() if l.strip()]


def _read_remote_text(path: str, max_bytes: int = 65_536) -> str:
    """Reads a text file from the console via FTP (last max_bytes only)."""
    ftp = connect_ftp()
    try:
        buf = BytesIO()
        ftp.retrbinary(f"RETR {path}", buf.write)
    finally:
        try:
            ftp.quit()
        except OSError:
            ftp.close()
    return buf.getvalue()[-max_bytes:].decode("utf-8", "replace")


def _last_launch_from_payload_log() -> dict | None:
    """Le o ultimo bloco de launch de /data/mcp_payload.log (rv/appId do payload).

    The payload writes this file on the console; it is the only direct proof of what the
    sceSystemServiceLaunchApp call returned (payload stdout does not go
    to the Klog). The log is append-only, so we slice the last block.
    """
    try:
        text = _read_remote_text("/data/mcp_payload.log")
    except all_errors as e:
        _log("LAUNCH", f"payload_log_read_error={_classify_net_error(e)}")
        return None
    idx = text.rfind("MCP: main() entered")
    block = text[idx:] if idx >= 0 else text
    launch_rv = None
    app_id = None
    user_id = None
    user_source = None
    for line in block.splitlines():
        s = line.strip()
        if (s.startswith("MCP: LaunchApp rv=")
                or s.startswith("MCP: LaunchApp(off) rv=")):
            # Forma offset (rodada 2c, via sceLncUtilLaunchApp) e a classica
            # (sceSystemServiceLaunchApp): full relevant_patterns, no false positive.
            launch_rv = s.split("=", 1)[1].strip()
        elif s.startswith("MCP: app launched, appId="):
            app_id = s.split("=", 1)[1].strip()
        elif s.startswith("MCP: LaunchApp user_id="):
            # "MCP: LaunchApp user_id=0x10000000 user_source=foreground"
            m = re.search(r"user_id=(0x[0-9A-Fa-f]+|-?\d+)", s)
            if m:
                user_id = m.group(1)
            m = re.search(r"user_source=([A-Za-z_]+)", s)
            if m:
                user_source = m.group(1)
    if launch_rv is None and app_id is None and user_id is None and user_source is None:
        return None
    tail = [l for l in block.splitlines() if l.strip()][-6:]
    return {
        "launch_rv": launch_rv,
        "app_id": app_id,
        "user_id": user_id,
        "user_source": user_source,
        "tail": tail,
    }


@contextlib.contextmanager
def _klog_guard(operation: str, wait: float | None = None):
    """Holds the Klog lock during an operation (e.g. launch capture)."""
    wait = KLOG_LOCK_TIMEOUT if wait is None else wait
    if not _KLOG_LOCK.acquire(timeout=max(wait, 0)):
        _log("KLOG", f"operation={operation} busy=true capture=skipped")
        yield False
        return
    try:
        yield True
    finally:
        _KLOG_LOCK.release()


@mcp.tool()
def ps4_install_pkg(local_path: str, reinstall: bool = False) -> dict:
    """Installs a .pkg on the PS4 100% remotely, WITHOUT needing an app open on the console.

    Uploads the pkg via FTP to /data/pkg on the console and runs a payload (BinLoader
    9090) that registers the installation in the system BGFT (same flow as
    ItemzFlow, via BGFT ByStorage - no HTTP). With reinstall=True, the
    payload uninstalls the old version via the official API
    (sceAppInstUtilAppUnInstall) before installing - ideal for the build/test cycle
    (the app must not be running). The response includes log lines
    captured from the console; the pkg stays in /data/pkg (delete it with ps4_delete_pkg).

    Reinstall semantics: reinstall=True on an app that is NOT installed yet is a
    clean install, no error — the MCP checks _app_installed(tid) and, if the
    app provably does not exist, builds the payload with reinstall=False
    (previously_installed=False, reinstall_effective=False). Se estiver
    installed, or if the check fails/is unknown (previously_installed=None),
    the payload runs with reinstall=True and the payload layer (AppExists on
    the console, source of truth) skips uninstalling a missing app.
    """
    local_path = os.path.abspath(os.path.expanduser(local_path))
    if not os.path.isfile(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")
    name = os.path.basename(local_path)
    if not name.lower().endswith(".pkg"):
        raise ValueError("Only .pkg files can be installed.")

    content_id, tid = _read_pkg_header_info(local_path)
    # Pre-queue guard: without a readable header TID the payload cannot be built
    # (build/upload). Fail right here, before the queue and any sending.
    if not isinstance(tid, str) or not TITLE_ID_RE.match(tid):
        raise ValueError(
            "Could not read the pkg title_id (invalid header); "
            "nothing was sent/installed."
        )

    with _binloader_queue.operation("install", f"pkg={name} tid={tid}") as op:
        # Effective-reinstall decision BEFORE upload and build: it only becomes
        # False when provably not installed; True if installed or
        # unknown (the payload layer protects when unknown).
        # Without a reinstall request, FTP is not checked (current behavior).
        previously_installed = None
        effective_reinstall = False
        if reinstall:
            previously_installed = _app_installed(tid)
            effective_reinstall = previously_installed is not False
        op.log(
            "OPERATION",
            f"reinstall_requested={bool(reinstall)} "
            f"previously_installed={previously_installed} "
            f"reinstall_effective={effective_reinstall}",
        )
        remote_path = _upload_to_pkg_dir(local_path, name)
        op.log("OPERATION", f"upload=done remote={remote_path} bytes={os.path.getsize(local_path)}")
        # BGFT (ShellCore) sees the disk under the /user/data/... namespace — /data/... does not
        # exist there and the task fails with "could not download" (0x80990004)
        payload_path = "/user/data" + remote_path[len("/data"):] if remote_path.startswith("/data/") else remote_path
        payload_data = _build_payload("install", tid, payload_path, reinstall=effective_reinstall)
        op.log("OPERATION", f"payload=ready bytes={len(payload_data)}")
        attempts = _send_binloader(payload_data, op)
        # sendall confirmed transmission, NOT installation: BGFT runs afterwards.
        op.status = "accepted"
        op.log("OPERATION", f"status=accepted transmission=sent attempts={attempts}")
        time.sleep(6)
        console_log = _klog_snapshot(6)
        relevant_lines = [l for l in console_log if any(
            k in l for k in ("payloader", "BGFT", "PLAYGO", "AppInstall", "nstall")
        )]
        return {
            "content_id": content_id,
            "title_id": tid,
            "previously_installed": previously_installed,
            "reinstall_requested": bool(reinstall),
            "reinstall_effective": effective_reinstall,
            "remote_pkg_path": remote_path,
            "payload_bytes": len(payload_data),
            "operation_id": op.id,
            "operation_status": "accepted",
            "transmission": "sent",
            "attempts": attempts,
            "queue_wait_seconds": round(op.started_at - op.queued_at, 2),
            "console_log": relevant_lines[-15:],
            "note": (
                "Payload transmitted and accepted (not the same as installation finished: "
                "o BGFT copia o pkg em segundo plano). Se console_log mostrar "
                "'start task rv=0x00000000' and 'task id=' the installation was accepted and runs "
                "on the console (TV notification). Copying a large pkg takes a few "
                "minutes; confirm with ps4_list_apps and delete the .pkg from /data/pkg afterwards "
                "(ps4_delete_pkg)."
            ),
        }


@mcp.tool()
def ps4_launch_app(title_id: str, watch_seconds: float = 15.0) -> dict:
    """Launches an app/game on the PS4 remotely and captures the console log (debug view).

    Sends a payload to the BinLoader (9090) that calls sceSystemServiceLaunchApp (the
    same path as the ShellUI; proven: returns appId 0x6XXXXXXX). After
    triggering the launch, captures the klog for watch_seconds and returns the lines
    de launch/spawn/exec + stdout do app (enable TTY Redirect in GoldHEN > Klog
    Settings to see the app printf). The app must be installed
    (ps4_install_pkg).

    The payload user_id resolves the currently LOGGED-IN user in a chain
    (foreground -> login list -> initial user -> fallback
    0x10000000), logged with provenance in /data/mcp_payload.log; the response
    exposes payload_user_id/payload_user_source (from payload_log) next to the
    legacy launch_rv/app_id/tail keys.
    """
    tid = title_id.strip().upper()
    if not TITLE_ID_RE.match(tid):
        raise ValueError("invalid title_id. Expected format: 4 letters + 5 digits (ex.: BREW00083).")
    watch_seconds = min(max(watch_seconds, 3.0), 60.0)

    with _binloader_queue.operation("launch", f"tid={tid}") as op:
        # Round 2c: LncUtil offsets derived from the console ELF (FTP);
        # any failure here NEVER breaks the launch (the payload runs with
        # sentinela -1 e usa o caminho SystemService por nome).
        try:
            lnc_offsets = _lncutil_rel_offsets()
        except Exception:
            lnc_offsets = None
        op.log("OPERATION", f"lnc_offsets={lnc_offsets if lnc_offsets else 'unavailable (fallback SystemService)'}")
        # compile first; klog capture starts BEFORE sending, so the launch is not lost
        payload_data = _build_payload("launch", tid, lnc_offsets=lnc_offsets)
        captured = bytearray()
        watcher = None
        with _klog_guard(f"launch:{op.id}") as klog_ok:
            if klog_ok:
                def _capture():
                    try:
                        captured.extend(_klog_capture_locked(watch_seconds + 8))
                    except OSError as e:
                        op.log("KLOG", f"capture_error={_classify_net_error(e)}")

                watcher = threading.Thread(target=_capture, daemon=True)
                watcher.start()
                time.sleep(0.5)
            try:
                attempts = _send_binloader(payload_data, op)
                op.status = "accepted"
                op.log("OPERATION", f"status=accepted transmission=sent attempts={attempts}")
            finally:
                # the Klog lock can only be released after capture finishes
                if watcher is not None:
                    watcher.join()

        text = captured.decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if l.strip()]
        relevant_patterns = ("LncService", "Syscore App", "AppMgr", "payloader", "EXEC", "launchApp",
                   "spawnApp", "AppFocus", "eboot", "BGFT", "PLAYGO", "Error", "ERROR", "error")
        relevant_lines = [l for l in lines if any(p in l for p in relevant_patterns)]
        app_started = any(
            ("GameStartBoot" in l) or ("spawnApp" in l) or ("EXEC /app0/eboot.bin" in l)
            for l in lines
        )
        # Direct payload proof (rv/appId + resolved user) + console health.
        payload_log = _last_launch_from_payload_log()
        _plog = payload_log if isinstance(payload_log, dict) else {}
        payload_user_id = _plog.get("user_id")
        payload_user_source = _plog.get("user_source")
        console_responsive = _probe_port(PS4_FTP_PORT, timeout=3.0)
        if not console_responsive:
            warning = (
                "The console did NOT answer FTP right after launch: it may have frozen "
                "(black screen). Hold POWER ~7s to turn it off. After reboot, avoid the "
                "first launch right after installing a pkg (let BGFT finish "
                "and, preferably, reboot the console before the first launch)."
            )
        elif not app_started:
            warning = (
                "The payload was accepted, but the klog showed no GameStartBoot/spawnApp: "
                "the app may not have opened. Check the TV and use ps4_klog to investigate."
            )
        else:
            warning = (
                "Experimental apps can freeze the console UI (black screen with no "
                "PS button response). If that happens: ps4_kill_app (if the console "
                "still answers on the network) or hold POWER ~7s to turn it off."
            )
        note = (
            "If console_log shows 'spawnApp' and 'EXEC /app0/eboot.bin', the app opened. "
            "The app's own lines (printf) appear in the log with TTY Redirect active "
            "(GoldHEN > Klog Settings). Use ps4_klog at any time. "
            "payload_log carries the payload's real return (LaunchApp rv/appId) read from "
            "/data/mcp_payload.log. First launch after installing may fail due to "
            "direct memory still held by BGFT: if app_started=false or "
            "console_responsive=false, reboot the console and try again."
            + ("" if klog_ok else " WARNING: the Klog was busy; the launch "
               "was sent, but no log was captured.")
        )
        if payload_user_id is not None or payload_user_source is not None:
            note += (
                f" Payload user: user_id={payload_user_id} "
                f"user_source={payload_user_source}."
            )
        return {
            "title_id": tid,
            "payload_bytes": len(payload_data),
            "operation_id": op.id,
            "operation_status": "accepted",
            "transmission": "sent",
            "attempts": attempts,
            "queue_wait_seconds": round(op.started_at - op.queued_at, 2),
            "klog_capture": bool(klog_ok),
            "app_started": app_started,
            "console_responsive": console_responsive,
            "payload_log": payload_log,
            "payload_user_id": payload_user_id,
            "payload_user_source": payload_user_source,
            "console_log": relevant_lines[-40:],
            "total_captured_lines": len(lines),
            "warning": warning,
            "note": note,
        }


@mcp.tool()
def ps4_uninstall_app(title_id: str) -> dict:
    """Uninstalls a PS4 app/game the clean way (official system API).

    Sends a payload to the BinLoader (9090) that calls sceAppInstUtilAppUnInstall:
    removes files AND the system database record (no orphan tile,
    unlike FTP deletion). No app needs to be open on the console.
    The app must not be running. title_id: e.g. BREW00083 or CUSA12345.

    If the app is provably NOT installed (_app_installed via FTP),
    returns installed=False WITHOUT sending a payload (nothing to uninstall; on
    the console the payload also treats a missing app as a no-op). If the
    check is inconclusive (None), the normal send flow continues.
    """
    tid = title_id.strip().upper()
    if not TITLE_ID_RE.match(tid):
        raise ValueError("invalid title_id. Expected format: 4 letters + 5 digits (ex.: CUSA12345).")

    if _app_installed(tid) is False:
        return {
            "title_id": tid,
            "installed": False,
            "note": "app not installed; nothing to uninstall (no payload sent)",
        }

    with _binloader_queue.operation("uninstall", f"tid={tid}") as op:
        payload_data = _build_payload("uninstall", tid)
        attempts = _send_binloader(payload_data, op)
        op.status = "accepted"
        op.log("OPERATION", f"status=accepted transmission=sent attempts={attempts}")
        time.sleep(5)
        console_log = _klog_snapshot(6)
        relevant_lines = [l for l in console_log if any(
            k in l for k in ("payloader", "AppInstall", "uninstall", "Uninstall")
        )]
        return {
            "title_id": tid,
            "payload_bytes": len(payload_data),
            "operation_id": op.id,
            "operation_status": "accepted",
            "transmission": "sent",
            "attempts": attempts,
            "queue_wait_seconds": round(op.started_at - op.queued_at, 2),
            "console_log": relevant_lines[-12:],
            "note": (
                "Payload transmitted and accepted (the uninstall runs on the console; "
                "TV notification). Confirm with ps4_list_apps or by looking at the home "
                "screen before reinstalling."
            ),
        }


@mcp.tool()
def ps4_kill_app() -> dict:
    """Terminates the running app/game on the PS4 (for freezes).

    Sends a payload to the BinLoader that calls sceSystemServiceKillApp on the
    running big app. Use when the app freezes and PS does not return to the menu
    (avoids force power-off). Requires an active BinLoader.
    """
    with _binloader_queue.operation("kill", "") as op:
        payload_data = _build_payload("kill", "")
        attempts = _send_binloader(payload_data, op)
        op.status = "accepted"
        op.log("OPERATION", f"status=accepted transmission=sent attempts={attempts}")
        time.sleep(5)
        console_log = _klog_snapshot(5)
        relevant_lines = [l for l in console_log if any(
            k in l for k in ("payloader", "Kill", "kill", "app_id", "Error", "ERROR")
        )]
        return {
            "payload_bytes": len(payload_data),
            "operation_id": op.id,
            "operation_status": "accepted",
            "transmission": "sent",
            "attempts": attempts,
            "queue_wait_seconds": round(op.started_at - op.queued_at, 2),
            "console_log": relevant_lines[-12:],
            "note": (
                "Payload transmitted and accepted. If console_log shows 'KillApp rv=0x00000000' "
                "the app was terminated and the menu returns. If the console no longer answers even by "
                "rede, restaure segurando o POWER ~7s (2 bipes)."
            ),
        }


@mcp.tool()
def ps4_send_payload(local_path: str) -> dict:
    """Sends a payload (.bin/.elf) to the GoldHEN BinLoader (port 9090).

    Ative o BinLoader em GoldHEN > Server Settings. O payload executa no
    console (e.g. homebrew ELF tools). The BinLoader returns no
    response: use ps4_klog to see the result. Caution: a wrong payload can
    freeze the console.
    """
    local_path = os.path.abspath(os.path.expanduser(local_path))
    if not os.path.isfile(local_path):
        raise FileNotFoundError(f"Local file not found: {local_path}")
    with open(local_path, "rb") as f:
        data = f.read()
    with _binloader_queue.operation("send_payload", f"file={os.path.basename(local_path)}") as op:
        attempts = _send_binloader(data, op)
        op.status = "accepted"
        op.log("OPERATION", f"status=accepted transmission=sent attempts={attempts}")
        return {
            "sent": True,
            "payload": local_path,
            "bytes": len(data),
            "operation_id": op.id,
            "operation_status": "accepted",
            "transmission": "sent",
            "attempts": attempts,
            "queue_wait_seconds": round(op.started_at - op.queued_at, 2),
            "note": (
                "Transmission confirmed by the socket, but the BinLoader returns no "
                "execution result: 'sent' does not mean 'executed'. Check "
                "the console and use ps4_klog (or /data/mcp_payload.log) to see the logs."
            ),
        }


@mcp.tool()
def ps4_klog(duration: float = 4.0, max_lines: int = 200) -> dict:
    """Captures the PS4 real-time log (Klog, port 3232) and returns the lines.

    It is a live stream, not history: connect and capture while things
    happen. Typical flow: start the game/app on the PS4 and then call this
    tool to see startup messages, errors and title crashes.
    To also see homebrew stdout, enable TTY Redirect in
    GoldHEN > Klog Settings on the console.
    """
    duration = min(max(duration, 1.0), 30.0)
    max_lines = min(max(max_lines, 10), 2000)
    buffer = _klog_read(
        duration,
        wait=KLOG_LOCK_TIMEOUT,
        raise_on_busy=True,
        raise_on_connect_error=True,
    )

    text = buffer.decode("utf-8", "replace")
    lines = [l for l in text.splitlines() if l.strip()]
    result = {
        "captured_bytes": len(buffer),
        "duration_seconds": duration,
        "lines": lines[-max_lines:],
    }
    if not lines:
        result["note"] = (
            "No data captured in this interval. The Klog only shows what happens "
            "while capture runs: do something on the PS4 (open the game) and call again, "
            "or check whether the Klog Server is enabled in GoldHEN."
        )
    return result


if __name__ == "__main__":
    mcp.run()
