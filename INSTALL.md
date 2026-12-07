# Install PingVoice

PingVoice gives a coding agent a voice: a greeting when a session starts, an alert when the agent needs the user, optional spoken briefings at the end of a turn, and a `speak` skill. Audio plays in the PingVoice dashboard, desktop app or phone app. This file installs release `v1.1.0`.

You are the agent. Carry out these steps in order. Do not summarise them for the user instead.

## 1. Safety rules

- Do not use `sudo`. Do not edit shell profiles (`~/.bashrc`, `~/.zshrc`, PowerShell profiles).
- Never ask the user for an API key, and never read one aloud, print it or write it anywhere. Sign-in is by link.
- Run only the commands in this file, with the placeholders filled in.
- If a command fails, stop and tell the user which step failed and what it printed. Do not try a workaround.

This install changes only your plugin or skill configuration and PingVoice's own settings directory (`~/.config/pingvoice`, or `%APPDATA%\pingvoice` on Windows). It sends one short test message to pingvoice.io.

## 2. Detect the agent

Decide which agent you are: Claude Code, Codex, Hermes, or another agent. Then check whether PingVoice is installed:

- Claude Code: `claude plugin list` lists `pingvoice@pingvoice`.
- Codex: `codex plugin list` lists `pingvoice@pingvoice` as installed.
- Hermes: `hermes plugins list` lists `pingvoice`.
- Another agent: the file `~/.agents/skills/speak/scripts/run` exists.

If it is installed, run your agent's **Update** commands in step 3 instead of the install commands. After an update in Claude Code, Codex or Hermes, the list command must show version 1.1.0 or later; if it does not, stop and tell the user.

In Codex, run every command in this file with escalated permissions (network access and writes outside the workspace), and ask the user to approve each one. Codex's sandbox blocks them otherwise.

## 3. Install

**Claude Code** (agent id `claude-code`):

```sh
claude plugin marketplace add pingvoice/claude-code@v1.1.0
claude plugin install pingvoice@pingvoice
```

- Update: `claude plugin marketplace update pingvoice`, then `claude plugin update pingvoice@pingvoice`. Use these too if `marketplace add` says the `pingvoice` marketplace already exists or its source does not match.
- Launcher: `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/cache/pingvoice/pingvoice/<version>/scripts/run`, where `<version>` is the version `claude plugin list` shows.

**Codex** (agent id `codex`):

```sh
codex plugin marketplace add pingvoice/claude-code@v1.1.0
codex plugin add pingvoice@pingvoice
```

- Update: `codex plugin marketplace upgrade pingvoice`, then `codex plugin add pingvoice@pingvoice`.
- Launcher: `<plugin root>/scripts/run`. `codex plugin add` prints the plugin root; it is `${CODEX_HOME:-$HOME/.codex}/plugins/cache/pingvoice/pingvoice/<version>`.

**Hermes** (agent id `hermes`):

```sh
hermes plugins install pingvoice/claude-code --enable
hermes plugins enable pingvoice
```

- Run both: the first command alone leaves the plugin disabled. If Hermes asks whether to allow a tool override, the answer is no. This install follows the main branch, because Hermes can pin only to a full commit hash.
- Update: `hermes plugins update claude-code`.
- Launcher: `${HERMES_HOME:-$HOME/.hermes}/plugins/claude-code/pingvoice/scripts/run`.

**Another agent** (agent id `generic`; speak skill only; needs `git` and a POSIX shell). If `~/.agents/skills/speak` or `~/.agents/skills/setup` exists and its `SKILL.md` does not mention PingVoice, stop and tell the user that another skill already uses that name. Install and update are the same command:

```sh
tmp="$(mktemp -d)"
git clone --quiet --depth 1 --branch v1.1.0 https://github.com/pingvoice/claude-code.git "$tmp/src"
for s in speak setup; do
  rm -rf "$HOME/.agents/skills/$s"
  mkdir -p "$HOME/.agents/skills/$s"
  cp -R "$tmp/src/pingvoice/skills/$s/." "$HOME/.agents/skills/$s/"
  cp -R "$tmp/src/pingvoice/scripts" "$HOME/.agents/skills/$s/scripts"
done
rm -rf "$tmp"
```

- Launcher: `$HOME/.agents/skills/setup/scripts/run`.

**Find the launcher.** Check that the launcher file exists. If it does not, run `find "$HOME/.claude" "$HOME/.codex" "$HOME/.hermes" "$HOME/.agents" -path '*/skills/speak/SKILL.md' 2>/dev/null`, take a result whose `SKILL.md` mentions PingVoice, and use `scripts/run` in that folder if it exists, otherwise `../../scripts/run` from it. If there is none, stop and tell the user. Below, `<launcher>` is the absolute path and `<id>` is your agent id. On Windows without `sh`, run `run.cmd` from the same folder instead of `sh "<launcher>"`.

## 4. Sign in

Run `sh "<launcher>" --agent <id> status`.

- `signed_in: yes`: skip to step 5. If `key_source` is `env` or `project`, tell the user that their existing API key is in use.
- Otherwise sign in by link. Your shell tool cannot wait for the user, so do it in two commands:
  1. Run `sh "<launcher>" --agent <id> login --no-wait`. Show the user the link and the code exactly as printed. Ask them to open the link, sign in to PingVoice if asked, check that the code matches, press Approve, and tell you when they have.
  2. When they say so, run `sh "<launcher>" --agent <id> login --resume`. Exit code 0 means connected. If your shell tool times out first, run it again (the sign-in stays open for 10 minutes). Exit code 2: the user denied it; stop. Exit code 3: the link expired; start step 4 again. Exit code 1: stop and report the error.

## 5. Spoken briefings

Ask the user once: "Do you want a short spoken briefing at the end of each turn?"

- Claude Code: run nothing. If yes, tell them to type `/output-style` and choose **pingvoice:TTS Summary**.
- Codex and Hermes: if yes, run `sh "<launcher>" --agent <id> config set briefings on`; if no, run `sh "<launcher>" --agent <id> config set briefings off`.
- Another agent: skip this step. Briefings need hooks that this agent does not have.

## 6. Verify

Run `sh "<launcher>" --agent <id> speak "cheerful: PingVoice is connected."`

It worked only if the exit code is 0 and it printed `Queued: ...`. Otherwise show the user what it printed and stop. Never report success without this.

## 7. Tell the user

- To hear PingVoice, keep the dashboard open in a browser (https://pingvoice.io/dashboard), or use the PingVoice desktop app or phone app. The test message is waiting there.
- Restart the agent (start a new session) so the plugin loads.
- Codex: hooks do not run until trusted. On the next start Codex shows "Hooks need review": choose **Trust all and continue** (or run `/hooks` and press `t` on each PingVoice hook). In the Codex app use **Review hooks** or **Settings > Hooks**. Trust them again after each PingVoice update.
- Another agent: PingVoice speaks only when the speak skill is used. Greetings and alerts are not available in this agent.
- Connected agents are listed on the pingvoice.io dashboard under **API Keys**, where each one can be revoked.
