import os
import re
import unittest

from helpers import HERE

SCRIPTS = os.path.join(HERE, "..", "pingvoice", "scripts")
SKILLS = os.path.join(HERE, "..", "pingvoice", "skills")


def read_bytes(*parts):
    with open(os.path.join(*parts), "rb") as f:
        return f.read()


class LineEndingTest(unittest.TestCase):
    def test_run_cmd_is_crlf_on_every_line(self):
        data = read_bytes(SCRIPTS, "run.cmd")
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertGreater(data.count(b"\r\n"), 5)

    def test_posix_launcher_has_no_carriage_returns(self):
        self.assertNotIn(b"\r", read_bytes(SCRIPTS, "run"))

    def test_gitattributes_pins_the_line_endings(self):
        text = read_bytes(HERE, "..", ".gitattributes").decode()
        for rule in ("*.cmd text eol=crlf", "pingvoice/scripts/run text eol=lf", "*.py text eol=lf", "*.md text eol=lf"):
            self.assertIn(rule, text.splitlines())


class SkillPermissionTest(unittest.TestCase):
    def allowed(self, skill):
        text = read_bytes(SKILLS, skill, "SKILL.md").decode()
        return re.search(r"^allowed-tools: (.*)$", text, re.M).group(1)

    def test_setup_allows_only_the_subcommands_it_uses(self):
        rules = self.allowed("setup")
        for sub in ("status", "login", "config set", "speak"):
            self.assertIn("--agent * %s" % sub, rules)
        self.assertNotIn('run" --agent *)', rules)
        self.assertNotIn("run --agent *)", rules)
        self.assertNotIn("logout", rules)


if __name__ == "__main__":
    unittest.main()
