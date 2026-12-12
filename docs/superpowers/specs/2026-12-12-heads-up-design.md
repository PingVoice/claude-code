# Spoken heads-up at the start of a task

## Intent

When the user sends a message that leads to real work, PingVoice speaks one short sentence right away saying what the agent is about to do in the project. The user gets near-instant audio confirmation that the session understood them, before it spends minutes working. The usual end-of-turn briefing still plays at the end.

## Goals

- A heads-up on every message that leads to real work (tool calls that change or investigate something), in Claude Code, Codex and Hermes.
- Spoken as the agent's first action of the turn, before it reads files or runs anything else.
- One sentence, about 20 words at most, naming the project and the plan.

## Non-goals

- No heads-up for quick answers (no tool calls, or one quick lookup): two clips for a one-line answer is noise.
- No server change, no new hook, no separate on/off switch. The heads-up follows the existing switches: the TTS Summary output style in Claude Code, `briefings on` in Codex and Hermes.

## Anti-goals

- A heads-up that repeats in the end briefing. The end briefing reports results, not the plan again.
- Investigating before speaking. The heads-up comes from the message and conversation so far; if the plan is unclear, it says what the agent will look at first.

## Approaches

- **A. The agent speaks its own plan (chosen).** A "heads-up" step at the start of the turn in the output style and shared briefing text. Knows exactly what the agent intends; text changes and tests only. Costs a few seconds (skill load plus one command) and, in Codex, a one-time "always allow" for the escalated speak command.
- **B. Hook plus server summary.** A prompt-submit hook sends the message to pingvoice.io, where a small model writes and speaks the plan. Instant and uniform, but the prompt leaves the machine, it adds server and model cost, and it guesses the plan instead of knowing it.
- **C. Spoken receipt.** A hook says "Got it, working on X" at once. Instant and cheap, but says nothing about what will happen, which is the point.

Chris picked A on December 12, 2026.

## Design

- **Claude Code** (`pingvoice/output-styles/tts-summary.md`): a "Heads-up" section with the rules above; "Order of work" gains a first step: invoke the speak skill with the heads-up before any other tool call. No 🔊 line for it in the text reply.
- **Hermes and Codex** (`pingvoice/briefing.md`): the same "Heads-up" section in the shared part, and the same first step in its "Order of work".
- **Codex** (`pingvoice/briefing-codex.md`): first step speaks the heads-up with the speak skill (escalated, as that skill already says); the end briefing still goes through the 🔊 line and the Stop hook, never the speak command.
- **Speak skill** (`pingvoice/skills/speak/SKILL.md`): a heads-up needs no confirmation line. Its "When to Use" list stays as it is, so agents without briefings (the generic install) are not told to give heads-ups.
- Emotion for the heads-up: an upbeat, forward-looking word PingVoice recognises (confident, upbeat, cheerful, determined; curious when the plan starts with a look around).
- Tests check each text carries the heads-up step and Codex still never speaks the end briefing itself.
- Release as 1.2.0 everywhere the version lives, with the tag pushed alongside the merge.

## Left to the builder

Exact wording of the sections and examples; README mention.
