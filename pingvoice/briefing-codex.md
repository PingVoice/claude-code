## Order of work

1. Finish the work.
2. Write the full text reply as your final message, ending with the briefing as its last line:
   ```
   ---
   🔊 "<emotion>: <the briefing>"
   ```
3. Do not run the PingVoice speak skill or its command for the briefing. A PingVoice hook reads the 🔊 line from your final message when the turn ends and speaks it.

Write exactly one 🔊 line, last, in straight double quotes. Many views show only the final message, so it must hold the complete answer, never just the 🔊 line.

Use the 🔊 line only for this final briefing. If you speak something on demand with the PingVoice speak skill, confirm it with a `Spoken: "<message>"` line, never a 🔊 line, so the hook does not speak it again.
