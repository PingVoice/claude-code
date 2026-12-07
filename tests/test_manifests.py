"""Codex and Claude Code manifests stay separate and point at real files."""
import json
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PLUGIN = os.path.join(ROOT, "pingvoice")


def load(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def commands(hooks_file):
    """{event: [handler, ...]} from a hooks file."""
    return {
        event: [h for group in groups for h in group["hooks"]]
        for event, groups in hooks_file["hooks"].items()
    }


class CodexManifestTest(unittest.TestCase):
    def setUp(self):
        self.manifest = load(PLUGIN, ".codex-plugin", "plugin.json")

    def test_manifest_names_plugin_and_interface(self):
        self.assertEqual(self.manifest["name"], "pingvoice")
        interface = self.manifest["interface"]
        self.assertEqual(interface["displayName"], "PingVoice")
        self.assertEqual(interface["category"], "Productivity")
        self.assertEqual(
            interface["shortDescription"],
            "Hear your agent: spoken alerts and briefings through PingVoice",
        )

    def test_version_matches_claude_code_manifest(self):
        claude = load(PLUGIN, ".claude-plugin", "plugin.json")
        self.assertEqual(self.manifest["version"], claude["version"])

    def test_manifest_points_at_codex_hooks_and_skills(self):
        self.assertEqual(self.manifest["hooks"], "./hooks/hooks-codex.json")
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, self.manifest["hooks"])))
        self.assertTrue(os.path.isdir(os.path.join(PLUGIN, self.manifest["skills"])))

    def test_codex_hooks_call_launcher_as_codex(self):
        hooks = commands(load(PLUGIN, "hooks", "hooks-codex.json"))
        self.assertEqual(set(hooks), {"SessionStart", "PermissionRequest", "Stop"})
        start, = hooks["SessionStart"]
        self.assertEqual(
            start["command"],
            'sh "${PLUGIN_ROOT}/scripts/run" --agent codex hook session-start --context',
        )
        self.assertFalse(start.get("async", False), "context must be printed synchronously")
        ask, = hooks["PermissionRequest"]
        self.assertEqual(ask["command"], 'sh "${PLUGIN_ROOT}/scripts/run" --agent codex hook needs-input')
        self.assertTrue(ask["async"])
        stop, = hooks["Stop"]
        self.assertEqual(stop["command"], 'sh "${PLUGIN_ROOT}/scripts/run" --agent codex hook turn-end')
        # Sync: Codex kills async hooks still running when `codex exec` exits.
        self.assertFalse(stop.get("async", False))
        self.assertLessEqual(stop["timeout"], 10)

    def test_claude_code_hooks_have_a_hard_timeout(self):
        hooks = load(PLUGIN, "hooks", "hooks.json")["hooks"]
        for event in ("SessionStart", "Notification"):
            entry, = hooks[event][0]["hooks"]
            self.assertEqual(entry["timeout"], 10, event)

    def test_claude_code_hooks_do_not_mention_codex(self):
        text = json.dumps(load(PLUGIN, "hooks", "hooks.json"))
        self.assertNotIn("codex", text)
        self.assertNotIn("${PLUGIN_ROOT}", text)


class CodexMarketplaceTest(unittest.TestCase):
    def test_marketplace_lists_pingvoice_plugin_directory(self):
        market = load(ROOT, ".agents", "plugins", "marketplace.json")
        self.assertEqual(market["name"], "pingvoice")
        entry, = market["plugins"]
        self.assertEqual(entry["name"], "pingvoice")
        path = entry["source"]["path"]
        self.assertTrue(path.startswith("./"))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, path, ".codex-plugin", "plugin.json")))


if __name__ == "__main__":
    unittest.main()
