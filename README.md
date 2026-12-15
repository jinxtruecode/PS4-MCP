# PS4 GoldHEN Controller MCP

MCP server to control a PS4 running GoldHEN over the network, directly from
OpenCode (or any MCP client): install/remove/launch apps and games remotely,
stream console logs for debugging, and do it all without touching the console.

A single global FIFO queue serializes every BinLoader (port 9090) operation,
retries only happen for failures *before* sending (never duplicate a payload),
`ps4_status` never probes port 9090 with an empty connection, and the Klog has
its own exclusive lock. The launch payload resolves the logged-in user in a
chain (foreground → login list → initial → fallback, always logged with
provenance) and, since the LncUtil names do not resolve via dlsym on current
firmware, the server derives LncUtil offsets at runtime from the console's own
module ELF (downloaded via FTP) — nothing is hard-coded per firmware.

> ⚠️ Heads up: this project was vibe-coded — expect rough edges, experimental hacks, and plenty of trial and error along the way.

## Requirements

- A PS4 with GoldHEN running and, in **GoldHEN > Server Settings**:
  - **FTP Server** enabled (port 2121) — navigation, PKG upload, deletion
  - **BinLoader** enabled (port 9090) — sending payloads (.elf)
  - **Klog Server** enabled (port 3232, optional but recommended)
- A Linux host (WSL works) with `gcc`/`as`/`ld`/`bash` to compile payloads
- Python 3.11+
- The Remote Package Installer app open on the console only if you use the
  `ps4_rpi_*` alternative tools

## Quick start

```bash
git clone https://github.com/jinxtruecode/PS4-MCP.git
cd ps4-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export PS4_HOST=192.168.1.50   # your console IP on your network
```

Configure the MCP server in OpenCode (`~/.config/opencode/opencode.json`) with
*your* machine paths:

```json
{
  "mcp": {
    "ps4": {
      "type": "local",
      "command": ["/path/to/ps4-mcp/.venv/bin/python", "/path/to/ps4-mcp/server.py"]
    }
  }
}
```

On Windows that would typically be `C:\path\to\ps4-mcp\.venv\...` — the server
itself resolves its payload directory from `server.py`'s location, so it works
from any cwd. Then start a new OpenCode session and call `ps4_status` first.

## Configuration (environment variables)

| Variable | Default | Description |
|---|---|---|
| `PS4_HOST` | `192.168.1.50` | Console IP (placeholder default — set yours) |
| `PS4_FTP_PORT` | `2121` | GoldHEN FTP |
| `PS4_BINLOADER_PORT` | `9090` | GoldHEN BinLoader |
| `PS4_KLOG_PORT` | `3232` | GoldHEN Klog |
| `PS4_RPI_PORT` | `12801` | Remote Package Installer app |
| `PC_HTTP_PORT` | `9898` | Local HTTP port used to serve PKGs to the RPI app |
| `PS4_BINLOADER_ATTEMPTS` | `4` | Total BinLoader connection attempts (1st + retries) |
| `PS4_BINLOADER_BACKOFF` | `2,5,10,20` | Wait (s) before each retry |
| `PS4_BINLOADER_CONNECT_TIMEOUT` | `8` | Connect timeout (s) |
| `PS4_BINLOADER_SEND_TIMEOUT` | `20` | Send timeout (s) |
| `PS4_BINLOADER_MIN_INTERVAL` | `2.0` | Minimum seconds between BinLoader sends (protects the GoldHEN listener) |
| `PS4_BINLOADER_DRAIN_TIMEOUT` | `3.0` | Seconds to drain the BinLoader response after the graceful shutdown |
| `PS4_BINLOADER_MAX_CONSECUTIVE_FAILURES` | `4` | Consecutive connect failures before sends are blocked outright (toggle BinLoader in GoldHEN settings) |
| `PS4_QUEUE_MAX_WAIT` | `900` | Max time an operation waits in the queue (anti-deadlock) |
| `PS4_KLOG_LOCK_TIMEOUT` | `30` | Max wait for the Klog lock (s) |
| `PS4MCP_PKG_DIR` | — | Default test-pkg directory for `dev/real_validation.py` / `run_all_tests.py` |
| `PS4MCP_PKG` | — | Default test-pkg file (used when no dir match) |

## Tools (16)

| Tool | Purpose |
|---|---|
| `ps4_status` | State of FTP/BinLoader/Klog/RPI **and the queue**. BinLoader state is passive (never opens a test connection on 9090). Call first. |
| `ps4_list_directory(path)` | Lists console directories via FTP (read-only). |
| `ps4_list_apps()` | Installed apps/games with names. |
| `ps4_list_pkgs()` | `.pkg` files pending in `/data/pkg` (with size). |
| `ps4_upload_pkg(local_path)` | Uploads a `.pkg` from the PC to `/data/pkg` via FTP (manual mode). |
| `ps4_install_pkg(local_path, reinstall)` | **100% remote installation**: FTP upload + BinLoader payload (BGFT ByStorage). With `reinstall=True` the old version is uninstalled via the official API first; if the app is not installed yet it becomes a clean install (see semantics below). |
| `ps4_launch_app(title_id, watch_seconds)` | **Launches an app remotely** (LncUtil path by derived offset, SystemService fallback; payload resolves the logged-in user and exposes `payload_user_id`/`payload_user_source`) and captures the klog during startup. |
| `ps4_uninstall_app(title_id)` | **Clean uninstall** (official API: database + files, no orphan tile). A provably missing app returns `installed=False` without sending a payload. |
| `ps4_kill_app()` | Terminates the running app/game (for freezes). |
| `ps4_delete_app(title_id, confirm)` | FTP deletion of `/user/app/<tid>` + `/user/appmeta/<tid>` (leaves an orphan record — prefer `ps4_uninstall_app`). Requires `confirm=True`. |
| `ps4_delete_pkg(name, confirm)` | Deletes a `.pkg` from `/data/pkg` to free space after installing. Requires `confirm=True`. |
| `ps4_rpi_status` / `ps4_rpi_install` / `ps4_rpi_jobs` | Alternative via the Remote Package Installer app (must be open in the foreground). Does not use the queue. |
| `ps4_klog(duration, max_lines)` | Captures the live console log (stream, no history). Uses the Klog lock. |
| `ps4_send_payload(local_path)` | Sends a generic `.elf` payload to the BinLoader. `sent` ≠ `executed`. |

## How it works

```
OpenCode session
      │
      ▼
server.py (FastMCP, stdio) ──FTP──► /data/pkg/<pkg> on the console
      │                              │
      └──BinLoader 9090──► payload.elf (compiled per mode, cached)
                                   ├─ install:    BGFT ByStorageEx (+ optional uninstall first)
                                   ├─ uninstall:  sceAppInstUtilAppUnInstall
                                   ├─ launch:     LncUtil path (offset) / SystemService fallback
                                   ├─ kill / progress / probe
                                   └─ logs to /data/mcp_payload.log on the console (read back via FTP)
```

- **Global FIFO queue** (`threading.Condition`): every 9090 operation waits its
  turn; the hold covers the whole cycle (upload/prep/send/initial follow-up),
  and the lock is released in `finally`, including on exceptions. Each
  operation gets a unique id and structured `[QUEUE]`/`[BINLOADER]`/`[OPERATION]`
  logs on stderr (stdout is the MCP protocol).
- **Retry only before sending**: connection refused/timeout ⇒ safe to retry
  with progressive backoff. Failure during/after `sendall` ⇒ result `unknown`,
  never resent automatically — check the console (`ps4_list_apps`, screen,
  `/data/mcp_payload.log`) before deciding. `transmission=sent` +
  `operation_status=accepted` means *accepted to run*, not "installed/opened".
- **Passive BinLoader status**: `ps4_status` reports `available`/`unavailable`/
  `not_checked` from the last *real* operation, plus queue state. Probing 9090
  with an empty connection used to kill the GoldHEN listener.
- **Klog lock**: the Klog accepts one client at a time; `ps4_klog` and the
  launch capture serialize through a dedicated lock (busy captures fail with a
  clear message or proceed without logging for internal feedback captures).
- **Payload log**: the payload writes `/data/mcp_payload.log` on the console;
  the launch response exposes `payload_log` (rv/appId/user) parsed from its
  last block — direct proof the payload ran.
- Operation states: `queued → running → accepted` (sent + initial follow-up),
  `unknown` (failed mid-send), `failed` (failed before sending), plus
  `transmission`: `sending → sent | unknown | not_sent`.

## Install / reinstall semantics (two layers)

`reinstall=True` on an app that is **not yet installed is a clean install, not
an error** — in two layers:

1. **Python**: the MCP checks `_app_installed(tid)` via FTP (`/user/app`
   listing). Provably absent ⇒ payload built with `reinstall=False`
   (`previously_installed=false`, `reinstall_effective=false`). Installed or
   unknown ⇒ payload runs with `reinstall=True`.
2. **Payload** (console, source of truth): `sceAppInstUtilAppExists` is checked
   before uninstalling; a missing app logs `reinstall skipped` and goes straight
   to BGFT registration. The uninstall-only payload treats a missing app as a
   logged no-op. Same for `ps4_uninstall_app` of a missing app: `installed=False`,
   no payload sent from Python.

The BGFT (ShellCore) sees the disk under `/user/data/...` — the MCP translates
`/data/pkg/...` before embedding it in the payload, or the task fails with
`0x80990004`. **First launch right after installing**: wait for the BGFT copy
to finish and preferably reboot the console first; the app can fail to boot
(black screen) while BGFT still holds direct memory/cores.

## Launch & the logged-in user

The payload resolves the launch `user_id` in a chain, logging each step to
`/data/mcp_payload.log` with provenance (`user_source`): `GetForegroundUser` →
first valid of `GetLoginUserIdList` → `GetInitialUser` → fallback
`0x10000000` (never silent). `Terminate` only runs if `Initialize` returned 0.

**Getting the pad to work (hard-won):** launching via
`sceSystemServiceLaunchApp` *alone* (even with the correct foreground user and
`check_flag=0`) opens the game **without pad input** — the input goes to the
ShellUI because the app never went through the LncUtil lifecycle. The working
etaHEN/ItemzFlow order is `sceLncUtilInitialize` → `sceLncUtilLaunchApp` →
`sceLncUtilSetAppFocus(appId, 0)`. Those names do not resolve via dlsym on
current firmware (they live in the secondary `libSceLncUtil` library inside
`libSceSystemService.sprx`), so:

- The **server derives the offsets at runtime**: `_lncutil_rel_offsets()` FTP-
  downloads the module ELF from the console, parses its SCE symbol table by
  NID, and returns each target's `st_value` relative to
  `sceSystemServiceLaunchApp`. Nothing is hard-coded per firmware; any parse
  failure degrades to the by-name/SystemService path.
- The payload validates each candidate (same loaded segment as the control
  symbol, plausible prologue bytes) and only then calls it, logging
  `LncUtilInitialize(off) rv=`, `using sceLncUtilLaunchApp (offset)`,
  `LaunchApp(off) rv=`, `LncUtilSetAppFocus(off) rv=`.
- If any step is unavailable or fails, it falls back to
  `sceLncUtilLaunchApp` by name (if it ever resolves) or
  `sceSystemServiceLaunchApp`, without double-initializing.
- `check_flag=0` (`Flag_None`): with `2` (SkipSystemUpdateCheck) the app may
  come up in background without focus — the original dead-pad symptom.

For debugging, enable **TTY Redirect** (GoldHEN > Klog Settings) to see the
app's own printf output in `ps4_klog`.

## Testing

Single entry point (offline by default; real phases are opt-in):

```bash
.venv/bin/python dev/run_all_tests.py                 # preflight + unit tests + payload build (no network)
.venv/bin/python dev/run_all_tests.py --fast --json /tmp/report.json
.venv/bin/python dev/run_all_tests.py --real          # + safe real phases (read-only/probe/klog)
.venv/bin/python dev/run_all_tests.py --real --install --reinstall-again --launch --kill --uninstall --cleanup --retry-test --yes --retry-fast --wait-timeout 600
```

- **Offline phases** never touch the console network: preflight (import-only,
  no port probing; 16 tools + signatures; `py_compile`; toolchain), the three
  mocked unit suites, and a fresh build of all 7 payload variants with ELF
  magic/size and marker-matrix checks. `--fast` skips the suites and the batch
  build (preflight always runs).
- **Real phases** run in a fixed order (preflight → probe user → klog → retry
  → install → reinstall-again → launch → kill → uninstall → cleanup).
  `--real` is read-only/probe/klog only; destructive phases
  (install/reinstall/launch/kill/uninstall/cleanup) require the single
  confirmation `--yes` — without it they are SKIP with instructions, never
  executed. `--retry-test` (closed port 9099) needs no `--yes`. Exit code is
  non-zero only if an *executed* phase FAILs. Default test pkg resolution:
  `$PS4MCP_PKG_DIR` → `$PS4MCP_PKG` → `<repo>/pkgs/*.pkg` →
  `<repo>/output/*.pkg` (or pass `--pkg PATH`).
- Unit suites can also run directly:
  `.venv/bin/python dev/test_queue_retry.py`,
  `dev/test_install_launch_user.py`, `dev/test_edge_cases.py`.

## Troubleshooting

- **BinLoader down** (`Connection refused` on 9090): GoldHEN > Server Settings
  > uncheck and re-check the BinLoader Server (or reboot). Never probe 9090
  with an empty connection — old `ps4_status` versions did and killed it.
- **Rest mode**: FTP and the GoldHEN servers die in rest mode; wake the console
  and reload GoldHEN after boot if needed.
- **Black screen after launch**: hold POWER ~7s to shut down. After reboot,
  avoid the first launch right after installing (let BGFT finish; preferably
  reboot first).
- **Game opens but pad is dead**: you are likely on the SystemService-only
  path — check the payload log for `using sceLncUtilLaunchApp (offset)` and
  `LncUtilSetAppFocus(off) rv=0x00000000`. Enable TTY Redirect for app logs.
- **Kill returns non-zero rv**: known limitation (`0x80940004` in the injected
  context); transmission + a responsive console still count.
- **Don't delete `/user/app` via FTP** without uninstalling first: orphan
  database records (ghost tiles) make BGFT refuse reinstalls.
- **fPKGs from OpenOrbis** use magic `\x7fCNT` — that is normal; GoldHEN and
  the RPI parser expect exactly that.
- **One agent per console**: the queue serializes only within this server
  process; two processes sending payloads concurrently can still kill the
  listener.

## Project layout

```
server.py                  MCP server (16 tools, queue/retry, payload cache)
payload/
  dpi_install.c            BinLoader payload (install/uninstall/launch/kill/progress/probe)
  build.sh                 builds one mode via env/args defines
  lib/, freebsd-headers/, ps4-libjbc/   vendored support code (crt, syscall stubs, headers)
dev/
  run_all_tests.py         single test runner (offline + opt-in real phases)
  real_validation.py       real-hardware validation script (reused by the runner)
  test_queue_retry.py      queue/retry/Klog-lock unit tests (mocked sockets)
  test_install_launch_user.py  reinstall/launch-user unit tests (mocked)
  test_edge_cases.py       edge-case unit tests (mocked, no network)
  ps4_launch_app_dev.py    legacy standalone launch-tool draft (reference only)
ps4test.py / ps4ftp.py     small dev helpers (payload send / FTP with retry)
ftp_size_check.py / read_goldhen_logs.py / analyze_psr.py   one-off diagnostics
```

## Contact

Dev Discord: jinxtruecode_91893

## License

GPL-3.0 — see `LICENSE`. The payload (`payload/dpi_install.c`) is based on the
Direct Package Installer by marcussacana (GPL-3.0) and on ItemzFlow /
LightningMods flows (GPL-3.0). `payload/ps4-libjbc/` is vendored from
[sleirsgoevy/ps4-libjbc](https://github.com/sleirsgoevy/ps4-libjbc) (upstream
ships no license file). Requires GoldHEN on the console.
