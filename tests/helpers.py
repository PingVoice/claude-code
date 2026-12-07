import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "pingvoice", "scripts", "pingvoice.py")

_spec = importlib.util.spec_from_file_location("pingvoice_script", SCRIPT)
pv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pv)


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
