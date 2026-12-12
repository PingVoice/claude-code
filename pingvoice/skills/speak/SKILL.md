---
name: speak
description: Speak a message aloud via PingVoice TTS. Use after completing coding tasks to announce what you accomplished, when summarizing work you've done, or when the user asks to hear something spoken.
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run" --agent claude-code speak *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run --agent claude-code speak *), Bash("${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd" --agent claude-code speak *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/run.cmd --agent claude-code speak *)
argument-hint: [message]
---

# Voice Announcement

Speak a message to the user using PingVoice text-to-speech. Audio plays in their browser via the PingVoice Dashboard.

## Command

This SKILL.md sits in `<plugin>/skills/speak/`. The launcher is `<plugin>/scripts/run` (`run.cmd` on Windows without a POSIX shell).

**Find the launcher** relative to the directory containing this SKILL.md: go up two levels and into scripts, so the launcher is `<directory containing this SKILL.md>/../../scripts/run`. If a `scripts` folder sits next to this SKILL.md (the skill was installed on its own), the launcher is `<directory containing this SKILL.md>/scripts/run` instead. Resolve it to an absolute path.

**Claude Code only:** the plugin root is `${CLAUDE_PLUGIN_ROOT}`, so the launcher is exactly `${CLAUDE_PLUGIN_ROOT}/scripts/run` (already resolved to an absolute path in this text). Use that path as written, without `..`: it is what the permission rule matches.

Pass `--agent <agent-id>`, the id of the agent you are running in: `claude-code` for Claude Code, `codex` for Codex, `hermes` for Hermes, `generic` for any other agent.

Run this to speak (replace the path with the resolved absolute path and `<agent-id>` with yours):
```bash
"<resolved_launcher_path>" --agent <agent-id> speak "<emotion>: <message>"
```

If it prints `Not signed in`, tell the user to run the PingVoice setup skill.

In Codex, the default sandbox blocks the network and the PingVoice settings directory, so run PingVoice commands with escalated permissions (network access and write access to the PingVoice settings directory).

Start the message with an emotion prefix, e.g. `excited: All forty tests pass!`. PingVoice sends the emotion to the voice as its speaking style, so it is performed, not read aloud, whatever the message length. Use one lowercase emotion word followed by a colon and a space. PingVoice recognises common emotions (all of those listed below, plus words like happy, grateful, relieved, reassuring, encouraging, concerned, frustrated); any other prefix, such as `Note:`, is spoken as part of the message.

## Message Guidelines

- Keep messages under 25 words (not counting the emotion prefix), unless the active output style sets a different length (the TTS Summary style allows up to three sentences, about 50 words)
- Pick an emotion that fits the moment: pleased or cheerful for routine work, excited or proud for big wins, playful for light moments, apologetic or calm for failures, curious when you need input
- Address the user directly with warmth
- Focus on outcomes ("You're all set", "I've got you covered")
- Be conversational, not robotic
- No pet names (darling, love, babe, etc.)

## When to Use

- At the start of a task, to say in one sentence what you're about to do (the heads-up)
- After completing a coding task
- When summarizing what you accomplished
- When the user explicitly asks to hear something
- After significant milestones in a session

## Response Format

After running the command, continue with your response. **Never replace your answer with a confirmation.** If you were in the middle of answering the user, your next message must contain the full answer, ending with:

```
---
🔊 "<the full message that was sent>"
```

**In Codex, do not use the 🔊 line for this.** A PingVoice hook speaks the last 🔊 line of a final message when briefings are on, so a 🔊 confirmation here would be spoken twice. In Codex end with this line instead:

```
---
Spoken: "<the full message that was sent>"
```

A heads-up spoken at the start of a task needs no confirmation line at all: go straight on with the work.

If the user invoked `/pingvoice:speak` directly and there is nothing else to say, the 🔊 line alone is fine.

Do NOT add commentary like "queued for playback" or "audio sent".
