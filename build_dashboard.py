#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the usage & quota dashboard as one self-contained HTML file.

    python3 build_dashboard.py [-o OUTPUT] [--open]

Two data sources, kept apart on purpose because they mean different things:

  quota    — real subscription quota. Claude from the snapshot statusline.py
             writes; Codex read back from its session logs. Both are snapshots.
  ccusage  — tokens and *equivalent* cost reconstructed from local logs. Has no
             conversion to subscription quota whatsoever.

Cost stops at the agent/day level and never descends to per-model. The Codex log
reports only a daily total with no per-model cost, so apportioning it across
models would be inventing numbers. Model comparison therefore uses tokens.
"""

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import codex_quota
import i18n
import paths

AGENTS = ["claude", "codex", "gemini"]
HISTORY_KEEP = 600  # ~4 days at one sample per 10 minutes
MODEL_LIMIT = 12

CCUSAGE = paths.find_ccusage()


def run_ccusage(agent):
    """`ccusage <agent> daily --json`; an unavailable agent yields no rows.

    Never passes --offline: cached pricing measurably understates the total
    (~10% low in testing), and a wrong number is worse than a slow one.
    """
    try:
        out = subprocess.check_output(
            [CCUSAGE, agent, "daily", "--json"],
            stderr=subprocess.PIPE, env=paths.child_env(CCUSAGE),
        )
    except (subprocess.CalledProcessError, OSError) as exc:
        sys.stderr.write("warn: ccusage %s unavailable (%s)\n" % (agent, exc))
        return []
    try:
        return json.loads(out.decode("utf-8")).get("daily", [])
    except ValueError:
        sys.stderr.write("warn: ccusage %s returned non-JSON\n" % agent)
        return []


def row_cost(row):
    # claude/gemini report totalCost, codex reports costUSD; same meaning
    for key in ("totalCost", "costUSD"):
        if row.get(key) is not None:
            return float(row[key])
    return 0.0


def row_models(row):
    """[(model, tokens)] — absorbs claude/gemini's list and codex's dict shape."""
    out = []
    for entry in row.get("modelBreakdowns") or []:
        name = entry.get("modelName")
        if name:
            out.append((name, sum(int(entry.get(k) or 0) for k in (
                "inputTokens", "outputTokens",
                "cacheCreationTokens", "cacheReadTokens"))))
    for name, stats in (row.get("models") or {}).items():
        out.append((name, int(stats.get("totalTokens") or 0)))
    return out


def collect():
    by_date, models = {}, {}
    for agent in AGENTS:
        for row in run_ccusage(agent):
            date = row.get("date") or row.get("period")
            if not date:
                continue
            by_date.setdefault(date, {})[agent] = {
                "cost": row_cost(row),
                "tokens": int(row.get("totalTokens") or 0),
            }
            for name, tokens in row_models(row):
                slot = models.setdefault(
                    name, {"name": name, "agent": agent, "tokens": 0})
                slot["tokens"] += tokens

    daily = [{"date": d, "byAgent": by_date[d]} for d in sorted(by_date)]
    ranked = sorted(models.values(), key=lambda m: -m["tokens"])
    return daily, ranked


def weekly(daily):
    """Monday-start buckets, matching `ccusage weekly`."""
    weeks = {}
    for day in daily:
        date = dt.datetime.strptime(day["date"], "%Y-%m-%d").date()
        start = (date - dt.timedelta(days=date.weekday())).isoformat()
        bucket = weeks.setdefault(start, {})
        for agent, values in day["byAgent"].items():
            acc = bucket.setdefault(agent, {"cost": 0.0, "tokens": 0})
            acc["cost"] += values["cost"]
            acc["tokens"] += values["tokens"]
    return [{"date": w, "byAgent": weeks[w]} for w in sorted(weeks)]


def load_claude_quota():
    try:
        with open(paths.QUOTA_SNAPSHOT) as fh:
            return json.load(fh)
    except (IOError, OSError, ValueError):
        return None


def load_history():
    try:
        with open(paths.QUOTA_HISTORY) as fh:
            lines = fh.readlines()[-HISTORY_KEEP:]
    except (IOError, OSError):
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("t"):
            rows.append(row)
    rows.sort(key=lambda r: r["t"])
    return rows


def demo_data():
    """Synthetic dataset, for README screenshots and for trying this before installing.

    Fixed shape, no randomness, so a regenerated screenshot is diffable.
    """
    today = dt.date.today()
    daily = []
    for offset in range(41, -1, -1):
        day = today - dt.timedelta(days=offset)
        wave = 18 + 34 * abs(((offset * 7) % 20) - 10) / 10.0
        row = {"claude": {"cost": round(wave, 2),
                          "tokens": int(wave * 1_100_000)}}
        if offset % 5 == 0:
            row["codex"] = {"cost": round(wave / 22, 2),
                            "tokens": int(wave * 60_000)}
        if offset % 11 == 0:
            row["gemini"] = {"cost": round(wave / 90, 3),
                             "tokens": int(wave * 9_000)}
        daily.append({"date": day.isoformat(), "byAgent": row})

    models = [
        {"name": "claude-opus-4-8", "agent": "claude", "tokens": 1_990_000_000},
        {"name": "claude-opus-5", "agent": "claude", "tokens": 303_000_000},
        {"name": "gpt-5.5", "agent": "codex", "tokens": 123_000_000},
        {"name": "claude-sonnet-5", "agent": "claude", "tokens": 83_000_000},
        {"name": "claude-haiku-4-5", "agent": "claude", "tokens": 76_000_000},
        {"name": "gemini-2.5-pro", "agent": "gemini", "tokens": 5_600_000},
    ]

    now = int(dt.datetime.now().timestamp())
    history = []
    for i in range(48):
        stamp = now - (48 - i) * 1800
        history.append({"t": stamp,
                        "h5": (i * 9) % 100,
                        "d7": min(97, 12 + i * 1.8)})
    quota = {
        "claude": {"captured_at": now, "rate_limits": {
            "five_hour": {"used_percentage": 23, "resets_at": now + 9000},
            "seven_day": {"used_percentage": 91, "resets_at": now + 61000}}},
        "codex": {"captured_at": now - 7200, "plan_type": "plus", "windows": [
            {"used_percentage": 34.0, "resets_at": now + 380000,
             "window_minutes": 10080, "window_hours": 168.0}]},
    }
    return daily, models, history, quota


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-o", "--output", default=paths.DASHBOARD,
                        help="output HTML path (default: %(default)s)")
    parser.add_argument("--open", action="store_true",
                        help="open the result in a browser when done")
    parser.add_argument("--demo", action="store_true",
                        help="render synthetic data instead of reading your logs")
    args = parser.parse_args()

    if args.demo:
        daily, models, history, quota = demo_data()
    else:
        daily, models = collect()
        history, quota = load_history(), {
            "claude": load_claude_quota(), "codex": codex_quota.read()}
    if not daily:
        sys.stderr.write(
            "error: ccusage returned nothing. Install it with "
            "`npm i -g ccusage` and confirm `ccusage daily` works.\n")
        return 1

    strings = i18n.Strings()
    payload = {
        "generatedAt": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "locale": strings.key,
        "strings": strings.as_dict(),
        "agents": AGENTS,
        "codexSessionsPath": paths.CODEX_SESSIONS.replace(
            os.path.expanduser("~"), "~"),
        "rebuildCommand": "python3 %s" % os.path.relpath(
            os.path.abspath(__file__), os.getcwd()),
        "daily": daily,
        "weekly": weekly(daily),
        "models": models[:MODEL_LIMIT],
        "quota": quota,
        "quotaHistory": history,
    }

    with open(paths.TEMPLATE) as fh:
        html = fh.read()
    html = html.replace("__DATA__", json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")))

    out = os.path.abspath(os.path.expanduser(args.output))
    parent = os.path.dirname(out)
    if parent:
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError as exc:
            sys.stderr.write("error: cannot create %s (%s)\n" % (parent, exc))
            return 1
    with open(out, "w") as fh:
        fh.write(html)

    total = sum(v["cost"] for d in daily for v in d["byAgent"].values())
    print("%s  (%d days, %d models, $%.2f total, locale %s)"
          % (out, len(daily), len(models), total, strings.key))
    if args.open:
        webbrowser.open("file://" + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
