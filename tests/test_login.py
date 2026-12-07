import io
import os
import socket
import stat
import unittest
from contextlib import redirect_stdout
from unittest import mock

from fake_server import FakeServer
from helpers import IsolatedCase, pv

AUTH = "/api/agent/authorize"
TOKEN = "/api/agent/token"
SECRET = "plain-sanctum-token-XYZ"
DEVICE_CODE = "d" * 64
PENDING = (400, {"error": "authorization_pending"})


def authorize_ok(expires_in=600, interval=3):
    return (200, {
        "device_code": DEVICE_CODE,
        "user_code": "KDRT-4827",
        "verification_uri": "http://x/connect",
        "verification_uri_complete": "http://x/connect?code=KDRT-4827",
        "expires_in": expires_in,
        "interval": interval,
    })


def approved():
    return (200, {"token": SECRET, "agent": "codex", "device_name": socket.gethostname()})


class LoginTest(IsolatedCase):
    def setUp(self):
        super().setUp()
        self.t = 1000.0
        self.sleeps = []

        def fake_sleep(seconds):
            self.sleeps.append(seconds)
            self.t += seconds

        for name, fn in (("_now", lambda: self.t), ("_sleep", fake_sleep)):
            p = mock.patch.object(pv, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def run_login(self, srv, *extra):
        os.environ["PINGVOICE_BASE_URL"] = srv.url
        out = io.StringIO()
        with redirect_stdout(out):
            code = pv.main(["--agent", "codex", "login", *extra])
        return code, out.getvalue()

    def test_login_prints_link_and_code_and_saves_key_after_approval(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, PENDING, approved()]}
        with FakeServer(routes=routes) as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "Open this link to connect PingVoice:",
            "http://x/connect?code=KDRT-4827",
            "Code: KDRT-4827",
            "Waiting for approval...",
            "Connected as Codex on %s." % socket.gethostname(),
        ])
        self.assertEqual(srv.requests[0]["body"], {"agent": "codex", "device_name": socket.gethostname()})
        self.assertEqual(self.sleeps, [3, 3])
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, SECRET)

    def test_login_never_prints_the_token_or_device_code(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, approved()]}
        with FakeServer(routes=routes) as srv:
            code, out = self.run_login(srv)
            code2, out2 = self.run_login(srv, "--no-wait")
        for text in (out, out2):
            self.assertNotIn(SECRET, text)
            self.assertNotIn(DEVICE_CODE, text)

    def test_denied_exits_2(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, (400, {"error": "access_denied"})]}
        with FakeServer(routes=routes) as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 2)
        self.assertIsNone(pv.load_settings("codex", self.project_dir).key)

    def test_server_reported_expiry_exits_3(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [(400, {"error": "expired_token"})]}
        with FakeServer(routes=routes) as srv:
            code, _ = self.run_login(srv)
        self.assertEqual(code, 3)

    def test_expired_exits_3_without_polling_past_expiry(self):
        routes = {AUTH: [authorize_ok(expires_in=10, interval=3)], TOKEN: [PENDING]}
        with FakeServer(routes=routes) as srv:
            code, _ = self.run_login(srv)
        self.assertEqual(code, 3)
        self.assertEqual(len([r for r in srv.requests if r["path"] == TOKEN]), 4)
        self.assertLessEqual(self.t, 1000.0 + 10)

    def test_existing_environment_key_skips_sign_in(self):
        os.environ["PINGVOICE_API_KEY"] = "env-key"
        with FakeServer() as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "An API key is already set in your environment, so sign-in is not needed.")
        self.assertEqual(srv.requests, [])

    def test_project_env_key_skips_sign_in(self):
        self.write_project_env("PINGVOICE_API_KEY=proj-key\n")
        with FakeServer() as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(srv.requests, [])

    def test_no_wait_then_resume_completes(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, approved()]}
        with FakeServer(routes=routes) as srv:
            code, out = self.run_login(srv, "--no-wait")
            self.assertEqual(code, 0)
            self.assertNotIn("Waiting for approval", out)
            path = os.path.join(self.config_dir, "pending-codex.json")
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual([r["path"] for r in srv.requests], [AUTH])
            code, out = self.run_login(srv, "--resume")
        self.assertEqual(code, 0)
        self.assertIn("Connected as Codex", out)
        self.assertFalse(os.path.exists(path))
        self.assertEqual(srv.requests[1]["body"], {"device_code": DEVICE_CODE})
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, SECRET)

    def test_resume_removes_pending_when_denied_or_expired(self):
        path = os.path.join(self.config_dir, "pending-codex.json")
        for answer, expected in (((400, {"error": "access_denied"}), 2), ((400, {"error": "expired_token"}), 3)):
            with FakeServer(routes={AUTH: [authorize_ok()], TOKEN: [answer]}) as srv:
                self.run_login(srv, "--no-wait")
                self.assertTrue(os.path.exists(path))
                code, _ = self.run_login(srv, "--resume")
            self.assertEqual(code, expected)
            self.assertFalse(os.path.exists(path))

    def test_resume_after_wall_clock_expiry_exits_3_without_polling(self):
        with FakeServer(routes={AUTH: [authorize_ok(expires_in=600)]}) as srv:
            self.run_login(srv, "--no-wait")
            self.t += 601
            code, _ = self.run_login(srv, "--resume")
        self.assertEqual(code, 3)
        self.assertEqual([r["path"] for r in srv.requests], [AUTH])

    def test_resume_without_pending_exits_1(self):
        with FakeServer() as srv:
            code, out = self.run_login(srv, "--resume")
        self.assertEqual(code, 1)
        self.assertEqual(srv.requests, [])

    def test_network_error_during_polling_is_retried(self):
        routes = {AUTH: [authorize_ok()], TOKEN: ["drop", PENDING, "drop", approved()]}
        with FakeServer(routes=routes) as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(len(self.sleeps), 3)

    def test_authorize_failure_exits_1(self):
        with FakeServer(routes={AUTH: [(429, {"message": "Too Many Attempts."})]}) as srv:
            code, out = self.run_login(srv)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
