#!/usr/bin/env python3
"""Offline edge-case tests for server.py (no PS4, everything mocked).

Rode com:  .venv/bin/python dev/test_edge_cases.py

Formaliza em unittest (mesmo estilo de test_queue_retry.py /
test_install_launch_user.py) os sondadores qa-reports/qa_extra.py,
qa_extra2.py and qa_extra3.py — adapted to the CURRENT behavior of
server.py (qa_extra2 reflects the pre-QA-02-fix state: today
ps4_install_pkg tem a guarda pre-fila de title_id) — e acrescenta casos
deterministic offline cases derived from reading the code:

  - _app_installed: invalid types (None, "", whitespace, int, bytes),
    lowercase normalization, quit() raising does not break, entries of
    nlst() already with full paths (ps4_list_apps/_app_installed parser);
  - _last_launch_from_payload_log: empty, no marker, main only (legacy rv/
    appId only; user-only in each source foreground/login_list/initial/
    fallback), complete, TWO blocks (old-block user does not leak),
    exception from _read_remote_text -> None;
  - TID guard: ps4_install_pkg with header (None,None)/("CID","")/
    ("CID","tid-malformado")/("CID",123) -> pre-queue ValueError, empty
    queue and zero upload/build/send; ps4_launch_app/ps4_uninstall_app with
    invalid title_id -> ValueError before any sending;
  - _read_pkg_header_info with a synthetic pkg (magic \x7fCNT/\x7fPKG,
    content_id at 0x40): valid extracts content_id+tid; content_id without
    TID pattern and magic-only file -> tid None; missing magic/
    2-byte file -> ValueError (real function behavior, which
    ps4_install_pkg propagates as an invalid-input error);
  - Pure pre-network validations of the other tools: missing file /
    non-.pkg in install/upload/rpi_install/send_payload, confirm=False
    on delete_pkg/delete_app, _safe_path/_guard_delete with traversal
    and outside allowed roots, ps4_klog clamping (duration/max_lines);
  - New pure logic from run_all_tests (post-QA F-01..F-05): FRESH
    probe evidence (before/after snapshot + probe-only marker),
    launch appId freshness, failed real_validation import =
    FAIL (not SKIP/PASS), kill gate (requires launch PASS/WARN) and
    queue-id snapshot for the uninstall "no payload" assert.

No real console connection is made: all FTP/
BinLoader/Klog accesses are replaced by counting fakes.
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

sys.path.insert(0, str(ROOT / "dev"))
import run_all_tests as rat  # noqa: E402


class FakeFTP:
    """Minimal fake FTP for _app_installed: cwd() + nlst() + quit()."""

    def __init__(self, names=(), fail_nlst=False, quit_raises=False):
        self.names = list(names)
        self.fail_nlst = fail_nlst
        self.quit_raises = quit_raises
        self.cwd_path = None
        self.quit_called = False

    def cwd(self, path):
        self.cwd_path = path

    def nlst(self):
        if self.fail_nlst:
            raise ConnectionResetError(104, "FTP reset (fake)")
        return list(self.names)

    def quit(self):
        self.quit_called = True
        if self.quit_raises:
            raise RuntimeError("quit boom (fake)")


class BaseCase(unittest.TestCase):
    ATTRS = (
        "_build_payload", "_send_binloader", "_upload_to_pkg_dir",
        "_app_installed", "_read_remote_text", "_read_pkg_header_info",
        "_klog_snapshot", "_klog_read", "_delete_app_via_ftp",
        "_ensure_http_server", "_pc_lan_ip", "connect_ftp",
    )

    def setUp(self):
        self._orig = {name: getattr(server, name) for name in self.ATTRS}
        server._binloader_queue.reset()
        self.calls = {
            "upload": 0, "build": 0, "send": 0, "installed": 0,
            "connect": 0, "header": 0, "http_server": 0, "pc_ip": 0,
            "delete_app_ftp": 0,
        }
        self._tmpdir = tempfile.mkdtemp(prefix="edge_cases_")
        # Real (synthetic) pkg only to pass isfile()/extension pre-header.
        self.pkg_path = os.path.join(self._tmpdir, "game.pkg")
        hdr = bytearray(256)
        hdr[0:4] = b"\x7fCNT"
        cid = b"UP0001-BREW00083_00-0000000000000000"
        hdr[0x40:0x40 + len(cid)] = cid
        with open(self.pkg_path, "wb") as f:
            f.write(bytes(hdr))

    def tearDown(self):
        for name, orig in self._orig.items():
            setattr(server, name, orig)
        server._binloader_queue.reset()
        for name in os.listdir(self._tmpdir):
            try:
                os.unlink(os.path.join(self._tmpdir, name))
            except OSError:
                pass
        try:
            os.rmdir(self._tmpdir)
        except OSError:
            pass

    # -- fakes contadores ----------------------------------------------------
    def _counting_network_fakes(self):
        """Installs counting fakes that prove nothing was sent."""
        server._upload_to_pkg_dir = lambda p, n: self.calls.__setitem__(
            "upload", self.calls["upload"] + 1) or f"/data/pkg/{n}"
        server._build_payload = lambda *a, **k: self.calls.__setitem__(
            "build", self.calls["build"] + 1) or b"elf-fake"
        server._send_binloader = lambda data, op=None: self.calls.__setitem__(
            "send", self.calls["send"] + 1) or 1
        server._app_installed = lambda tid: self.calls.__setitem__(
            "installed", self.calls["installed"] + 1) or True
        server._delete_app_via_ftp = lambda tid: self.calls.__setitem__(
            "delete_app_ftp", self.calls["delete_app_ftp"] + 1) or {}

        def fake_connect():
            self.calls["connect"] += 1
            return FakeFTP(["BREW00083"])

        server.connect_ftp = fake_connect
        server._ensure_http_server = lambda: self.calls.__setitem__(
            "http_server", self.calls["http_server"] + 1)
        server._pc_lan_ip = lambda: self.calls.__setitem__(
            "pc_ip", self.calls["pc_ip"] + 1) or "192.0.2.1"

    def _assert_no_network(self, *keys):
        for key in keys:
            self.assertEqual(self.calls[key], 0, f"{key} was called")
        self.assertFalse(server._binloader_queue.status()["busy"])
        self.assertEqual(server._binloader_queue.status()["recent_operations"], [])


class TestAppInstalledEdge(BaseCase):
    def test_invalid_types_return_none_without_ftp(self):
        def fake_connect():
            self.calls["connect"] += 1
            return FakeFTP(["BREW00083"])

        server.connect_ftp = fake_connect
        for bad in (None, "", "   ", 123, b"BREW00083", 0):
            with self.subTest(bad=repr(bad)):
                self.assertIsNone(server._app_installed(bad))
        self.assertEqual(self.calls["connect"], 0)

    def test_lowercase_and_spaces_normalize(self):
        server.connect_ftp = lambda: FakeFTP(["BREW00083"])
        self.assertIs(server._app_installed("brew00083"), True)
        self.assertIs(server._app_installed("  Brew00083  "), True)
        self.assertIs(server._app_installed("cusa12345"), False)

    def test_raising_quit_does_not_break(self):
        ftp = FakeFTP(["BREW00083"], quit_raises=True)
        server.connect_ftp = lambda: ftp
        self.assertIs(server._app_installed("BREW00083"), True)
        self.assertTrue(ftp.quit_called)

    def test_nlst_with_full_paths(self):
        # Current parser (same as ps4_list_apps): split("/")[-1].upper()
        ftp = FakeFTP(["/user/app/BREW00083", "/user/app/NPXS10002", ".", "..", ""])
        server.connect_ftp = lambda: ftp
        self.assertIs(server._app_installed("BREW00083"), True)
        self.assertIs(server._app_installed("NPXS10002"), True)
        self.assertIs(server._app_installed("CUSA12345"), False)
        self.assertEqual(ftp.cwd_path, "/user/app")

    def test_lowercase_nlst_entry_normalizes(self):
        server.connect_ftp = lambda: FakeFTP(["brew00083"])
        self.assertIs(server._app_installed("BREW00083"), True)

    def test_trailing_slash_dropped_by_current_parser(self):
        # "/user/app/CUSA12345/" -> split("/")[-1] == "" -> dropped.
        server.connect_ftp = lambda: FakeFTP(["/user/app/CUSA12345/"])
        self.assertIs(server._app_installed("CUSA12345"), False)


class TestLastLaunchEdge(BaseCase):
    def _set_log(self, text):
        server._read_remote_text = lambda path, max_bytes=65_536: text

    def test_empty_and_no_marker_return_none(self):
        for text in ("", "foo\nbar\n"):
            with self.subTest(text=repr(text)):
                self._set_log(text)
                self.assertIsNone(server._last_launch_from_payload_log())

    def test_main_only_returns_none(self):
        self._set_log("MCP: main() entered\n")
        self.assertIsNone(server._last_launch_from_payload_log())

    def test_legacy_rv_appid_only(self):
        self._set_log(
            "MCP: main() entered\n"
            "MCP: LaunchApp rv=0x6000140C\n"
            "MCP: app launched, appId=0x6000140C\n"
        )
        info = server._last_launch_from_payload_log()
        self.assertIsNotNone(info)
        self.assertEqual(info["launch_rv"], "0x6000140C")
        self.assertEqual(info["app_id"], "0x6000140C")
        self.assertIsNone(info["user_id"])
        self.assertIsNone(info["user_source"])

    def test_user_only_each_source(self):
        for source in ("foreground", "login_list", "initial", "fallback"):
            with self.subTest(source=source):
                self._set_log(
                    "MCP: main() entered\n"
                    f"MCP: LaunchApp user_id=0x10000000 user_source={source}\n"
                )
                info = server._last_launch_from_payload_log()
                self.assertIsNotNone(info)
                self.assertIsNone(info["launch_rv"])
                self.assertIsNone(info["app_id"])
                self.assertEqual(info["user_id"], "0x10000000")
                self.assertEqual(info["user_source"], source)

    def test_completo(self):
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp user_id=0x10000000 user_source=foreground",
            "MCP: LaunchApp rv=0x6000140C",
            "MCP: app launched, appId=0x6000140C",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["launch_rv"], "0x6000140C")
        self.assertEqual(info["app_id"], "0x6000140C")
        self.assertEqual(info["user_id"], "0x10000000")
        self.assertEqual(info["user_source"], "foreground")
        self.assertIn("tail", info)
        self.assertLessEqual(len(info["tail"]), 6)

    def test_two_blocks_old_user_does_not_leak(self):
        # Complete old block (with user) + new legacy block (without user):
        # the result must come only from the new block.
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp user_id=0x10000000 user_source=foreground",
            "MCP: LaunchApp rv=0x111",
            "MCP: app launched, appId=0x111",
            "MCP: main() entered",
            "MCP: LaunchApp rv=0x222",
            "MCP: app launched, appId=0x222",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["launch_rv"], "0x222")
        self.assertEqual(info["app_id"], "0x222")
        self.assertIsNone(info["user_id"])
        self.assertIsNone(info["user_source"])

    def test_two_blocks_old_rv_does_not_leak(self):
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp rv=0x111",
            "MCP: app launched, appId=0x111",
            "MCP: main() entered",
            "MCP: LaunchApp user_id=0x10000000 user_source=login_list",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertIsNone(info["launch_rv"])
        self.assertIsNone(info["app_id"])
        self.assertEqual(info["user_id"], "0x10000000")
        self.assertEqual(info["user_source"], "login_list")

    def test_launch_off_rv_is_parsed(self):
        """Round 2c: 'LaunchApp(off) rv=' also fills launch_rv."""
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp user_id=0x1AE3FE3F user_source=foreground",
            "MCP: param check_flag=0x00000000",
            "MCP: using sceLncUtilLaunchApp (offset)",
            "MCP: LaunchApp(off) rv=0x60001F0C",
            "MCP: app launched, appId=0x60001F0C",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["launch_rv"], "0x60001F0C")
        self.assertEqual(info["app_id"], "0x60001F0C")
        self.assertEqual(info["user_source"], "foreground")

    def test_mixed_two_launches_last_wins(self):
        # Old block (classic form) + new block (offset form).
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp rv=0x111",
            "MCP: app launched, appId=0x111",
            "MCP: main() entered",
            "MCP: LaunchApp(off) rv=0x222",
            "MCP: app launched, appId=0x222",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["launch_rv"], "0x222")
        self.assertEqual(info["app_id"], "0x222")

    def test_mixed_offset_then_classic_last_wins(self):
        self._set_log("\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp(off) rv=0x111",
            "MCP: app launched, appId=0x111",
            "MCP: main() entered",
            "MCP: LaunchApp rv=0x222",
            "MCP: app launched, appId=0x222",
            "",
        ]))
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["launch_rv"], "0x222")

    def test_user_id_hex_and_negative_decimal(self):
        self._set_log(
            "MCP: main() entered\n"
            "MCP: LaunchApp user_id=0xFFFFFFFF user_source=fallback\n"
            "MCP: LaunchApp rv=0x1\n"
        )
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["user_id"], "0xFFFFFFFF")
        self.assertEqual(info["user_source"], "fallback")

        self._set_log(
            "MCP: main() entered\n"
            "MCP: LaunchApp user_id=-1 user_source=fallback\n"
        )
        info = server._last_launch_from_payload_log()
        self.assertEqual(info["user_id"], "-1")

    def test_read_exception_returns_none(self):
        def boom(path, max_bytes=65_536):
            raise ConnectionRefusedError(111, "FTP off (fake)")

        server._read_remote_text = boom
        self.assertIsNone(server._last_launch_from_payload_log())


class TestTidGuards(BaseCase):
    def test_install_header_without_valid_tid_fails_pre_queue(self):
        self._counting_network_fakes()

        def fake_header(path):
            self.calls["header"] += 1
            return fake_header.value

        server._read_pkg_header_info = fake_header
        for header in ((None, None), ("CID", ""), ("CID", "tid-malformado"),
                       ("CID", 123), ("CID", "BREW1")):
            with self.subTest(header=header):
                fake_header.value = header
                server._binloader_queue.reset()
                before = dict(self.calls)
                with self.assertRaises(ValueError) as ctx:
                    server.ps4_install_pkg(self.pkg_path, reinstall=True)
                self.assertIn("pkg title_id", str(ctx.exception))
                self.assertIn("nothing was sent", str(ctx.exception))
                for key in ("upload", "build", "send", "installed", "connect"):
                    self.assertEqual(self.calls[key], before[key], key)
                self.assertFalse(server._binloader_queue.status()["busy"])
                self.assertEqual(
                    server._binloader_queue.status()["recent_operations"], [])

    def test_launch_invalid_tid_fails_before_sending(self):
        self._counting_network_fakes()
        for bad in ("brew1", "BREW1", "", "   ", "cusa12", "BREW000833"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError):
                    server.ps4_launch_app(bad, watch_seconds=3)
        self._assert_no_network("build", "send", "connect")

    def test_uninstall_invalid_tid_fails_before_check_and_send(self):
        self._counting_network_fakes()
        for bad in ("brew1", "BREW1", "", "   ", "cusa12", "BREW000833"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError):
                    server.ps4_uninstall_app(bad)
        # Format validation comes even before the _app_installed check.
        self._assert_no_network("build", "send", "connect", "installed")


class TestReadPkgHeaderInfo(BaseCase):
    def _write(self, name, data):
        path = os.path.join(self._tmpdir, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def _pkg(self, magic, content_id):
        hdr = bytearray(256)
        hdr[0:4] = magic
        cid = content_id.encode("ascii") if isinstance(content_id, str) else content_id
        hdr[0x40:0x40 + len(cid)] = cid
        return bytes(hdr)

    def test_valid_cnt_extracts_tid(self):
        path = self._write("a.pkg", self._pkg(b"\x7fCNT", "UP0001-BREW00083_00-0000000000000000"))
        cid, tid = server._read_pkg_header_info(path)
        self.assertEqual(cid, "UP0001-BREW00083_00-0000000000000000")
        self.assertEqual(tid, "BREW00083")

    def test_valid_pkg_extracts_tid(self):
        path = self._write("b.pkg", self._pkg(b"\x7fPKG", "UP0001-CUSA12345_00-000"))
        cid, tid = server._read_pkg_header_info(path)
        self.assertEqual(tid, "CUSA12345")

    def test_content_id_without_pattern_returns_none_tid(self):
        path = self._write("c.pkg", self._pkg(b"\x7fCNT", "NO-TID-HERE-1234567890"))
        cid, tid = server._read_pkg_header_info(path)
        self.assertEqual(cid, "NO-TID-HERE-1234567890")
        self.assertIsNone(tid)

    def test_magic_only_returns_empty_content_id_none_tid(self):
        path = self._write("d.pkg", b"\x7fCNT")
        cid, tid = server._read_pkg_header_info(path)
        self.assertEqual(cid, "")
        self.assertIsNone(tid)

    def test_no_magic_raises_value_error(self):
        # Real behavior: the function raises ValueError (the ps4_install_pkg
        # guard only handles the valid-magic unreadable-tid case).
        path = self._write("e.pkg", b"XXXX" + bytes(252))
        with self.assertRaises(ValueError):
            server._read_pkg_header_info(path)

    def test_two_byte_file_raises_value_error(self):
        path = self._write("f.pkg", b"\x7fC")
        with self.assertRaises(ValueError):
            server._read_pkg_header_info(path)


class TestPreNetworkValidations(BaseCase):
    def _txt_file(self):
        path = os.path.join(self._tmpdir, "nota.txt")
        with open(path, "w") as f:
            f.write("not a pkg")
        return path

    def test_install_missing_file(self):
        self._counting_network_fakes()
        server._read_pkg_header_info = lambda p: self.calls.__setitem__(
            "header", self.calls["header"] + 1) or (None, None)
        missing = os.path.join(self._tmpdir, "missing.pkg")
        with self.assertRaises(FileNotFoundError):
            server.ps4_install_pkg(missing)
        self._assert_no_network("header", "upload", "build", "send", "connect")

    def test_install_non_pkg_file(self):
        self._counting_network_fakes()
        server._read_pkg_header_info = lambda p: self.calls.__setitem__(
            "header", self.calls["header"] + 1) or (None, None)
        with self.assertRaises(ValueError):
            server.ps4_install_pkg(self._txt_file())
        self._assert_no_network("header", "upload", "build", "send", "connect")

    def test_upload_pkg_missing_and_non_pkg(self):
        self._counting_network_fakes()
        with self.assertRaises(FileNotFoundError):
            server.ps4_upload_pkg(os.path.join(self._tmpdir, "x.pkg"))
        with self.assertRaises(ValueError):
            server.ps4_upload_pkg(self._txt_file())
        with self.assertRaises(ValueError):
            server.ps4_upload_pkg(self.pkg_path, remote_name="mal.bin")
        self.assertEqual(self.calls["connect"], 0)

    def test_send_payload_missing_file(self):
        self._counting_network_fakes()
        with self.assertRaises(FileNotFoundError):
            server.ps4_send_payload(os.path.join(self._tmpdir, "x.elf"))
        self._assert_no_network("send", "connect")

    def test_delete_pkg_no_confirm_and_empty_name(self):
        self._counting_network_fakes()
        with self.assertRaises(ValueError) as ctx:
            server.ps4_delete_pkg("game.pkg")  # confirm=False by default
        self.assertIn("confirm=True", str(ctx.exception))
        with self.assertRaises(ValueError):
            server.ps4_delete_pkg("   ", confirm=True)
        self.assertEqual(self.calls["connect"], 0)

    def test_delete_app_no_confirm_and_invalid_tid(self):
        self._counting_network_fakes()
        with self.assertRaises(ValueError) as ctx:
            server.ps4_delete_app("BREW00083")  # confirm=False by default
        self.assertIn("confirm=True", str(ctx.exception))
        with self.assertRaises(ValueError):
            server.ps4_delete_app("brew1", confirm=True)
        self._assert_no_network("delete_app_ftp", "connect")

    def test_list_directory_invalid_path(self):
        self._counting_network_fakes()
        for bad in ("relativo", "../etc", ""):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError):
                    server.ps4_list_directory(bad)
        self.assertEqual(self.calls["connect"], 0)

    def test_rpi_install_missing_and_non_pkg(self):
        self._counting_network_fakes()
        with self.assertRaises(FileNotFoundError):
            server.ps4_rpi_install(os.path.join(self._tmpdir, "x.pkg"))
        with self.assertRaises(ValueError):
            server.ps4_rpi_install(self._txt_file())
        self._assert_no_network("pc_ip", "http_server", "connect")


class TestSafePathGuard(BaseCase):
    def test_safe_path_ok_and_invalid(self):
        self.assertEqual(server._safe_path("/data/pkg/a.pkg"), "/data/pkg/a.pkg")
        self.assertEqual(server._safe_path("/user/app/BREW00083"), "/user/app/BREW00083")
        for bad in ("", "relativo", "/data/pkg/../etc", "/../etc", "/a/../../b"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError):
                    server._safe_path(bad)

    def test_guard_delete_allowed_roots(self):
        for ok in ("/data/pkg", "/data/pkg/x.pkg", "/user/app/BREW00083",
                   "/user/appmeta/BREW00083/param.sfo"):
            with self.subTest(ok=ok):
                self.assertEqual(server._guard_delete(ok), ok)

    def test_guard_delete_denies_outside_roots_and_traversal(self):
        for bad in ("/etc/passwd", "/data/pkgx/evil", "/data", "/user/app2/x",
                    "/user/app/../appmeta/BREW00083", "relativo"):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ValueError):
                    server._guard_delete(bad)


class TestKlogClamp(BaseCase):
    def test_duration_and_max_lines_clamped(self):
        seen = {}

        def fake_read(seconds, max_bytes=200_000, wait=None,
                      raise_on_busy=False, raise_on_connect_error=False):
            seen["seconds"] = seconds
            return b"\n".join(b"line%d" % i for i in range(15)) + b"\n"

        server._klog_read = fake_read

        result = server.ps4_klog(duration=0.01, max_lines=1)
        self.assertEqual(seen["seconds"], 1.0)          # minimo 1.0s
        self.assertEqual(result["duration_seconds"], 1.0)
        self.assertEqual(len(result["lines"]), 10)      # minimo 10 linhas

        result = server.ps4_klog(duration=999)
        self.assertEqual(seen["seconds"], 30.0)         # maximo 30.0s
        self.assertEqual(result["duration_seconds"], 30.0)


class TestProbeFreshEvidence(unittest.TestCase):
    """F-01: _probe_fresh_evidence/_probe_user_verdict (funcoes puras).

    An identical old block before/after must be REJECTED (sendall ok
    does not prove execution); a new block with the probe-only marker
    ("MCP: probe ...") is accepted and extracts the source; a new launch without
    probe marker is rejected; truncated/chainless log is rejected.
    """

    @staticmethod
    def _probe_block(source="foreground", uid="0x10000000"):
        return "\n".join([
            "MCP: main() entered",
            "MCP: fgUser rv=0x00000000",
            "MCP: fgUser uid=0x10000000",
            "MCP: loginList rv=0x00000000",
            "MCP: loginList[0]=0x10000000",
            "MCP: initialUser rv=0x00000000",
            "MCP: initialUser uid=0x10000000",
            f"MCP: LaunchApp user_id={uid} user_source={source}",
            "MCP: probe dlopen common/SystemService=0x00000001",
            "MCP: probe fgUser uid=0x10000000",
            "MCP: probe loginList[0]=0x10000000",
            "MCP: probe initialUser uid=0x10000000",
            "MCP: probe sizeof(LncAppParam)=0x00000018",
            f"MCP: LaunchApp user_id={uid} user_source={source}",
            "",
        ])

    @staticmethod
    def _launch_block(source="foreground", uid="0x10000000"):
        return "\n".join([
            "MCP: main() entered",
            "MCP: fgUser rv=0x00000000",
            "MCP: fgUser uid=0x10000000",
            "MCP: loginList rv=0x00000000",
            "MCP: loginList[0]=0x10000000",
            "MCP: initialUser rv=0x00000000",
            "MCP: initialUser uid=0x10000000",
            f"MCP: LaunchApp user_id={uid} user_source={source}",
            "MCP: using sceSystemServiceLaunchApp",
            "MCP: LaunchApp rv=0x6000140C",
            "MCP: app launched, appId=0x6000140C",
            "",
        ])

    def test_identical_old_block_rejected(self):
        block = self._probe_block()
        ev = rat._probe_fresh_evidence(block, block)
        self.assertFalse(ev["fresh"])
        self.assertTrue(ev["has_probe_marker"])
        self.assertFalse(ev["block_is_new"])
        status, detail = rat._probe_user_verdict(ev, attempts=1)
        self.assertEqual(status, "FAIL")
        self.assertIn("probe did not append to the log (sendall ok != executed)", detail)
        self.assertIn("stale block ignored", detail)

    def test_new_block_with_marker_accepted_extracts_source(self):
        ev = rat._probe_fresh_evidence("", self._probe_block("login_list"))
        self.assertTrue(ev["fresh"])
        self.assertTrue(ev["complete"])
        self.assertEqual(ev["user_source"], "login_list")
        self.assertEqual(ev["user_id"], "0x10000000")
        status, _detail = rat._probe_user_verdict(ev, attempts=1)
        self.assertEqual(status, "PASS")

    def test_probe_after_old_launch_accepted(self):
        before = self._launch_block("fallback")
        after = before + self._probe_block("foreground")
        ev = rat._probe_fresh_evidence(before, after)
        self.assertTrue(ev["fresh"])
        self.assertEqual(ev["user_source"], "foreground")

    def test_new_launch_without_probe_marker_rejected(self):
        ev = rat._probe_fresh_evidence("", self._launch_block())
        self.assertFalse(ev["has_probe_marker"])
        self.assertFalse(ev["fresh"])
        status, detail = rat._probe_user_verdict(ev, attempts=1)
        self.assertEqual(status, "FAIL")
        self.assertIn("stale block ignored", detail)

    def test_identical_appended_probe_block_accepted_by_count(self):
        block = self._probe_block()
        ev = rat._probe_fresh_evidence(block, block + block)
        self.assertTrue(ev["block_is_new"])  # contagem de main() aumentou
        self.assertTrue(ev["fresh"])

    def test_truncated_log_without_chain_rejected(self):
        truncado = "\n".join([
            "MCP: main() entered",
            "MCP: fgUser uid=0x10000000",
            "MCP: probe dlopen common/SystemService=0x00000001",
            "",
        ])
        ev = rat._probe_fresh_evidence("", truncado)
        self.assertTrue(ev["fresh"])          # block+marker are fresh...
        self.assertFalse(ev["complete"])      # ...but the chain does not close
        status, detail = rat._probe_user_verdict(ev, attempts=1)
        self.assertEqual(status, "FAIL")
        self.assertIn("loginList absent", detail)

    def test_sources_initial_warn_and_fallback_fail(self):
        ev = rat._probe_fresh_evidence("", self._probe_block("initial"))
        status, _ = rat._probe_user_verdict(ev, attempts=2)
        self.assertEqual(status, "WARN")
        ev = rat._probe_fresh_evidence("", self._probe_block("fallback"))
        status, detail = rat._probe_user_verdict(ev, attempts=1)
        self.assertEqual(status, "FAIL")
        self.assertIn("fallback", detail)


class TestFreshAppId(unittest.TestCase):
    """F-02 + R-01: _fresh_appid(before, after, payload_log, payload_log_fresh)."""

    def test_freshness_table_r01(self):
        cases = [
            # same file, log without app_id -> stale
            (("0x60000001", "0x60000001", {}, False), None),
            # file changed (log not fresh) -> accepted via file
            (("0x60000001", "0x60000002", {}, False), "0x60000002"),
            # proven-empty -> valid: changed from empty -> accepted
            (("", "0x6000000A", {}, False), "0x6000000A"),
            # before None (read failed) + valid after + not fresh -> None
            ((None, "0x6000000A", {}, False), None),
            ((None, None, None, False), None),
            # fresh payload_log saves even with an unchanged file
            (("0x60000001", "0x60000001", {"app_id": "0x60000009"}, True), "0x60000009"),
            (("", "", {"app_id": "0x6000000B"}, True), "0x6000000B"),
            (("0x60000001", "", {"app_id": None}, False), None),
            (("0x10000001", "0x10000002", {}, False), None),
            # literal R-01 (qa_extra5 STALE): old payload_log + unchanged file
            # + NOT-fresh block -> None (accepted before the fix)
            (("0x6000000A", "0x6000000A",
              {"app_id": "0x6000000A", "user_source": "foreground"}, False), None),
            # same payload_log, but fresh block -> accepted
            (("0x6000000A", "0x6000000A",
              {"app_id": "0x6000000A", "user_source": "foreground"}, True), "0x6000000A"),
            # valid but NOT-fresh payload_log + changed file -> accepted
            # VIA FILE (file value, not the old payload_log one)
            (("0x60000001", "0x60000002", {"app_id": "0x60000009"}, False), "0x60000002"),
            # unproven before (None): only a fresh payload_log saves it
            ((None, "0x6000000A", {"app_id": "0x6000000B"}, True), "0x6000000B"),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual(rat._fresh_appid(*args), expected)

    def test_literal_qa_extra5_r01_stale_scenario(self):
        """Literal reproduction of qa_extra5.py (STALE line), post-fix."""
        result = rat._fresh_appid(
            "0x6000000A", "0x6000000A",
            {"app_id": "0x6000000A", "user_source": "foreground"}, False)
        self.assertIsNone(result)


class TestLogBlockFresh(unittest.TestCase):
    """R-01: _log_block_fresh (pure) — no new block, payload_log is stale."""

    BLOCK_A = "MCP: main() entered\nMCP: LaunchApp rv=0x111\n"
    BLOCK_B = "MCP: main() entered\nMCP: LaunchApp rv=0x222\n"
    BLOCK_C = "MCP: main() entered\nMCP: LaunchApp rv=0x333\n"

    def test_same_old_block_false(self):
        text = self.BLOCK_A + self.BLOCK_B
        self.assertFalse(rat._log_block_fresh(text, text))

    def test_new_appended_block_true(self):
        self.assertTrue(rat._log_block_fresh(self.BLOCK_A, self.BLOCK_A + self.BLOCK_B))

    def test_rotation_equal_count_changed_block_true(self):
        # 64KB window rotated: BLOCK_A left, count equal (2), last block changes.
        before = self.BLOCK_A + self.BLOCK_B
        after = self.BLOCK_B + self.BLOCK_C
        self.assertTrue(rat._log_block_fresh(before, after))

    def test_none_and_empty_false(self):
        self.assertFalse(rat._log_block_fresh(None, self.BLOCK_B))
        self.assertFalse(rat._log_block_fresh(self.BLOCK_A, None))
        self.assertFalse(rat._log_block_fresh("", ""))
        self.assertFalse(rat._log_block_fresh(None, None))
        # empty before (even proven) is conservative: False per the R-01 rule
        self.assertFalse(rat._log_block_fresh("", self.BLOCK_B))
        self.assertFalse(rat._log_block_fresh(self.BLOCK_A, ""))


class TestSnapshotText(unittest.TestCase):
    """R-01: _snapshot_text distinguishes failure (None) from proven-empty ("")."""

    def test_success_empty_and_text(self):
        class FakeServer:
            def __init__(self, values):
                self.values = values

            def _read_remote_text(self, path, max_bytes=65_536):
                return self.values[path]

        srv = FakeServer({"/x.txt": "", "/y.txt": "0x6000000A"})
        self.assertEqual(rat._snapshot_text(srv, "/x.txt"), "")
        self.assertEqual(rat._snapshot_text(srv, "/y.txt"), "0x6000000A")

    def test_exception_becomes_none_never_empty_string(self):
        class BoomServer:
            def _read_remote_text(self, path, max_bytes=65_536):
                raise ConnectionRefusedError(111, "FTP off (fake)")

        self.assertIsNone(rat._snapshot_text(BoomServer(), "/x.txt"))


class _FakeLaunchServer:
    """fake server for exec_real_launch: per-file read sequences."""

    ps4_launch_app = staticmethod(lambda *a, **k: {})

    def __init__(self, appid_reads, log_reads):
        self._appid_reads = list(appid_reads)   # [before, after]
        self._log_reads = list(log_reads)       # [before, after]

    def _read_remote_text(self, path, max_bytes=65_536):
        if path.endswith("mcp_appid.txt"):
            return self._appid_reads.pop(0)
        return self._log_reads.pop(0)


class TestExecRealLaunchR01(BaseCase):
    """R-01 at executor level: a launch that never logs must not become WARN."""

    OLD_LOG = "\n".join([
        "MCP: main() entered",
        "MCP: LaunchApp user_id=0x10000000 user_source=foreground",
        "MCP: LaunchApp rv=0x6000140C",
        "MCP: app launched, appId=0x6000000A",
        "",
    ])
    NEW_BLOCK = "\n".join([
        "MCP: main() entered",
        "MCP: LaunchApp user_id=0x10000000 user_source=foreground",
        "MCP: LaunchApp rv=0x6000140C",
        "MCP: app launched, appId=0x6000000B",
        "",
    ])

    def _run_launch(self, fake_server, app_started=True):
        result = {
            "transmission": "sent",
            "payload_log": {"launch_rv": "0x6000140C", "app_id": "0x6000000A",
                            "user_id": "0x10000000", "user_source": "foreground"},
            "payload_user_source": "foreground",
            "app_started": app_started,
            "console_responsive": True,
            "klog_capture": True,
        }
        rv_fake = SimpleNamespace(
            call=lambda tool, *a, **k: result,
            _ftp_read_text=lambda path: "",
        )
        ctx = {"args": SimpleNamespace(launch_seconds=20.0),
               "rv": rv_fake, "server": fake_server, "pkg": self.pkg_path,
               "tid": "BREW00083", "size": 256, "content_id": "CID",
               "prior_installed": True, "prior_determined": True}
        return rat.exec_real_launch(ctx)

    def test_literal_qa_extra5_payload_did_not_log_fail(self):
        """qa_extra5 R-01 in the flow: sendall ok, payload appended nothing.

        Log before==after (old block), unchanged file, payload_log from the
        return = previous block in full -> FAIL 'no fresh appId',
        never WARN with stale appId/source.
        """
        fake = _FakeLaunchServer(
            appid_reads=["0x6000000A", "0x6000000A"],
            log_reads=[self.OLD_LOG, self.OLD_LOG])
        status, detail = self._run_launch(fake, app_started=False)
        self.assertEqual(status, "FAIL")
        self.assertIn("no fresh appId from this run", detail)
        self.assertIn("payload_log_fresh=False", detail)
        self.assertNotIn("fonte:", detail)

    def test_fresh_block_accepted_via_payload_log(self):
        fake = _FakeLaunchServer(
            appid_reads=["0x6000000A", "0x6000000A"],
            log_reads=[self.OLD_LOG, self.OLD_LOG + self.NEW_BLOCK])
        status, detail = self._run_launch(fake, app_started=True)
        self.assertEqual(status, "PASS")
        self.assertIn("source: fresh payload_log", detail)

    def test_file_changed_accepted_via_file_despite_stale_log(self):
        fake = _FakeLaunchServer(
            appid_reads=["0x6000000A", "0x6000000B"],
            log_reads=[self.OLD_LOG, self.OLD_LOG])
        status, detail = self._run_launch(fake, app_started=True)
        self.assertEqual(status, "PASS")
        self.assertIn("source: file changed", detail)
        self.assertIn("appId=0x6000000B", detail)


class TestFailedImportGate(unittest.TestCase):
    """F-03: import de real_validation falho = FAIL selecionadas, verdict FAIL."""

    def test_outcomes_selected_fail_unselected_skip(self):
        selected = {"real_preflight": True, "real_install": True}
        outcomes = rat._failed_import_outcomes(
            "RuntimeError: simulated boom", lambda n: selected.get(n, False))
        by_name = {name: (status, detail) for name, status, detail in outcomes}
        self.assertEqual(by_name["real_preflight"][0], "FAIL")
        self.assertIn("RuntimeError: simulated boom", by_name["real_preflight"][1])
        self.assertEqual(by_name["real_install"][0], "FAIL")
        self.assertEqual(by_name["real_klog"][0], "SKIP")
        self.assertEqual(by_name["real_retry"][0], "SKIP")
        self.assertEqual(len(outcomes), len(rat.REAL_PHASE_NAMES))

    def test_compute_verdict(self):
        self.assertEqual(rat._compute_verdict(["PASS", "SKIP", "WARN"]), "PASS")
        self.assertEqual(rat._compute_verdict(["SKIP", "FAIL"]), "FAIL")
        self.assertEqual(rat._compute_verdict([]), "PASS")

    def test_main_with_sabotaged_import_returns_1_and_fail_verdict(self):
        """Runs main(--fast --real) with _load_real_validation raising.

        No real phase runs (the import fails before any
        executor), logo zero rede por construcao.
        """

        def boom():
            raise RuntimeError("simulated import boom")

        buf = io.StringIO()
        with mock.patch.object(rat, "_load_real_validation", boom):
            with contextlib.redirect_stdout(buf):
                rc = rat.main(["--fast", "--real"])
        out = buf.getvalue()
        self.assertEqual(rc, 1)
        self.assertIn("VERDICT: FAIL", out)
        self.assertIn("[FAIL] real_preflight", out)
        self.assertIn("import of dev/real_validation.py failed", out)
        self.assertIn("RuntimeError: simulated import boom", out)


class TestKillGate(BaseCase):
    """F-05: kill only runs with this run's launch PASS/WARN."""

    def _fake_ctx(self):
        args = SimpleNamespace(
            real=False, install=True, reinstall_again=False, launch=True,
            kill=True, uninstall=False, cleanup=False, retry_test=False,
            yes=True, retry_fast=False, wait_timeout=300, launch_seconds=20.0,
            verbose=False, fast=False, pkg="x.pkg", json=None)
        return {"args": args, "rv": SimpleNamespace(RESULTS=[]),
                "server": object(), "pkg": "x.pkg", "tid": None, "size": None,
                "content_id": None, "prior_installed": None,
                "prior_determined": False, "installed": False,
                "install_failed": False, "launch_failed": False}

    def test_kill_block_reason_helper(self):
        self.assertIsNone(rat._kill_block_reason("PASS"))
        self.assertIsNone(rat._kill_block_reason("WARN"))
        for status in ("SKIP", "FAIL", None, ""):
            with self.subTest(status=status):
                reason = rat._kill_block_reason(status)
                self.assertIsNotNone(reason)
                self.assertIn("real_launch ended", reason)

    def test_install_fail_launch_skip_kill_skip_without_calling_executors(self):
        calls = {"install": 0, "launch": 0, "kill": 0}

        def fake_install(ctx):
            calls["install"] += 1
            return "FAIL", "simulated install failed"

        def fake_launch(ctx):
            calls["launch"] += 1
            return "PASS", "must not run"

        def fake_kill(ctx):
            calls["kill"] += 1
            return "PASS", "must not run"

        results = []
        with mock.patch.object(rat, "exec_real_install", fake_install), \
                mock.patch.object(rat, "exec_real_launch", fake_launch), \
                mock.patch.object(rat, "exec_real_kill", fake_kill):
            rat.run_real_phases(self._fake_ctx(), results.append)
        by_name = {r["name"]: r for r in results}
        self.assertEqual(by_name["real_install"]["status"], "FAIL")
        self.assertEqual(by_name["real_launch"]["status"], "SKIP")
        self.assertEqual(by_name["real_kill"]["status"], "SKIP")
        self.assertIn("real_launch ended SKIP", by_name["real_kill"]["detail"])
        self.assertEqual(calls, {"install": 1, "launch": 0, "kill": 0})

    def test_launch_pass_kill_runs(self):
        calls = {"launch": 0, "kill": 0}

        def fake_install(ctx):
            ctx["installed"] = True
            return "PASS", "simulated install ok"

        def fake_launch(ctx):
            calls["launch"] += 1
            return "PASS", "simulated launch ok"

        def fake_kill(ctx):
            calls["kill"] += 1
            return "PASS", "simulated kill ok"

        results = []
        with mock.patch.object(rat, "exec_real_install", fake_install), \
                mock.patch.object(rat, "exec_real_launch", fake_launch), \
                mock.patch.object(rat, "exec_real_kill", fake_kill):
            rat.run_real_phases(self._fake_ctx(), results.append)
        by_name = {r["name"]: r for r in results}
        self.assertEqual(by_name["real_launch"]["status"], "PASS")
        self.assertEqual(by_name["real_kill"]["status"], "PASS")
        self.assertEqual(calls, {"launch": 1, "kill": 1})


class TestInstallMarkerVerdict(unittest.TestCase):
    """Rodada 2a: assert de marcadores do install por (prior, effective).

    Cobre o bug visto em hardware: prior=False monta payload SEM
    reinstall na camada Python, logo 'reinstall skipped' absent e sem
    uninstall is expected (before, the runner required the marker and failed
    an install the console had completed).
    """

    def test_prior_effective_table(self):
        cases = [
            # (prior, effective, skipped, uninstall, expected_ok)
            (False, False, False, False, True),    # install limpo (Python)
            (False, False, True, False, False),
            (False, False, False, True, False),
            (True, True, False, True, True),       # real uninstall on the console
            (True, True, True, True, False),
            (True, True, False, False, False),
            (None, True, True, False, True),       # console decided: skipped
            (None, True, False, True, True),       # console decided: uninstalled
            (None, True, False, False, False),
        ]
        for prior, effective, skipped_flag, uninstall, expected in cases:
            with self.subTest(prior=prior, effective=effective,
                              skipped=skipped_flag, uninstall=uninstall):
                self.assertEqual(
                    rat._install_marker_verdict(prior, effective, skipped_flag, uninstall),
                    expected)


class TestLncutilRelOffsets(unittest.TestCase):
    """2b-prep: server._lncutil_rel_offsets with an in-memory synthetic ELF.

    O parser baixa o .sprx via FTP e resolve st_values por NID; os
    relative to the control symbol feed the MCP_LNC_*_OFF build defines.
    Monkeypatch de _read_remote_binary (zero rede) + reset do cache.
    """

    CONTROL = "l4FB3wNa-Ac"
    ENTRIES = [
        (CONTROL, 0x4600),
        ("f-Q8Nd33FBc", 0x5890),   # Initialize
        ("+nRJUD-7qCk", 0x58B0),   # LaunchApp
        ("v7DYuX0G5TQ", 0x5BA0),   # SetAppFocus
        ("r07vD4SP2sc", 0x5E30),   # StartByTitleId (opcional)
        ("SZ2uH5Abws8", 0x58D0),   # KillApp (opcional)
        ("X8gYbyLG1wk", 0),        # zeroed: must be ignored
        ("AAAAAAAAAAA", 0x9999),   # unknown nid: ignored
    ]

    @staticmethod
    def _synthetic_elf(entries, with_dynamic=True):
        import struct as _st

        strtab = bytearray(b"\x00")
        name_offs = {}
        for nid, _val in entries:
            name_offs[nid] = len(strtab)
            strtab += nid.encode() + b"#A#B\x00"
        symtab = bytearray(bytes(24))  # sym[0] nulo
        for nid, val in entries:
            symtab += _st.pack("<IBBHQQ", name_offs[nid], 0x12, 0, 3, val, 0)
        # Layout (semantica real do FTP/ELF): ehdr | phdrs(2) | DYNLIBDATA
        # starting with the dynamic table; SCE tag values are
        # relative to the start of the DYNLIBDATA segment.
        dyn_off = 64 + 2 * 56
        dyn_size = 5 * 16 if with_dynamic else 0
        symtab_rel = dyn_size
        strtab_rel = dyn_size + len(symtab)
        dyn_entries = [
            (0x61000039, symtab_rel),     # DT_SCE_SYMTAB
            (0x61000035, strtab_rel),     # DT_SCE_STRTAB
            (0x61000037, len(strtab)),    # DT_SCE_STRSZ
            (0x6100003F, len(symtab)),    # DT_SCE_SYMTABSZ
        ] if with_dynamic else []
        ehdr = bytearray(64)
        ehdr[0:4] = b"\x7fELF"
        ehdr[4] = 2
        ehdr[5] = 1
        ehdr[6] = 1
        ehdr[7] = 9
        _st.pack_into("<HHI", ehdr, 16, 0xFE18, 62, 1)
        _st.pack_into("<QQQ", ehdr, 24, 0, 64, 0)
        _st.pack_into("<IHHHHHH", ehdr, 48, 0, 64, 56, 2, 0, 0, 0)
        seg_total = dyn_size + len(symtab) + len(strtab)
        ph_dynlib = _st.pack("<IIQQQQQQ", 0x61000000, 4, dyn_off, 0, 0,
                             seg_total, seg_total, 8)
        ph_dyn = _st.pack("<IIQQQQQQ", 2, 4, dyn_off, 0, 0, dyn_size, dyn_size, 8)
        body = bytearray()
        if with_dynamic:
            for tag, val in dyn_entries:
                body += _st.pack("<qQ", tag, val)
            body += _st.pack("<qQ", 0, 0)
            body += symtab
            body += strtab
        return bytes(ehdr) + ph_dynlib + ph_dyn + bytes(body)

    def setUp(self):
        self._orig_read = server._read_remote_binary
        self._orig_cache = server._LNCUTIL_REL_CACHE
        server._LNCUTIL_REL_CACHE = None

    def tearDown(self):
        server._read_remote_binary = self._orig_read
        server._LNCUTIL_REL_CACHE = self._orig_cache

    def _patch(self, payload):
        server._read_remote_binary = lambda path, max_bytes=2_000_000: payload

    def test_synthetic_parse_returns_exact_relatives(self):
        self._patch(self._synthetic_elf(self.ENTRIES))
        result = server._lncutil_rel_offsets()
        self.assertEqual(result, {
            "init": 0x5890 - 0x4600,
            "launch": 0x58B0 - 0x4600,
            "focus": 0x5BA0 - 0x4600,
            "start": 0x5E30 - 0x4600,
            "killapp": 0x58D0 - 0x4600,
        })
        self.assertNotIn("setctrl", result)  # st_value=0 ignored

    def test_positive_cache_reused(self):
        self._patch(self._synthetic_elf(self.ENTRIES))
        first = server._lncutil_rel_offsets()
        server._read_remote_binary = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("cache should avoid a new download"))
        self.assertEqual(server._lncutil_rel_offsets(), first)

    def test_failures_return_none_without_exception(self):
        valid = self._synthetic_elf(self.ENTRIES)
        cases = {
            "lixo": b"not an elf at all, definitely not",
            "truncado_no_meio_da_symtab": valid[:250],
            "sem_pt_dynamic": self._synthetic_elf(self.ENTRIES, with_dynamic=False),
            "faltando_launchapp": self._synthetic_elf(
                [e for e in self.ENTRIES if e[0] != "+nRJUD-7qCk"]),
        }
        for name, payload in cases.items():
            with self.subTest(case=name):
                server._LNCUTIL_REL_CACHE = None
                self._patch(payload)
                self.assertIsNone(server._lncutil_rel_offsets())


class _LaunchFakeSocket:
    """Socket falso minimo p/ _send_binloader (estilo test_queue_retry)."""

    def __init__(self):
        self.sent = []

    def settimeout(self, value):
        pass

    def sendall(self, data):
        self.sent.append(data)

    def close(self):
        pass


class TestLaunchLncWiring(BaseCase):
    """2c: ps4_launch_app derives offsets and passes them to _build_payload.

    Available offsets (dict) reach the build; None/exception become
    lnc_offsets=None e o launch prossegue (fallback no payload).
    No network: BinLoader socket and captures are fakes.
    """

    def _run_launch(self, offsets_fn):
        import contextlib as _ctx

        captured = {}

        def fake_build(mode, tid, *a, **k):
            captured["mode"] = mode
            captured["lnc_offsets"] = k.get("lnc_offsets", "<absent>")
            return b"elf-fake"

        stack = _ctx.ExitStack()
        stack.enter_context(mock.patch.object(server, "_build_payload", fake_build))
        stack.enter_context(mock.patch.object(
            server, "_lncutil_rel_offsets", offsets_fn))
        stack.enter_context(mock.patch.object(
            server, "_klog_capture_locked",
            lambda seconds, max_bytes=200_000: b"spawnApp\nEXEC /app0/eboot.bin\n"))
        stack.enter_context(mock.patch.object(
            server, "_last_launch_from_payload_log",
            lambda: {"launch_rv": "0x6000140C", "app_id": "0x6000140C",
                     "user_id": "0x10000000", "user_source": "foreground"}))
        stack.enter_context(mock.patch.object(
            server, "_probe_port", lambda port, timeout=1.5: True))
        stack.enter_context(mock.patch.object(server.socket, "create_connection",
                                              lambda _addr, timeout=None: _LaunchFakeSocket()))
        stack.enter_context(mock.patch.object(server, "BINLOADER_MIN_INTERVAL", 0.0))
        try:
            result = server.ps4_launch_app("BREW00083", watch_seconds=3)
        finally:
            stack.close()
        return result, captured

    def test_offsets_dict_e_repassado_ao_build(self):
        offs = {"init": 0x1290, "launch": 0x12B0, "focus": 0x15A0}
        result, captured = self._run_launch(lambda: offs)
        self.assertEqual(captured["mode"], "launch")
        self.assertEqual(captured["lnc_offsets"], offs)
        self.assertEqual(result["transmission"], "sent")

    def test_offsets_none_launch_prossegue(self):
        result, captured = self._run_launch(lambda: None)
        self.assertIsNone(captured["lnc_offsets"])
        self.assertEqual(result["transmission"], "sent")

    def test_offsets_excecao_launch_prossegue_com_none(self):
        def boom():
            raise RuntimeError("FTP down (fake)")

        result, captured = self._run_launch(boom)
        self.assertIsNone(captured["lnc_offsets"])
        self.assertEqual(result["transmission"], "sent")


class TestQueueOpIds(BaseCase):
    """F-04: id snapshot detects a new operation (len is blind when full)."""

    def test_ids_before_after_real_queue_operation(self):
        server._binloader_queue.reset()
        before = rat._queue_op_ids(server)
        self.assertEqual(before, [])
        with server._binloader_queue.operation("probe-teste") as op:
            pass
        after = rat._queue_op_ids(server)
        self.assertEqual(after, [op.id])
        self.assertNotEqual(before, after)
        # With no new operation between reads, the list is stable:
        self.assertEqual(rat._queue_op_ids(server), after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
