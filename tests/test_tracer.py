import os
import sys
import tempfile
import unittest
from pathlib import Path

from powercut.engine.tracer import trace


@unittest.skipUnless(sys.platform == "linux", "requires Linux tracing")
class TracerTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.data = self.root / "orders"
        self.data.write_text("old")

    def run_code(self, src, stop=None, timeout=4):
        return trace([sys.executable, "-IB", "-c", src], self.root, stop, timeout)

    def test_buffered_crash_and_prefix(self):
        src = """print("stdout")
with open("orders") as f:
    f.read()
with open("orders", "w") as f:
    f.write("new")
    f.write("er")
"""
        result = self.run_code(src)
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(result["stdout"], "stdout\n")
        events = result["events"]
        self.assertEqual([e["op"] for e in events], ["open_trunc", "write", "close"])
        self.assertTrue(all(e["phase"] == "exit" and e["path"] == "orders" for e in events))
        self.assertEqual(events[1]["bytes"], 5)
        for i, expected in enumerate(["", "newer", "newer"], 1):
            self.data.write_text("old")
            replay = self.run_code(src, events[:i])
            self.assertEqual(replay["status"], "killed", replay)
            self.assertEqual(self.data.read_text(), expected)
        self.assertEqual(self.run_code("pass", events)["status"], "diverged")
        self.assertEqual(self.run_code(src.replace("new", "N"), events)["status"], "diverged")

    def test_descriptor_paths(self):
        result = self.run_code("""import os
f = os.open('orders', os.O_RDWR)
os.writev(f,[b'a',b'b'])
os.pwrite(f,b'X',1)
os.fsync(f)
os.ftruncate(f, 2)
os.fdatasync(f)
os.close(f)
os.truncate('orders', 1)
os.replace('orders', 'renamed')
os.unlink('renamed')
""")
        self.assertEqual(result["status"], "complete", result)
        events = result["events"]
        self.assertEqual([e["op"] for e in events], [
            "writev", "pwrite", "fsync", "ftruncate", "fdatasync", "close",
            "truncate", "rename", "unlink"])
        self.assertEqual(events[1]["offset"], 1)
        self.assertEqual(events[-2]["src"], "orders")
        self.assertEqual(events[-2]["path"], "renamed")

    def test_limits(self):
        self.assertEqual(self.run_code("import time; time.sleep(5)", timeout=.2)["status"], "timeout")
        self.assertEqual(self.run_code("raise Exception()")["status"], "error")
        self.assertEqual(self.run_code("import os; os.fork()")["status"], "unsupported")
        mapping = self.run_code("import mmap; f=open('orders','r+b'); mmap.mmap(f.fileno(),0)")
        self.assertEqual(mapping["status"], "unsupported", mapping)

    def test_ignored_io(self):
        result = self.run_code("""import os, sys
print('stderr', file=sys.stderr)
print('stdout')
try:
    os.unlink("missing")
except FileNotFoundError:
    pass
""")
        self.assertEqual(result["stdout"], "stdout\n")
        self.assertEqual(result["events"], [])

    def test_generated_temporary_file(self):
        src = """import os, tempfile
with tempfile.NamedTemporaryFile(dir='.', prefix='.orders-', suffix='.tmp', delete=False) as f:
    f.write(b'new')
os.replace(f.name, 'orders')
"""
        result = self.run_code(src)
        self.assertEqual(result["status"], "complete", result)
        self.assertTrue(result["paths"]["<tmp:1>"].startswith(".orders-"))
        events = result["events"]
        self.assertEqual(events[-1]["src"], "<tmp:1>")
        self.assertEqual(events[-1]["path"], "orders")
        self.data.write_text("old")
        replay = self.run_code(src, events)
        self.assertEqual(replay["status"], "killed", replay)
        self.assertNotEqual(replay["paths"], result["paths"])
        self.assertEqual(replay["events"], events)

    def test_preserve_real_names(self):
        (self.root / "tmpabcdefgh").touch()
        result = self.run_code("""import os
os.unlink('tmpabcdefgh')
open('tmpabcdefgh', 'x').close()
open('tmp12345678', 'w').close()
""")
        self.assertEqual(result["status"], "complete", result)
        self.assertFalse(result["paths"])
        self.assertEqual({e["path"] for e in result["events"]}, {"tmpabcdefgh", "tmp12345678"})

    def test_rollback_journal_keeps_name(self):
        result = self.run_code("""import sqlite3
db = sqlite3.connect('orders.sqlite3')
db.execute('pragma journal_mode=delete')
db.execute('create table orders(id integer)')
db.close()
""")
        self.assertEqual(result["status"], "complete", result)
        self.assertFalse(result["paths"])
        self.assertIn("orders.sqlite3-journal", {e["path"] for e in result["events"]})

    def test_environment(self):
        from unittest.mock import patch
        with patch.dict(os.environ, POWERCUT_TEST_SECRET="fake"):
            result = self.run_code("import os; assert 'POWERCUT_TEST_SECRET' not in os.environ")
        self.assertEqual(result["status"], "complete", result)


import pytest


def test_sandbox_env_var_pins_the_mode(monkeypatch):
    """CI pins the sandbox: on a Docker-capable runner, `auto` is not "real ptrace"."""
    from powercut.sandbox import Sandbox, SandboxError, local_available

    monkeypatch.setenv("POWERCUT_SANDBOX", "local")
    ok, detail = local_available()
    if not ok:
        with pytest.raises(SandboxError):
            Sandbox()
        return
    assert Sandbox().mode == "local", detail


def test_unknown_sandbox_env_is_rejected(monkeypatch):
    from powercut.sandbox import Sandbox, SandboxError

    monkeypatch.setenv("POWERCUT_SANDBOX", "kubernetes")
    with pytest.raises(SandboxError):
        Sandbox()
