"""Every agent's guidance speaks a one-sentence heads-up before the work starts."""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # also runs as tests.test_heads_up
from helpers import pv  # noqa: E402

PLUGIN = Path(__file__).resolve().parent.parent / "pingvoice"
STYLE = (PLUGIN / "output-styles" / "tts-summary.md").read_text(encoding="utf-8")
SPEAK = (PLUGIN / "skills" / "speak" / "SKILL.md").read_text(encoding="utf-8")


def section(text, heading):
    """The body under a heading of any level, up to the next heading."""
    match = re.search(r"^#+ %s.*\n([\s\S]*?)(?=^#|\Z)" % re.escape(heading), text, re.M)
    return match.group(1).strip()


class HeadsUpTextTest(unittest.TestCase):
    def test_every_agent_gets_the_same_heads_up_section(self):
        expected = section(STYLE, "Heads-up")
        self.assertIn("about 20 words", expected)
        self.assertIn("no 🔊 line", expected)
        self.assertIn("before reading files or running anything else", expected)
        self.assertIn("carry on with the work", expected)
        for agent in ("codex", "hermes"):
            with self.subTest(agent):
                self.assertEqual(section(pv.briefing_text(agent), "Heads-up"), expected)

    def test_order_of_work_starts_with_the_heads_up(self):
        for name, text in (("style", STYLE), ("codex", pv.briefing_text("codex")), ("hermes", pv.briefing_text("hermes"))):
            with self.subTest(name):
                first = re.search(r"^1\. (.*)$", section(text, "Order of work"), re.M).group(1)
                self.assertIn("heads-up", first)

    def test_speak_skill_asks_no_confirmation_for_a_heads_up(self):
        self.assertIn("heads-up spoken at the start of a task needs no confirmation line", SPEAK)


if __name__ == "__main__":
    unittest.main()
