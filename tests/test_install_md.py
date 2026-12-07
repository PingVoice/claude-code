"""INSTALL.md is safe to fetch, matches the manifests' version, and names only real commands."""
import contextlib
import io
import json
import os
import re
import shlex
import unittest

from helpers import pv

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PLUGIN = os.path.join(ROOT, "pingvoice")
INSTALL_MD = os.path.join(ROOT, "INSTALL.md")
SKILLS = [os.path.join(PLUGIN, "skills", name, "SKILL.md") for name in ("setup", "speak")]
SUBCOMMANDS = ("speak", "status", "login", "logout", "config", "hook")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def manifest_versions():
    """{manifest: version} for every manifest that carries the plugin version."""
    market, = json.loads(read(ROOT, ".claude-plugin", "marketplace.json"))["plugins"]
    hermes = re.search(r"^version:\s*(\S+)\s*$", read(ROOT, ".hermes-plugin", "plugin.yaml"), re.M)
    return {
        "claude-code plugin.json": json.loads(read(PLUGIN, ".claude-plugin", "plugin.json"))["version"],
        "claude-code marketplace.json": market["version"],
        "codex plugin.json": json.loads(read(PLUGIN, ".codex-plugin", "plugin.json"))["version"],
        "hermes plugin.yaml": hermes.group(1) if hermes else None,
    }


def code_snippets(text):
    """Every line of every fenced block, and every inline code span outside them."""
    snippets = []
    outside = []
    for i, part in enumerate(re.split(r"^```[^\n]*\n", text, flags=re.M)):
        # Odd parts sit inside a fence; the fence ends at the next ``` line.
        if i % 2:
            block, _, rest = part.partition("```")
            snippets.extend(line for line in block.splitlines() if line.strip())
            outside.append(rest)
        else:
            outside.append(part)
    for part in outside:
        snippets.extend(re.findall(r"`([^`\n]+)`", part))
    return snippets


def script_commands(text):
    """(argv, full) for each pingvoice.py command named in the text.

    A full invocation names the launcher and `--agent <id>` and must parse as
    written. A short form starts with a subcommand (`login --no-wait`,
    `config set briefings on`) and may leave out required arguments, because
    prose also names a command family (`config set`, the `speak` skill).
    """
    commands = []
    for snippet in code_snippets(text):
        snippet = snippet.replace("<agent-id>", "generic").replace("<id>", "generic")
        match = re.search(r"--agent\s+(\S+)\s+(.+)$", snippet)
        if match and match.group(2).startswith("<"):
            continue  # a template such as `--agent <agent-id> <subcommand>`
        if match:
            commands.append((["--agent", match.group(1)] + shlex.split(match.group(2)), True))
        elif snippet.split(" ", 1)[0] in SUBCOMMANDS:
            commands.append((shlex.split(snippet), False))
    return commands


class InstallMdTest(unittest.TestCase):
    def setUp(self):
        self.text = read(INSTALL_MD)

    def test_install_md_contains_no_curl_pipe_shell(self):
        pipe_to_shell = re.compile(r"\|\s*(sudo\s+)?(sh|bash|zsh|iex|python3?|node)\b", re.I)
        for line in self.text.splitlines():
            self.assertIsNone(pipe_to_shell.search(line), line)
        for snippet in code_snippets(self.text):
            self.assertNotRegex(snippet, r"(^|\s|;|&&)sudo\s", snippet)

    def test_install_md_names_the_same_version_as_the_manifests(self):
        version, = set(manifest_versions().values())
        tags = re.findall(r"\bv\d+\.\d+\.\d+\b", self.text)
        self.assertTrue(tags, "INSTALL.md pins no release tag")
        self.assertEqual(set(tags), {"v" + version})
        bare = re.findall(r"(?<![\w.])\d+\.\d+\.\d+\b", self.text)
        self.assertEqual(set(bare) - {version}, set(), "every version in INSTALL.md is the release")

    def test_only_the_fallback_download_is_pinned(self):
        # A pinned marketplace stays on its tag through the agent's own update command.
        native = [s for s in code_snippets(self.text)
                  if re.match(r"(claude|codex) plugin marketplace add |hermes plugins install ", s)]
        self.assertEqual(len(native), 3, native)
        for snippet in native:
            self.assertNotRegex(snippet, r"@|#|--ref", snippet)
        pinned = [s for s in code_snippets(self.text) if re.search(r"\bv\d+\.\d+\.\d+\b", s)]
        self.assertEqual(len(pinned), 1, pinned)
        self.assertRegex(pinned[0], r"^git clone .*--branch v\d+\.\d+\.\d+ ")

    def test_every_command_referenced_exists(self):
        parser = pv.build_parser()
        install_commands = set()
        for path in [INSTALL_MD] + SKILLS:
            commands = script_commands(read(path))
            self.assertTrue(commands, path)
            for argv, full in commands:
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    try:
                        args = parser.parse_args(argv)
                    except SystemExit:
                        error = err.getvalue()
                        if full or "the following arguments are required" not in error:
                            self.fail("%s: `%s` is rejected: %s" % (path, " ".join(argv), error.strip()))
                        continue
                if path == INSTALL_MD:
                    self.assertTrue(full, "INSTALL.md names `%s` without the launcher" % " ".join(argv))
                    install_commands.add(" ".join(argv[2:4]) if args.command == "login" else args.command)
        self.assertEqual(install_commands, {"status", "login --no-wait", "login --resume", "config", "speak"})


class ManifestVersionTest(unittest.TestCase):
    def test_all_manifests_share_one_version(self):
        versions = manifest_versions()
        self.assertEqual(len(set(versions.values())), 1, versions)
        self.assertRegex(next(iter(versions.values())), r"^\d+\.\d+\.\d+$")

    def test_marketplace_is_not_described_as_claude_code_only(self):
        market = json.loads(read(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertNotIn("Claude Code plugins", market["metadata"]["description"])


if __name__ == "__main__":
    unittest.main()
