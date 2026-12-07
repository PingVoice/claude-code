"""INSTALL.md is safe to fetch, matches the manifests' version, and names only real commands."""
import contextlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # also runs as tests.test_install_md
from helpers import pv  # noqa: E402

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

    def test_a_summary_is_detectable_and_the_exact_file_is_fetchable(self):
        version, = set(manifest_versions().values())
        lines = self.text.rstrip("\n").splitlines()
        self.assertEqual(lines[-1], "<!-- pingvoice-install-end v%s -->" % version)
        self.assertIn("curl -fsSL https://pingvoice.io/install.md -o <temp file>", self.text)
        self.assertIn("summary", self.text.split("## 1.")[0])

    def test_the_launcher_search_is_limited_to_the_agents_own_folder(self):
        self.assertNotRegex(self.text, r'find "\$HOME/\.claude" "\$HOME/\.codex"')
        self.assertIn("1.0.x", self.text)
        self.assertIn("Windows has not been tested", self.text)
        self.assertIn("already added is fine", self.text)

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


def fallback_block():
    """The other-agents shell block from INSTALL.md (the one that runs git clone)."""
    blocks = re.findall(r"^```sh\n(.*?)^```", read(INSTALL_MD), re.M | re.S)
    block, = [b for b in blocks if "git clone" in b]
    return block


FAKE_GIT_FAILS = "#!/bin/sh\necho git-called >> \"$GIT_LOG\"\necho 'fatal: unable to access' >&2\nexit 128\n"
# Stands in for a clone of the release: copies this checkout to the last argument.
FAKE_GIT_CLONES = "#!/bin/sh\necho git-called >> \"$GIT_LOG\"\nfor last; do :; done\ncp -R \"$REPO\" \"$last\"\n"


@unittest.skipIf(os.name == "nt", "POSIX shell block")
class FallbackCopyBlockTest(unittest.TestCase):
    """Run INSTALL.md's other-agents block in a scratch HOME with a fake git."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home")
        self.tmpdir = os.path.join(tmp.name, "tmp")
        self.bin = os.path.join(tmp.name, "bin")
        self.git_log = os.path.join(tmp.name, "git.log")
        for d in (self.home, self.tmpdir, self.bin):
            os.makedirs(d)
        self.skills = os.path.join(self.home, ".agents", "skills")

    def run_block(self, fake_git):
        git = os.path.join(self.bin, "git")
        with open(git, "w") as f:
            f.write(fake_git)
        os.chmod(git, 0o755)
        env = {"HOME": self.home, "TMPDIR": self.tmpdir, "GIT_LOG": self.git_log,
               "REPO": os.path.abspath(ROOT), "PATH": self.bin + os.pathsep + os.environ["PATH"]}
        return subprocess.run(["sh", "-c", fallback_block()], env=env, cwd=self.home,
                              capture_output=True, text=True, timeout=60)

    def write_skill(self, name, text):
        os.makedirs(os.path.join(self.skills, name, "scripts"), exist_ok=True)
        with open(os.path.join(self.skills, name, "SKILL.md"), "w") as f:
            f.write(text)
        with open(os.path.join(self.skills, name, "scripts", "run"), "w") as f:
            f.write("old launcher\n")

    def snapshot(self):
        found = {}
        for root, _, files in os.walk(self.skills):
            for name in files:
                path = os.path.join(root, name)
                with open(path, encoding="utf-8", errors="replace") as f:
                    found[os.path.relpath(path, self.skills)] = f.read()
        return found

    def git_called(self):
        return os.path.exists(self.git_log)

    def assert_installed(self):
        for name in ("speak", "setup"):
            folder = os.path.join(self.skills, name)
            self.assertEqual(read(folder, "SKILL.md"), read(PLUGIN, "skills", name, "SKILL.md"))
            run = os.path.join(folder, "scripts", "run")
            self.assertTrue(os.access(run, os.X_OK), run)
            self.assertEqual(read(folder, "scripts", "pingvoice.py"), read(PLUGIN, "scripts", "pingvoice.py"))
            self.assertTrue(os.path.isfile(os.path.join(folder, "scripts", "run.cmd")))
        self.assertEqual(os.listdir(self.tmpdir), [], "temporary files left behind")

    def test_failed_clone_exits_non_zero_and_keeps_the_existing_install(self):
        self.write_skill("speak", "PingVoice speak skill\n")
        self.write_skill("setup", "PingVoice setup skill\n")
        before = self.snapshot()
        proc = self.run_block(FAKE_GIT_FAILS)
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(self.git_called())
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(os.listdir(self.tmpdir), [], "temporary files left behind")

    def test_failed_clone_on_a_fresh_home_leaves_no_empty_folders(self):
        proc = self.run_block(FAKE_GIT_FAILS)
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.skills, "speak")))
        self.assertFalse(os.path.exists(os.path.join(self.skills, "setup")))

    def test_clone_installs_skills_with_their_scripts(self):
        proc = self.run_block(FAKE_GIT_CLONES)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_installed()
        # The launcher sits where the skills look for it: scripts/ next to SKILL.md.
        status = subprocess.run(["sh", os.path.join(self.skills, "setup", "scripts", "run"), "--agent", "generic",
                                 "status"], env={"HOME": self.home, "PATH": os.environ["PATH"],
                                                 "PINGVOICE_CONFIG_DIR": os.path.join(self.home, "cfg")},
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("agent: generic", status.stdout)

    def test_update_replaces_an_older_pingvoice_install(self):
        self.write_skill("speak", "PingVoice speak skill, old\n")
        self.write_skill("setup", "PingVoice setup skill, old\n")
        proc = self.run_block(FAKE_GIT_CLONES)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_installed()

    def test_empty_leftover_folders_are_replaced(self):
        os.makedirs(os.path.join(self.skills, "speak"))
        os.makedirs(os.path.join(self.skills, "setup"))
        proc = self.run_block(FAKE_GIT_CLONES)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assert_installed()

    def test_another_skill_with_the_same_name_stops_before_any_change(self):
        self.write_skill("speak", "A different speak skill\n")
        before = self.snapshot()
        proc = self.run_block(FAKE_GIT_CLONES)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("another skill", proc.stdout + proc.stderr)
        self.assertFalse(self.git_called())
        self.assertEqual(self.snapshot(), before)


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
