#!/usr/bin/env python3
"""Local tests for the BinLoader queue/retry and the Klog lock (no PS4).

Rode com:  .venv/bin/python dev/test_queue_retry.py

The tests replace socket.create_connection with fakes; no real connection
with the console is made.
"""

import asyncio
import contextlib
import inspect
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


class FakeSocket:
    """Socket falso do BinLoader."""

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


class FakeKlogSocket:
    """Socket falso do Klog; conta conexoes simultaneas."""

    def __init__(self, tracker, chunks):
        self.tracker = tracker
        self.chunks = list(chunks)
        self.timeout = None
        self.closed = False

    def settimeout(self, value):
        self.timeout = value

    def recv(self, size):
        time.sleep(0.03)
        if self.chunks:
            return self.chunks.pop(0)
        return b""

    def close(self):
        if not self.closed:
            self.closed = True
            self.tracker.close()


class Tracker:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.opened = 0

    def open(self):
        with self.lock:
            self.active += 1
            self.opened += 1
            self.max_active = max(self.max_active, self.active)

    def close(self):
        with self.lock:
            self.active -= 1


class BaseCase(unittest.TestCase):
    def setUp(self):
        self._orig = {
            "create_connection": server.socket.create_connection,
            "attempts": server.BINLOADER_ATTEMPTS,
            "backoff": server.BINLOADER_BACKOFF,
            "max_wait": server.QUEUE_MAX_WAIT,
            "probe": server._probe_port,
            "connect_ftp": server.connect_ftp,
        }
        server.BINLOADER_ATTEMPTS = 4
        server.BINLOADER_BACKOFF = (0.01, 0.01, 0.01)
        server.QUEUE_MAX_WAIT = 10.0
        server._binloader_queue.reset()
        self._lock_held = False

    def tearDown(self):
        if self._lock_held:
            server._KLOG_LOCK.release()
            self._lock_held = False
        server.socket.create_connection = self._orig["create_connection"]
        server.BINLOADER_ATTEMPTS = self._orig["attempts"]
        server.BINLOADER_BACKOFF = self._orig["backoff"]
        server.QUEUE_MAX_WAIT = self._orig["max_wait"]
        server._probe_port = self._orig["probe"]
        server.connect_ftp = self._orig["connect_ftp"]
        server._binloader_queue.reset()

    @contextlib.contextmanager
    def patch_connect(self, fn):
        server.socket.create_connection = fn
        try:
            yield
        finally:
            server.socket.create_connection = self._orig["create_connection"]


class TestQueue(BaseCase):
    def test_1_fifo_concurrency_no_overlap(self):
        """Test 1: 3 simultaneous calls enter the queue and run serially."""
        order, active, lock = [], {"now": 0, "max": 0}, threading.Lock()

        def on_send(_data):
            with lock:
                active["now"] += 1
                active["max"] = max(active["max"], active["now"])
                order.append(threading.current_thread().name)
            time.sleep(0.15)
            with lock:
                active["now"] -= 1

        def create(_addr, timeout=None):
            return FakeSocket(on_send=on_send)

        queue = server.BinLoaderQueue()
        done, ops = [], []

        def worker(index):
            with queue.operation(f"op{index}") as op:
                server._send_binloader(b"payload", op)
                done.append((index, op.id))
                ops.append(op)

        threads = []
        with self.patch_connect(create):
            for index in range(3):
                t = threading.Thread(target=worker, args=(index,), name=f"T{index}")
                threads.append(t)
                t.start()
                time.sleep(0.05)  # garante a ordem de entrada na fila
            for t in threads:
                t.join(10)

        self.assertFalse(any(t.is_alive() for t in threads), "deadlock na fila")
        self.assertEqual(active["max"], 1, "a simultaneous transmission happened")
        self.assertEqual(order, ["T0", "T1", "T2"], "queue did not preserve order")
        self.assertEqual([d[0] for d in done], [0, 1, 2])
        self.assertTrue(all(op.status == "completed" for op in ops))

    def test_2_retry_connection_refused(self):
        """Test 2: ConnectionRefused on the first 2 attempts, connects on the 3rd."""
        calls = []
        sent = []

        def create(_addr, timeout=None):
            calls.append(1)
            if len(calls) <= 2:
                raise ConnectionRefusedError(111, "Connection refused")
            return FakeSocket(on_send=lambda data: sent.append(data))

        queue = server.BinLoaderQueue()
        with self.patch_connect(create):
            with queue.operation("retry") as op:
                attempts = server._send_binloader(b"abc", op)

        self.assertEqual(attempts, 3)
        self.assertEqual(len(calls), 3)
        self.assertEqual(sent, [b"abc"])
        self.assertEqual(op.transmission, "sent")
        logs = "\n".join(op.logs)
        self.assertIn("error=ConnectionRefused", logs)
        self.assertIn("retry_in=", logs)

    def test_3_permanent_failure_respects_limit(self):
        """Test 3: port always closed -> attempt limit + recovery instructions."""
        calls = []

        def create(_addr, timeout=None):
            calls.append(1)
            raise ConnectionRefusedError(111, "Connection refused")

        queue = server.BinLoaderQueue()
        with self.patch_connect(create):
            with self.assertRaises(server.BinLoaderUnavailable) as ctx:
                with queue.operation("fail") as op:
                    server._send_binloader(b"x", op)

        self.assertEqual(len(calls), server.BINLOADER_ATTEMPTS)
        message = str(ctx.exception)
        self.assertIn("GoldHEN > Server Settings", message)
        self.assertIn("NO payload was transmitted", message)
        self.assertEqual(op.transmission, "not_sent")
        self.assertEqual(op.status, "failed")

    def test_4_failure_during_send_no_resend(self):
        """Test 4: sendall error -> unknown result, no retry."""
        calls = []

        def bad_send(_data):
            raise BrokenPipeError(32, "Broken pipe")

        def create(_addr, timeout=None):
            calls.append(1)
            return FakeSocket(on_send=bad_send)

        queue = server.BinLoaderQueue()
        with self.patch_connect(create):
            with self.assertRaises(server.BinLoaderUnknown) as ctx:
                with queue.operation("unknown") as op:
                    server._send_binloader(b"x" * 10, op)

        self.assertEqual(len(calls), 1, "payload was resent after a send failure")
        self.assertIn("UNKNOWN", str(ctx.exception))
        self.assertIn("Do not resend", str(ctx.exception))
        self.assertEqual(op.transmission, "unknown")
        self.assertEqual(op.status, "unknown")

    def test_5_queue_released_after_exception(self):
        """Test 5: exception inside an operation does not wedge the next one."""
        queue = server.BinLoaderQueue()
        errors = []

        def boom():
            try:
                with queue.operation("boom"):
                    raise ValueError("simulated failure")
            except ValueError as e:
                errors.append(str(e))

        t = threading.Thread(target=boom)
        t.start()
        t.join(5)
        self.assertFalse(t.is_alive(), "deadlock after exception")
        self.assertEqual(errors, ["simulated failure"])
        self.assertFalse(queue.status()["busy"])

        with queue.operation("after") as op:
            pass
        self.assertEqual(op.status, "completed")
        self.assertFalse(queue.status()["busy"])

    def test_6_passive_status_does_not_probe_9090(self):
        """Test 6: ps4_status opens no test connection to 9090."""
        probed = []

        def probe(port, timeout=1.5):
            probed.append(port)
            return False

        def ftp_fail():
            raise ConnectionRefusedError(111, "FTP off")

        server._probe_port = probe
        server.connect_ftp = ftp_fail
        server._binloader_queue.reset()

        for _ in range(3):
            result = server.ps4_status()

        self.assertNotIn(server.BINLOADER_PORT, probed,
                         "ps4_status sondou a porta do BinLoader")
        binloader = result["services"]["binloader"]
        self.assertEqual(binloader["state"], "not_checked")
        self.assertNotIn("port_open", binloader)
        self.assertIn("queue", binloader)
        self.assertFalse(binloader["queue"]["busy"])
        self.assertEqual(binloader["queue"]["waiting"], 0)

    def test_7_klog_lock_exclusive(self):
        """Test 7: two Klog captures never connect at the same time."""
        tracker = Tracker()

        def create(_addr, timeout=None):
            tracker.open()
            return FakeKlogSocket(tracker, [b"linha de log\n"])

        results = []

        def capture():
            results.append(server._klog_snapshot(0.2))

        threads = [threading.Thread(target=capture) for _ in range(2)]
        with self.patch_connect(create):
            for t in threads:
                t.start()
            for t in threads:
                t.join(5)

        self.assertFalse(any(t.is_alive() for t in threads), "deadlock no Klog")
        self.assertEqual(tracker.max_active, 1, "duas conexoes Klog simultaneas")
        self.assertEqual(tracker.opened, 2)
        self.assertTrue(all(r == ["linha de log"] for r in results))

        # lock busy: read does not block forever and can warn
        self.assertTrue(server._KLOG_LOCK.acquire(timeout=0))
        self._lock_held = True
        self.assertEqual(server._klog_read(0.1, wait=0.05), b"")
        with self.assertRaises(server.KlogBusy):
            server._klog_read(0.1, wait=0.05, raise_on_busy=True)


    def test_7b_launch_captures_klog_with_lock(self):
        """Teste 7 (cont.): ps4_launch_app captura os logs da abertura."""
        orig_build = server._build_payload
        orig_capture = server._klog_capture_locked
        orig_payload_log = server._last_launch_from_payload_log
        orig_probe = server._probe_port
        server._build_payload = lambda mode, tid, *a, **k: b"elf-fake"
        server._klog_capture_locked = (
            lambda seconds, max_bytes=200_000: b"spawnApp\nEXEC /app0/eboot.bin\n"
        )
        server._last_launch_from_payload_log = lambda: {
            "launch_rv": "0x6000140C", "app_id": "0x6000140C", "tail": ["MCP: LaunchApp rv=0x6000140C"]
        }
        server._probe_port = lambda port, timeout=1.5: True
        try:
            with self.patch_connect(lambda _addr, timeout=None: FakeSocket()):
                result = server.ps4_launch_app("BREW00083", watch_seconds=3)
        finally:
            server._build_payload = orig_build
            server._klog_capture_locked = orig_capture
            server._last_launch_from_payload_log = orig_payload_log
            server._probe_port = orig_probe

        self.assertTrue(result["klog_capture"])
        self.assertEqual(result["transmission"], "sent")
        self.assertTrue(any("spawnApp" in line for line in result["console_log"]))
        self.assertTrue(result["app_started"])
        self.assertTrue(result["console_responsive"])
        self.assertEqual(result["payload_log"]["app_id"], "0x6000140C")
        self.assertFalse(server._KLOG_LOCK.locked(), "Klog lock was not released")


class TestRegression(BaseCase):
    def test_8_tools_registered(self):
        """Test 8: all 16 tools stay registered in FastMCP."""
        tools = asyncio.run(server.mcp.list_tools())
        names = {t.name for t in tools}
        expected = {
            "ps4_status", "ps4_list_directory", "ps4_list_apps", "ps4_upload_pkg",
            "ps4_list_pkgs", "ps4_delete_pkg", "ps4_rpi_status", "ps4_rpi_install",
            "ps4_rpi_jobs", "ps4_delete_app", "ps4_install_pkg", "ps4_launch_app",
            "ps4_uninstall_app", "ps4_kill_app", "ps4_send_payload", "ps4_klog",
        }
        self.assertEqual(expected - names, set(), "tools disappeared")
        self.assertEqual(len(tools), 16)

    def test_9_signatures_preserved(self):
        """Teste 8 (cont.): public tool parameters unchanged."""
        sig = inspect.signature(server.ps4_install_pkg)
        self.assertEqual(list(sig.parameters), ["local_path", "reinstall"])
        sig = inspect.signature(server.ps4_launch_app)
        self.assertEqual(list(sig.parameters), ["title_id", "watch_seconds"])
        sig = inspect.signature(server.ps4_klog)
        self.assertEqual(list(sig.parameters), ["duration", "max_lines"])
        sig = inspect.signature(server.ps4_send_payload)
        self.assertEqual(list(sig.parameters), ["local_path"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
