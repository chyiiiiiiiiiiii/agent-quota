#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Where agent-quota keeps its state, and where the agents keep theirs.

Nothing in this project hardcodes a user's home path. Override any of these with
environment variables if your setup differs:

    AGENT_QUOTA_HOME     state directory        (default ~/.agent-quota)
    AGENT_QUOTA_LANG     force a UI language    (default: follow the OS)
    CODEX_HOME           Codex CLI state        (default ~/.codex)
"""

import glob
import os
import shutil

HOME = os.path.expanduser(
    os.environ.get("AGENT_QUOTA_HOME") or "~/.agent-quota"
)

QUOTA_SNAPSHOT = os.path.join(HOME, "quota.json")
QUOTA_HISTORY = os.path.join(HOME, "quota-history.jsonl")
ALERT_STATE = os.path.join(HOME, "alert-state.json")
LOCALE_CACHE = os.path.join(HOME, "locale")
DASHBOARD = os.path.join(HOME, "dashboard.html")

CODEX_HOME = os.path.expanduser(os.environ.get("CODEX_HOME") or "~/.codex")
CODEX_SESSIONS = os.path.join(CODEX_HOME, "sessions")

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "template.html")


def ensure_home():
    """Create the state directory on demand.

    Called from the statusline, which runs on every render — so it has to be
    cheap and it must never raise. A missing state dir degrades to "no history",
    never to a broken status bar.
    """
    try:
        os.makedirs(HOME, exist_ok=True)
        return True
    except OSError:
        return False


def find_ccusage():
    """Locate the ccusage executable.

    Never hardcode an nvm version directory — one `nvm install` and the path is
    gone. launchd also starts with a PATH that has no nvm in it, so PATH lookup
    alone is not enough either. Try both, then the usual package managers.
    """
    found = shutil.which("ccusage")
    if found:
        return found
    candidates = glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/ccusage"))
    candidates += glob.glob(os.path.expanduser("~/.volta/bin/ccusage"))
    candidates += glob.glob(os.path.expanduser("~/.bun/bin/ccusage"))
    if candidates:
        # Newest install wins when several Node versions are present.
        return max(candidates, key=os.path.getmtime)
    for path in ("/opt/homebrew/bin/ccusage", "/usr/local/bin/ccusage"):
        if os.path.exists(path):
            return path
    return "ccusage"  # let PATH try; the caller reports the failure


def child_env(executable):
    """Environment for running `executable`, with its own bin dir on PATH.

    ccusage ships as a Node shim, so the interpreter named in its shebang has to
    be reachable. Resolving the shim's path is not sufficient — without `node`
    beside it on PATH the process exits 127. That bin dir holds both.
    """
    env = dict(os.environ)
    bindir = os.path.dirname(executable)
    if bindir:
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    return env
