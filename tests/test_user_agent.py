import json
import os
import unittest
from unittest import mock

from helpers import HERE, IsolatedCase, pv, run_main
from test_login import AUTH, TOKEN, approved, authorize_ok

ROOT = os.path.join(HERE, "..")
REFUSED = "PingVoice refused the request (HTTP 403). If this keeps happening, update the PingVoice plugin."


class UserAgentTest(IsolatedCase):
    def assert_ua(self, request, agent):
        ua = request["headers"]["user-agent"]
        self.assertTrue(ua.startswith("PingVoice/%s (" % pv.VERSION), ua)
        self.assertIn(agent, ua)
        self.assertNotIn("urllib", ua)

    def test_speak_sends_a_pingvoice_user_agent(self):
        pv.save_agent("codex", key="k")
        srv = self.serve()
        run_main(["--agent", "codex", "speak", "hi"])
        self.assert_ua(srv.requests[0], "codex")

    def test_hook_sends_a_pingvoice_user_agent(self):
        pv.save_agent("claude-code", key="k")
        srv = self.serve()
        run_main(["--agent", "claude-code", "hook", "needs-input"], stdin="{}")
        self.assert_ua(srv.requests[0], "claude-code")

    def test_both_login_requests_send_a_pingvoice_user_agent(self):
        srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [approved()]})
        with mock.patch.object(pv, "_sleep", lambda s: None):
            run_main(["--agent", "hermes", "login"])
        self.assertEqual([r["path"] for r in srv.requests], [AUTH, TOKEN])
        for request in srv.requests:
            self.assert_ua(request, "hermes")

    def test_a_cloudflare_style_403_gets_one_clear_line(self):
        pv.save_agent("codex", key="k")
        self.serve(routes={"/api/notify": [(403, "<html>Error 1010</html>")]})
        code, out = run_main(["--agent", "codex", "speak", "hi"])
        self.assertEqual((code, out.strip()), (1, REFUSED))

    def test_login_reports_a_403_block_page_clearly(self):
        self.serve(routes={AUTH: [(403, "<html>Error 1010</html>")]})
        code, out = run_main(["--agent", "codex", "login"])
        self.assertEqual((code, out.strip()), (1, REFUSED))

    def test_a_json_403_from_the_api_is_not_called_a_block(self):
        pv.save_agent("codex", key="k")
        self.serve(routes={"/api/notify": [(403, {"message": "Forbidden"})]})
        code, out = run_main(["--agent", "codex", "speak", "hi"])
        self.assertEqual(out.strip(), "Error: HTTP 403")

    def test_hook_stays_silent_on_a_403(self):
        pv.save_agent("codex", key="k")
        self.serve(routes={"/api/notify": [(403, "<html>x</html>")]})
        code, out = run_main(["--agent", "codex", "hook", "needs-input"], stdin="{}")
        self.assertEqual((code, out), (0, ""))


class VersionTest(unittest.TestCase):
    def test_script_version_equals_the_manifests(self):
        with open(os.path.join(ROOT, "pingvoice", ".claude-plugin", "plugin.json")) as f:
            manifest = json.load(f)["version"]
        with open(os.path.join(ROOT, "pingvoice", ".codex-plugin", "plugin.json")) as f:
            codex = json.load(f)["version"]
        self.assertEqual(pv.VERSION, manifest)
        self.assertEqual(pv.VERSION, codex)
        self.assertRegex(pv.VERSION, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
