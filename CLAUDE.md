# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

PingVoice is a Claude Code plugin marketplace that provides text-to-speech audio feedback via the PingVoice API. Audio plays through the browser (PingVoice Dashboard) - no local TTS engine required.

**Key Design Principle:** Fire-and-forget - all hooks send TTS requests and exit immediately, never blocking Claude Code.

## Commands

```bash
# Run the tests (standard library only, fake local server)
python3 -m unittest discover -s tests -v

# Test TTS manually
pingvoice/scripts/run --agent claude-code speak "cheerful: Test message"

# Test plugin loading (from repo root)
claude --plugin-dir pingvoice
```

No build or lint commands.

## Architecture

```
Claude Code Event → Hook (hooks.json) → scripts/run → pingvoice.py hook → PingVoice API → Browser audio
```

**Two-level structure:**
- Repo root (`.claude-plugin/marketplace.json`) - Marketplace manifest listing available plugins
- Repo root (`.agents/plugins/marketplace.json`) - The same marketplace for Codex
- `pingvoice/` directory - The actual plugin with hooks, skills, and scripts

**Key files:**
- `pingvoice/hooks/hooks.json` - Registers Claude Code hooks for SessionStart, Notification
- `pingvoice/.codex-plugin/plugin.json` - Codex manifest; its `hooks` field points at `pingvoice/hooks/hooks-codex.json` (SessionStart, PermissionRequest, Stop, using `${PLUGIN_ROOT}` and `--agent codex`), so neither agent loads the other's hooks
- `pingvoice/scripts/pingvoice.py` - Dependency-free client (stdlib only, Python 3.8+): settings, speak, status, login, hook. Launched through `pingvoice/scripts/run` (`run.cmd` on Windows)
- `pingvoice/briefing.md` - Spoken-briefing guidance printed by `hook session-start --context`
- `pingvoice/briefing-codex.md` - Codex's "Order of work" section, which replaces the one in `briefing.md` for Codex: the model ends its reply with the 🔊 line and the Stop hook (`hook turn-end`) speaks it, because Codex's sandbox blocks the speak skill's network call
- `pingvoice/skills/setup/SKILL.md` - Sign-in and briefings setup
- `pingvoice/skills/speak/SKILL.md` - Skill definition for `/pingvoice:speak` command

## Hook Pattern

Every hook is `pingvoice.py hook <event>`: it reads and discards stdin (except `turn-end`, which takes the 🔊 line from the payload's `last_assistant_message`), gives up on the network after 5 seconds, prints nothing on failure and always exits 0, so it never blocks Claude Code. With no key it prints a one-line sign-in hint at most once a day.

## Environment Variables

`PINGVOICE_API_KEY` - API authentication token (or sign in with the setup skill, which stores a per-agent key in the PingVoice config directory)

Optional: `PINGVOICE_USER_NAME`, `PINGVOICE_API_VOICE_ID`, `PINGVOICE_ORIGIN`

Per-project `.env` files override shell defaults (loaded via `CLAUDE_PROJECT_DIR`).

## Adding New Hooks

1. Add the event to `HOOK_MESSAGES` in `pingvoice/scripts/pingvoice.py` (and a test in `tests/test_hooks.py`)
2. Register in `pingvoice/hooks/hooks.json` using `${CLAUDE_PLUGIN_ROOT}` for paths:
   ```json
   "command": "sh \"${CLAUDE_PLUGIN_ROOT}/scripts/run\" --agent claude-code hook your-event"
   ```
3. Available events: SessionStart, Notification, SubagentStop, Stop, PreToolUse, PostToolUse, UserPromptSubmit
