#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Claude Code statusLine: show subscription quota remaining, not estimated cost.

Claude Code pipes a JSON payload in on stdin. It carries an undocumented field
that no usage tool surfaces:

    "rate_limits": {"five_hour":  {"used_percentage": 6,  "resets_at": …},
                    "seven_day":  {"used_percentage": 89, "resets_at": …}}

Output:

    Opus 5 · high │ 5小時 剩 96% ↻3小時 │ 本週 剩 11% ↻21小時 │ 上下文 剩 90% │ 本次 $2.48

Every segment names itself. A bare "11%" is not information — the reader cannot
tell what it is a percentage of, or whether it means remaining or consumed. So
the shape is always: noun, "left", value. Keep the line compact — the shipped
locales land at 86-87 display columns; past roughly 90 a terminal truncates, and
what gets cut is the right-hand side you were trying to read.

Deliberately Claude-only. Codex quota belongs in the dashboard, not mixed into
Claude Code's own status bar.

Install (~/.claude/settings.json):

    "statusLine": {"type": "command",
                   "command": "/usr/bin/python3 /path/to/statusline.py"}
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import i18n
import paths

HISTORY_MIN_GAP = 600  # seconds; renders happen ~1/s, so throttle hard

RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
GREEN = "\033[38;5;71m"
YELLOW = "\033[38;5;179m"
RED = "\033[38;5;167m"
BLUE = "\033[38;5;110m"
GREY = "\033[38;5;245m"


def tone(left_pct):
    """Colour by what is LEFT: less remaining is redder."""
    if left_pct <= 20:
        return RED
    if left_pct <= 50:
        return YELLOW
    return GREEN


def short_eta(ts, S):
    """Coarsest useful unit — a status bar has no room for hh:mm:ss."""
    if not ts:
        return ""
    delta = int(ts - time.time())
    if delta <= 0:
        return S("reset_now")
    if delta >= 86400:
        return S("window_days", int(round(delta / 86400.0)))
    if delta >= 3600:
        return S("window_hours", int(round(delta / 3600.0)))
    return S("window_minutes", max(1, delta // 60))


def persist(limits):
    """Snapshot for the dashboard, plus an append-only history for the burn chart.

    Runs on every render, so every failure is swallowed: better to lose a
    snapshot than to blank the status bar.
    """
    if not limits or not paths.ensure_home():
        return
    now = int(time.time())
    try:
        with open(paths.QUOTA_SNAPSHOT, "w") as fh:
            json.dump({"captured_at": now, "rate_limits": limits}, fh)
    except (IOError, OSError):
        return

    try:
        last = os.path.getmtime(paths.QUOTA_HISTORY)
    except OSError:
        last = 0
    if now - last < HISTORY_MIN_GAP:
        return
    try:
        row = {"t": now}
        for key, short in (("five_hour", "h5"), ("seven_day", "d7")):
            block = limits.get(key) or {}
            if block.get("used_percentage") is not None:
                row[short] = block["used_percentage"]
                row[short + "_resets"] = block.get("resets_at")
        with open(paths.QUOTA_HISTORY, "a") as fh:
            fh.write(json.dumps(row) + "\n")
    except (IOError, OSError):
        pass


def quota_segment(label, block, S):
    if not block or block.get("used_percentage") is None:
        return None
    left = max(0, 100 - block["used_percentage"])
    eta = short_eta(block.get("resets_at"), S)
    tail = " %s↻%s%s" % (DIM, eta, RESET) if eta else ""
    return "%s%s%s %s%d%%%s%s" % (
        GREY, S("left", label), RESET, tone(left) + BOLD, left, RESET, tail,
    )


def main():
    S = i18n.Strings()
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return

    parts = []

    model = (data.get("model") or {}).get("display_name")
    if model:
        head = "%s%s%s" % (BLUE + BOLD, model, RESET)
        effort = (data.get("effort") or {}).get("level")
        if effort and effort != "medium":
            head += "%s · %s%s" % (DIM, effort, RESET)
        if data.get("fast_mode"):
            head += "%s · fast%s" % (DIM, RESET)
        parts.append(head)

    limits = data.get("rate_limits") or {}
    persist(limits)
    for key, label_key in (("five_hour", "window_5h"), ("seven_day", "window_7d")):
        segment = quota_segment(S(label_key), limits.get(key), S)
        if segment:
            parts.append(segment)
    if not limits:
        # API-key users and older Claude Code builds have no such field. Say so
        # rather than leaving a silent gap the reader has to interpret.
        parts.append("%s%s%s" % (DIM, S("quota_none"), RESET))

    used = (data.get("context_window") or {}).get("used_percentage")
    if used is not None:
        left = max(0, 100 - used)
        parts.append("%s%s%s %s%d%%%s" % (
            GREY, S("left", S("context")), RESET, tone(left) + BOLD, left, RESET,
        ))

    cost = (data.get("cost") or {}).get("total_cost_usd")
    if cost is not None:
        parts.append("%s%s%s" % (DIM, S("session_cost", cost), RESET))

    sys.stdout.write((" %s│%s " % (DIM, RESET)).join(parts))


if __name__ == "__main__":
    main()
