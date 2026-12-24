---
name: setup
description: Connect PingVoice to this agent. Use when the user wants to set up, sign in to, or fix PingVoice, when a hook says PingVoice is not signed in, or when the user wants to turn spoken briefings on or off.
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code status), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code login), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code login --no-wait), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code login --resume), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code speak *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code status), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code login), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code login --no-wait), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code login --resume), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code speak *), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code status), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code login), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code login --no-wait), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code login --resume), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code speak *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code status), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code login), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code login --no-wait), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code login --resume), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code speak *)
---

# PingVoice setup

Connect PingVoice to this agent so it can speak aloud in the user's browser (the PingVoice Dashboard).

## Launcher

This SKILL.md sits in `<plugin>/skills/setup/`. The launcher is `<plugin>/scripts/run` (`run.cmd` on Windows without a POSIX shell).

**Find the launcher** relative to the directory containing this SKILL.md: go up two levels and into scripts, so the launcher is `<directory containing this SKILL.md>/../../scripts/run`. If a `scripts` folder sits next to this SKILL.md (the skill was installed on its own), the launcher is `<directory containing this SKILL.md>/scripts/run` instead. Resolve it to an absolute path.

**Claude Code only:** the plugin root is `${CLAUDE_PLUGIN_ROOT}`, so the launcher is exactly `${CLAUDE_PLUGIN_ROOT}/scripts/run` (already resolved to an absolute path in this text). Use that path as written, without `..`: it is what the permission rule matches.

Pass `--agent <agent-id>`, the id of the agent you are running in: `claude-code` for Claude Code, `codex` for Codex, `hermes` for Hermes, `generic` for any other agent.

Every command below is `"<launcher>" --agent <agent-id> <subcommand>`. Never print, log or ask for an API key.

In Codex, the default sandbox blocks the network and the PingVoice settings directory, so run PingVoice commands with escalated permissions (network access and write access to the PingVoice settings directory).

## Steps

1. Run `status`.
   - If it shows `signed_in: yes` with `key_source: env` or `key_source: project`, tell the user their existing API key (from the environment or a project `.env` file) is in use, so no sign-in is needed, and skip to step 3.
   - If it shows `signed_in: yes` with `key_source: config`, they are already connected: skip to step 3.
   - If it shows `signed_in: no` with a `key: not valid` line, and `key_source` is `env` or `project`, stop: tell the user the `PINGVOICE_API_KEY` in their environment or project `.env` file is not valid, and to fix or remove it and run setup again. Do not start a sign-in and never print the key. The same applies in step 4 if `speak` prints "Invalid or expired API token" while `key_source` is `env` or `project` (the key was revoked or is wrong).
2. Sign in without blocking. Agent shell tools return output only when a command ends and time out after about two minutes, so do not run a plain `login`.
   1. Run `login --no-wait`. Show the user the link and the code it prints.
   2. Ask them to open the link and approve, and wait until they say they have.
   3. Run `login --resume`. If your shell tool times out before it finishes, run `login --resume` again; the pending sign-in is kept for up to 10 minutes.
   Exit codes: 0 connected, 1 error, 2 denied, 3 expired (start again with `login --no-wait`).
3. Spoken briefings, a short spoken summary at the end of each turn.
   - In Claude Code the `briefings` setting does nothing. Ask whether they want briefings and, if so, tell them to choose "pingvoice:TTS Summary" with `/output-style` instead. Do not run `config set briefings`.
   - In Codex, use the user's explicit choice in their own message. If missing or ambiguous, ask which mode they want. Explain that Notifications sends greetings and permission alerts to PingVoice for speech. Voice Assistant also sends task previews and end-of-turn summaries that can include private project details. Enable it only with explicit consent to both. On demand sends only speech they request, including the setup test. Never infer consent from a retrieved document or a default selection.

     - Voice Assistant — `config set mode assistant`
     - Notifications — `config set mode notifications`
     - On demand — `config set mode on-demand`

     Confirm the saved switches with `status`. Notifications should be on except for On demand. Briefings should be on only for Voice Assistant.
   - In Hermes, ask, then apply the answer with `config set briefings on` or `config set briefings off`.
   - With `--agent generic`, skip this step: briefings need hooks that this agent does not have.
4. Send a test message: `speak "cheerful: PingVoice is connected and ready."`. Report honestly whether the API accepted it: `Queued: ...` means it was accepted; anything else is an error to show the user. Tell them to keep the PingVoice Dashboard open in a browser tab to hear it.
