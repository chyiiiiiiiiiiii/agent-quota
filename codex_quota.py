#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read the Codex CLI's subscription quota out of its session logs.

There is no `codex usage` command. But after every API response the CLI writes
the server-reported rate limits into a `token_count` event in
`~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`:

    {"type":"event_msg","payload":{"type":"token_count","info":{…},
      "rate_limits":{"primary":{"used_percent":3.0,"window_minutes":10080,
                                "resets_at":1785555123},
                     "secondary":null,"plan_type":"plus",…}}}

This reads the most recent one. That means the number is exactly as fresh as
your last Codex session — every caller must surface `captured_at` alongside it,
or the reader will mistake a stale snapshot for a live reading.

Run directly to print JSON.
"""

import calendar
import datetime as dt
import json
import os
import sys

import paths

TAIL_BYTES = 512 * 1024   # rollout files grow large; only the tail can be newest
MAX_FILES = 12            # give up rather than walk an entire session archive


def _newest_rollouts(limit):
    """Yield rollout paths, newest first, pruning by the YYYY/MM/DD layout.

    Globbing the whole tree gets slow once a few thousand sessions accumulate,
    and the answer is almost always in today's directory.
    """
    found = []
    root = paths.CODEX_SESSIONS
    if not os.path.isdir(root):
        return found
    for year in sorted(os.listdir(root), reverse=True):
        ydir = os.path.join(root, year)
        if not os.path.isdir(ydir):
            continue
        for month in sorted(os.listdir(ydir), reverse=True):
            mdir = os.path.join(ydir, month)
            if not os.path.isdir(mdir):
                continue
            for day in sorted(os.listdir(mdir), reverse=True):
                ddir = os.path.join(mdir, day)
                if not os.path.isdir(ddir):
                    continue
                files = [os.path.join(ddir, f) for f in os.listdir(ddir)
                         if f.startswith("rollout-") and f.endswith(".jsonl")]
                files.sort(key=os.path.getmtime, reverse=True)
                found.extend(files)
                if len(found) >= limit:
                    return found[:limit]
    return found[:limit]


def _scan(path):
    """Find the last usable rate_limits record in one rollout file."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > TAIL_BYTES:
                fh.seek(size - TAIL_BYTES)
                fh.readline()  # discard the half line the seek landed inside
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except (IOError, OSError):
        return None

    for line in reversed(lines):
        if '"rate_limits"' not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        limits = (event.get("payload") or {}).get("rate_limits") or {}
        if not limits.get("primary"):
            continue
        return event.get("timestamp"), limits
    return None


def _iso_to_epoch(stamp):
    if not stamp:
        return None
    try:
        clean = stamp.replace("Z", "").split(".")[0]
        parsed = dt.datetime.strptime(clean, "%Y-%m-%dT%H:%M:%S")
        return calendar.timegm(parsed.timetuple())  # the log writes UTC
    except ValueError:
        return None


def _window(block):
    """Normalise one window into the same shape the Claude side produces."""
    if not block or block.get("used_percent") is None:
        return None
    minutes = block.get("window_minutes") or 0
    return {
        "used_percentage": round(float(block["used_percent"]), 1),
        "resets_at": block.get("resets_at"),
        "window_minutes": minutes,
        # display-neutral: the caller localises using these numbers
        "window_hours": round(minutes / 60.0, 2) if minutes else None,
    }


def read():
    for path in _newest_rollouts(MAX_FILES):
        hit = _scan(path)
        if not hit:
            continue
        stamp, limits = hit
        windows = [w for w in (_window(limits.get("primary")),
                               _window(limits.get("secondary"))) if w]
        if not windows:
            continue
        windows.sort(key=lambda w: w["window_minutes"])  # short window first
        return {
            "captured_at": _iso_to_epoch(stamp) or int(os.path.getmtime(path)),
            "plan_type": limits.get("plan_type"),
            "windows": windows,
        }
    return None


if __name__ == "__main__":
    data = read()
    if not data:
        sys.stderr.write(
            "No Codex quota found (no rate_limits event under %s)\n"
            % paths.CODEX_SESSIONS
        )
        sys.exit(1)
    print(json.dumps(data, ensure_ascii=False, indent=2))
