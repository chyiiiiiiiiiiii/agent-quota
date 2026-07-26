#!/bin/sh
# Bootstrap agent-quota: clone (or update) the repo, then run install.py.
#
#   curl -fsSL https://raw.githubusercontent.com/chyiiiiiiiiiiii/agent-quota/main/install.sh | sh
#
# Any arguments are passed through to install.py, so this works too:
#
#   curl -fsSL .../install.sh | sh -s -- --dry-run
#
# If you would rather not pipe a script from the internet into a shell — a
# reasonable position — clone the repo and run install.py yourself. That is the
# documented primary path; this file only saves you the clone.
#
# Deliberate behaviours:
#   - refuses to touch an existing directory that is not this repo, instead of
#     clobbering whatever is there
#   - updates in place when re-run, so this doubles as an upgrade command
#   - checks for git and python3 up front, because failing at step three with a
#     half-done install is worse than failing at step zero

set -eu

REPO_URL="${AGENT_QUOTA_REPO:-https://github.com/chyiiiiiiiiiiii/agent-quota.git}"
SRC="${AGENT_QUOTA_SRC:-$HOME/agent-quota}"

die() {
    printf 'agent-quota: %s\n' "$1" >&2
    exit 1
}

command -v git >/dev/null 2>&1 || die "git not found — install it, or download the repo as a zip"
if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif [ -x /usr/bin/python3 ]; then
    PY=/usr/bin/python3
else
    die "python3 not found — required (3.8+, no third-party packages)"
fi

if [ -d "$SRC/.git" ]; then
    # Only pull if this really is the same repo; a same-named unrelated checkout
    # must not be silently rewritten.
    origin=$(git -C "$SRC" remote get-url origin 2>/dev/null || echo "")
    case "$origin" in
        *agent-quota*)
            printf 'Updating %s\n' "$SRC"
            git -C "$SRC" pull --ff-only --quiet
            ;;
        *)
            die "$SRC is a git repo for something else (origin: ${origin:-none}).
       Set AGENT_QUOTA_SRC to a different path and re-run."
            ;;
    esac
elif [ -e "$SRC" ]; then
    die "$SRC already exists and is not a git checkout.
       Move it aside, or set AGENT_QUOTA_SRC to a different path."
else
    printf 'Cloning into %s\n' "$SRC"
    git clone --quiet --depth 1 "$REPO_URL" "$SRC"
fi

printf '\n'
exec "$PY" "$SRC/install.py" "$@"
