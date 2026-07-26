#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Notify before the weekly quota runs out, instead of waiting to be noticed.

Runs as a Claude Code Stop hook (once per turn). Reads the snapshot that
statusline.py leaves behind, so it needs no API access of its own.

Deduplication is the whole design. A notification that fires every turn gets
muted within a day, which is the same as having no alert. So: one notification
per threshold per reset cycle. Crossing a higher threshold (85 → 95) speaks
again; sitting at 90% does not.

Install (~/.claude/settings.json):

    "hooks": {"Stop": [{"matcher": "*", "hooks": [
        {"type": "command",
         "command": "/usr/bin/python3 /path/to/quota_alert.py", "timeout": 10}]}]}

Thresholds via AGENT_QUOTA_THRESHOLDS, e.g. "seven_day=80,95 five_hour=90".
macOS only: notification delivery goes through osascript.
"""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import i18n
import paths

DEFAULTS = [
    ("seven_day", "window_7d", [95, 85]),
    ("five_hour", "window_5h", [95]),
]


def thresholds():
    """Allow overrides like "seven_day=80,95 five_hour=90"; ignore junk quietly."""
    raw = os.environ.get("AGENT_QUOTA_THRESHOLDS")
    if not raw:
        return DEFAULTS
    overrides = {}
    for chunk in raw.replace(",", " ").split():
        if "=" not in chunk:
            continue
        key, _, values = chunk.partition("=")
        nums = [int(v) for v in values.split("|") if v.strip().isdigit()]
        if nums:
            overrides[key.strip()] = sorted(nums, reverse=True)
    return [(k, label, overrides.get(k, default))
            for k, label, default in DEFAULTS]


def notify(title, body):
    if sys.platform != "darwin":
        # No cross-platform backend yet; stay silent rather than pretend.
        return
    script = 'display notification %s with title %s sound name "Submarine"' % (
        json.dumps(body), json.dumps(title),
    )
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script], timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def load(path, default):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (IOError, OSError, ValueError):
        return default


def main():
    # --test fires one notification regardless of thresholds. macOS gives no way
    # to query notification permission, so the only honest check is to send one.
    if "--test" in sys.argv:
        S = i18n.Strings()
        notify(S("alert_title", S("window_7d_long"), 12), S("alert_body", 88, 85))
        print("Sent a test notification. If no banner appeared, allow "
              "notifications for your terminal in System Settings.")
        return 0

    sys.stdin.read()  # hook payload is unused, but must be drained

    quota = load(paths.QUOTA_SNAPSHOT, None)
    if not quota or not quota.get("rate_limits"):
        return 0

    S = i18n.Strings()
    state = load(paths.ALERT_STATE, {})
    changed = False

    for key, label_key, marks in thresholds():
        block = (quota["rate_limits"] or {}).get(key) or {}
        used = block.get("used_percentage")
        if used is None:
            continue
        # The reset timestamp identifies the cycle: crossing a reset invalidates
        # every previous notification for that window automatically.
        cycle = str(block.get("resets_at") or "")
        for mark in marks:
            if used < mark:
                continue
            marker = "%s@%s" % (mark, cycle)
            if state.get(key) == marker:
                break  # already announced this threshold this cycle
            state[key] = marker
            changed = True
            notify(S("alert_title", S(label_key), max(0, 100 - int(used))),
                   S("alert_body", int(used), mark))
            break      # only ever report the highest threshold reached

    if changed and paths.ensure_home():
        try:
            with open(paths.ALERT_STATE, "w") as fh:
                json.dump(state, fh)
        except (IOError, OSError):
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
