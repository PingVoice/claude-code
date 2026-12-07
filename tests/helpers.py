import importlib.util
import io
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from fake_server import FakeServer

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "pingvoice", "scripts", "pingvoice.py")

_spec = importlib.util.spec_from_file_location("pingvoice_script", SCRIPT)
pv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pv)


def run_main(argv, stdin=None):
    """Run pv.main in-process (stdin defaults to empty). Returns (code, output)
    where output is stdout and stderr together: what a person would see."""
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out), mock.patch("sys.stdin", io.StringIO(stdin or "")):
        code = pv.main(list(argv))
    return code, out.getvalue()


def run_script(*argv, env=None, stdin="", text=True):
    """Run the script as a real process (for what only a process can show: exit
    code, silence, encoding). `env` entries are added to the current environment."""
    return subprocess.run(
        [sys.executable, SCRIPT, *argv], input=stdin if text else stdin.encode("utf-8"),
        capture_output=True, text=text, env=dict(os.environ, **(env or {})), timeout=30,
    )


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def dead_url():
    """A base URL nothing listens on."""
    return "http://127.0.0.1:%d" % free_port()


class IsolatedCase(unittest.TestCase):
    """Temp config dir and project dir; no inherited PINGVOICE_* variables."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config_dir = os.path.join(self._tmp.name, "cfg")
        self.project_dir = os.path.join(self._tmp.name, "proj")
        os.makedirs(self.project_dir)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("PINGVOICE_", "CLAUDE_PROJECT_DIR", "XDG_CONFIG_HOME"))}
        env["PINGVOICE_CONFIG_DIR"] = self.config_dir
        env["CLAUDE_PROJECT_DIR"] = self.project_dir
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_project_env(self, text):
        with open(os.path.join(self.project_dir, ".env"), "w") as f:
            f.write(text)

    def serve(self, **kwargs):
        """Start a fake server for this test and point PINGVOICE_BASE_URL at it."""
        server = FakeServer(**kwargs)
        server.__enter__()
        self.addCleanup(server.__exit__, None, None, None)
        os.environ["PINGVOICE_BASE_URL"] = server.url
        return server
