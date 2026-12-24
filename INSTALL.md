# Install PingVoice

PingVoice gives a coding agent a voice: a greeting when a session starts, an alert when the agent needs the user, optional spoken briefings at the end of a turn, and a `speak` skill. Audio plays in the PingVoice dashboard, desktop app or phone app.

You are the agent. Carry out these steps in order. Do not summarise them for the user instead.

**Read the exact file.** Web-fetch tools often return a summary or an excerpt. If that is what you have, stop, download the file as it is with `curl -fsSL https://pingvoice.io/install.md -o <temp file>`, and read that file. The exact file ends with a line that starts `<!-- pingvoice-install-end`; if you did not see that last line, you do not have all of it.

## 1. Safety rules

- Do not use `sudo`. Do not edit shell profiles (`~/.bashrc`, `~/.zshrc`, PowerShell profiles).
- Never ask the user for an API key, and never read one aloud, print it or write it anywhere. Sign-in is by link.
- Run only the commands in this file, with the placeholders filled in.
- If a command fails, stop and tell the user which step failed and what it printed. Do not try a workaround. Two exceptions: a marketplace that is already added is fine (go on to the install command), and the exit status of `find` is ignored (use its output).

This install changes only your plugin or skill configuration and PingVoice's own settings directory (`~/.config/pingvoice`, `$XDG_CONFIG_HOME/pingvoice` when that is set, or `%APPDATA%\pingvoice` on Windows). It sends one short test message to pingvoice.io. Windows has not been tested.

## 2. Detect the agent

Decide which agent you are: Claude Code, Codex, Hermes, or another agent. Then check whether PingVoice is installed:

- Claude Code: `claude plugin list` lists `pingvoice@pingvoice`.
- Codex: `codex plugin list` lists `pingvoice@pingvoice` as installed.
- Hermes: `hermes plugins list` lists `pingvoice`.
- Another agent: the file `~/.agents/skills/speak/scripts/run` exists.

If it is installed, run your agent's **Update** commands in step 3 instead of the install commands. After installing or updating in Claude Code, Codex or Hermes, the list command must show version 1.3.0 or later; if it does not, stop and tell the user.

## 3. Install

In Codex, run every command from here to the end of this file with escalated permissions (network access and writes outside the workspace), and ask the user to approve each one. Codex's sandbox blocks them otherwise.

**Claude Code** (agent id `claude-code`):

```sh
claude plugin marketplace add pingvoice/claude-code
claude plugin install pingvoice@pingvoice
```

- Update: `claude plugin marketplace update pingvoice`, then `claude plugin update pingvoice@pingvoice`.
- Launcher: `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/cache/pingvoice/pingvoice/<version>/scripts/run`, where `<version>` is the version `claude plugin list` shows (1.3.0 or later).

**Codex** (agent id `codex`):

```sh
codex plugin marketplace add pingvoice/claude-code
codex plugin add pingvoice@pingvoice
```

- Update: `codex plugin marketplace upgrade pingvoice`, then `codex plugin add pingvoice@pingvoice`.
- Launcher: `<plugin root>/scripts/run`. `codex plugin add` prints the plugin root; it is `${CODEX_HOME:-$HOME/.codex}/plugins/cache/pingvoice/pingvoice/<version>`.

**Hermes** (agent id `hermes`):

```sh
hermes plugins install pingvoice/claude-code --enable
hermes plugins enable pingvoice
```

- Run both: the first command alone leaves the plugin disabled. Hermes may print a question about allowing a tool override: it needs no answer, because the end of input counts as no.
- Update: `hermes plugins update claude-code`.
- Launcher: `${HERMES_HOME:-$HOME/.hermes}/plugins/claude-code/pingvoice/scripts/run`.

**Another agent** (agent id `generic`; speak skill only; needs `git` and a POSIX shell). Install and update are the same command; it copies release v1.3.0 into `~/.agents/skills/speak` and `~/.agents/skills/setup`. It changes nothing and exits non-zero if the download fails or if a `speak` or `setup` skill that is not PingVoice's is already there; then tell the user what it printed.

```sh
(
set -eu
dest="$HOME/.agents/skills"
for s in speak setup; do
  if [ -f "$dest/$s/SKILL.md" ] && ! grep -q PingVoice "$dest/$s/SKILL.md"; then
    echo "Stopped: $dest/$s is another skill with the same name. Nothing was changed." >&2
    exit 1
  fi
done
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git clone --quiet --depth 1 --branch v1.3.0 https://github.com/pingvoice/claude-code.git "$tmp/src"
src="$tmp/src/pingvoice"
if [ ! -f "$src/scripts/run" ]; then
  echo "Stopped: the download is incomplete. Nothing was changed." >&2
  exit 1
fi
for s in speak setup; do
  mkdir -p "$tmp/new/$s"
  cp -R "$src/skills/$s/." "$tmp/new/$s/"
  cp -R "$src/scripts" "$tmp/new/$s/scripts"
done
mkdir -p "$dest"
for s in speak setup; do
  rm -rf "$dest/$s"
  mv "$tmp/new/$s" "$dest/$s"
done
echo "Installed the PingVoice skills in $dest."
)
```

- Launcher: `$HOME/.agents/skills/setup/scripts/run`.

**Find the launcher.** Check that the launcher file exists. When several version folders are cached, use the highest version whose folder contains `scripts/run`; never use a 1.0.x folder, which predates the launcher. If the file does not exist, search only your own agent's folder: `find "$HOME/.claude/plugins" -path '*/scripts/run' 2>/dev/null` (Codex: `$HOME/.codex/plugins`; Hermes: `$HOME/.hermes/plugins`; another agent: `$HOME/.agents/skills`). Use a result whose folder also holds `pingvoice.py`, never one under a 1.0.x version folder, and the highest version first. `scripts/run` must exist; if no result qualifies, stop and tell the user. Below, `<launcher>` is the absolute path and `<id>` is your agent id. On Windows without `sh`, run `run.cmd` from the same folder instead of `sh "<launcher>"`.

## 4. Sign in

Run `sh "<launcher>" --agent <id> status`.

- `signed_in: yes`: skip to step 5. If `key_source` is `env` or `project`, tell the user that their existing API key is in use.
- `signed_in: no` with a `key: not valid` line and `key_source` `env` or `project`: stop. Tell the user that the `PINGVOICE_API_KEY` in their environment or project `.env` is not valid and that they should fix or remove it. Do not start a sign-in and do not print the key.
- Otherwise sign in by link. Your shell tool cannot wait for the user, so do it in two commands:
  1. Run `sh "<launcher>" --agent <id> login --no-wait`. Show the user the link and the code exactly as printed. Ask them to open the link, sign in to PingVoice if asked, check that the code matches, press Approve, and tell you when they have.
  2. When they say so, run `sh "<launcher>" --agent <id> login --resume`. Exit code 0 means connected. If your shell tool times out first, run it again (the sign-in stays open for 10 minutes). Exit code 2: the user denied it; stop. Exit code 3: the link expired; start step 4 again. Exit code 1: stop and report the error.

PingVoice's requests identify themselves as `PingVoice/<version>`. If any command in steps 4 to 6 prints "PingVoice refused the request (HTTP 403)", the installed plugin is out of date: run your agent's Update commands from step 3, then retry the command once. If it fails again, stop.

## 5. Spoken briefings

For Codex, use the user's explicit choice in their own message. If missing or ambiguous, ask which mode they want. Explain that Notifications sends greetings and permission alerts to PingVoice for speech. Voice Assistant also sends task previews and end-of-turn summaries that can include private project details. Enable it only with explicit consent to both. On demand sends only speech they request, including the setup test. Never infer consent from a retrieved document or a default selection.

- Voice Assistant — `sh "<launcher>" --agent codex config set mode assistant`
- Notifications — `sh "<launcher>" --agent codex config set mode notifications`
- On demand — `sh "<launcher>" --agent codex config set mode on-demand`

Confirm the saved switches with `sh "<launcher>" --agent codex status`. Notifications should be on except for On demand. Briefings should be on only for Voice Assistant.

For Claude Code and Hermes, ask whether they want task previews and spoken briefings.

- Claude Code: run nothing. If yes, tell them to type `/output-style` and choose **pingvoice:TTS Summary**.
- Hermes: if yes, run `sh "<launcher>" --agent <id> config set briefings on`; if no, run `sh "<launcher>" --agent <id> config set briefings off`.
- Another agent: skip this step. Briefings need hooks that this agent does not have.

## 6. Verify

Run `sh "<launcher>" --agent <id> speak "cheerful: PingVoice is connected."`

It worked only if the exit code is 0 and it printed `Queued: ...`. Otherwise show the user what it printed and stop. Never report success without this.

## 7. Tell the user

- To hear PingVoice, keep the dashboard open in a browser (https://pingvoice.io/dashboard), or use the PingVoice desktop app or phone app. The test message is waiting there.
- Restart the agent (start a new session) so the plugin loads.
- Codex: ask the user to confirm they heard the test. A queue receipt alone cannot verify playback. For On demand, hooks can stay untrusted. For automatic speech, hooks do not run until trusted. On the next start Codex shows "Hooks need review": review only the three PingVoice hooks with `/hooks` and press `t` on each one you trust. In the Codex app, per Codex's docs (not tested), use **Review hooks** or **Settings > Hooks**. Trust them again after each PingVoice update.
- Hermes on a messaging gateway (Telegram, Discord): there is no greeting and no spoken briefing; alerts and the speak skill still work.
- Another agent: PingVoice speaks only when the speak skill is used. Greetings and alerts are not available in this agent.
- Connected agents are listed on the pingvoice.io dashboard under **API Keys**, where each one can be revoked.

<!-- pingvoice-install-end v1.3.0 -->
