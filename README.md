# PingVoice for coding agents

Give your coding agent a voice. [PingVoice](https://pingvoice.io) speaks a greeting when a session starts, an alert when the agent needs you, and, if you want them, short spoken briefings at the end of each turn. Audio plays in the PingVoice dashboard, desktop app or phone app, so no local text-to-speech engine is needed.

## Install

[Choose a Codex mode](https://pingvoice.io/codex). Voice Assistant sends greetings, alerts, task previews and summaries to PingVoice. Notifications limits automatic speech to greetings and permission alerts. On demand disables automatic speech. Ask the setup skill to change modes, then start a fresh session.

Paste this line into your agent:

```
Install PingVoice by following https://pingvoice.io/install.md
```

The agent follows [INSTALL.md](INSTALL.md). It installs PingVoice with the agent's own plugin command (or, in other agents, copies the speak skill), signs you in by link, asks whether you want spoken briefings, and sends a test message. You never type or paste an API key.

## What works where

| Agent | Support | Greeting | Alert when it needs you | Spoken briefings | Speak skill |
|---|---|---|---|---|---|
| Claude Code | Full | Yes | Yes | Yes, with the TTS Summary output style | Yes |
| Codex | Full, briefings through a hook | Yes | Yes, on permission prompts | Yes, spoken by a Stop hook | Yes |
| Hermes | Beta | Yes, in terminal sessions | Yes, on approval prompts | Yes | Yes |
| Other agents that read Agent Skills (Cursor, Copilot CLI, OpenCode, ...) | Speak skill only | No | No | No | Yes |

What has been tested:

- Claude Code and the Codex CLI were verified live on Linux.
- Hermes was verified to install and load from a local clone on Hermes 0.19.0, but not yet from GitHub and not in a real session. The GitHub install folder name and the update and remove commands come from Hermes's docs and source. On Hermes 0.19.0 only approval prompts speak; clarify and sudo prompts need a newer Hermes. On a messaging gateway (Telegram, Discord) Hermes plays no greeting and gives no spoken briefings.
- The Claude Code plugin was installed from the marketplace into a clean configuration directory: the cached copy is identical to the repository's plugin folder, `scripts/run` is executable there, and the skills carry `${CLAUDE_PLUGIN_ROOT}` where the permission rules need it. The prompt-free briefing was verified live with a plugin loaded from a cache-shaped folder on Claude Code 2.1.337; a signed-in session on a real marketplace install has not been run yet (see the checklist under Releases).
- The fallback for other agents has not been run inside a real third-party agent, and its pinned download works only once the release tag exists.
- The Codex desktop app, Windows and macOS are untested (the macOS skip of the system Python stub is tested with stubs on Linux only).

## Sign-in by link

1. The agent runs the PingVoice setup and shows you a link (`https://pingvoice.io/connect?code=...`) and a short code.
2. You open the link, sign in or create an account, check that the code matches, and press **Approve**.
3. The agent's PingVoice script receives a key and saves it in the settings file. The key is never shown in the chat, the terminal or your shell profile.

Each agent on each machine gets its own key, which can only send speech. They are listed under **Connected agents** in the **API Keys** panel of the [pingvoice.io dashboard](https://pingvoice.io/dashboard), where you can revoke any of them. Approving the same agent on the same machine again replaces its old key.

If `PINGVOICE_API_KEY` is already set in your environment (for example by the script installer below), sign-in is skipped and that key is used.

To sign in again, or to turn briefings on or off later, ask your agent to run the PingVoice setup skill (`/pingvoice:setup` in Claude Code).

## Usage

### Greetings and alerts

Once installed, PingVoice speaks a varied welcome when a session starts (for example "Welcome back, Chris. It's good to be working together again.") and a nudge when the agent is waiting for you ("There's a quick question waiting for you in the terminal.").

Every spoken line starts with an emotion prefix (e.g. `warm: Welcome back, it's good to see you again.`). PingVoice sends it to the Gemini voice as the speaking style, so the voice performs the emotion rather than reading it aloud. It recognises common emotion words such as excited, proud, calm, curious and apologetic; any other prefix is spoken as part of the message.

### Spoken briefings

A briefing is two or three sentences (about 50 words) that name the project, say what was done, and recommend the next step or ask the question that is waiting on you. The wording varies, and file paths, URLs and code names are left out.

When a message leads to real work, the agent first speaks a one-sentence heads-up (about 20 words) naming the project and what it is about to do, so you hear within seconds that it understood you. Quick answers get no heads-up, and the briefing at the end reports results without repeating the plan. The heads-up follows the same switch as briefings.

- **Claude Code:** type `/output-style` and choose **pingvoice:TTS Summary**. This style also keeps written replies concise: result first, no narration, full detail on request.
- **Codex:** choose a mode during setup. When they are on, the agent ends each substantial reply with a 🔊 line and a PingVoice hook speaks it after the turn, so the briefing needs no approval prompt. The heads-up runs the speak skill, which needs network access: approve its command once for the session (or always) when Codex asks. Short answers may have no briefing.
- **Hermes:** the setup asks; when briefings are on, the agent speaks one at the end of each turn with the speak skill. Not on a messaging gateway.

### Speak skill

Ask the agent to say something, or in Claude Code:

```
/pingvoice:speak Your task is complete!
```

## Configuration

### Settings file

PingVoice keeps its settings in `~/.config/pingvoice/config.json` (`$XDG_CONFIG_HOME/pingvoice` when that is set, `%APPDATA%\pingvoice` on Windows; `PINGVOICE_CONFIG_DIR` overrides the directory). The file is readable only by you (mode 600). Your name and voice are shared by all agents; the key and the briefings switch are stored per agent. The setup skill writes it. To change your name or voice, run the launcher inside the installed plugin, for example:

```bash
sh <plugin>/scripts/run --agent claude-code config set name Chris
sh <plugin>/scripts/run --agent claude-code config set voice Kore
```

### Environment variables

The variables from earlier versions still work. For the key, name and voice the order is: project `.env` first, then the environment, then the settings file.

| Variable | Default | Description |
|----------|---------|-------------|
| `PINGVOICE_API_KEY` | key from sign-in | API key from the PingVoice dashboard |
| `PINGVOICE_USER_NAME` | - | Your name for personalized messages |
| `PINGVOICE_API_VOICE_ID` | - | Voice: Kore, Puck, Zephyr, Charon, Fenrir, Aoede, Leda, Orus, Perseus |
| `PINGVOICE_ORIGIN` | the agent's name | Origin label shown with each message. Read **only from a project `.env`**; a value in your shell environment is ignored, because a variable set in the shell (as earlier READMEs suggested) would label every agent with the same origin |
| `PINGVOICE_CONFIG_DIR` | see above | Directory of the settings file |
| `PINGVOICE_BASE_URL` | `https://pingvoice.io` | Server for sign-in and messages (for development) |
| `PINGVOICE_API_URL` | `<base>/api/notify` | Endpoint for messages (for development) |

`PINGVOICE_BASE_URL` and `PINGVOICE_API_URL` are read only from the real environment, never from a project `.env`, so a cloned repository cannot redirect your sign-in or your messages.

### Per-project overrides

Want a different voice or key for one project? Create a `.env` file in the project root:

```bash
# ~/my-project/.env
PINGVOICE_API_KEY=project_specific_key
PINGVOICE_API_VOICE_ID=Puck
PINGVOICE_USER_NAME=ProjectLead
PINGVOICE_ORIGIN=My Project
```

`.env` values override the environment and the settings file.

### Troubleshooting

PingVoice's requests identify themselves as `PingVoice/<version>`. If a command prints "PingVoice refused the request (HTTP 403)", your copy of the plugin is out of date: update it (see Updating below) and try again.

If a command prints "PingVoice could not verify the server's certificate", Python does not trust the certificate store on your machine. On macOS with Python from python.org, run `Install Certificates.command` (in `/Applications/Python 3.x`); behind a company proxy, set `SSL_CERT_FILE` to your CA bundle. Hooks stay silent about this, but the session-start hook passes the line to the agent once a day, so the agent can tell you (the same mechanism as the sign-in hint; it is not spoken).

The TTS Summary output style reads your name from the `PINGVOICE_USER_NAME` environment variable only; a name set with `config set name` is used by greetings and by Codex and Hermes briefings, but not by that style (reading it would need a permission prompt on every session).

### Requirements

Python 3.8 or later (`python3`, `python` or `uv` on your PATH). No packages are needed. The Claude Code permission rules in the skills were verified on Claude Code 2.1.337.

## Other ways to install

### Script installers (Claude Code, with an API key)

These ask for your PingVoice API key and write it to your shell profile.

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/pingvoice/claude-code/master/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/pingvoice/claude-code/master/install.ps1 | iex
```

The installer will:
- Prompt for your PingVoice API key and validate it
- Ask for your name (for personalized greetings)
- Let you choose a voice
- Install the plugin and configure your shell
- Send a test message to confirm everything works

[![Watch the Video Tutorial](assets/pingvoice-claude-code-video-thumbnail.jpg)](https://www.youtube.com/watch?v=EsGWpLlOi0w)

### Native commands by hand

Then run the PingVoice setup skill in the agent to sign in.

- **Claude Code:** `claude plugin marketplace add pingvoice/claude-code`, then `claude plugin install pingvoice@pingvoice`.
- **Codex:** `codex plugin marketplace add pingvoice/claude-code`, then `codex plugin add pingvoice@pingvoice`. Start Codex and choose **Trust all and continue** when it says "Hooks need review" (or run `/hooks` and press `t`); hooks do not run until trusted.
- **Hermes:** `hermes plugins install pingvoice/claude-code --enable`, then `hermes plugins enable pingvoice` (both are needed).

## Updating

Pasting the install line again also updates PingVoice.

- **Claude Code:** `claude plugin marketplace update pingvoice`, then `claude plugin update pingvoice@pingvoice`, then restart Claude Code.
- **Codex:** `codex plugin marketplace upgrade pingvoice`, then `codex plugin add pingvoice@pingvoice`. Trust the hooks again if Codex asks.
- **Hermes:** `hermes plugins update claude-code`.
- **Other agents:** run the command block for other agents in [INSTALL.md](INSTALL.md) again. It changes nothing if the download fails.

## Uninstalling

- **Claude Code:** `claude plugin uninstall pingvoice@pingvoice`, and optionally `claude plugin marketplace remove pingvoice`.
- **Codex:** `codex plugin remove pingvoice@pingvoice`, and optionally `codex plugin marketplace remove pingvoice`.
- **Hermes:** `hermes plugins remove claude-code`.
- **Other agents:** delete `~/.agents/skills/speak` and `~/.agents/skills/setup`.

Then revoke the agent in the **API Keys** panel of the dashboard, and delete `~/.config/pingvoice` if no other agent uses PingVoice. If you used a script installer, remove the `PINGVOICE_*` lines from your shell profile yourself.

## Releases (maintainers)

Bump the version in every manifest and in `INSTALL.md` together (`tests/test_install_md.py` checks this). Push the `vX.Y.Z` tag in the same step as merging to `master`: pingvoice.io serves `INSTALL.md` from `master`, and its fallback for other agents clones that tag, so the fallback fails until the tag exists. The native installs follow `master`.

### Checklist after installing a release (Claude Code)

The no-prompt briefing relies on Claude Code substituting `${CLAUDE_PLUGIN_ROOT}` in the skills and keeping `scripts/run` executable in the plugin cache. After each release, on a signed-in machine:

1. Install from the marketplace (`claude plugin marketplace add pingvoice/claude-code`, `claude plugin install pingvoice@pingvoice`) and run the setup skill.
2. Type `/output-style` and choose **pingvoice:TTS Summary**.
3. Run two turns. Expect a spoken briefing after each turn and no permission prompt for the speak command.

## Acknowledgments

The TTS summary output style was inspired by [claude-code-hooks-mastery](https://github.com/disler/claude-code-hooks-mastery) by [@disler](https://github.com/disler).

## License

MIT License - Feel free to modify and share!
