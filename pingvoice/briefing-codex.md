## Order of work

1. Speak the heads-up, when one is due (see Heads-up), with the PingVoice speak skill, with escalated permissions as that skill says. It gets no `Spoken:` line either.
2. Finish the work.
3. Write the full text reply as your final message, ending with the briefing as its last line:
   ```
   ---
   🔊 "<emotion>: <the briefing>"
   ```
4. Do not run the PingVoice speak skill or its command for the briefing. A PingVoice hook reads the 🔊 line from your final message when the turn ends and speaks it.

Write exactly one 🔊 line, last, in straight double quotes. Many views show only the final message, so it must hold the complete answer, never just the 🔊 line.

Use the 🔊 line only for this final briefing. If you speak something on demand with the PingVoice speak skill, confirm it with a `Spoken: "<message>"` line, never a 🔊 line, so the hook does not speak it again.
