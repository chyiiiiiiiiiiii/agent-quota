#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Wire agent-quota into Claude Code without hand-editing JSON.

    python3 install.py              # status bar + quota alert
    python3 install.py --dry-run    # show the diff, change nothing
    python3 install.py --no-alert   # status bar only
    python3 install.py --uninstall  # remove both again

Written in Python rather than shell on purpose: editing settings.json means
parsing JSON, and doing that in shell needs jq, which is one more thing for the
user to install. python3 is already required by everything else here.

Safety properties, in order of how much they matter:
  - never clobbers unrelated settings: the file is parsed, two keys are touched,
    everything else is written back untouched
  - backs up before writing, and reports the backup path
  - idempotent: re-running replaces this tool's own entries instead of appending
    a second copy
  - refuses to run against a settings.json it cannot parse, rather than
    overwriting a file whose contents it does not understand
"""

import argparse
import datetime as dt
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def stable_python():
    """Pick an interpreter path that will still exist next month.

    sys.executable resolves /usr/bin/python3 through to the Command Line Tools
    copy inside /Applications/Xcode.app, which moves or disappears when Xcode is
    updated or removed. /usr/bin/python3 is the shim that survives that, so
    prefer it whenever it can run this file's version of Python.
    """
    shim = "/usr/bin/python3"
    if sys.platform == "darwin" and os.path.exists(shim):
        return shim
    return sys.executable or shim


PYTHON = stable_python()

STATUSLINE = os.path.join(HERE, "statusline.py")
ALERT = os.path.join(HERE, "quota_alert.py")
DASHBOARD = os.path.join(HERE, "build_dashboard.py")
DEFAULT_SETTINGS = os.path.expanduser("~/.claude/settings.json")

# How this tool's own entries are recognised on a re-run or uninstall.
MARKERS = ("statusline.py", "quota_alert.py")


def load_settings(path):
    if not os.path.exists(path):
        return {}, False
    try:
        with open(path) as fh:
            text = fh.read().strip()
    except IOError as exc:
        sys.exit("error: cannot read %s (%s)" % (path, exc))
    if not text:
        return {}, True
    try:
        return json.loads(text), True
    except ValueError as exc:
        sys.exit(
            "error: %s is not valid JSON (%s).\n"
            "Refusing to overwrite a file I cannot parse — fix the syntax first."
            % (path, exc)
        )


def is_ours(command):
    return any(m in command for m in MARKERS)


def desired(no_alert):
    status = {"type": "command",
              "command": "%s %s" % (PYTHON, STATUSLINE),
              "padding": 0}
    hook = {"type": "command",
            "command": "%s %s" % (PYTHON, ALERT),
            "timeout": 10}
    return status, (None if no_alert else hook)


def apply(settings, no_alert, uninstall):
    """Mutate `settings` in place; return a list of human-readable changes."""
    changes = []
    status, hook = desired(no_alert)

    # --- status line ---
    current = settings.get("statusLine")
    if uninstall:
        if current and is_ours(current.get("command", "")):
            del settings["statusLine"]
            changes.append("removed statusLine")
    elif current == status:
        changes.append("statusLine already correct")
    elif current and not is_ours(current.get("command", "")):
        # Someone else's status line. Overwriting it silently would be theft of
        # a setting the user chose; make them decide.
        changes.append(
            "SKIPPED statusLine — another one is configured:\n      %s\n"
            "      Replace it by hand, or remove it and re-run."
            % current.get("command", "?"))
    else:
        settings["statusLine"] = status
        changes.append("set statusLine")

    # --- Stop hook ---
    hooks = settings.setdefault("hooks", {})
    stop = hooks.setdefault("Stop", [])
    # Reuse the matcher-"*" group if one exists; a second group with the same
    # matcher works but makes the file confusing to read later.
    group = next((g for g in stop if g.get("matcher", "*") == "*"), None)
    existing = [h for h in (group or {}).get("hooks", []) if is_ours(h.get("command", ""))]

    if uninstall:
        if existing:
            group["hooks"] = [h for h in group["hooks"] if not is_ours(h.get("command", ""))]
            if not group["hooks"]:
                stop.remove(group)
            changes.append("removed Stop hook")
    elif no_alert:
        if existing:
            changes.append("left existing Stop hook alone (--no-alert only skips adding one)")
    elif existing == [hook]:
        changes.append("Stop hook already correct")
    elif existing:
        group["hooks"] = [h for h in group["hooks"] if not is_ours(h.get("command", ""))] + [hook]
        changes.append("updated Stop hook (path changed)")
    else:
        if group is None:
            group = {"matcher": "*", "hooks": []}
            stop.append(group)
        group.setdefault("hooks", []).append(hook)
        changes.append("added Stop hook")

    # Leave no empty scaffolding behind on uninstall.
    if not stop:
        hooks.pop("Stop", None)
    if not hooks:
        settings.pop("hooks", None)

    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--settings", default=DEFAULT_SETTINGS,
                        help="settings file to patch (default: %(default)s)")
    parser.add_argument("--no-alert", action="store_true",
                        help="install the status line only, no quota notification")
    parser.add_argument("--uninstall", action="store_true",
                        help="remove the status line and hook this tool installed")
    parser.add_argument("--dry-run", action="store_true",
                        help="print what would change and exit")
    parser.add_argument("--print-config", action="store_true",
                        help="print the JSON to paste in by hand, and exit")
    args = parser.parse_args()

    if args.print_config:
        # Printed from the same values the installer would write, so the manual
        # path can never drift from the automatic one.
        status, hook = desired(args.no_alert)
        blob = {"statusLine": status}
        if hook:
            blob["hooks"] = {"Stop": [{"matcher": "*", "hooks": [hook]}]}
        print("// merge into %s" % DEFAULT_SETTINGS)
        # Strip the outer braces: this is a fragment to merge, not a whole file,
        # and printing a complete object invites someone to replace their file.
        body = json.dumps(blob, indent=2, ensure_ascii=False)
        print("\n".join(body.splitlines()[1:-1]) + ",")
        return 0

    path = os.path.abspath(os.path.expanduser(args.settings))
    settings, existed = load_settings(path)
    before = json.dumps(settings, indent=2, sort_keys=True)

    changes = apply(settings, args.no_alert, args.uninstall)
    after = json.dumps(settings, indent=2, sort_keys=True)

    print("settings file: %s%s" % (path, "" if existed else "  (will be created)"))
    for line in changes:
        print("  - %s" % line)

    if before == after:
        print("\nNothing to write.")
        return 0
    if args.dry_run:
        print("\n--dry-run: nothing written.")
        return 0

    if existed:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = "%s.bak-%s" % (path, stamp)
        shutil.copy2(path, backup)
        print("\nbackup: %s" % backup)
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)

    with open(path, "w") as fh:
        fh.write(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    print("written.")

    if args.uninstall:
        print("\nState in ~/.agent-quota was left alone. Delete it by hand if you\n"
              "want the quota history gone too.")
        return 0

    print("""
Next:
  1. Restart Claude Code (or open /hooks once) so it picks up the new settings.
  2. Send any message — the status bar should show quota remaining.
  3. Build the dashboard:  %s %s --open
  4. Check everything:     %s %s
""" % (PYTHON, DASHBOARD, PYTHON, os.path.join(HERE, "doctor.py")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
