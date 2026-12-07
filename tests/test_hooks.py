import io
import os
import socket
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from fake_server import FakeServer
from helpers import SCRIPT, IsolatedCase, pv

HINT = "PingVoice is installed but not signed in. Run the PingVoice setup skill to connect it."


class HookTest(IsolatedCase):
    def run_hook(self, *argv, base_url=None, stdin="{}"):
        """Run the script as the agent would: a real process, stdin piped."""
        env = dict(os.environ)
        if base_url:
            env["PINGVOICE_BASE_URL"] = base_url
        started = time.time()
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--agent", "claude-code", "hook", *argv],
            input=stdin, capture_output=True, text=True, env=env, timeout=30,
        )
        return proc, time.time() - started

    def in_process(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.StringIO("{}")):
            code = pv.main(["--agent", "claude-code", "hook", *argv])
        return code, out.getvalue(), err.getvalue()

    def free_port(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        return port

    def test_hook_exits_0_and_is_silent_when_server_is_down(self):
        os.environ["PINGVOICE_API_KEY"] = "k"
        proc, _ = self.run_hook("session-start", base_url="http://127.0.0.1:%d" % self.free_port())
        self.assertEqual(proc.returncode, 0)
        self.assertEqual((proc.stdout, proc.stderr), ("", ""))

    def test_hook_returns_within_6_seconds_when_server_hangs(self):
        os.environ["PINGVOICE_API_KEY"] = "k"
        hang = socket.socket()
        hang.bind(("127.0.0.1", 0))
        hang.listen(5)  # accepts connections in the kernel, never answers
        self.addCleanup(hang.close)
        proc, elapsed = self.run_hook("needs-input", base_url="http://127.0.0.1:%d" % hang.getsockname()[1])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual((proc.stdout, proc.stderr), ("", ""))
        self.assertLess(elapsed, 6)

    def test_hook_without_key_prints_hint_once_per_day(self):
        first, _ = self.run_hook("session-start")
        second, _ = self.run_hook("needs-input")
        self.assertEqual((first.returncode, first.stdout.strip()), (0, HINT))
        self.assertEqual((second.returncode, second.stdout), (0, ""))
        stamp = os.path.join(self.config_dir, "hint-claude-code.stamp")
        old = time.time() - 25 * 3600
        os.utime(stamp, (old, old))
        third, _ = self.run_hook("session-start")
        self.assertEqual(third.stdout.strip(), HINT)

    def test_hook_sends_a_listed_message_with_the_agent_origin(self):
        os.environ["PINGVOICE_API_KEY"] = "k"
        with FakeServer() as srv:
            proc, _ = self.run_hook("needs-input", base_url=srv.url)
        self.assertEqual((proc.returncode, proc.stdout), (0, ""))
        body = srv.requests[0]["body"]
        self.assertIn(body["message"], pv.HOOK_MESSAGES["needs-input"][0])
        self.assertEqual(body["origin"], "Claude Code")
        self.assertEqual(srv.requests[0]["headers"]["authorization"], "Bearer k")

    def test_session_start_uses_name_when_set(self):
        os.environ["PINGVOICE_API_KEY"] = "k"
        os.environ["PINGVOICE_USER_NAME"] = "Chris"
        named = pv.HOOK_MESSAGES["session-start"][1]
        with FakeServer() as srv, mock.patch.object(pv.random, "choice", side_effect=lambda items: items[-1]):
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            self.in_process("session-start")
        self.assertEqual(srv.requests[0]["body"]["message"], named[-1].format(name="Chris"))
        self.assertIn("Chris", srv.requests[0]["body"]["message"])

    def test_session_start_never_uses_name_variants_without_a_name(self):
        for event in pv.HOOK_MESSAGES:
            plain, _ = pv.HOOK_MESSAGES[event]
            for _ in range(50):
                self.assertIn(pv.pick_message(event, ""), plain)

    def test_context_prints_briefing_only_when_briefings_on(self):
        os.environ["PINGVOICE_API_KEY"] = "k"
        with open(pv.briefing_path(), encoding="utf-8") as f:
            briefing = f.read().rstrip("\n")
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            _, out, _ = self.in_process("session-start", "--context")
            self.assertEqual(out, "")
            pv.save_agent("claude-code", briefings=True)
            _, out, _ = self.in_process("session-start", "--context")
            self.assertEqual(out.strip(), briefing)
            _, out, _ = self.in_process("session-start")
            self.assertEqual(out, "")
            _, out, _ = self.in_process("needs-input", "--context")
            self.assertEqual(out, "")

    def test_hook_exits_0_with_corrupt_settings_file(self):
        os.makedirs(self.config_dir)
        with open(os.path.join(self.config_dir, "config.json"), "w") as f:
            f.write("{not json")
        proc, _ = self.run_hook("session-start", "--context")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertEqual(proc.stdout.strip(), HINT)
        os.environ["PINGVOICE_API_KEY"] = "k"
        proc, _ = self.run_hook("session-start", "--context", base_url="http://127.0.0.1:%d" % self.free_port())
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))

    def test_hook_exits_0_when_the_stamp_cannot_be_written(self):
        # config dir path is a file, so nothing can be created under it
        with open(self.config_dir, "w") as f:
            f.write("x")
        proc, _ = self.run_hook("session-start")
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        self.assertEqual(proc.stdout.strip(), HINT)
