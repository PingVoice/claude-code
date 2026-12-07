# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

PingVoice gives coding agents a voice through the PingVoice API: one repo serves as a plugin for Claude Code, Codex and Hermes, and as a speak skill for any other agent that reads Agent Skills. Audio plays in the PingVoice dashboard, desktop app or phone app - no local TTS engine required.

`INSTALL.md` is the front door: an agent-readable runbook that users point their agent at ("Install PingVoice by following https://pingvoice.io/install.md"; pingvoice.io serves this file from `master`). Keep it short, imperative and safe: no `sudo`, no shell profile edits, no API key handling, nothing piped into a shell.

**Key Design Principle:** Fire-and-forget - every hook sends its request and exits, never blocking the agent.

## Commands

```bash
# Run the tests (standard library only, fake local server)
python3 -m unittest discover -s tests -v

# The same on the oldest supported Python
uv run --python 3.8 -m unittest discover -s tests

# Test TTS manually
pingvoice/scripts/run --agent claude-code speak "cheerful: Test message"

# Test plugin loading (from repo root)
claude --plugin-dir pingvoice
```

No build or lint commands.

## Architecture

```
Agent event → hook (per-agent wiring) → scripts/run → pingvoice.py hook → PingVoice API → dashboard / apps
```

**Layout:**
- `.claude-plugin/marketplace.json` - Claude Code marketplace listing the plugin
- `.agents/plugins/marketplace.json` - The same marketplace for Codex
- `.hermes-plugin/` - Hermes plugin (`plugin.yaml`, `__init__.py`); Hermes installs the whole repo to `~/.hermes/plugins/claude-code/` and the plugin calls `pingvoice/scripts/run --agent hermes`
- `pingvoice/` - The plugin itself: manifests, hooks, skills, scripts
- `INSTALL.md` - The agent-readable install runbook (see above)

**Key files:**
- `pingvoice/hooks/hooks.json` - Claude Code hooks: SessionStart, Notification
- `pingvoice/.codex-plugin/plugin.json` - Codex manifest; its `hooks` field points at `pingvoice/hooks/hooks-codex.json` (SessionStart, PermissionRequest, Stop, using `${PLUGIN_ROOT}` and `--agent codex`), so neither agent loads the other's hooks
- `pingvoice/scripts/pingvoice.py` - Dependency-free client (stdlib only, Python 3.8+): settings, speak, status, login, config set, logout, hook. Launched through `pingvoice/scripts/run` (`run.cmd` on Windows)
- `pingvoice/briefing.md` - Spoken-briefing guidance printed by `hook session-start --context` (Codex, Hermes); Claude Code uses `pingvoice/output-styles/tts-summary.md` instead
- `pingvoice/briefing-codex.md` - Codex's "Order of work" section, which replaces the one in `briefing.md` for Codex: the model ends its reply with the 🔊 line and the Stop hook (`hook turn-end`) speaks it, because Codex's sandbox blocks the speak skill's network call
- `pingvoice/skills/setup/SKILL.md` - Sign-in by link (`login --no-wait`, then `login --resume`) and the briefings question
- `pingvoice/skills/speak/SKILL.md` - Skill definition for `/pingvoice:speak` command

The skills find the launcher at `../../scripts/run` from their folder, or at `scripts/run` inside it when a skill was copied on its own (the "other agents" path in `INSTALL.md`). That copy block is tested in a scratch HOME by `tests/test_install_md.py`: it must change nothing and exit non-zero when the download fails.

## Hook Pattern

Every hook is `pingvoice.py hook <event>`: it reads and discards stdin (except `turn-end`, which takes the 🔊 line from the payload's `last_assistant_message`), limits each network operation to 5 seconds (3 for `turn-end`; this is per operation, not a total deadline), prints nothing on failure and always exits 0. The hard bound is the hook `timeout` (10 seconds) in `hooks/hooks.json` and `hooks/hooks-codex.json`, so a hook never blocks the agent for long. The no-key sign-in hint and the certificate hint are printed by `session-start` only, each at most once a day. The Hermes hooks in `.hermes-plugin/__init__.py` follow the same rule: the greeting and alert start the launcher detached and return at once, the `status` read for briefings has a 6-second timeout, and every exception is swallowed.

## Environment Variables

`PINGVOICE_API_KEY` - API authentication token (or sign in with the setup skill, which stores a per-agent key in the PingVoice config directory)

Optional: `PINGVOICE_USER_NAME`, `PINGVOICE_API_VOICE_ID`, `PINGVOICE_ORIGIN` (project `.env` only), `PINGVOICE_CONFIG_DIR`, `PINGVOICE_BASE_URL` and `PINGVOICE_API_URL` (real environment only, never a project `.env`)

Per-project `.env` files override shell defaults (loaded via `CLAUDE_PROJECT_DIR`, else the current directory).

## Releases

One version everywhere: `pingvoice/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `pingvoice/.codex-plugin/plugin.json`, `.hermes-plugin/plugin.yaml`, the minimum version `INSTALL.md` checks, and the `vX.Y.Z` tag its fallback for other agents clones. `tests/test_install_md.py` fails when they differ. The native installs (Claude Code, Codex, Hermes) are deliberately unpinned so the agents' own update commands keep working; only the fallback clone is pinned. Push the release tag in the same step as the merge to `master`: pingvoice.io serves `INSTALL.md` from `master`, and the fallback clone fails until the tag exists.

## Adding New Hooks

1. Add the event to `HOOK_MESSAGES` in `pingvoice/scripts/pingvoice.py` (and a test in `tests/test_hooks.py`)
2. Register in `pingvoice/hooks/hooks.json` using `${CLAUDE_PLUGIN_ROOT}` for paths:
   ```json
   "command": "sh \"${CLAUDE_PLUGIN_ROOT}/scripts/run\" --agent claude-code hook your-event"
   ```
   and, for Codex, in `pingvoice/hooks/hooks-codex.json` with `${PLUGIN_ROOT}` and `--agent codex`
3. Available events: SessionStart, Notification, SubagentStop, Stop, PreToolUse, PostToolUse, UserPromptSubmit
