import json
import os
import stat
import sys
import unittest
from unittest import mock

from helpers import IsolatedCase, pv, run_main


class SettingsTest(IsolatedCase):
    def test_project_env_beats_environment_beats_file(self):
        pv.save_agent("codex", key="file-key")
        pv.save_shared(name="FileName", voice="FileVoice")
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual((s.key, s.key_source, s.name, s.voice), ("file-key", "config", "FileName", "FileVoice"))

        os.environ.update(PINGVOICE_API_KEY="env-key", PINGVOICE_USER_NAME="EnvName", PINGVOICE_API_VOICE_ID="EnvVoice")
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual((s.key, s.key_source, s.name, s.voice), ("env-key", "env", "EnvName", "EnvVoice"))

        self.write_project_env("PINGVOICE_API_KEY=proj-key\nPINGVOICE_USER_NAME=ProjName\nPINGVOICE_API_VOICE_ID=ProjVoice\n")
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual((s.key, s.key_source, s.name, s.voice), ("proj-key", "project", "ProjName", "ProjVoice"))

    def test_no_key_anywhere(self):
        s = pv.load_settings("codex", self.project_dir)
        self.assertIsNone(s.key)
        self.assertIsNone(s.key_source)

    def test_origin_ignores_shell_environment_but_honours_project_env(self):
        os.environ["PINGVOICE_ORIGIN"] = "Shell"
        self.assertEqual(pv.load_settings("codex", self.project_dir).origin, "Codex")
        self.assertEqual(pv.load_settings("claude-code", self.project_dir).origin, "Claude Code")
        self.assertEqual(pv.load_settings("hermes", self.project_dir).origin, "Hermes")
        self.assertEqual(pv.load_settings("generic", self.project_dir).origin, "Agent")
        self.write_project_env("PINGVOICE_ORIGIN=MyProject\n")
        self.assertEqual(pv.load_settings("codex", self.project_dir).origin, "MyProject")

    def test_notify_url_from_base_url_and_legacy_api_url(self):
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual(s.base_url, "https://pingvoice.io")
        self.assertEqual(s.notify_url, "https://pingvoice.io/api/notify")
        os.environ["PINGVOICE_BASE_URL"] = "http://localhost:9"
        self.assertEqual(pv.load_settings("codex", self.project_dir).notify_url, "http://localhost:9/api/notify")
        os.environ["PINGVOICE_API_URL"] = "http://legacy/x"
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual(s.notify_url, "http://legacy/x")
        self.assertEqual(s.base_url, "http://localhost:9")

    @unittest.skipIf(sys.platform == "win32", "POSIX modes")
    def test_file_is_created_with_mode_600(self):
        pv.save_agent("codex", key="k")
        path = os.path.join(self.config_dir, "config.json")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.config_dir).st_mode), 0o700)

    def test_saving_one_agent_keeps_the_others(self):
        pv.save_agent("codex", key="a", briefings=True)
        pv.save_agent("hermes", key="b")
        pv.save_shared(name="Chris")
        pv.save_agent("codex", key="a2")
        with open(os.path.join(self.config_dir, "config.json")) as f:
            data = json.load(f)
        self.assertEqual(data["agents"]["codex"], {"key": "a2", "briefings": True})
        self.assertEqual(data["agents"]["hermes"]["key"], "b")
        self.assertEqual(data["name"], "Chris")

    def test_corrupt_file_reads_as_empty_and_status_says_so(self):
        os.makedirs(self.config_dir)
        with open(os.path.join(self.config_dir, "config.json"), "w") as f:
            f.write("{not json")
        s = pv.load_settings("codex", self.project_dir)
        self.assertIsNone(s.key)
        code, out = run_main(["--agent", "codex", "status"])
        self.assertEqual(code, 0)
        self.assertIn("signed_in: no", out)
        self.assertIn("config: unreadable", out)

    def test_env_parser_handles_quotes_export_and_comments(self):
        text = (
            "# comment\n\n"
            "A=plain\n"
            "export B=exported\n"
            "C=\"double quoted\"\n"
            "D='single quoted'\n"
            "  E = spaced  \n"
            "F=value # trailing\n"
            "G=\"has # hash\"\n"
            "garbage line\n"
        )
        self.assertEqual(pv.parse_env(text), {
            "A": "plain", "B": "exported", "C": "double quoted", "D": "single quoted",
            "E": "spaced", "F": "value", "G": "has # hash",
        })

    def test_config_set_and_logout(self):
        pv.save_agent("codex", key="k")
        self.assertEqual(pv.main(["--agent", "codex", "config", "set", "briefings", "on"]), 0)
        self.assertEqual(pv.main(["--agent", "codex", "config", "set", "name", "Chris"]), 0)
        self.assertEqual(pv.main(["--agent", "codex", "config", "set", "voice", "Puck"]), 0)
        s = pv.load_settings("codex", self.project_dir)
        self.assertEqual((s.briefings, s.name, s.voice), (True, "Chris", "Puck"))
        self.assertEqual(pv.main(["--agent", "codex", "logout"]), 0)
        self.assertIsNone(pv.load_settings("codex", self.project_dir).key)
        self.assertEqual(pv.load_settings("codex", self.project_dir).name, "Chris")

    def test_briefings_accepts_only_a_real_true(self):
        for value, expected in ((True, True), ("false", False), ("off", False), ("true", False), (1, False), (False, False)):
            pv.save_agent("codex", briefings=value)
            self.assertIs(pv.load_settings("codex", self.project_dir).briefings, expected, repr(value))

    def test_an_unreadable_settings_file_is_never_rewritten_from_empty(self):
        os.makedirs(os.path.join(self.config_dir, "config.json"))  # open() fails with an OSError, not bad JSON
        for argv in (["config", "set", "briefings", "on"], ["config", "set", "name", "X"], ["logout"]):
            code, out = run_main(["--agent", "codex", *argv])
            self.assertEqual(code, 1, argv)
            self.assertEqual(len(out.strip().splitlines()), 1, out)
            self.assertNotIn("Traceback", out)
        self.assertTrue(os.path.isdir(os.path.join(self.config_dir, "config.json")))

    def test_invalid_json_still_counts_as_corrupt_and_can_be_replaced(self):
        os.makedirs(self.config_dir)
        with open(os.path.join(self.config_dir, "config.json"), "w") as f:
            f.write("{not json")
        self.assertEqual(run_main(["--agent", "codex", "config", "set", "briefings", "on"])[0], 0)
        self.assertTrue(pv.load_settings("codex", self.project_dir).briefings)

    def test_logout_write_failure_is_one_line_and_exit_1(self):
        pv.save_agent("codex", key="abc")
        with mock.patch.object(pv, "_write_json_atomic", side_effect=OSError(30, "Read-only file system")):
            code, out = run_main(["--agent", "codex", "logout"])
        self.assertEqual(code, 1)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIn("Read-only file system", out)

    def test_voice_from_a_project_env_is_cleaned_like_the_name(self):
        self.write_project_env("PINGVOICE_API_VOICE_ID=Puck\n\u2028INJECT" + "x" * 100 + "\n")
        voice = pv.load_settings("codex", self.project_dir).voice
        self.assertEqual(voice, "Puck")
        os.environ["PINGVOICE_API_VOICE_ID"] = "ab\x1b[31mc" + "y" * 100
        self.write_project_env("")
        voice = pv.load_settings("codex", self.project_dir).voice
        self.assertNotIn("\x1b", voice)
        self.assertEqual(len(voice), 60)


if __name__ == "__main__":
    unittest.main()
