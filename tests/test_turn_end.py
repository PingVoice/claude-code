"""`hook turn-end`: speak the 🔊 line of the agent's final message (Codex Stop hook)."""
import io
import json
import os
import socket
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from fake_server import FakeServer
from helpers import SCRIPT, IsolatedCase, pv

REPLY = 'Fixed the login page.\n\n---\n🔊 "pleased: The login page works again. Nothing needed from you."'


def stop_payload(message):
    """A Codex Stop hook payload; message None leaves the field out."""
    payload = {
        "session_id": "s1", "turn_id": "t1", "transcript_path": None, "cwd": "/tmp",
        "hook_event_name": "Stop", "model": "m", "permission_mode": "default",
        "stop_hook_active": False,
    }
    if message is not None:
        payload["last_assistant_message"] = message
    return json.dumps(payload)


class ExtractTest(IsolatedCase):
    def test_takes_the_last_of_several_lines(self):
        text = '🔊 "calm: first"\nmore text\n🔊 "pleased: second one."\n'
        self.assertEqual(pv.extract_briefing(text), "pleased: second one.")

    def test_accepts_curly_quotes_markdown_and_spacing(self):
        self.assertEqual(pv.extract_briefing('---\n  **🔊 “warm: All done.”**  '), "warm: All done.")
        self.assertEqual(pv.extract_briefing('🔊️ "dry: Quoted "inner" words."'),
                         'dry: Quoted "inner" words.')

    def test_only_the_final_non_blank_line_counts(self):
        self.assertEqual(pv.extract_briefing('text\n---\n🔊 "calm: last."\n\n  \n'), "calm: last.")
        self.assertIsNone(pv.extract_briefing('🔊 "calm: not last."\nand then some more text'))
        self.assertIsNone(pv.extract_briefing('🔊 "calm: first"\nmore text\n🔊 "pleased: second one." trailing'))

    def test_a_quoted_line_is_not_a_briefing(self):
        self.assertIsNone(pv.extract_briefing('The user wrote:\n> 🔊 "dry: Not mine."'))

    def test_a_line_inside_a_fenced_block_is_not_a_briefing(self):
        self.assertIsNone(pv.extract_briefing('Example:\n```\n---\n🔊 "calm: example"\n```'))
        self.assertIsNone(pv.extract_briefing('Example:\n```text\n🔊 "calm: unclosed example"'))
        self.assertIsNone(pv.extract_briefing('~~~\n🔊 "calm: tilde fence"'))
        self.assertEqual(pv.extract_briefing('```\ncode\n```\n🔊 "calm: after a closed block."'),
                         "calm: after a closed block.")

    def test_the_on_demand_confirmation_format_is_ignored(self):
        self.assertIsNone(pv.extract_briefing('Done.\n---\nSpoken: "calm: already spoken on demand."'))

    def test_codex_skill_and_briefing_agree_on_the_confirmation_format(self):
        base = os.path.join(os.path.dirname(SCRIPT), os.pardir)
        for rel in ("skills/speak/SKILL.md", "briefing-codex.md"):
            with open(os.path.join(base, rel), encoding="utf-8") as f:
                self.assertIn('Spoken: "<', f.read(), rel)

    def test_nothing_without_a_speaker_line(self):
        self.assertIsNone(pv.extract_briefing("All done, no briefing here."))
        self.assertIsNone(pv.extract_briefing('Say 🔊 "x" mid-sentence is not a briefing line.'))
        self.assertIsNone(pv.extract_briefing('🔊 ""'))
        self.assertIsNone(pv.extract_briefing(""))

    def test_caps_over_long_text(self):
        text = '🔊 "pleased: %s"' % ("word " * 300)
        spoken = pv.extract_briefing(text)
        self.assertLessEqual(len(spoken), 600)
        self.assertTrue(spoken.startswith("pleased: word word"))


class TurnEndHookTest(IsolatedCase):
    def in_process(self, stdin, agent="codex"):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.StringIO(stdin)):
            code = pv.main(["--agent", agent, "hook", "turn-end"])
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        super().setUp()
        os.environ["PINGVOICE_API_KEY"] = "k"

    def test_turn_end_gives_the_network_call_a_3_second_timeout(self):
        pv.save_agent("codex", briefings=True)
        with mock.patch.object(pv, "send", return_value=(True, "")) as send:
            self.in_process(stop_payload(REPLY))
        self.assertEqual(send.call_args[1]["timeout"], 3)

    def test_sends_only_the_briefing_when_briefings_on(self):
        pv.save_agent("codex", briefings=True)
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            result = self.in_process(stop_payload(REPLY))
        self.assertEqual(result, (0, "", ""))
        self.assertEqual(len(srv.requests), 1)
        body = srv.requests[0]["body"]
        self.assertEqual(body["message"], "pleased: The login page works again. Nothing needed from you.")
        self.assertEqual(body["origin"], "Codex")

    def test_briefings_off_sends_nothing(self):
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            result = self.in_process(stop_payload(REPLY))
        self.assertEqual(result, (0, "", ""))
        self.assertEqual(srv.requests, [])

    def test_missing_message_or_bad_payload_sends_nothing(self):
        pv.save_agent("codex", briefings=True)
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            for stdin in (stop_payload(None), json.dumps({"last_assistant_message": None}),
                          stop_payload("No speaker line."), "not json", "[1, 2]", ""):
                self.assertEqual(self.in_process(stdin), (0, "", ""))
        self.assertEqual(srv.requests, [])

    def test_no_key_prints_nothing(self):
        del os.environ["PINGVOICE_API_KEY"]
        pv.save_agent("codex", briefings=True)
        self.assertEqual(self.in_process(stop_payload(REPLY)), (0, "", ""))

    def test_exits_0_and_is_silent_when_server_is_down(self):
        pv.save_agent("codex", briefings=True)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        env = dict(os.environ, PINGVOICE_BASE_URL="http://127.0.0.1:%d" % port)
        proc = subprocess.run([sys.executable, SCRIPT, "--agent", "codex", "hook", "turn-end"],
                              input=stop_payload(REPLY), capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))


class CodexBriefingTest(IsolatedCase):
    def context(self, agent):
        os.environ["PINGVOICE_API_KEY"] = "k"
        pv.save_agent(agent, briefings=True)
        out = io.StringIO()
        with FakeServer() as srv, redirect_stdout(out), mock.patch("sys.stdin", io.StringIO("{}")):
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            pv.main(["--agent", agent, "hook", "session-start", "--context"])
        return out.getvalue()

    def test_codex_briefing_ends_with_the_speaker_line_and_never_runs_speak(self):
        with open(pv.briefing_path(), encoding="utf-8") as f:
            shared = f.read().split("\n## Order of work")[0]
        text = self.context("codex")
        self.assertTrue(text.startswith(shared))
        delivery = text[len(shared):]
        self.assertIn("🔊", delivery)
        self.assertIn("Do not run the PingVoice speak skill", delivery)
        self.assertNotIn("Speak first", delivery)

    def test_other_agents_keep_the_speak_skill_delivery(self):
        with open(pv.briefing_path(), encoding="utf-8") as f:
            briefing = f.read().rstrip("\n")
        self.assertEqual(self.context("hermes").rstrip("\n"), briefing)
        self.assertIn("Speak first", briefing)


class ConfigSetWriteFailureTest(IsolatedCase):
    def test_read_only_settings_directory_prints_one_line_and_exits_1(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(pv, "_write_json_atomic", side_effect=OSError(30, "Read-only file system")), \
                redirect_stdout(out), redirect_stderr(err):
            code = pv.main(["--agent", "codex", "config", "set", "briefings", "on"])
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue(), "")
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("Error: could not save PingVoice settings"))
        self.assertIn("Read-only file system", lines[0])
