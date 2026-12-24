#!/usr/bin/env python3
"""PingVoice agent client: settings, speak, status, login, hooks.

Dependency-free (Python 3.8+ standard library only). Invoke through the
launcher: ``run --agent <id> <subcommand> ...``.

Never prints, logs or passes the API key on a command line.
"""

# Hooks run on every agent turn, so argparse, the network stack (http.client,
# urllib, ssl, email), tempfile, random and socket are imported only where
# they are used: a hook that sends nothing never pays for them.
from __future__ import annotations

import json
import math
import os
import re
import sys
import time
import types
from typing import TYPE_CHECKING, Any, Dict, List, NamedTuple, Optional, Tuple

if TYPE_CHECKING:
    import argparse

VERSION = "1.3.0"  # must equal the version in every plugin manifest (tests check)
DEFAULT_BASE_URL = "https://pingvoice.io"
# id -> (display name, True when a hook speaks the briefing from the final
# message's speaker line instead of the agent running the speak skill).
AGENTS = {
    "claude-code": ("Claude Code", False),
    "codex": ("Codex", True),
    "hermes": ("Hermes", False),
    "generic": ("Agent", False),
}
NOT_SIGNED_IN = "Not signed in. Run the PingVoice setup skill."


# ---------------------------------------------------------------- settings

def display_name(agent: str) -> str:
    return AGENTS.get(agent, AGENTS["generic"])[0]


class Settings(NamedTuple):
    agent: str
    key: Optional[str]
    key_source: Optional[str]  # 'project' | 'env' | 'config' | None
    name: str
    voice: str
    origin: str
    briefings: bool
    base_url: str
    notify_url: str
    config_corrupt: bool = False
    notifications: bool = True


def config_dir() -> str:
    explicit = os.environ.get("PINGVOICE_CONFIG_DIR")
    if explicit:
        return explicit
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return os.path.join(xdg, "pingvoice")
    if os.name == "nt" and os.environ.get("APPDATA"):
        return os.path.join(os.environ["APPDATA"], "pingvoice")
    return os.path.join(os.path.expanduser("~"), ".config", "pingvoice")


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


def parse_env(text: str) -> Dict[str, str]:
    """Parse KEY=VALUE lines: optional `export`, quotes, # comments, blanks."""
    values = {}  # type: Dict[str, str]
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not key:
            continue
        if value[:1] in ("'", '"'):
            end = value.find(value[0], 1)
            value = value[1:end] if end != -1 else value[1:]
        else:
            hash_at = value.find(" #")
            if hash_at != -1:
                value = value[:hash_at].rstrip()
        values[key] = value
    return values


def read_project_env(project_dir: Optional[str]) -> Dict[str, str]:
    directory = project_dir or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    try:
        with open(os.path.join(directory, ".env"), encoding="utf-8") as f:
            return parse_env(f.read())
    except (OSError, UnicodeDecodeError):
        return {}


def read_config() -> Tuple[Dict[str, Any], bool]:
    """Return (config, corrupt). A missing file is empty; invalid JSON is corrupt
    (callers start empty). Any other read error raises OSError, so a save fails
    loudly instead of rewriting the file from empty and dropping other keys."""
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}, False
    except (ValueError, UnicodeDecodeError):
        return {}, True
    if not isinstance(data, dict):
        return {}, True
    return data, False


def _ensure_config_dir(directory: Optional[str] = None) -> str:
    """Create the settings directory private (700) and return it."""
    directory = directory or config_dir()
    os.makedirs(directory, mode=0o700, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    return directory


def _write_json_atomic(path: str, data: Dict[str, Any], **dump_args: Any) -> None:
    """Write JSON to path with mode 600 via a temp file, in a 700 directory."""
    import tempfile

    directory = _ensure_config_dir(os.path.dirname(path))
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".pv-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, **dump_args)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_config(data: Dict[str, Any]) -> None:
    _write_json_atomic(config_path(), data, indent=2)


def _agents_of(data: Dict[str, Any]) -> Dict[str, Any]:
    """The `agents` table of the config, created in `data` when missing or invalid."""
    agents = data.get("agents")
    if not isinstance(agents, dict):
        agents = data["agents"] = {}
    return agents


def _agent_entry(data: Dict[str, Any], agent: str) -> Dict[str, Any]:
    """This agent's settings dict (the live one in `data`), or {} when absent or invalid."""
    entry = _agents_of(data).get(agent)
    return entry if isinstance(entry, dict) else {}


def save_agent(agent: str, **fields: Any) -> None:
    data, _ = read_config()
    _agents_of(data)[agent] = dict(_agent_entry(data, agent), **fields)
    _write_config(data)


def save_shared(**fields: Any) -> None:
    data, _ = read_config()
    data.update(fields)
    _write_config(data)


def _is_control(c: str) -> bool:
    return ord(c) < 32 or 0x7F <= ord(c) <= 0x9F or c in "\u2028\u2029"


def _has_control(text: str) -> bool:
    return any(_is_control(c) for c in text)


def clean_name(name: str) -> str:
    """The name ends up in the agent's context: no control characters, 60 characters at most."""
    return "".join(c for c in name if not _is_control(c)).strip()[:60]


def load_settings(agent: str, project_dir: Optional[str] = None) -> Settings:
    project = read_project_env(project_dir)
    try:
        data, corrupt = read_config()
    except OSError:
        data, corrupt = {}, True  # reading for use: carry on without a file
    entry = _agent_entry(data, agent)

    def pick(var: str, from_file: Any) -> Tuple[str, Optional[str]]:
        for source, value in (("project", project.get(var)), ("env", os.environ.get(var)),
                              ("config", from_file)):
            value = str(value).strip() if value else ""
            if value:
                return value, source
        return "", None

    key, key_source = pick("PINGVOICE_API_KEY", entry.get("key"))
    name, _ = pick("PINGVOICE_USER_NAME", data.get("name"))
    name = clean_name(name)
    voice, _ = pick("PINGVOICE_API_VOICE_ID", data.get("voice"))
    voice = clean_name(voice)
    base_url = (os.environ.get("PINGVOICE_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    return Settings(
        agent=agent,
        key=key or None,
        key_source=key_source,
        name=name,
        voice=voice,
        origin=project.get("PINGVOICE_ORIGIN") or display_name(agent),
        briefings=entry.get("briefings") is True,
        base_url=base_url,
        notify_url=os.environ.get("PINGVOICE_API_URL") or base_url + "/api/notify",
        config_corrupt=corrupt,
        notifications=(agent != "codex" or entry.get("notifications") is not False),
    )


# ----------------------------------------------------------------- network

BAD_KEY = "The saved API key is not valid. Run the PingVoice setup skill to sign in again."
BAD_KEY_FROM_ENV = ("The API key in PINGVOICE_API_KEY (your environment or a project .env file) is not valid. "
                    "Remove or fix it, then run the PingVoice setup skill.")
CERT_MESSAGE = ("PingVoice could not verify the server's certificate. On macOS with Python from python.org, "
                'run "Install Certificates.command"; behind a company proxy, set SSL_CERT_FILE to your CA bundle.')


def key_is_valid(key: Optional[str]) -> bool:
    """A usable key is printable ASCII with no spaces."""
    return bool(key) and all(33 <= ord(c) <= 126 for c in key)


_OPENER = None


def _opener() -> Any:
    """The shared URL opener, built on first use. It never follows a redirect,
    which would forward the Authorization header to another host."""
    global _OPENER
    if _OPENER is None:
        import urllib.request

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args: Any, **kwargs: Any) -> None:
                return None

        _OPENER = urllib.request.build_opener(_NoRedirect)
    return _OPENER


def user_agent(agent: str) -> str:
    # Cloudflare's Browser Integrity Check rejects urllib's default User-Agent.
    return "PingVoice/%s (%s; +https://pingvoice.io)" % (VERSION, agent)


REFUSED = "PingVoice refused the request (HTTP 403). If this keeps happening, update the PingVoice plugin."


def _is_blocked(status: Optional[int], parsed: Dict[str, Any]) -> bool:
    """A 403 that is not our API's JSON is a CDN block page."""
    return status == 403 and not parsed


def _http_post(url: str, payload: Dict[str, Any], headers: Dict[str, str], agent: str,
               timeout: float) -> Tuple[Optional[int], bytes, str]:
    """POST JSON. Returns (status, body, failure): failure is '', 'timeout', 'cert' or 'network'.

    Never raises for a request-path problem and never exposes exception text,
    which could contain request headers.
    """
    import http.client
    import socket
    import ssl
    import urllib.error
    import urllib.request

    timeouts = (socket.timeout, TimeoutError)  # distinct classes before Python 3.10
    all_headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": user_agent(agent)}
    all_headers.update(headers)
    try:
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), method="POST", headers=all_headers)
        try:
            with _opener().open(request, timeout=timeout) as response:
                return response.status, response.read(), ""
        except urllib.error.HTTPError as e:
            try:
                return e.code, e.read(), ""
            finally:
                e.close()
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            return None, b"", "cert"
        return None, b"", "timeout" if isinstance(e.reason, timeouts) else "network"
    except ssl.SSLCertVerificationError:
        return None, b"", "cert"
    except timeouts:
        return None, b"", "timeout"
    except (OSError, ValueError, http.client.HTTPException):
        return None, b"", "network"


def _json_object(body: bytes) -> Dict[str, Any]:
    try:
        parsed = json.loads(body.decode("utf-8"))
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _cert_marker(agent: str) -> str:
    return os.path.join(config_dir(), "cert-failure-%s" % agent)


def _note_certificate_failure(agent: str, failed: bool, worked: bool) -> None:
    """Remember a certificate failure (cleared by the next request that works)."""
    try:
        if failed:
            _ensure_config_dir()
            with open(_cert_marker(agent), "w"):
                pass
        elif worked:
            os.unlink(_cert_marker(agent))
    except OSError:
        pass


def send(settings: Settings, message: str, timeout: float = 10) -> Tuple[bool, str]:
    """POST a message to the notify endpoint. Returns (ok, one-line text)."""
    if not key_is_valid(settings.key):
        return False, BAD_KEY_FROM_ENV if settings.key_source in ("env", "project") else BAD_KEY
    status, body, failure = _http_post(
        settings.notify_url,
        {"message": message, "voice_id": settings.voice or None, "origin": settings.origin},
        {"Authorization": "Bearer %s" % settings.key},
        settings.agent,
        timeout,
    )
    _note_certificate_failure(settings.agent, failure == "cert", failure == "")
    if failure == "cert":
        return False, CERT_MESSAGE
    if failure == "timeout":
        return False, "Error: Request timed out"
    if failure:
        return False, "Error: Could not connect to API. Is the server running?"
    parsed = _json_object(body)
    if _is_blocked(status, parsed):
        return False, REFUSED
    if status == 202:
        return True, "Queued: %s" % parsed.get("message_id", "unknown")
    if status == 401:
        return False, "Error: Invalid or expired API token"
    if status == 422:
        detail = json.dumps(parsed.get("errors", {}), ensure_ascii=False)
        return False, "Validation error: %s" % detail
    if status == 429:
        return False, "Error: Rate limit exceeded (10 requests/minute)"
    return False, "Error: HTTP %s" % status


# ------------------------------------------------------------------- login

# Injectable for tests: wall clock and sleep.
_now = time.time
_sleep = time.sleep

BAD_LINK = "The server returned an unexpected sign-in link, so sign-in was stopped."
BAD_RESPONSE = "Error: the server sent an unexpected sign-in response."
ALREADY_SET = "An API key is already set in your environment, so sign-in is not needed."


def _post_json(url: str, payload: Dict[str, Any], agent: str,
               timeout: float = 10) -> Tuple[Optional[int], Dict[str, Any], str]:
    """POST JSON without auth. Returns (status, body, failure); status is None on a request failure."""
    status, body, failure = _http_post(url, payload, {}, agent, timeout)
    return status, _json_object(body), failure


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _same_origin(url: str, base: str) -> bool:
    import urllib.parse

    try:
        a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
        return bool(a.scheme) and a.scheme == b.scheme and a.netloc.lower() == b.netloc.lower()
    except ValueError:
        return False


def _pending_path(agent: str) -> str:
    return os.path.join(config_dir(), "pending-%s.json" % agent)


def _write_pending(agent: str, data: Dict[str, Any]) -> None:
    _write_json_atomic(_pending_path(agent), data)


def _clear_pending(agent: str) -> None:
    try:
        os.unlink(_pending_path(agent))
    except OSError:
        pass


def _read_pending(agent: str) -> Optional[Dict[str, Any]]:
    try:
        with open(_pending_path(agent), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if not (isinstance(data.get("device_code"), str) and data["device_code"]):
        return None
    if not _is_number(data.get("expires_at")):
        return None
    if data.get("interval") is not None and not _is_number(data["interval"]):
        return None
    return data


def _valid_token_response(token: Any, device: Any) -> bool:
    return isinstance(token, str) and key_is_valid(token) and isinstance(device, str) and not _has_control(device)


def _poll(settings: Settings, pending: Dict[str, Any]) -> int:
    """Poll the token endpoint until approved, denied or expired."""
    agent = settings.agent
    interval = max(1, float(pending.get("interval") or 3))
    expires_at = float(pending["expires_at"])
    url = settings.base_url + "/api/agent/token"
    while True:
        if _now() >= expires_at:
            break
        status, body, failure = _post_json(url, {"device_code": pending["device_code"]}, agent)
        if failure == "cert":
            _clear_pending(agent)
            print(CERT_MESSAGE)
            return 1
        if not failure:
            if status == 200:
                token, device = body.get("token"), body.get("device_name")
                if device is None:
                    device = pending.get("device_name") or ""
                if not _valid_token_response(token, device):
                    _clear_pending(agent)
                    print(BAD_RESPONSE)
                    return 1
                _clear_pending(agent)
                try:
                    save_agent(agent, key=token)
                except Exception as e:
                    print("Signed in, but the key could not be saved: %s. Run setup again." % (getattr(e, "strerror", None) or e))
                    return 1
                print("Connected as %s on %s." % (display_name(agent), device))
                return 0
            error = body.get("error")
            if status == 400 and error == "access_denied":
                _clear_pending(agent)
                print("Sign-in was denied.")
                return 2
            if status == 400 and error == "expired_token":
                break
            retryable = status in (429,) or status >= 500 or (status == 400 and error == "authorization_pending")
            if not retryable:
                _clear_pending(agent)
                print(REFUSED if _is_blocked(status, body) else "Error: sign-in failed (HTTP %d)." % status)
                return 1
        if _now() + interval >= expires_at:
            break
        _sleep(interval)
    _clear_pending(agent)
    print("The sign-in link expired. Run login again.")
    return 3


def cmd_login(args: argparse.Namespace, settings: Settings) -> int:
    if settings.key and settings.key_source in ("env", "project"):
        print(ALREADY_SET)
        return 0
    agent = settings.agent
    if args.resume:
        pending = _read_pending(agent)
        if pending is None:
            print("No pending sign-in. Run login first.")
            return 1
        return _poll(settings, pending)

    import socket

    device = socket.gethostname()
    status, body, failure = _post_json(settings.base_url + "/api/agent/authorize",
                                       {"agent": agent, "device_name": device}, agent)
    if failure:
        print(CERT_MESSAGE if failure == "cert" else "Error: Could not connect to PingVoice.")
        return 1
    needed = ("device_code", "user_code", "verification_uri_complete")
    if status != 200 or not all(isinstance(body.get(k), str) and body[k] for k in needed):
        print(REFUSED if _is_blocked(status, body) else "Error: could not start sign-in (HTTP %d)." % status)
        return 1
    link, code = body["verification_uri_complete"], body["user_code"]
    if not _same_origin(link, settings.base_url) or _has_control(link) or _has_control(code):
        print(BAD_LINK)
        return 1
    for field in ("interval", "expires_in"):
        if body.get(field) is not None and not _is_number(body[field]):
            print(BAD_RESPONSE)
            return 1
    pending = {
        "device_code": body["device_code"],
        "device_name": device,
        "interval": body.get("interval") or 3,
        "expires_at": _now() + float(body.get("expires_in") or 600),
    }
    try:
        _write_pending(agent, pending)  # before the link is shown, so --resume works if this process is killed
    except OSError:
        if args.no_wait:
            print("Error: could not save the pending sign-in.")
            return 1
    print("Open this link to connect PingVoice:")
    print(link)
    print("Code: %s" % code)
    if args.no_wait:
        print("Run login --resume once the link is approved.")
        return 0
    print("Waiting for approval...")
    sys.stdout.flush()
    return _poll(settings, pending)


# ------------------------------------------------------------------- hooks

HINT_TEXT = "PingVoice is installed but not signed in. Run the PingVoice setup skill to connect it."
HINT_INTERVAL = 24 * 60 * 60
HOOK_TIMEOUT = 5
TURN_END_TIMEOUT = 3  # the Codex Stop hook is synchronous: it delays the end of every turn

# {name} is filled in only when a user name is set.
HOOK_MESSAGES = {
    "session-start": (
        [
            "cheerful: A fresh session is up, so let's start coding.",
            "relaxed: All set up and ready to go whenever you are.",
            "energetic: New session, clean slate. Let's build something good today.",
            "playful: The terminal's all warmed up. So, what are we making?",
            "upbeat: Back at it again. What should we tackle first?",
        ],
        [
            "cheerful: Hi {name}, the session is ready, so let's start coding.",
            "warm: Welcome back, {name}. It's good to be working together again.",
            "relaxed: {name}, everything's set up and ready whenever you are.",
        ],
    ),
    "needs-input": (
        [
            "curious: I've hit a question and need your input before going on.",
            "curious: There's a quick question waiting for you in the terminal.",
            "patient: I'm paused here until you get a chance to weigh in.",
            "thoughtful: This one is your call, so I'm waiting on you.",
            "calm: Standing by for your go-ahead whenever you're ready.",
        ],
        [
            "polite: {name}, I need your input before I can keep going.",
            "curious: I've got a question for you, {name}, whenever you have a moment.",
            "friendly: Over to you, {name}. I need a decision to continue.",
        ],
    ),
}


def pick_message(event: str, name: str) -> str:
    import random

    plain, named = HOOK_MESSAGES[event]
    messages = list(plain)
    if name:
        messages += [m.format(name=name) for m in named]
    return random.choice(messages)


def briefing_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "briefing.md")


# Agents whose briefing a hook speaks (see AGENTS) take their "Order of work"
# section from briefing-<agent>.md; everything above it is shared.
DELIVERY_HEADING = "\n## Order of work"


def briefing_text(agent: str) -> str:
    with open(briefing_path(), encoding="utf-8") as f:
        text = f.read().rstrip("\n")
    if AGENTS.get(agent, AGENTS["generic"])[1]:
        shared = text.split(DELIVERY_HEADING)[0]
        delivery = os.path.join(os.path.dirname(briefing_path()), "briefing-%s.md" % agent)
        with open(delivery, encoding="utf-8") as f:
            text = shared + "\n" + f.read().rstrip("\n")
    return text


BRIEFING_MAX = 600
# A whole line: optional markdown (*, _; never a > quote), the speaker emoji, then quoted text.
_SPEAKER_LINE = r'^[\s*_]*\U0001F50A\uFE0F?[\s*_]*["\u201C\u201D](.+)["\u201C\u201D][\s*_]*$'


def extract_briefing(message: str) -> Optional[str]:
    """The text of the final 🔊 "..." line, capped at BRIEFING_MAX, or None.

    Only the last non-blank line of the message counts, and not when it sits
    inside a fenced code block.
    """
    lines = message.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return None
    match = re.match(_SPEAKER_LINE, lines[-1])
    if not match:
        return None
    fences = sum(1 for line in lines[:-1] if line.lstrip().startswith(("```", "~~~")))
    if fences % 2:
        return None
    return match.group(1).strip()[:BRIEFING_MAX].rstrip() or None


def _speak_turn_end(payload: str, args: argparse.Namespace) -> None:
    """Stop hook: speak the briefing line of the final message. Never prints.

    Returns before loading settings (or a project .env) when there is nothing to speak.
    """
    try:
        data = json.loads(payload)
    except ValueError:
        return
    message = data.get("last_assistant_message") if isinstance(data, dict) else None
    briefing = extract_briefing(message) if isinstance(message, str) else None
    if not briefing:
        return
    settings = load_settings(args.agent)
    if settings.key and settings.briefings:
        send(settings, briefing, timeout=TURN_END_TIMEOUT)


def _print_once_a_day(stamp_name: str, text: str) -> None:
    stamp = os.path.join(config_dir(), stamp_name)
    try:
        if _now() - os.stat(stamp).st_mtime < HINT_INTERVAL:
            return
    except OSError:
        pass
    print(text)
    try:
        _ensure_config_dir()
        with open(stamp, "w"):
            pass
    except OSError:
        pass


def _read_stdin() -> str:
    """The hook payload as UTF-8 whatever the locale (Windows ANSI code page, LC_ALL=C)."""
    if sys.stdin.isatty():
        return ""
    raw = getattr(sys.stdin, "buffer", None)
    return raw.read().decode("utf-8", "replace") if raw else sys.stdin.read()


def _run_hook(args: argparse.Namespace) -> None:
    payload = _read_stdin()
    if args.event == "turn-end":
        _speak_turn_end(payload, args)
        return
    settings = load_settings(args.agent)
    if not settings.key:
        if args.event == "session-start":
            _print_once_a_day("hint-%s.stamp" % settings.agent, HINT_TEXT)
        return
    if settings.notifications:
        send(settings, pick_message(args.event, settings.name), timeout=HOOK_TIMEOUT)
    if args.event == "session-start" and os.path.exists(_cert_marker(settings.agent)):
        _print_once_a_day("cert-hint-%s.stamp" % settings.agent, CERT_MESSAGE)
    if args.context and args.event == "session-start" and settings.briefings:
        print(briefing_text(settings.agent))
        if settings.name:
            print("The user's name is %s." % settings.name)


def cmd_hook(args: argparse.Namespace) -> int:
    """Hooks never block or break the agent: exit 0, silent on failure."""
    try:
        _run_hook(args)
    except Exception:
        pass
    return 0


# ------------------------------------------------------------- subcommands

def cmd_speak(args: argparse.Namespace, settings: Settings) -> int:
    if not settings.key:
        print(NOT_SIGNED_IN)
        return 1
    ok, line = send(settings, " ".join(args.words))
    print(line)
    return 0 if ok else 1


def cmd_status(args: argparse.Namespace, settings: Settings) -> int:
    print("agent: %s" % settings.agent)
    usable = key_is_valid(settings.key)
    print("signed_in: %s" % ("yes" if usable else "no"))
    if settings.key and not usable:
        print("key: not valid, run the PingVoice setup skill")
    print("key_source: %s" % (settings.key_source or "none"))
    if settings.agent == "codex":
        print("notifications: %s" % ("on" if settings.notifications else "off"))
    print("briefings: %s" % ("on" if settings.briefings else "off"))
    print("name: %s" % settings.name)
    print("voice: %s" % settings.voice)
    if settings.config_corrupt:
        print("config: unreadable (ignored); %s" % config_path())
    if os.path.exists(_cert_marker(settings.agent)):
        print("certificate: the last request could not verify the server's certificate (see the README)")
    return 0


def cmd_config_set(args: argparse.Namespace, settings: Settings) -> int:
    if args.field == "briefings":
        value = args.value.strip().lower()
        if value not in ("on", "off", "true", "false", "yes", "no", "1", "0"):
            print("Error: briefings must be on or off")
            return 1
    try:
        if args.field == "mode":
            if args.agent != "codex" or args.value not in ("assistant", "notifications", "on-demand"):
                print("Error: Codex mode must be assistant, notifications or on-demand")
                return 1
            save_agent(args.agent, notifications=args.value != "on-demand", briefings=args.value == "assistant")
        elif args.field == "briefings":
            save_agent(args.agent, briefings=value in ("on", "true", "yes", "1"))
        else:
            save_shared(**{args.field: args.value})
    except OSError as e:
        return _save_failed(e)
    return 0


def _save_failed(e: OSError) -> int:
    print("Error: could not save PingVoice settings to %s (%s)." % (config_dir(), e.strerror or e))
    return 1


def cmd_logout(args: argparse.Namespace, settings: Settings) -> int:
    try:
        data, _ = read_config()
        entry = _agent_entry(data, args.agent)
        if "key" in entry:
            del entry["key"]
            _write_config(data)
    except OSError as e:
        return _save_failed(e)
    return 0


def build_parser() -> "argparse.ArgumentParser":
    import argparse

    parser = argparse.ArgumentParser(prog="pingvoice", description="PingVoice agent client")
    parser.add_argument("--agent", default="generic", choices=sorted(AGENTS))
    sub = parser.add_subparsers(dest="command", required=True)

    speak = sub.add_parser("speak", help="speak a message aloud")
    speak.add_argument("words", nargs="+", metavar="word")
    speak.set_defaults(func=cmd_speak)

    status = sub.add_parser("status", help="show sign-in state and settings")
    status.set_defaults(func=cmd_status)

    config = sub.add_parser("config", help="change settings")
    config_sub = config.add_subparsers(dest="config_command", required=True)
    cset = config_sub.add_parser("set", help="set Codex mode, briefings, name or voice")
    cset.add_argument("field", choices=["briefings", "name", "voice", "mode"])
    cset.add_argument("value")
    cset.set_defaults(func=cmd_config_set)

    login = sub.add_parser("login", help="sign in by link")
    mode = login.add_mutually_exclusive_group()
    mode.add_argument("--no-wait", action="store_true", help="print the link and exit")
    mode.add_argument("--resume", action="store_true", help="finish a --no-wait sign-in")
    login.set_defaults(func=cmd_login)

    hook = sub.add_parser("hook", help="run an agent hook (always exits 0)")
    hook.add_argument("event", choices=HOOK_EVENTS)
    hook.add_argument("--context", action="store_true", help="also print the briefing when briefings are on")

    logout = sub.add_parser("logout", help="remove this agent's key")
    logout.set_defaults(func=cmd_logout)
    return parser


HOOK_EVENTS = sorted(list(HOOK_MESSAGES) + ["turn-end"])


def _parse_hook_call(tokens: List[str]) -> Optional[types.SimpleNamespace]:
    """Parse `[--agent <id>] hook <event> [--context]` without argparse (hooks must start fast).

    Anything else, such as a newer hooks file's event or flag, is None: the
    caller then exits 0 silently rather than breaking the agent.
    """
    rest = list(tokens)
    agent = "generic"
    if rest[:1] == ["--agent"] and len(rest) > 1:
        agent, rest = rest[1], rest[2:]
    if agent not in AGENTS or rest[:1] != ["hook"] or len(rest) < 2 or rest[1] not in HOOK_EVENTS:
        return None
    if any(flag != "--context" for flag in rest[2:]) or (len(rest) > 2 and rest[1] != "session-start"):
        return None
    return types.SimpleNamespace(agent=agent, command="hook", event=rest[1], context=len(rest) > 2)


def _is_hook_call(argv: List[str]) -> bool:
    """True when the first positional argument is `hook`."""
    skip = False
    for token in argv:
        if skip:
            skip = False
        elif token == "--agent":
            skip = True
        elif not token.startswith("-"):
            return token == "hook"
    return False


def _use_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def main(argv: Optional[List[str]] = None) -> int:
    _use_utf8()
    tokens = sys.argv[1:] if argv is None else argv
    if _is_hook_call(tokens):
        args = _parse_hook_call(tokens)
        return cmd_hook(args) if args else 0
    args = build_parser().parse_args(tokens)
    return args.func(args, load_settings(args.agent))


if __name__ == "__main__":
    sys.exit(main())
