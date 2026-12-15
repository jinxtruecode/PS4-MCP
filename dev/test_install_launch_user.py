#!/usr/bin/env python3
"""Offline tests for tolerant reinstall + launch user (no PS4).

Rode com:  .venv/bin/python dev/test_install_launch_user.py

Cobre a logica nova (server.py):
  - ps4_install_pkg with reinstall=True and a provably missing app
    -> payload with reinstall=False, sending happens, previously_* fields;
  - reinstall=True with an installed app -> payload with reinstall=True;
  - reinstall=True with unknown state (None / FTP failing)
    -> payload with reinstall=True (the payload layer protects);
  - reinstall=False -> does not check FTP, effective False;
  - _app_installed in isolation (present/absent/exception/invalid tid);
  - ps4_uninstall_app of a missing app -> installed=False, no payload;
  - _last_launch_from_payload_log parseando user_id/user_source novos
    (and legacy text without those lines -> None, no breakage);
  - ps4_launch_app expondo payload_user_id/payload_user_source.

No real console connection is made: everything is mocked.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


class FakeSocket:
    """Socket falso do BinLoader (mesmo estilo de test_queue_retry.py)."""

    def __init__(self, on_send=None):
        self.on_send = on_send
        self.timeout = None
        self.closed = False

    def settimeout(self, value):
        self.timeout = value

    def sendall(self, data):
        if self.on_send:
            self.on_send(data)

    def close(self):
        self.closed = True


class FakeFTP:
    """Fake FTP: cwd("/user/app") + nlst() with the given list (or failing)."""

    def __init__(self, names=(), fail_nlst=False):
        self.names = list(names)
        self.fail_nlst = fail_nlst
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


class BaseCase(unittest.TestCase):
    def setUp(self):
        self._orig = {
            "build": server._build_payload,
            "send": server._send_binloader,
            "upload": server._upload_to_pkg_dir,
            "app_installed": server._app_installed,
            "klog_snapshot": server._klog_snapshot,
            "read_remote": server._read_remote_text,
            "header_info": server._read_pkg_header_info,
            "last_launch": server._last_launch_from_payload_log,
            "klog_capture": server._klog_capture_locked,
            "probe": server._probe_port,
            "connect_ftp": server.connect_ftp,
            "create_connection": server.socket.create_connection,
        }
        server._binloader_queue.reset()
        # Fake pkg with valid magic and a content_id containing the expected TID.
        hdr = bytearray(256)
        hdr[0:4] = b"\x7fCNT"
        cid = b"UP0001-BREW00083_00-0000000000000000"
        hdr[0x40:0x40 + len(cid)] = cid
        fd, self.pkg_path = tempfile.mkstemp(suffix=".pkg")
        with os.fdopen(fd, "wb") as f:
            f.write(bytes(hdr))
        self.build_calls = []
        self.sent = []

    def tearDown(self):
        for attr, orig in (
            ("_build_payload", self._orig["build"]),
            ("_send_binloader", self._orig["send"]),
            ("_upload_to_pkg_dir", self._orig["upload"]),
            ("_app_installed", self._orig["app_installed"]),
            ("_klog_snapshot", self._orig["klog_snapshot"]),
            ("_read_remote_text", self._orig["read_remote"]),
            ("_read_pkg_header_info", self._orig["header_info"]),
            ("_last_launch_from_payload_log", self._orig["last_launch"]),
            ("_klog_capture_locked", self._orig["klog_capture"]),
            ("_probe_port", self._orig["probe"]),
            ("connect_ftp", self._orig["connect_ftp"]),
        ):
            setattr(server, attr, orig)
        server.socket.create_connection = self._orig["create_connection"]
        server._binloader_queue.reset()
        try:
            os.unlink(self.pkg_path)
        except OSError:
            pass

    # -- installation ---------------------------------------------------------
    def _run_install(self, reinstall, installed_value):
        """Runs mocked ps4_install_pkg; installed_value=None does not check."""
        consult = {"calls": 0}

        def fake_installed(tid):
            consult["calls"] += 1
            return installed_value

        def fake_build(mode, tid, remote_pkg_path="", reinstall=False):
            self.build_calls.append({
                "mode": mode, "tid": tid,
                "remote_pkg_path": remote_pkg_path, "reinstall": reinstall,
            })
            return b"elf-fake"

        def fake_send(data, op=None):
            self.sent.append(data)
            return 1

        server._app_installed = fake_installed
        server._build_payload = fake_build
        server._send_binloader = fake_send
        server._upload_to_pkg_dir = lambda local_path, name: f"/data/pkg/{name}"
        server._klog_snapshot = lambda seconds, max_bytes=200_000: []
        with mock.patch.object(server.time, "sleep", lambda *_a, **_k: None):
            result = server.ps4_install_pkg(self.pkg_path, reinstall=reinstall)
        return result, consult

    def test_install_reinstall_missing_app_clean_install(self):
        result, consult = self._run_install(reinstall=True, installed_value=False)
        self.assertEqual(consult["calls"], 1)
        self.assertEqual(len(self.build_calls), 1)
        self.assertEqual(self.build_calls[0]["mode"], "install")
        self.assertIs(self.build_calls[0]["reinstall"], False)
        self.assertEqual(self.sent, [b"elf-fake"])  # sending happens
        self.assertIs(result["previously_installed"], False)
        self.assertIs(result["reinstall_requested"], True)
        self.assertIs(result["reinstall_effective"], False)
        self.assertEqual(result["transmission"], "sent")
        # campos antigos intactos
        for key in ("content_id", "title_id", "remote_pkg_path", "payload_bytes",
                    "operation_id", "operation_status", "attempts",
                    "queue_wait_seconds", "console_log", "note"):
            self.assertIn(key, result)

    def test_install_reinstall_installed_app(self):
        result, consult = self._run_install(reinstall=True, installed_value=True)
        self.assertEqual(consult["calls"], 1)
        self.assertIs(self.build_calls[0]["reinstall"], True)
        self.assertIs(result["previously_installed"], True)
        self.assertIs(result["reinstall_effective"], True)
        self.assertEqual(self.sent, [b"elf-fake"])

    def test_install_reinstall_unknown_state(self):
        result, consult = self._run_install(reinstall=True, installed_value=None)
        self.assertEqual(consult["calls"], 1)
        # unknown -> keeps reinstall=True; the payload layer protects
        self.assertIs(self.build_calls[0]["reinstall"], True)
        self.assertIsNone(result["previously_installed"])
        self.assertIs(result["reinstall_requested"], True)
        self.assertIs(result["reinstall_effective"], True)
        self.assertEqual(self.sent, [b"elf-fake"])

    def test_install_no_reinstall_skips_check(self):
        result, consult = self._run_install(reinstall=False, installed_value=True)
        self.assertEqual(consult["calls"], 0)  # no unnecessary check
        self.assertIs(self.build_calls[0]["reinstall"], False)
        self.assertIsNone(result["previously_installed"])
        self.assertIs(result["reinstall_requested"], False)
        self.assertIs(result["reinstall_effective"], False)
        self.assertEqual(self.sent, [b"elf-fake"])

    def test_install_invalid_tid_fails_before_queue(self):
        """QA-02: header without a readable TID -> pre-queue ValueError, nothing sent."""
        calls = {"upload": 0, "build": 0, "send": 0}

        def fake_upload(local_path, name):
            calls["upload"] += 1
            return f"/data/pkg/{name}"

        def fake_build(*a, **k):
            calls["build"] += 1
            return b"elf-fake"

        def fake_send(data, op=None):
            calls["send"] += 1
            return 1

        server._upload_to_pkg_dir = fake_upload
        server._build_payload = fake_build
        server._send_binloader = fake_send
        for header in ((None, None), ("CID", "tid-malformado"), ("CID", "")):
            with self.subTest(header=header):
                server._read_pkg_header_info = lambda path, h=header: h
                with self.assertRaises(ValueError) as ctx:
                    server.ps4_install_pkg(self.pkg_path, reinstall=True)
                self.assertIn("pkg title_id", str(ctx.exception))
                self.assertIn("nothing was sent", str(ctx.exception))
        self.assertEqual(calls, {"upload": 0, "build": 0, "send": 0})
        self.assertFalse(server._binloader_queue.status()["busy"])

    # -- _app_installed -----------------------------------------------------
    def test_app_installed_present_and_absent(self):
        server.connect_ftp = lambda: FakeFTP(["BREW00083", "NPXS10002", ".", ".."])
        self.assertIs(server._app_installed("BREW00083"), True)
        self.assertIs(server._app_installed("CUSA12345"), False)
        # correct cwd (same pattern as ps4_list_apps)
        ftp = FakeFTP(["BREW00083"])
        server.connect_ftp = lambda: ftp
        self.assertIs(server._app_installed("brew00083"), True)
        self.assertEqual(ftp.cwd_path, "/user/app")
        self.assertTrue(ftp.quit_called)

    def test_app_installed_exceptions_and_invalid_tid(self):
        def boom_connect():
            raise ConnectionRefusedError(111, "FTP off (fake)")

        server.connect_ftp = boom_connect
        self.assertIsNone(server._app_installed("BREW00083"))  # nunca levanta

        server.connect_ftp = lambda: FakeFTP(fail_nlst=True)
        self.assertIsNone(server._app_installed("BREW00083"))

        def forbidden_connect():
            raise AssertionError("must not check FTP for an invalid tid")

        server.connect_ftp = forbidden_connect
        for bad in (None, "", "   ", "BREW1", "12345", "BREW000833"):
            self.assertIsNone(server._app_installed(bad))

    # -- uninstall ----------------------------------------------------------
    def test_uninstall_missing_app_sends_no_payload(self):
        calls = {"build": 0, "send": 0}

        def fake_build(*a, **k):
            calls["build"] += 1
            return b"elf-fake"

        def fake_send(data, op=None):
            calls["send"] += 1
            return 1

        server._app_installed = lambda tid: False
        server._build_payload = fake_build
        server._send_binloader = fake_send
        result = server.ps4_uninstall_app("BREW00083")
        self.assertEqual(result["title_id"], "BREW00083")
        self.assertIs(result["installed"], False)
        self.assertIn("app not installed; nothing to uninstall (no payload sent)",
                      result["note"])
        self.assertEqual(calls, {"build": 0, "send": 0})

    def test_uninstall_installed_sends_as_before(self):
        server._app_installed = lambda tid: True
        server._build_payload = lambda mode, tid, *a, **k: (
            self.build_calls.append(mode) or b"elf-fake"
        )
        sent = []
        server._send_binloader = lambda data, op=None: (sent.append(data) or 1)
        server._klog_snapshot = lambda seconds, max_bytes=200_000: []
        with mock.patch.object(server.time, "sleep", lambda *_a, **_k: None):
            result = server.ps4_uninstall_app("BREW00083")
        self.assertEqual(self.build_calls, ["uninstall"])
        self.assertEqual(sent, [b"elf-fake"])
        self.assertEqual(result["transmission"], "sent")
        self.assertEqual(result["operation_status"], "accepted")

    def test_uninstall_unknown_sends_as_before(self):
        server._app_installed = lambda tid: None
        server._build_payload = lambda mode, tid, *a, **k: b"elf-fake"
        sent = []
        server._send_binloader = lambda data, op=None: (sent.append(data) or 1)
        server._klog_snapshot = lambda seconds, max_bytes=200_000: []
        with mock.patch.object(server.time, "sleep", lambda *_a, **_k: None):
            result = server.ps4_uninstall_app("BREW00083")
        self.assertEqual(sent, [b"elf-fake"])
        self.assertEqual(result["transmission"], "sent")

    # -- payload log / launch ----------------------------------------------
    NOVO_LOG = "\n".join([
        "MCP: main() entered",
        "MCP: dlsym GetForegroundUser=0x00000001",
        "MCP: fgUser rv=0x00000000",
        "MCP: fgUser uid=0x10000000",
        "MCP: loginList rv=0x00000000",
        "MCP: loginList[0]=0x10000000",
        "MCP: initialUser rv=0x00000000",
        "MCP: initialUser uid=0x10000000",
        "MCP: LaunchApp user_id=0x10000000 user_source=foreground",
        "MCP: using sceSystemServiceLaunchApp",
        "MCP: param user_id=0x10000000",
        "MCP: LaunchApp rv=0x6000140C",
        "MCP: app launched, appId=0x6000140C",
        "",
    ])

    ANTIGO_LOG = "\n".join([
        "MCP: main() entered",
        "MCP: LaunchApp rv=0x6000140C",
        "MCP: app launched, appId=0x6000140C",
        "",
    ])

    def test_last_launch_parses_new_user(self):
        server._read_remote_text = lambda path, max_bytes=65_536: self.NOVO_LOG
        info = server._last_launch_from_payload_log()
        self.assertIsNotNone(info)
        self.assertEqual(info["launch_rv"], "0x6000140C")
        self.assertEqual(info["app_id"], "0x6000140C")
        self.assertEqual(info["user_id"], "0x10000000")
        self.assertEqual(info["user_source"], "foreground")
        self.assertIn("tail", info)

    def test_last_launch_truncated_user_only(self):
        """QA-04: truncated log with only the user line -> dict with the user."""
        truncado = "\n".join([
            "MCP: main() entered",
            "MCP: LaunchApp user_id=0x10000000 user_source=login_list",
            "",
        ])
        server._read_remote_text = lambda path, max_bytes=65_536: truncado
        info = server._last_launch_from_payload_log()
        self.assertIsNotNone(info)
        self.assertIsNone(info["launch_rv"])
        self.assertIsNone(info["app_id"])
        self.assertEqual(info["user_id"], "0x10000000")
        self.assertEqual(info["user_source"], "login_list")

    def test_last_launch_legacy_text_no_user(self):
        server._read_remote_text = lambda path, max_bytes=65_536: self.ANTIGO_LOG
        info = server._last_launch_from_payload_log()
        self.assertIsNotNone(info)
        self.assertEqual(info["launch_rv"], "0x6000140C")
        self.assertEqual(info["app_id"], "0x6000140C")
        self.assertIsNone(info["user_id"])
        self.assertIsNone(info["user_source"])

    def test_launch_exposes_payload_user(self):
        server._build_payload = lambda mode, tid, *a, **k: b"elf-fake"
        server._klog_capture_locked = (
            lambda seconds, max_bytes=200_000: b"spawnApp\nEXEC /app0/eboot.bin\n"
        )
        server._last_launch_from_payload_log = lambda: {
            "launch_rv": "0x6000140C", "app_id": "0x6000140C",
            "user_id": "0x10000000", "user_source": "foreground",
            "tail": ["MCP: LaunchApp rv=0x6000140C"],
        }
        server._probe_port = lambda port, timeout=1.5: True
        server.socket.create_connection = lambda _addr, timeout=None: FakeSocket()
        result = server.ps4_launch_app("BREW00083", watch_seconds=3)
        self.assertEqual(result["payload_user_id"], "0x10000000")
        self.assertEqual(result["payload_user_source"], "foreground")
        self.assertEqual(result["payload_log"]["user_source"], "foreground")
        self.assertTrue(result["app_started"])
        self.assertFalse(server._KLOG_LOCK.locked(),
                         "Klog lock was not released")

    def test_launch_legacy_payload_log_no_user(self):
        # dict without user_id/user_source (legacy format, as in test 7b):
        # ps4_launch_app does not break and exposes None.
        server._build_payload = lambda mode, tid, *a, **k: b"elf-fake"
        server._klog_capture_locked = (
            lambda seconds, max_bytes=200_000: b"spawnApp\nEXEC /app0/eboot.bin\n"
        )
        server._last_launch_from_payload_log = lambda: {
            "launch_rv": "0x6000140C", "app_id": "0x6000140C",
            "tail": ["MCP: LaunchApp rv=0x6000140C"],
        }
        server._probe_port = lambda port, timeout=1.5: True
        server.socket.create_connection = lambda _addr, timeout=None: FakeSocket()
        result = server.ps4_launch_app("BREW00083", watch_seconds=3)
        self.assertIsNone(result["payload_user_id"])
        self.assertIsNone(result["payload_user_source"])
        self.assertEqual(result["transmission"], "sent")


if __name__ == "__main__":
    unittest.main(verbosity=2)
