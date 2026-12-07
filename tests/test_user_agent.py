import io
import json
import os
import re
import socket
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from fake_server import FakeServer
from helpers import HERE, IsolatedCase, pv
from test_login import AUTH, TOKEN, approved, authorize_ok

ROOT = os.path.join(HERE, "..")
REFUSED = "PingVoice refused the request (HTTP 403). If this keeps happening, update the PingVoice plugin."


def run(argv):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        code = pv.main(argv)
    return code, out.getvalue()


class UserAgentTest(IsolatedCase):
    def assert_ua(self, request, agent):
        ua = request["headers"]["user-agent"]
        self.assertTrue(ua.startswith("PingVoice/%s (" % pv.VERSION), ua)
        self.assertIn(agent, ua)
        self.assertNotIn("urllib", ua)

    def test_speak_sends_a_pingvoice_user_agent(self):
        pv.save_agent("codex", key="k")
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            run(["--agent", "codex", "speak", "hi"])
        self.assert_ua(srv.requests[0], "codex")

    def test_hook_sends_a_pingvoice_user_agent(self):
        pv.save_agent("claude-code", key="k")
        with FakeServer() as srv, mock.patch("sys.stdin", io.StringIO("{}")):
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            run(["--agent", "claude-code", "hook", "needs-input"])
        self.assert_ua(srv.requests[0], "claude-code")

    def test_both_login_requests_send_a_pingvoice_user_agent(self):
        with FakeServer(routes={AUTH: [authorize_ok()], TOKEN: [approved()]}) as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            with mock.patch.object(pv, "_sleep", lambda s: None):
                run(["--agent", "hermes", "login"])
        self.assertEqual([r["path"] for r in srv.requests], [AUTH, TOKEN])
        for request in srv.requests:
            self.assert_ua(request, "hermes")

    def test_a_cloudflare_style_403_gets_one_clear_line(self):
        pv.save_agent("codex", key="k")
        with FakeServer(routes={"/api/notify": [(403, "<html>Error 1010</html>")]}) as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run(["--agent", "codex", "speak", "hi"])
        self.assertEqual((code, out.strip()), (1, REFUSED))

    def test_login_reports_a_403_block_page_clearly(self):
        with FakeServer(routes={AUTH: [(403, "<html>Error 1010</html>")]}) as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run(["--agent", "codex", "login"])
        self.assertEqual((code, out.strip()), (1, REFUSED))

    def test_a_json_403_from_the_api_is_not_called_a_block(self):
        pv.save_agent("codex", key="k")
        with FakeServer(routes={"/api/notify": [(403, {"message": "Forbidden"})]}) as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run(["--agent", "codex", "speak", "hi"])
        self.assertEqual(out.strip(), "Error: HTTP 403")

    def test_hook_stays_silent_on_a_403(self):
        pv.save_agent("codex", key="k")
        with FakeServer(routes={"/api/notify": [(403, "<html>x</html>")]}) as srv, \
                mock.patch("sys.stdin", io.StringIO("{}")):
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run(["--agent", "codex", "hook", "needs-input"])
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
