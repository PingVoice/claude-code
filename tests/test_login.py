import os
import socket
import stat
import unittest
from unittest import mock

from helpers import IsolatedCase, pv, run_main

AUTH = "/api/agent/authorize"
TOKEN = "/api/agent/token"
SECRET = "plain-sanctum-token-XYZ"
DEVICE_CODE = "d" * 64
PENDING = (400, {"error": "authorization_pending"})


def authorize_ok(expires_in=600, interval=3):
    return (200, {
        "device_code": DEVICE_CODE,
        "user_code": "KDRT-4827",
        "verification_uri": "{base}/connect",
        "verification_uri_complete": "{base}/connect?code=KDRT-4827",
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
        return run_main(["--agent", "codex", "login", *extra])

    def test_login_prints_link_and_code_and_saves_key_after_approval(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, PENDING, approved()]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "Open this link to connect PingVoice:",
            srv.url + "/connect?code=KDRT-4827",
            "Code: KDRT-4827",
            "Waiting for approval...",
            "Connected as Codex on %s." % socket.gethostname(),
        ])
        self.assertEqual(srv.requests[0]["body"], {"agent": "codex", "device_name": socket.gethostname()})
        self.assertEqual(self.sleeps, [3, 3])
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, SECRET)

    def test_login_never_prints_the_token_or_device_code(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, approved()]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        code2, out2 = self.run_login(srv, "--no-wait")
        for text in (out, out2):
            self.assertNotIn(SECRET, text)
            self.assertNotIn(DEVICE_CODE, text)

    def test_denied_exits_2(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, (400, {"error": "access_denied"})]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        self.assertEqual(code, 2)
        self.assertIsNone(pv.load_settings("codex", self.project_dir).key)

    def test_server_reported_expiry_exits_3(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [(400, {"error": "expired_token"})]}
        srv = self.serve(routes=routes)
        code, _ = self.run_login(srv)
        self.assertEqual(code, 3)

    def test_expired_exits_3_without_polling_past_expiry(self):
        routes = {AUTH: [authorize_ok(expires_in=10, interval=3)], TOKEN: [PENDING]}
        srv = self.serve(routes=routes)
        code, _ = self.run_login(srv)
        self.assertEqual(code, 3)
        self.assertEqual(len([r for r in srv.requests if r["path"] == TOKEN]), 4)
        self.assertLessEqual(self.t, 1000.0 + 10)

    def test_existing_environment_key_skips_sign_in(self):
        os.environ["PINGVOICE_API_KEY"] = "env-key"
        srv = self.serve()
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "An API key is already set in your environment, so sign-in is not needed.")
        self.assertEqual(srv.requests, [])

    def test_project_env_key_skips_sign_in(self):
        self.write_project_env("PINGVOICE_API_KEY=proj-key\n")
        srv = self.serve()
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(srv.requests, [])

    def test_no_wait_then_resume_completes(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, approved()]}
        srv = self.serve(routes=routes)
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
            srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [answer]})
            self.run_login(srv, "--no-wait")
            self.assertTrue(os.path.exists(path))
            code, _ = self.run_login(srv, "--resume")
            self.assertEqual(code, expected)
            self.assertFalse(os.path.exists(path))

    def test_resume_after_wall_clock_expiry_exits_3_without_polling(self):
        srv = self.serve(routes={AUTH: [authorize_ok(expires_in=600)]})
        self.run_login(srv, "--no-wait")
        self.t += 601
        code, _ = self.run_login(srv, "--resume")
        self.assertEqual(code, 3)
        self.assertEqual([r["path"] for r in srv.requests], [AUTH])

    def test_resume_without_pending_exits_1(self):
        srv = self.serve()
        code, out = self.run_login(srv, "--resume")
        self.assertEqual(code, 1)
        self.assertEqual(srv.requests, [])

    def test_network_error_during_polling_is_retried(self):
        routes = {AUTH: [authorize_ok()], TOKEN: ["drop", PENDING, "drop", approved()]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(len(self.sleeps), 3)

    def test_authorize_failure_exits_1(self):
        srv = self.serve(routes={AUTH: [(429, {"message": "Too Many Attempts."})]})
        code, out = self.run_login(srv)
        self.assertEqual(code, 1)

    # ---- hardening

    def assert_stopped_on_bad_link(self, body):
        srv = self.serve(routes={AUTH: [(200, body)]})
        code, out = self.run_login(srv)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "The server returned an unexpected sign-in link, so sign-in was stopped.")
        self.assertFalse(os.path.exists(os.path.join(self.config_dir, "pending-codex.json")))

    def test_link_on_another_host_is_refused(self):
        body = authorize_ok()[1]
        body["verification_uri_complete"] = "https://evil.example/connect?code=KDRT-4827"
        self.assert_stopped_on_bad_link(body)

    def test_link_on_another_scheme_is_refused(self):
        body = authorize_ok()[1]
        body["verification_uri_complete"] = "https://127.0.0.1/connect"
        self.assert_stopped_on_bad_link(body)

    def test_control_characters_in_code_or_link_are_refused(self):
        for field, value in (("user_code", "KD\x1b[2JRT"), ("verification_uri_complete", "{base}/c\nonnect")):
            body = authorize_ok()[1]
            body[field] = value
            self.assert_stopped_on_bad_link(body)

    def test_control_characters_in_device_name_are_refused(self):
        bad = (200, {"token": SECRET, "agent": "codex", "device_name": "pc\x1b[31m"})
        srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [bad]})
        code, out = self.run_login(srv)
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out)
        self.assertNotIn(SECRET, out)
        self.assertIsNone(pv.load_settings("codex", self.project_dir).key)

    def test_wrong_types_from_authorize_exit_1_cleanly(self):
        for field, value in (("interval", "soon"), ("expires_in", "later"), ("interval", True),
                             ("expires_in", [600]), ("device_code", 5), ("user_code", None)):
            body = authorize_ok()[1]
            body[field] = value
            srv = self.serve(routes={AUTH: [(200, body)]})
            code, out = self.run_login(srv)
            self.assertEqual(code, 1, field)
            self.assertNotIn("Traceback", out)
            self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_non_finite_number_from_authorize_exits_1(self):
        body = authorize_ok()[1]
        body["expires_in"] = float("inf")
        srv = self.serve(routes={AUTH: [(200, body)]})
        code, out = self.run_login(srv)
        self.assertEqual(code, 1)

    def test_bad_token_response_exits_1_and_saves_nothing(self):
        for token in (123, "", None, ["x"], {"a": 1}):
            srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [(200, {"token": token})]})
            code, out = self.run_login(srv)
            self.assertEqual(code, 1, token)
            self.assertNotIn("Traceback", out)
            self.assertIn("Error: the server sent an unexpected sign-in response.", out.splitlines())
            self.assertIsNone(pv.load_settings("codex", self.project_dir).key)
            self.assertFalse(os.path.exists(os.path.join(self.config_dir, "config.json")))

    def test_garbled_responses_during_polling_are_retried(self):
        routes = {AUTH: [authorize_ok()], TOKEN: ["truncated-200", "truncated-500", PENDING, approved()]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertNotIn("Traceback", out)
        self.assertEqual(len(self.sleeps), 3)

    def test_server_errors_and_rate_limits_are_retried(self):
        routes = {AUTH: [authorize_ok()],
                  TOKEN: [(500, {}), (502, {"x": 1}), (429, {"message": "slow down"}), approved()]}
        srv = self.serve(routes=routes)
        code, out = self.run_login(srv)
        self.assertEqual(code, 0)
        self.assertEqual(len(self.sleeps), 3)

    def test_unknown_client_error_exits_1_and_removes_pending(self):
        path = os.path.join(self.config_dir, "pending-codex.json")
        srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [(404, {})]})
        self.run_login(srv, "--no-wait")
        self.assertTrue(os.path.exists(path))
        code, out = self.run_login(srv, "--resume")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(path))

    def test_pending_file_is_private_and_directory_is_700(self):
        os.makedirs(self.config_dir, mode=0o755)
        os.chmod(self.config_dir, 0o755)
        srv = self.serve(routes={AUTH: [authorize_ok()]})
        self.run_login(srv, "--no-wait")
        self.assertEqual(stat.S_IMODE(os.stat(self.config_dir).st_mode), 0o700)
        self.assertEqual([n for n in os.listdir(self.config_dir) if n.endswith(".tmp")], [])

    def test_corrupt_pending_file_is_treated_as_missing(self):
        os.makedirs(self.config_dir)
        path = os.path.join(self.config_dir, "pending-codex.json")
        for content in ('{"device_code": "x", "expires_at": "soon"}', '{"device_code": 5, "expires_at": 1}',
                        '{"device_code": "x", "expires_at": 9999999999, "interval": "no"}', "[]", "{"):
            with open(path, "w") as f:
                f.write(content)
            srv = self.serve()
            code, out = self.run_login(srv, "--resume")
            self.assertEqual(code, 1, content)
            self.assertEqual(srv.requests, [])

    def test_no_wait_and_resume_cannot_be_combined(self):
        srv = self.serve()
        with self.assertRaises(SystemExit) as cm:
            self.run_login(srv, "--no-wait", "--resume")
        self.assertEqual(cm.exception.code, 2)

    def test_save_failure_prints_one_line_and_exits_1(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [approved()]}
        srv = self.serve(routes=routes)
        with mock.patch.object(pv, "save_agent", side_effect=PermissionError(13, "Permission denied")):
            code, out = self.run_login(srv)
        self.assertEqual(code, 1)
        self.assertIn("Signed in, but the key could not be saved: Permission denied. Run setup again.", out.splitlines())
        self.assertNotIn("Traceback", out)
        self.assertNotIn(SECRET, out)

    def test_token_with_control_characters_is_rejected_before_saving(self):
        for token in ("abc\r", "ab\x00c", "ab c", "ab\u00e9c"):
            srv = self.serve(routes={AUTH: [authorize_ok()], TOKEN: [(200, {"token": token})]})
            code, out = self.run_login(srv)
            self.assertEqual(code, 1, repr(token))
            self.assertIsNone(pv.load_settings("codex", self.project_dir).key)
            self.assertFalse(os.path.exists(os.path.join(self.config_dir, "config.json")))

    def test_blocking_login_leaves_a_pending_file_so_resume_works_after_a_kill(self):
        def kill(seconds):
            raise KeyboardInterrupt

        routes = {AUTH: [authorize_ok()], TOKEN: [PENDING, approved()]}
        srv = self.serve(routes=routes)
        with mock.patch.object(pv, "_sleep", kill), self.assertRaises(KeyboardInterrupt):
            self.run_login(srv)
        self.assertTrue(os.path.exists(os.path.join(self.config_dir, "pending-codex.json")))
        code, out = self.run_login(srv, "--resume")
        self.assertEqual(code, 0)
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, SECRET)

    def test_save_failure_message_survives_exceptions_without_strerror(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [approved()]}
        srv = self.serve(routes=routes)
        with mock.patch.object(pv, "save_agent", side_effect=RuntimeError("boom")):
            code, out = self.run_login(srv)
        self.assertEqual(code, 1)
        self.assertIn("Signed in, but the key could not be saved: boom. Run setup again.", out.splitlines())

    def test_no_wait_saves_the_pending_file_before_showing_the_link(self):
        srv = self.serve(routes={AUTH: [authorize_ok()]})
        with mock.patch.object(pv, "_write_pending", side_effect=PermissionError(13, "Permission denied")):
            code, out = self.run_login(srv, "--no-wait")
        self.assertEqual(code, 1)
        self.assertNotIn("connect?code", out)
        self.assertNotIn("Code:", out)

    def test_certificate_failure_during_login_has_its_own_message(self):
        import ssl
        import urllib.error
        error = urllib.error.URLError(ssl.SSLCertVerificationError(1, "bad"))
        srv = self.serve()
        with mock.patch.object(pv._opener(), "open", side_effect=error):
            code, out = self.run_login(srv)
        self.assertEqual(code, 1)
        self.assertIn("could not verify the server's certificate", out)

    def test_settings_file_is_mode_600_after_login(self):
        routes = {AUTH: [authorize_ok()], TOKEN: [approved()]}
        srv = self.serve(routes=routes)
        self.run_login(srv)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.config_dir, "config.json")).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.config_dir).st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
