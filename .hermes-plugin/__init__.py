"""PingVoice for Hermes Agent.

Everything goes through the shared launcher, `pingvoice/scripts/run --agent hermes`.
Hooks never block or break Hermes: each one has a short timeout and swallows
every exception. Sign-in is by link (the `setup` skill), so there is no
`requires_env`.

Facts checked against Hermes (docs and source, December 2026):
- Hook names: on_session_start, on_human_input_request (kind sudo, clarify or
  approval), pre_approval_request, pre_llm_call.
- on_session_start return values are ignored, so the briefing is injected from
  pre_llm_call, which returns {"context": ...} on the first turn.
- `platform` is "cli", "tui", "desktop", "acp" or "local" for a terminal or
  local client, the messaging platform's name for a gateway ("telegram",
  "discord", ...), and "subagent" for a delegated child.
- register_skill needs a pathlib.Path; a str disables the whole plugin.
"""
import logging
import os
import re
import subprocess
import time
from pathlib import Path

log = logging.getLogger(__name__)

AGENT = "hermes"
HOOK_TIMEOUT = 6
# Platforms where the user sits at the machine and can hear the browser.
LOCAL_PLATFORMS = (None, "", "cli", "tui", "desktop", "acp", "local")
# One prompt can raise both on_human_input_request and pre_approval_request.
NEEDS_INPUT_WINDOW = 3.0
SKILLS = ("speak", "setup")

HINT = "PingVoice is installed but not signed in. Run the PingVoice setup skill to connect it."

_last_needs_input = [0.0]
_hint_shown = [False]


def _root() -> Path:
    """Repo root: the parent of .hermes-plugin/, or this folder when flattened."""
    here = Path(os.path.realpath(__file__)).parent
    for candidate in (here.parent, here):
        if (candidate / "pingvoice" / "scripts").is_dir():
            return candidate
    return here.parent


def _launcher() -> str:
    scripts = _root() / "pingvoice" / "scripts"
    return str(scripts / ("run.cmd" if os.name == "nt" else "run"))


def _run(*args: str):
    """Run the launcher for this agent; None on any failure."""
    try:
        proc = subprocess.run(
            [_launcher(), "--agent", AGENT, *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=HOOK_TIMEOUT,
        )
    except Exception:
        return None
    return proc if proc.returncode == 0 else None


def _spawn(*args: str) -> None:
    """Start the launcher detached and return at once, so Hermes never waits."""
    try:
        subprocess.Popen(
            [_launcher(), "--agent", AGENT, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        pass


def _status_lines() -> list:
    proc = _run("status")
    if proc is None:
        return []
    return [line.strip() for line in (proc.stdout or "").splitlines()]


def _briefing_text():
    try:
        path = _root() / "pingvoice" / "briefing.md"
        with open(path, encoding="utf-8") as f:
            return f.read().rstrip("\n") or None
    except Exception:
        return None


def _frontmatter_value(content: str, key: str) -> str:
    match = re.match(r"^---\n([\s\S]*?)\n---\n", content)
    if not match:
        return ""
    for line in match.group(1).splitlines():
        name, sep, value = line.partition(":")
        if sep and name.strip() == key:
            return value.strip().strip("\"'")
    return ""


def on_session_start(session_id=None, model=None, platform=None, **kwargs):
    if platform in LOCAL_PLATFORMS:
        _spawn("hook", "session-start")


def needs_input(**kwargs):
    """on_human_input_request and pre_approval_request: one alert per prompt."""
    now = time.monotonic()
    if now - _last_needs_input[0] < NEEDS_INPUT_WINDOW:
        return
    _last_needs_input[0] = now
    _spawn("hook", "needs-input")


def pre_llm_call(session_id=None, user_message=None, conversation_history=None,
                 is_first_turn=None, model=None, platform=None, **kwargs):
    try:
        if is_first_turn and platform != "subagent":
            lines = _status_lines()
            if "signed_in: no" in lines:
                # Hermes discards hook output, so tell the model to say it.
                if not _hint_shown[0]:
                    _hint_shown[0] = True
                    return {"context": HINT}
            elif "briefings: on" in lines and platform in LOCAL_PLATFORMS:
                text = _briefing_text()
                name = next((line[len("name:"):].strip() for line in lines if line.startswith("name:")), "")
                if text:
                    # Same closing line as `hook session-start --context` prints for other agents.
                    return {"context": text + ("\nThe user's name is %s." % name if name else "")}
    except Exception:
        pass
    return None


def register(ctx):
    for name in SKILLS:
        try:
            skill_md = _root() / "pingvoice" / "skills" / name / "SKILL.md"
            description = _frontmatter_value(skill_md.read_text(encoding="utf-8"), "description")
            ctx.register_skill(name, skill_md, description=description)
        except Exception as exc:
            log.warning("pingvoice: could not register skill %s: %s", name, exc)
    ctx.register_hook("on_session_start", on_session_start)
    ctx.register_hook("on_human_input_request", needs_input)
    ctx.register_hook("pre_approval_request", needs_input)
    ctx.register_hook("pre_llm_call", pre_llm_call)
