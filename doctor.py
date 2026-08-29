#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Check whether agent-quota is actually working, and say what to do if not.

    python3 doctor.py

Most "it doesn't work" reports for a tool like this have one of five causes, and
all five are checkable locally: the status line was never wired up, Claude Code
has not reloaded settings, ccusage is missing, no snapshot exists yet, or macOS
is swallowing the notifications. Each check below prints the fix rather than just
the failure — a diagnostic that only says "no" makes you go read the README again.

Exit code is 1 if anything failed, so this can gate a CI or a setup script.
"""

import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import paths

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.expanduser("~/.claude/settings.json")

OK, WARN, FAIL = "ok", "warn", "fail"
MARK = {OK: "  ok  ", WARN: " warn ", FAIL: " FAIL "}

results = []


def check(name, status, detail, fix=None):
    results.append((name, status, detail, fix))


def settings_blob():
    try:
        with open(SETTINGS) as fh:
            return json.load(fh)
    except (IOError, OSError):
        return None
    except ValueError:
        return False   # present but unparseable


def run():
    # --- interpreter ---
    v = sys.version_info
    check("python", OK if v >= (3, 8) else FAIL,
          "%d.%d.%d at %s" % (v[0], v[1], v[2], sys.executable),
          "Python 3.8+ required" if v < (3, 8) else None)

    # --- ccusage (only the cost half depends on it) ---
    ccusage = paths.find_ccusage()
    found = os.path.isabs(ccusage) and os.path.exists(ccusage)
    version = ""
    if found:
        try:
            version = subprocess.check_output(
                [ccusage, "--version"], stderr=subprocess.DEVNULL,
                env=paths.child_env(ccusage), timeout=60).decode().strip()
        except (subprocess.SubprocessError, OSError):
            version = "(found, but --version failed)"
    check("ccusage", OK if found else WARN,
          "%s %s" % (ccusage, version) if found else "not found",
          None if found else "npm i -g ccusage — only the cost charts need it; "
                            "quota works without it")

    # --- settings wiring ---
    blob = settings_blob()
    if blob is None:
        check("settings.json", FAIL, "%s does not exist" % SETTINGS,
              "python3 %s/install.py" % HERE)
    elif blob is False:
        check("settings.json", FAIL, "%s is not valid JSON" % SETTINGS,
              "fix the syntax by hand; nothing here can read it")
    else:
        cmd = (blob.get("statusLine") or {}).get("command", "")
        if "statusline.py" not in cmd:
            check("status line", FAIL,
                  "not wired" if not cmd else "points elsewhere: %s" % cmd,
                  "python3 %s/install.py" % HERE)
        elif HERE not in cmd:
            check("status line", WARN, "wired to a different copy: %s" % cmd,
                  "python3 %s/install.py  (repoints it here)" % HERE)
        else:
            check("status line", OK, cmd)

    # --- is a project overriding it? ---
    # Project settings win over ~/.claude/settings.json, so a repo that ships its
    # own statusLine silently switches agent-quota off for every session opened in
    # it — and the snapshot the dashboard and the alert read stops being written.
    # Only the current directory is checked; run this from a project to test it.
    overrides = []
    for name in ("settings.json", "settings.local.json"):
        local = os.path.join(os.getcwd(), ".claude", name)
        try:
            with open(local) as fh:
                cmd = (json.load(fh).get("statusLine") or {}).get("command", "")
        except (IOError, OSError, ValueError):
            continue
        if cmd and "statusline.py" not in cmd:
            overrides.append((local, cmd))
    if overrides:
        check("project override", FAIL,
              "%s sets statusLine to %s" % (overrides[0][0], overrides[0][1]),
              "remove the statusLine key from %s so the global one applies"
              % ", ".join(f for f, _ in overrides))
    else:
        check("project override", OK, "none in %s/.claude" % os.getcwd())

    if isinstance(blob, dict):
        hooks = [h.get("command", "")
                 for g in (blob.get("hooks", {}).get("Stop") or [])
                 for h in g.get("hooks", [])]
        ours = [h for h in hooks if "quota_alert.py" in h]
        if not ours:
            check("quota alert", WARN, "not wired",
                  "python3 %s/install.py  (or skip it — the status bar still works)" % HERE)
        elif not any(HERE in h for h in ours):
            check("quota alert", WARN, "wired to a different copy: %s" % ours[0],
                  "python3 %s/install.py" % HERE)
        else:
            check("quota alert", OK, ours[0])

    # --- has the status line actually run? ---
    try:
        age = time.time() - os.path.getmtime(paths.QUOTA_SNAPSHOT)
        with open(paths.QUOTA_SNAPSHOT) as fh:
            snap = json.load(fh)
        limits = snap.get("rate_limits") or {}
        parts = ["%s %s%% used" % (k, b.get("used_percentage"))
                 for k, b in limits.items() if b]
        if not parts:
            check("quota snapshot", WARN, "written, but contains no rate_limits",
                  "your plan or Claude Code build may not report quota; "
                  "check /usage in a session")
        else:
            check("quota snapshot", OK if age < 86400 else WARN,
                  "%s  (%d min old)" % (", ".join(parts), age / 60),
                  None if age < 86400 else "stale — send a message in Claude Code to refresh")
    except (IOError, OSError):
        check("quota snapshot", FAIL, "no snapshot at %s" % paths.QUOTA_SNAPSHOT,
              "restart Claude Code (or open /hooks) so the status line runs, "
              "then send any message")
    except ValueError:
        check("quota snapshot", FAIL, "snapshot is corrupt",
              "delete %s and let it rewrite" % paths.QUOTA_SNAPSHOT)

    # --- burn-down history ---
    try:
        with open(paths.QUOTA_HISTORY) as fh:
            rows = sum(1 for line in fh if line.strip())
        check("burn-down history", OK if rows >= 3 else WARN,
              "%d samples" % rows,
              None if rows >= 3 else "needs 3+ for a trend line; "
                                     "one is recorded every 10 minutes of use")
    except (IOError, OSError):
        check("burn-down history", WARN, "none yet",
              "accumulates as you use Claude Code")

    # --- codex ---
    if not os.path.isdir(paths.CODEX_SESSIONS):
        check("codex quota", WARN, "no %s — Codex CLI not in use?" % paths.CODEX_SESSIONS,
              "harmless if you don't use Codex")
    else:
        try:
            import codex_quota
            data = codex_quota.read()
        except Exception as exc:                      # noqa: BLE001 - report, don't crash
            data = None
            check("codex quota", WARN, "reader failed: %s" % exc, None)
        if data:
            w = data["windows"][-1]
            check("codex quota", OK, "%s%% used, captured %d min ago"
                  % (w["used_percentage"], (time.time() - data["captured_at"]) / 60))
        elif os.path.isdir(paths.CODEX_SESSIONS):
            check("codex quota", WARN, "no rate_limits event in recent sessions",
                  "run Codex once; the figure is only written after an API response")

    # --- dashboard ---
    if os.path.exists(paths.DASHBOARD):
        age = time.time() - os.path.getmtime(paths.DASHBOARD)
        check("dashboard", OK if age < 86400 * 2 else WARN,
              "%s  (%d h old)" % (paths.DASHBOARD, age / 3600),
              None if age < 86400 * 2 else "python3 %s/build_dashboard.py" % HERE)
    else:
        check("dashboard", WARN, "not built yet",
              "python3 %s/build_dashboard.py --open" % HERE)

    # --- notifications: not introspectable, so hand over a way to test ---
    if sys.platform == "darwin":
        check("notifications", WARN, "cannot be checked programmatically",
              "python3 %s/quota_alert.py --test — if no banner appears, allow "
              "notifications for your terminal in System Settings" % HERE)
    else:
        check("notifications", WARN, "unsupported on %s" % sys.platform,
              "alerts are macOS-only; everything else works")


def main():
    run()
    width = max(len(n) for n, _, _, _ in results)
    print()
    for name, status, detail, fix in results:
        print("[%s] %-*s  %s" % (MARK[status], width, name, detail))
        if fix:
            print("%s→ %s" % (" " * (width + 11), fix))
    failed = sum(1 for _, s, _, _ in results if s == FAIL)
    warned = sum(1 for _, s, _, _ in results if s == WARN)
    print("\n%d ok, %d warnings, %d failures\n"
          % (len(results) - failed - warned, warned, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
