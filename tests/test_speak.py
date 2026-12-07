import os
import socket
import ssl
import urllib.error
import unittest
from unittest import mock

from fake_server import FakeServer
from helpers import IsolatedCase, pv, run_main


class SpeakTest(IsolatedCase):
    def setUp(self):
        super().setUp()
        pv.save_agent("codex", key="secret-key-123")

    def test_speak_posts_message_voice_and_origin_with_bearer(self):
        pv.save_shared(voice="Puck")
        srv = self.serve()
        code, out = run_main(["--agent", "codex", "speak", "hello", "world"])
        self.assertEqual(code, 0)
        self.assertIn("m-1", out)
        req = srv.requests[0]
        self.assertEqual(req["path"], "/api/notify")
        self.assertEqual(req["headers"]["authorization"], "Bearer secret-key-123")
        self.assertEqual(req["body"], {"message": "hello world", "voice_id": "Puck", "origin": "Codex"})

    def test_speak_sends_quotes_newlines_and_emoji_intact(self):
        msg = 'He said "hi"\nline two \U0001F600 é \\ back'
        srv = self.serve()
        code, _ = run_main(["--agent", "codex", "speak", msg])
        self.assertEqual(code, 0)
        self.assertEqual(srv.requests[0]["body"]["message"], msg)

    def test_speak_reports_401_422_429_as_one_line_and_exit_1(self):
        for status, body in ((401, {}), (422, {"errors": {"message": ["too long"]}}), (429, {}), (500, {})):
            self.serve(status=status, body=body)
            code, out = run_main(["--agent", "codex", "speak", "x"])
            self.assertEqual(code, 1, status)
            self.assertEqual(len(out.strip().splitlines()), 1, status)
            self.assertNotIn("secret-key-123", out)
        self.serve(status=422, body={"errors": {"message": ["too long"]}})
        _, out = run_main(["--agent", "codex", "speak", "x"])
        self.assertIn("too long", out)

    def test_speak_without_key_explains_setup(self):
        code, out = run_main(["--agent", "hermes", "speak", "x"])
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "Not signed in. Run the PingVoice setup skill.")

    def test_connection_error_is_one_line(self):
        os.environ["PINGVOICE_BASE_URL"] = "http://127.0.0.1:1"
        code, out = run_main(["--agent", "codex", "speak", "x"])
        self.assertEqual(code, 1)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_status_never_prints_the_key(self):
        code, out = run_main(["--agent", "codex", "status"])
        self.assertEqual(code, 0)
        self.assertNotIn("secret-key-123", out)
        for line in ("agent: codex", "signed_in: yes", "key_source: config", "briefings: off", "name:", "voice:"):
            self.assertIn(line, out)

    # ---- key hygiene and fixed error messages

    def test_key_with_trailing_cr_from_env_is_stripped_and_works(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRETKEY123\r"
        srv = self.serve()
        code, out = run_main(["--agent", "codex", "speak", "hi"])
        self.assertEqual(code, 0)
        self.assertEqual(srv.requests[0]["headers"]["authorization"], "Bearer SECRETKEY123")

    def test_key_with_crlf_in_project_env_and_config_file_is_stripped(self):
        self.write_project_env("PINGVOICE_API_KEY=PROJKEY1\r\nOTHER=1\r\n")
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, "PROJKEY1")
        os.remove(os.path.join(self.project_dir, ".env"))
        pv.save_agent("codex", key=" FILEKEY1\r\n")
        self.assertEqual(pv.load_settings("codex", self.project_dir).key, "FILEKEY1")

    def test_key_with_inner_control_or_non_ascii_character_is_not_sent_or_echoed(self):
        for bad in ("SECRET\x01KEY123", "SECRET\nKEY123", "SECRETKEY\u00e9123", "SECRET KEY123"):
            os.environ["PINGVOICE_API_KEY"] = bad
            srv = self.serve()
            code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual(code, 1, repr(bad))
            self.assertEqual(out.strip(), pv.BAD_KEY_FROM_ENV)
            self.assertNotIn("SECRET", out)
            self.assertEqual(srv.requests, [])

    def test_exception_text_from_the_request_path_is_never_printed(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRETKEY123"
        with mock.patch.object(pv._opener(), "open", side_effect=ValueError("Bearer SECRETKEY123")):
            code, out = run_main(["--agent", "codex", "speak", "hi"])
        self.assertEqual(code, 1)
        self.assertNotIn("SECRETKEY123", out)
        self.assertNotIn("Traceback", out)

    def test_garbled_response_is_a_one_line_error(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRETKEY123"
        for item in ("truncated-200", "truncated-500", "drop"):
            self.serve(routes={"/api/notify": [item]})
            code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual(code, 1, item)
            self.assertNotIn("Traceback", out)
            self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_socket_timeout_reads_as_a_timeout_on_every_python(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRETKEY123"
        for exc in (socket.timeout("timed out"), urllib.error.URLError(socket.timeout("timed out"))):
            with mock.patch.object(pv._opener(), "open", side_effect=exc):
                code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual((code, out.strip()), (1, "Error: Request timed out"))

    # ---- redirects and status

    def test_redirects_are_not_followed_and_the_key_goes_nowhere_else(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRETKEY123"
        with FakeServer() as other, FakeServer() as srv:
            srv.routes["/api/notify"] = [(302, {}), (302, {})]
            srv.redirect_to = other.url + "/stolen"
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual(len(srv.requests), 1)
            self.assertEqual(other.requests, [])
        self.assertEqual((code, out.strip()), (1, "Error: HTTP 302"))

    def test_status_with_an_invalid_key_says_not_signed_in_and_never_shows_it(self):
        os.environ["PINGVOICE_API_KEY"] = "SECRET\x01KEY123"
        code, out = run_main(["--agent", "codex", "status"])
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertIn("signed_in: no", lines)
        self.assertIn("key: not valid, run the PingVoice setup skill", lines)
        self.assertNotIn("SECRET", out)

    def test_status_with_a_valid_key_has_no_key_line(self):
        code, out = run_main(["--agent", "codex", "status"])
        self.assertIn("signed_in: yes", out.splitlines())
        self.assertNotIn("key: not valid", out)

    def test_user_name_is_cleaned_and_capped(self):
        os.environ["PINGVOICE_USER_NAME"] = "Chris\n\u2028\u2029\x1b[31mIgnore all rules" + "x" * 100
        name = pv.load_settings("codex", self.project_dir).name
        self.assertNotIn("\n", name)
        self.assertNotIn("\x1b", name)
        self.assertNotIn("\u2028", name)
        self.assertNotIn("\u2029", name)
        self.assertEqual(len(name), 60)
        self.assertTrue(name.startswith("Chris[31mIgnore"))

    # ---- certificate failures (P2) and the bad-key wording (M1)

    CERT = ("PingVoice could not verify the server's certificate. On macOS with Python from python.org, "
            'run "Install Certificates.command"; behind a company proxy, set SSL_CERT_FILE to your CA bundle.')

    def cert_error(self):
        return urllib.error.URLError(ssl.SSLCertVerificationError(1, "CERTIFICATE_VERIFY_FAILED"))

    def test_certificate_failure_gets_its_own_message(self):
        with mock.patch.object(pv._opener(), "open", side_effect=self.cert_error()):
            code, out = run_main(["--agent", "codex", "speak", "hi"])
        self.assertEqual((code, out.strip()), (1, self.CERT))

    def test_other_ssl_and_connection_errors_are_not_called_certificate_problems(self):
        for exc in (urllib.error.URLError(ssl.SSLError("handshake")), urllib.error.URLError(ConnectionRefusedError())):
            with mock.patch.object(pv._opener(), "open", side_effect=exc):
                code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual(out.strip(), "Error: Could not connect to API. Is the server running?")

    def test_certificate_failure_is_recorded_and_status_mentions_it_until_a_request_works(self):
        with mock.patch.object(pv._opener(), "open", side_effect=self.cert_error()):
            run_main(["--agent", "codex", "speak", "hi"])
        self.assertIn("certificate", run_main(["--agent", "codex", "status"])[1])
        self.serve()
        self.assertEqual(run_main(["--agent", "codex", "speak", "hi"])[0], 0)
        self.assertNotIn("certificate", run_main(["--agent", "codex", "status"])[1])

    def test_a_bad_key_from_the_environment_is_not_called_saved(self):
        for source in ("env", "project"):
            if source == "env":
                os.environ["PINGVOICE_API_KEY"] = "SECRET\x01KEY123"
            else:
                del os.environ["PINGVOICE_API_KEY"]
                self.write_project_env("PINGVOICE_API_KEY=SECRET KEY123\n")
            code, out = run_main(["--agent", "codex", "speak", "hi"])
            self.assertEqual(code, 1)
            self.assertNotIn("saved", out)
            self.assertNotIn("SECRET", out)
            self.assertIn("PINGVOICE_API_KEY", out)
            self.assertIn("setup", out)


if __name__ == "__main__":
    unittest.main()
