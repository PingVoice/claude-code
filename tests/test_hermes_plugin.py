"""The Hermes plugin registers two skills and three hooks, and never raises."""
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT / ".hermes-plugin"


def load_plugin():
    spec = importlib.util.spec_from_file_location("pingvoice_hermes_plugin", PLUGIN_DIR / "__init__.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeCtx:
    def __init__(self):
        self.skills = {}
        self.hooks = {}

    def register_skill(self, name, path, description=""):
        if not isinstance(path, pathlib.Path):
            raise AttributeError("register_skill needs a pathlib.Path")
        self.skills[name] = (path, description)

    def register_hook(self, name, callback):
        self.hooks[name] = callback


def completed(stdout="", returncode=0):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")


class ScriptContractTest(unittest.TestCase):
    """The plugin reads `status` output: pin it to what the real script prints."""

    def status_lines(self, config):
        with tempfile.TemporaryDirectory() as tmp:
            if config is not None:
                with open(os.path.join(tmp, "config.json"), "w") as f:
                    json.dump(config, f)
            env = {k: v for k, v in os.environ.items() if not k.startswith("PINGVOICE_")}
            env["PINGVOICE_CONFIG_DIR"] = tmp
            with mock.patch.dict(os.environ, env, clear=True):
                return load_plugin()._status_lines()

    def test_plugin_reads_signed_in_and_briefings_from_the_real_status_output(self):
        lines = self.status_lines({"agents": {"hermes": {"key": "abc123", "briefings": True}}})
        self.assertIn("signed_in: yes", lines)
        self.assertIn("briefings: on", lines)
        lines = self.status_lines(None)
        self.assertIn("signed_in: no", lines)
        self.assertIn("briefings: off", lines)


class HermesPluginTest(unittest.TestCase):
    def setUp(self):
        self.plugin = load_plugin()
        self.ctx = FakeCtx()
        self.plugin.register(self.ctx)

    def calls(self, run, status="briefings: on\n"):
        """Patch subprocess.run; return the list of argument lists it received."""
        seen = []

        def fake(cmd, **kwargs):
            seen.append((cmd, kwargs))
            return completed(status if cmd[-1] == "status" else "")

        run.side_effect = fake
        return seen

    def test_registers_two_skills_with_descriptions(self):
        self.assertEqual(sorted(self.ctx.skills), ["setup", "speak"])
        for name, (path, description) in self.ctx.skills.items():
            self.assertTrue(path.is_file(), path)
            self.assertEqual(path, ROOT / "pingvoice" / "skills" / name / "SKILL.md")
            self.assertTrue(description.startswith(("Speak", "Connect")), description)

    def test_declares_the_hooks_it_registers(self):
        manifest = (PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8")
        for event in self.ctx.hooks:
            self.assertIn("  - %s" % event, manifest)
        self.assertEqual(
            sorted(self.ctx.hooks),
            ["on_human_input_request", "on_session_start", "pre_approval_request", "pre_llm_call"],
        )
        self.assertNotIn("requires_env", manifest)

    def spawned(self, popen):
        seen = []
        popen.side_effect = lambda cmd, **kw: seen.append((cmd, kw))
        return seen

    @mock.patch("subprocess.Popen")
    def test_session_start_is_skipped_on_gateway_and_subagent(self, popen):
        seen = self.spawned(popen)
        hook = self.ctx.hooks["on_session_start"]
        for platform in ("telegram", "discord", "slack", "subagent"):
            hook(session_id="s", model="m", platform=platform)
        self.assertEqual(seen, [])
        for platform in ("cli", "tui", "desktop", "acp", "local", None):
            hook(session_id="s", model="m", platform=platform)
        self.assertEqual(len(seen), 6)
        cmd, kwargs = seen[0]
        self.assertEqual(cmd[1:], ["--agent", "hermes", "hook", "session-start"])

    @mock.patch("subprocess.Popen")
    def test_alert_hooks_are_detached_and_never_wait(self, popen):
        seen = self.spawned(popen)
        self.ctx.hooks["on_session_start"](platform="cli")
        self.ctx.hooks["pre_approval_request"](command="x")
        self.assertEqual(len(seen), 2)
        for _, kw in seen:
            self.assertIs(kw["stdin"], subprocess.DEVNULL)
            self.assertIs(kw["stdout"], subprocess.DEVNULL)
            self.assertIs(kw["stderr"], subprocess.DEVNULL)
            self.assertTrue(kw["start_new_session"])

    @mock.patch("subprocess.Popen")
    def test_needs_input_events_call_the_hook(self, popen):
        seen = self.spawned(popen)
        self.ctx.hooks["on_human_input_request"](kind="clarify", platform="cli")
        self.assertEqual(seen[0][0][1:], ["--agent", "hermes", "hook", "needs-input"])
        # The same prompt can raise both events: speak once.
        self.ctx.hooks["pre_approval_request"](command="rm x", surface="cli")
        self.assertEqual(len(seen), 1)

    @mock.patch("subprocess.Popen")
    def test_needs_input_dedupe_window_is_three_seconds(self, popen):
        seen = self.spawned(popen)
        clock = [100.0]
        with mock.patch("time.monotonic", side_effect=lambda: clock[0]):
            hook = self.ctx.hooks["on_human_input_request"]
            hook(kind="clarify")
            clock[0] = 102.9
            hook(kind="clarify")
            self.assertEqual(len(seen), 1)
            clock[0] = 103.1
            hook(kind="clarify")
            self.assertEqual(len(seen), 2)

    @mock.patch("subprocess.Popen")
    def test_approval_request_alone_calls_the_hook(self, popen):
        seen = self.spawned(popen)
        self.ctx.hooks["pre_approval_request"](command="rm x", surface="cli")
        self.assertEqual(len(seen), 1)

    @mock.patch("subprocess.run")
    def test_pre_llm_call_returns_context_only_on_first_turn_with_briefings_on(self, run):
        seen = self.calls(run)
        hook = self.ctx.hooks["pre_llm_call"]
        briefing = (ROOT / "pingvoice" / "briefing.md").read_text(encoding="utf-8").rstrip("\n")
        self.assertEqual(hook(is_first_turn=True, platform="cli"), {"context": briefing})
        self.assertEqual(seen[0][0][1:], ["--agent", "hermes", "status"])
        self.assertIsNone(hook(is_first_turn=False, platform="cli"))
        self.assertIsNone(hook(is_first_turn=True, platform="subagent"))
        self.assertEqual(len(seen), 1)  # later turns and subagents never ask

        self.calls(run, status="signed_in: yes\nbriefings: off\n")
        self.assertIsNone(hook(is_first_turn=True, platform="cli"))

    @mock.patch("subprocess.run")
    def test_briefing_context_names_the_user_when_status_has_a_name(self, run):
        self.calls(run, status="signed_in: yes\nbriefings: on\nname: Chris\nvoice:\n")
        hook = self.ctx.hooks["pre_llm_call"]
        briefing = (ROOT / "pingvoice" / "briefing.md").read_text(encoding="utf-8").rstrip("\n")
        self.assertEqual(hook(is_first_turn=True, platform="cli"),
                         {"context": briefing + "\nThe user's name is Chris."})
        self.calls(run, status="signed_in: yes\nbriefings: on\nname:\n")
        self.assertEqual(hook(is_first_turn=True, platform="cli"), {"context": briefing})

    @mock.patch("subprocess.run")
    def test_pre_llm_call_gives_no_briefing_on_gateways(self, run):
        self.calls(run, status="signed_in: yes\nbriefings: on\n")
        hook = self.ctx.hooks["pre_llm_call"]
        for platform in ("telegram", "discord", "slack"):
            self.assertIsNone(hook(is_first_turn=True, platform=platform))
        self.assertIsNotNone(hook(is_first_turn=True, platform="cli"))

    @mock.patch("subprocess.run")
    def test_not_signed_in_returns_the_hint_once(self, run):
        self.calls(run, status="signed_in: no\nkey: not valid, expired\nbriefings: on\n")
        hook = self.ctx.hooks["pre_llm_call"]
        hint = "PingVoice is installed but not signed in. Run the PingVoice setup skill to connect it."
        self.assertEqual(hook(is_first_turn=True, platform="cli"), {"context": hint})
        self.assertIsNone(hook(is_first_turn=True, platform="cli"))
        self.assertIsNone(hook(is_first_turn=False, platform="cli"))

    @mock.patch("subprocess.run")
    def test_hook_failures_never_raise(self, run):
        for failure in (
            OSError("no launcher"),
            subprocess.TimeoutExpired("run", 6),
            RuntimeError("boom"),
        ):
            run.side_effect = failure
            with mock.patch("subprocess.Popen", side_effect=failure):
                self.ctx.hooks["on_session_start"](platform="cli")
                self.ctx.hooks["on_human_input_request"](kind="sudo", platform="cli")
                self.ctx.hooks["pre_approval_request"](command="x")
            self.assertIsNone(self.ctx.hooks["pre_llm_call"](is_first_turn=True, platform="cli"))
        run.side_effect = None
        run.return_value = completed("error\n", returncode=1)
        self.assertIsNone(self.ctx.hooks["pre_llm_call"](is_first_turn=True, platform="cli"))

    @mock.patch("subprocess.run")
    def test_missing_briefing_file_never_raises(self, run):
        self.calls(run)
        with mock.patch("builtins.open", side_effect=OSError("gone")):
            self.assertIsNone(self.ctx.hooks["pre_llm_call"](is_first_turn=True, platform="cli"))

    def test_skill_registration_failure_does_not_stop_hooks(self):
        ctx = FakeCtx()
        ctx.register_skill = mock.Mock(side_effect=RuntimeError("nope"))
        with self.assertLogs(self.plugin.log, "WARNING"):
            self.plugin.register(ctx)
        self.assertIn("on_session_start", ctx.hooks)

    def test_launcher_exists(self):
        self.assertTrue(os.path.isfile(self.plugin._launcher()))


if __name__ == "__main__":
    unittest.main()
