---
name: setup
description: Connect PingVoice to this agent. Use when the user wants to set up, sign in to, or fix PingVoice, when a hook says PingVoice is not signed in, or when the user wants to turn spoken briefings on or off.
allowed-tools: Bash(*/scripts/run --agent * status:*), Bash(*/scripts/run --agent * login:*), Bash(*/scripts/run --agent * config set:*), Bash(*/scripts/run --agent * speak:*), Bash(*/scripts/run.cmd --agent * status:*), Bash(*/scripts/run.cmd --agent * login:*), Bash(*/scripts/run.cmd --agent * config set:*), Bash(*/scripts/run.cmd --agent * speak:*)
---

# PingVoice setup

Connect PingVoice to this agent so it can speak aloud in the user's browser (the PingVoice Dashboard).

## Launcher

The skill base directory shown above is `<plugin>/skills/setup`. The launcher is `<base_directory>/../../scripts/run` (`run.cmd` on Windows without a POSIX shell). Resolve it to an absolute path.

Pass the `--agent` id of the agent you are running in: `claude-code` for Claude Code, `codex` for Codex, `hermes` for Hermes. Every command below is `"<launcher>" --agent <id> <subcommand>`. Never print, log or ask for an API key.

## Steps

1. Run `status`. If it shows `signed_in: yes`, skip to step 3.
2. Sign in with `login`. It prints a link and a code, then waits for the user to approve in the browser, so run it in a way that can last a few minutes and show the user the link and code as soon as they appear. If your environment cannot keep a long-running command going, run `login --no-wait` instead, show the user the link and code, wait until they say they have approved it, then run `login --resume`. Exit codes: 0 connected, 1 error, 2 denied, 3 expired (run `login` again).
3. Ask whether they want spoken briefings: a short spoken summary at the end of each turn. Apply the answer with `config set briefings on` or `config set briefings off`. In Claude Code, also tell them to choose "pingvoice:TTS Summary" with `/output-style` for the written side of briefings.
4. Send a test message: `speak "cheerful: PingVoice is connected and ready."`. Report honestly whether the API accepted it: `Queued: ...` means it was accepted; anything else is an error to show the user. Tell them to keep the PingVoice Dashboard open in a browser tab to hear it.
