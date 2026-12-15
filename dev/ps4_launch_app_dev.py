"""
v1.2 (IN DEVELOPMENT) - ps4_launch_app: remote app launching + debug view.

Status: the payload compiles and GoldHEN accepts it ("launched successfully"), but:
  - The original dlopen of libSceLncUtil.sprx failed (the right module is
    libSceSystemService.sprx, where the sceLncUtil* functions live) - FIXED in the payload.
  - The app's prior installation must be complete before launch.
  - Pending: validate the full cycle (install -> launch -> capture stdout
    of the app via klog TTY Redirect).

To test: copy the ps4_launch_app tool below into server.py (v1.2)
or run this module from a test script with a direct import.

Signatures used (confirmed in the Itemzflow / PS4-daemon-writeup projects):
    int sceLncUtilInitialize(void);
    unsigned int sceLncUtilLaunchApp(const char* titleId, const char** argv,
                                     struct lnc_app_param* param);
    int sceLncUtilIsAppLaunched(const char* titleId, int* launched);

struct lnc_app_param {           /* LncAppParam from LightningMods */
    unsigned int sz;
    unsigned int user_id;
    unsigned int app_opt;
    unsigned long crash_report;
    unsigned int check_flag;
};
"""

import threading
import time

import server

from fastmcp import FastMCP


def registrar(mcp: FastMCP):
    @mcp.tool()
    def ps4_launch_app(title_id: str, watch_seconds: float = 15.0) -> dict:
        """Launches an app/game on the PS4 remotely and captures the console log (debug view).

        Sends a payload to the BinLoader (9090) that calls sceLncUtilLaunchApp (the same
        ShellUI path). After triggering the launch, captures the klog for
        watch_seconds and returns the app launch/spawn/exec lines + stdout of the
        app's own lines (with TTY Redirect active in GoldHEN) - useful to watch the app
        start and debug failures. The app must be installed (ps4_install_pkg).
        """
        tid = title_id.strip().upper()
        if not server.TITLE_ID_RE.match(tid):
            raise ValueError("invalid title_id. Expected format: 4 letters + 5 digits.")
        watch_seconds = min(max(watch_seconds, 3.0), 60.0)

        captured = bytearray()
        klog_done = threading.Event()

        def _capture():
            import socket
            try:
                s = socket.create_connection((server.PS4_HOST, server.KLOG_PORT), timeout=5)
            except OSError:
                klog_done.set()
                return
            s.settimeout(0.5)
            deadline = time.monotonic() + watch_seconds + 8
            while time.monotonic() < deadline:
                try:
                    chunk = s.recv(65536)
                    if not chunk:
                        break
                    captured.extend(chunk)
                except socket.timeout:
                    continue
                except OSError:
                    break
            s.close()
            klog_done.set()

        watcher = threading.Thread(target=_capture, daemon=True)
        watcher.start()
        time.sleep(0.5)

        payload_data = server._build_payload("launch", tid)
        server._send_binloader(payload_data)

        watcher.join()
        text = captured.decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if l.strip()]
        patterns = ("LncService", "Syscore App", "AppMgr", "payloader", "EXEC", "launchApp",
                   "spawnApp", "AppFocus", "eboot", "BGFT", "PLAYGO", "Error", "ERROR", "error")
        relevant_lines = [l for l in lines if any(p in l for p in patterns)]
        return {
            "title_id": tid,
            "payload_bytes": len(payload_data),
            "console_log": relevant_lines[-40:],
            "total_captured_lines": len(lines),
            "note": (
                "If console_log shows 'spawnApp' and 'EXEC /app0/eboot.bin', the app opened. "
                "The app's own lines (printf with TTY Redirect) appear in the log. "
                "Use ps4_klog at any time to capture more."
            ),
        }
