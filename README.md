# agent-quota

**English** · [繁體中文](README.zh-TW.md)

**See how much subscription quota you have left — in your status bar, before you hit the wall.**

Every usage tool for Claude Code and Codex measures *cost*: tokens consumed, dollars at
API prices. That is not the number you need. On a subscription plan the question is
"how much of my quota is left, and will it last until the reset?" — and both CLIs know
the answer but never put it anywhere you'd look.

This surfaces it.

```
Opus 5 · high │ 5h left 96% ↻3h │ week left 11% ↻21h │ context left 90% │ session $2.48
```

Plus a dashboard for the whole picture, and a notification before the weekly window
runs dry.

![Dashboard, light](docs/dashboard-light.png)

<details>
<summary>Dark theme</summary>

![Dashboard, dark](docs/dashboard-dark.png)
</details>

Screenshots are `--demo` data. Your own numbers stay on your machine — nothing here
makes a network request except `ccusage` fetching model prices.

## Where the numbers come from

Neither figure is documented, which is why no tool shows them. Both were found by
reading what the CLIs write to disk:

**Claude Code** pipes a JSON payload into every `statusLine` command. It contains:

```json
"rate_limits": {
  "five_hour": {"used_percentage": 6,  "resets_at": 1785060000},
  "seven_day": {"used_percentage": 89, "resets_at": 1785124800}
}
```

There is no CLI equivalent — `claude` has no `usage` subcommand — so a status line is
the only place this can be captured. `statusline.py` reads it and also writes it to
disk, which is what lets the dashboard and the alert see it too.

**Codex** has no usage command either, but after each API response it records the
server-reported limits into `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`:

```json
{"type":"event_msg","payload":{"type":"token_count",
  "rate_limits":{"primary":{"used_percent":3.0,"window_minutes":10080,
                            "resets_at":1785555123},
                 "plan_type":"plus"}}}
```

`codex_quota.py` reads the most recent one (~2 ms; it prunes by date directory and
only reads each file's tail).

Both are therefore **snapshots, not live readings** — as fresh as your last status-bar
render and your last Codex session respectively. Every surface here labels how old the
number is, and you should keep that habit if you build on this.

## Install

Requires Python 3.8+ (the system `python3` on macOS is fine — no third-party packages)
and [ccusage](https://github.com/ryoppippi/ccusage) for the cost half:
`npm i -g ccusage`.

```sh
git clone https://github.com/chyiiiiiiiiiiii/agent-quota.git ~/agent-quota
python3 ~/agent-quota/install.py
```

Or, if you would rather not type two commands:

```sh
curl -fsSL https://raw.githubusercontent.com/chyiiiiiiiiiiii/agent-quota/main/install.sh | sh
```

Piping a script from the internet into a shell is a fair thing to refuse, which
is why the clone above is the documented primary path — the one-liner only saves
you the clone. It clones to `~/agent-quota` (override with `AGENT_QUOTA_SRC`),
refuses to touch a directory that is not this repo, and updates in place when
re-run, so it doubles as the upgrade command. Pass flags through with
`sh -s -- --dry-run`.

The installer patches `~/.claude/settings.json` for you: it parses the file, adds
the status line and the quota hook, and writes everything else back untouched. It
backs up first, tells you the backup path, and is safe to re-run — a second run
replaces its own entries rather than appending a duplicate. If another status line
is already configured it says so and changes nothing, rather than overwriting a
choice you made.

```sh
python3 install.py --dry-run     # show the changes, write nothing
python3 install.py --no-alert    # status line only
python3 install.py --uninstall   # remove both again
```

Then restart Claude Code (or open `/hooks` once) so it reloads settings, and send
any message. To confirm the whole chain:

```sh
python3 ~/agent-quota/doctor.py
```

It checks the interpreter, ccusage, both settings entries, whether a snapshot has
actually been written, how many burn-down samples exist, the Codex reader and the
dashboard — and prints the fix for anything that is not right. Notification
permission is the one thing macOS will not let a program query, so test it
directly: `python3 quota_alert.py --test`.

<details>
<summary>Wiring it by hand instead</summary>

`python3 install.py --print-config` prints the exact JSON to merge, generated from
the same values the installer would write — so the manual path cannot drift from
the automatic one. It prints a fragment rather than a whole file, because a
complete object invites replacing a settings.json that already has your own keys
in it.

**Status bar** — in `~/.claude/settings.json`:

```json
"statusLine": {
  "type": "command",
  "command": "/usr/bin/python3 /Users/you/agent-quota/statusline.py",
  "padding": 0
}
```

**Quota alert** (optional, macOS) — same file. It fires once per threshold per reset
cycle, so it stays worth reading:

```json
"hooks": {
  "Stop": [{"matcher": "*", "hooks": [
    {"type": "command",
     "command": "/usr/bin/python3 /Users/you/agent-quota/quota_alert.py",
     "timeout": 10}
  ]}]
}
```

macOS delivers these through `osascript`, so the terminal app needs notification
permission in System Settings — otherwise the hook runs and stays silent.

</details>

**Dashboard**:

```sh
python3 ~/agent-quota/build_dashboard.py --open      # your data
python3 ~/agent-quota/build_dashboard.py --demo --open   # synthetic, to look first
```

To rebuild it hourly, copy `launchd/com.agent-quota.dashboard.plist.template`, replace
the two placeholder paths, drop it in `~/Library/LaunchAgents/`, and
`launchctl load` it.

⚠️ Do **not** keep the repo in `~/Desktop`. macOS TCC blocks launchd-spawned
processes from the Desktop folder (`Operation not permitted`), so the schedule
fails silently. Somewhere like `~/Developer` is fine.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `AGENT_QUOTA_HOME` | `~/.agent-quota` | state directory (snapshot, history, cached locale) |
| `AGENT_QUOTA_LANG` | follows the OS | force `en` or `zh-Hant` |
| `AGENT_QUOTA_THRESHOLDS` | `seven_day=95\|85 five_hour=95` | alert thresholds, in percent used |
| `CODEX_HOME` | `~/.codex` | where the Codex CLI keeps its state |

Nothing hardcodes a home directory, and `ccusage` is located by searching `PATH`, nvm,
Volta, Bun and Homebrew — pinning an nvm version directory breaks on the next
`nvm install`. It is also a Node shim, so the child process needs `node` from that
same bin directory on its PATH or it exits 127.

## Language

The UI follows the operating system: `en` and `zh-Hant` ship today. On macOS the
`AppleLanguages` preference is read *before* the environment, because Claude Code runs
hooks with `LANG=C.UTF-8` and trusting that would show English to someone whose Mac is
entirely in another language.

Adding a language is one self-contained edit: copy the `EN` block in `i18n.py`,
translate the values, register it in `LOCALES`. Keys are shared by the status bar, the
alert and the dashboard, so a complete block localises all three, and a partial one
degrades key-by-key to English rather than showing blanks.

Two constraints if you translate:

- **Do not reorder format arguments.** `verdict_*` always receives
  `(window name, remaining, burn-rate clause)`. Reordering them silently produces
  sentences like "Tight — Claude Code week left on the 9% window".
- **Keep the status bar compact.** The shipped locales measure 86-87 display columns
  (CJK counts double); treat ~90 as the ceiling. Terminals truncate from the right, so
  an overlong line hides exactly the part you added.

## Design notes

Things that look like details but are load-bearing:

- **Every segment names itself.** A bare `11%` is not information — the reader can't
  tell what it's a percentage of, or whether it means remaining or consumed. The shape
  is always noun, "left", value.
- **One semantic direction per page.** If a card reads "left", the trend chart plots
  "left" too. Mixing remaining and consumed makes readers do arithmetic to compare two
  numbers side by side.
- **Cost stops at agent/day.** The Codex log reports only a daily total with no
  per-model cost, so models are ranked by tokens instead. Apportioning that total
  across models would be inventing numbers.
- **The burn-down charts are faceted, not overlaid.** Blue and orange already mean
  "Claude" and "Codex" further down the page; a third and fourth series here would read
  as more agents.
- **Alerts deduplicate per reset cycle.** A notification that fires every turn gets
  muted within a day, which is the same as having no alert.
- **`--offline` is never passed to ccusage.** Its cached prices measured ~10% low; a
  fast wrong number is worse than a slow right one.

## Caveats

- **macOS only** in practice. The dashboard and status bar are portable Python, but
  locale detection and notifications use macOS facilities.
- **Undocumented fields.** `rate_limits` carries no compatibility promise in either
  CLI. If a release renames or removes it, the quota segments go to "quota n/a" and the
  status bar keeps working — that degradation is deliberate, but you will need a patch.
- **`/usage` and `/status` remain authoritative.** Run them in-session when you need a
  live number rather than a snapshot.

## License

MIT
