import json
import os
from unittest import mock

from helpers import IsolatedCase, pv, run_main


class CodexModeTest(IsolatedCase):
    def test_switching_modes_controls_all_hooks_and_preserves_other_agents(self):
        os.environ["PINGVOICE_API_KEY"] = "test"
        pv.save_agent("hermes", briefings=True)
        cmd = ["--agent", "codex"]
        payload = json.dumps({"last_assistant_message": '🔊 "warm: This is a test message for Codex."'})
        for mode, count in [("assistant", 3), ("on-demand", 0), ("notifications", 2)]:
            self.assertEqual(run_main(cmd + ["config", "set", "mode", mode])[0], 0)
            with mock.patch.object(pv, "send") as send:
                code, context = run_main(cmd + ["hook", "session-start", "--context"])
                self.assertEqual(code, 0)
                self.assertEqual(bool(context), mode == "assistant")
                run_main(cmd + ["hook", "needs-input"])
                run_main(cmd + ["hook", "turn-end"], stdin=payload)
                self.assertEqual(send.call_count, count)
            self.assertTrue(pv.load_settings("hermes").briefings)

    def test_on_demand_preserves_manual_speech_and_saved_key(self):
        pv.save_agent("codex", key="test", briefings=True)
        server = self.serve()
        cmd = ["--agent", "codex"]
        self.assertEqual(run_main(cmd + ["config", "set", "mode", "on-demand"])[0], 0)
        status = run_main(cmd + ["status"])[1]
        self.assertIn("notifications: off", status)
        self.assertIn("briefings: off", status)
        self.assertEqual(run_main(cmd + ["speak", "test"])[0], 0)
        self.assertEqual(server.requests[-1]["body"]["message"], "test")

    def test_reject_invalid_modes_and_other_agents(self):
        for agent, mode in [("codex", "all"), ("hermes", "assistant")]:
            self.assertEqual(run_main(["--agent", agent, "config", "set", "mode", mode])[0], 1)
            self.assertFalse(pv.load_settings(agent).briefings)
