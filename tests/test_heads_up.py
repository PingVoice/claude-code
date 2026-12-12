"""Every agent's guidance speaks a one-sentence heads-up before the work starts."""
import os
import re
import unittest

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pingvoice")
STYLE = ("output-styles", "tts-summary.md")
BRIEFING = ("briefing.md",)
CODEX = ("briefing-codex.md",)
SPEAK = ("skills", "speak", "SKILL.md")


def read(parts):
    with open(os.path.join(PLUGIN, *parts), encoding="utf-8") as f:
        return f.read()


def shared_briefing():
    return read(BRIEFING).split("\n## Order of work")[0]


def first_step_of_order_of_work(text):
    section = re.split(r"^#+ Order of work.*$", text, maxsplit=1, flags=re.M)[1]
    return re.search(r"^1\. (.*)$", section, re.M).group(1)


class HeadsUpTextTest(unittest.TestCase):
    def test_style_and_shared_briefing_have_a_heads_up_section(self):
        for name, text in (("style", read(STYLE)), ("shared briefing", shared_briefing())):
            with self.subTest(name):
                self.assertRegex(text, r"(?m)^#+ Heads-up$")
                self.assertIn("about 20 words", text)

    def test_order_of_work_starts_with_the_heads_up(self):
        for parts in (STYLE, BRIEFING, CODEX):
            with self.subTest("/".join(parts)):
                self.assertIn("heads-up", first_step_of_order_of_work(read(parts)))

    def test_codex_still_leaves_the_end_briefing_to_the_hook(self):
        self.assertIn("Do not run the PingVoice speak skill or its command for the briefing", read(CODEX))

    def test_heads_up_has_no_speaker_line(self):
        for parts in (STYLE, BRIEFING, CODEX):
            with self.subTest("/".join(parts)):
                self.assertIn("no 🔊 line", read(parts))

    def test_speak_skill_lists_the_heads_up(self):
        when = read(SPEAK).split("## When to Use")[1].split("\n## ")[0]
        self.assertIn("about to do", when)


if __name__ == "__main__":
    unittest.main()
