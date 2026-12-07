import io
import os
import unittest
from contextlib import redirect_stdout

from fake_server import FakeServer
from helpers import IsolatedCase, pv


def run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = pv.main(argv)
    return code, out.getvalue()


class SpeakTest(IsolatedCase):
    def setUp(self):
        super().setUp()
        pv.save_agent("codex", key="secret-key-123")

    def test_speak_posts_message_voice_and_origin_with_bearer(self):
        pv.save_shared(voice="Puck")
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, out = run(["--agent", "codex", "speak", "hello", "world"])
        self.assertEqual(code, 0)
        self.assertIn("m-1", out)
        req = srv.requests[0]
        self.assertEqual(req["path"], "/api/notify")
        self.assertEqual(req["headers"]["authorization"], "Bearer secret-key-123")
        self.assertEqual(req["body"], {"message": "hello world", "voice_id": "Puck", "origin": "Codex"})

    def test_speak_sends_quotes_newlines_and_emoji_intact(self):
        msg = 'He said "hi"\nline two \U0001F600 é \\ back'
        with FakeServer() as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            code, _ = run(["--agent", "codex", "speak", msg])
        self.assertEqual(code, 0)
        self.assertEqual(srv.requests[0]["body"]["message"], msg)

    def test_speak_reports_401_422_429_as_one_line_and_exit_1(self):
        for status, body in ((401, {}), (422, {"errors": {"message": ["too long"]}}), (429, {}), (500, {})):
            with FakeServer(status=status, body=body) as srv:
                os.environ["PINGVOICE_BASE_URL"] = srv.url
                code, out = run(["--agent", "codex", "speak", "x"])
            self.assertEqual(code, 1, status)
            self.assertEqual(len(out.strip().splitlines()), 1, status)
            self.assertNotIn("secret-key-123", out)
        with FakeServer(status=422, body={"errors": {"message": ["too long"]}}) as srv:
            os.environ["PINGVOICE_BASE_URL"] = srv.url
            _, out = run(["--agent", "codex", "speak", "x"])
        self.assertIn("too long", out)

    def test_speak_without_key_explains_setup(self):
        code, out = run(["--agent", "hermes", "speak", "x"])
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "Not signed in. Run the PingVoice setup skill.")

    def test_connection_error_is_one_line(self):
        os.environ["PINGVOICE_BASE_URL"] = "http://127.0.0.1:1"
        code, out = run(["--agent", "codex", "speak", "x"])
        self.assertEqual(code, 1)
        self.assertEqual(len(out.strip().splitlines()), 1)

    def test_status_never_prints_the_key(self):
        code, out = run(["--agent", "codex", "status"])
        self.assertEqual(code, 0)
        self.assertNotIn("secret-key-123", out)
        for line in ("agent: codex", "signed_in: yes", "key_source: config", "briefings: off", "name:", "voice:"):
            self.assertIn(line, out)


if __name__ == "__main__":
    unittest.main()
