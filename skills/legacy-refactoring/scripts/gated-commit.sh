#!/bin/sh
# Run the checks; commit the move only when they all pass.
#
#   gated-commit.sh -c CHECK-COMMAND        store the check once, for this worktree
#   gated-commit.sh [-p PATHS] MESSAGE      run the stored check, then commit
#   gated-commit.sh [-p PATHS] CHECK-COMMAND MESSAGE
#
#   gated-commit.sh -c "clj-kondo --lint src test && bb test"
#   gated-commit.sh "Category 1: rename local c to customer (by hand)"
#   gated-commit.sh -p PROPOSALS.md "docs: propose making credit notes apply the line discount"
#   gated-commit.sh $'Category 1: extract line-tax (by hand)\n\nThe tax was computed twice.'
#
# The message is one argument, body included: with two, the first is the check. A move's message is committed with
# the move alone as its subject and the category and tool as trailers (refactor message).
#
# The stored check lives in the repository's git directory ($(git rev-parse
# --git-path gate-check)), one per worktree, and is never committed.
#
# Stages only PATHS (default: the run's source paths and test, as `refactor paths`
# prints them; "src test" before `refactor init`), including files the move created or
# deleted there. Refuses before running the checks when files outside PATHS
# have changed, ignoring tool caches (.clj-kondo/.cache, .lsp/.cache,
# .cpcache), the run's working log (run.log) and the paths that `refactor ignore` lists for this worktree (files the
# program under test writes, such as logs/). For untracked files outside PATHS, the refusal prints the `refactor
# ignore` command that lets the gate ignore them. On failure it commits nothing, leaves the move in place, and prints
# the command that reverts it.
set -u

usage() {
  echo "usage: gated-commit.sh -c CHECK-COMMAND | [-p PATHS] [CHECK-COMMAND] MESSAGE" >&2
  echo "MESSAGE is one argument, body included: \$'subject\\n\\nbody'" >&2
  exit 2
}

stored=$(git rev-parse --git-path gate-check) || exit 2
ignored=$(git rev-parse --git-path refactor/ignore)
here=$(cd "$(dirname "$0")" && pwd)
paths=$(python3 "$here/refactor" paths 2>/dev/null) || paths="src test"
set_check=""
while getopts c:p: opt; do
  case $opt in
    c) set_check=$OPTARG ;;
    p) paths=$OPTARG ;;
    *) usage ;;
  esac
done
shift $((OPTIND - 1))
if [ -n "$set_check" ]; then
  [ $# -eq 0 ] || usage
  printf '%s\n' "$set_check" > "$stored"
  echo "Stored the check for this worktree: $set_check"
  exit 0
fi
case $# in
  1) [ -s "$stored" ] || { echo "No stored check: run gated-commit.sh -c CHECK-COMMAND first." >&2; exit 2; }
     check=$(cat "$stored"); message=$1 ;;
  2) check=$1; message=$2 ;;
  *) usage ;;
esac

# A check whose command does not exist (a message body passed as a second argument makes the subject the check) is
# refused before it runs, and without a revert command: the move may be fine.
first=$(printf '%s\n' "$check" | sed 's/^[[:space:]]*//; s/^\([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]*\)*//' | cut -d' ' -f1)
if [ -n "$first" ] && ! command -v "$first" >/dev/null 2>&1; then
  echo "The check command \"$first\" does not exist: nothing ran and nothing changed." >&2
  echo "If that is the subject, pass the message as one argument, body included: \$'subject\\n\\nbody'." >&2
  exit 2
fi

git var GIT_COMMITTER_IDENT >/dev/null 2>&1 || {
  echo "git has no identity to commit with: set user.name and user.email first (the checks would run for nothing)." >&2
  exit 2
}

# Each line: git's two-letter status ("??" for untracked), a space, the path.
outside=$(git status --porcelain --untracked-files=all |
  sed -E 's/^(..) (.* -> )?/\1 /' |
  grep -v -E '^.. ((\.clj-kondo/\.cache|\.lsp/\.cache|\.cpcache)/|run\.log$)' |
  while IFS= read -r line; do
    file=${line#???}
    # git quotes a path that holds a space; the quotes stay in what is printed, which a shell can paste
    case "$file" in (\"*\") file=${file#\"}; file=${file%\"} ;; esac
    inside=no
    for p in $paths; do
      # The leading "(" lets bash 3.2, macOS's /bin/sh, parse a case inside $( ).
      case "$file" in ("$p" | "$p"/*) inside=yes ;; esac
    done
    if [ -s "$ignored" ]; then
      while IFS= read -r p; do
        p=${p%/}
        [ -n "$p" ] && case "$file" in ("$p" | "$p"/*) inside=yes ;; esac
      done < "$ignored"
    fi
    [ "$inside" = no ] && printf '%s\n' "$line"
  done)
if [ -n "$outside" ]; then
  untracked=$(printf '%s\n' "$outside" | sed -n 's/^?? //p')
  changed=$(printf '%s\n' "$outside" | grep -v '^?? ' | cut -c4-)
  echo "Changes outside $paths; the gate stages only those paths." >&2
  if [ -n "$changed" ]; then
    echo "Changed files:" >&2
    printf '%s\n' "$changed" | sed 's/^/  /' >&2
    echo "Commit, move or discard them first, or widen -p." >&2
  fi
  if [ -n "$untracked" ]; then
    echo "Untracked files:" >&2
    printf '%s\n' "$untracked" | sed 's/^/  /' >&2
    echo "When a move made them, widen -p or delete them. When they are yours and stay uncommitted (reports, notes), or" >&2
    echo "the program writes them, let the gate ignore them in this worktree:" >&2
    echo "  $here/refactor ignore $(printf '%s\n' "$untracked" | tr '\n' ' ' | sed 's/ $//')" >&2
  fi
  exit 3
fi

if [ -z "$(git status --porcelain -- $paths)" ]; then
  echo "Nothing changed in $paths; nothing to commit." >&2
  exit 4
fi

# Structural checks first (setup done, subject format, move shape, stale oracle, lint): fast, and they say what to do.
# After the checks, the entity ratchet (refactor check-entity) reads the report the oracle's replay wrote.
python3 "$here/refactor" check-move "$message" $paths || exit 5

# The check's log goes in the repository's git directory, not /tmp: never committed, on the project's own disk.
tmpbase=$(git rev-parse --path-format=absolute --git-path refactor/tmp); mkdir -p "$tmpbase"
log=$(mktemp "$tmpbase/gate.XXXXXX")
revert_hint() {
  tracked=""
  existing=""
  for p in $paths; do
    [ -e "$p" ] && existing="$existing $p"
    [ -n "$(git ls-files -- "$p" | head -n 1)" ] && tracked="$tracked $p"
  done
  echo "Revert the move with:" >&2
  if [ -n "$tracked" ]; then
    echo "  git restore --staged --worktree --$tracked && git clean -fd --$existing" >&2
  else
    echo "  git clean -fd --$existing" >&2
  fi
}

if sh -c "$check" >"$log" 2>&1; then
  tail -n 5 "$log"
  rm -f "$log"
  # The ratchet: with entities declared (refactor entity), a move may not raise their outside uses.
  python3 "$here/refactor" check-entity "$message" $paths || { echo "Nothing committed." >&2; revert_hint; exit 6; }
  # The token lets git's pre-commit hook accept exactly this staged tree, and nothing committed any other way.
  final=$(python3 "$here/refactor" message "$message") &&
    git add -A -- $paths && python3 "$here/refactor" token && git commit -q -m "$final" && git log --oneline -1 &&
    python3 "$here/refactor" due
else
  status=$?
  tail -n 40 "$log"
  rm -f "$log"
  echo "CHECKS FAILED (exit $status): nothing committed." >&2
  if [ "$status" -eq 127 ]; then
    echo "Exit 127 means the shell did not find a command in the check: fix the check (gated-commit.sh -c ...), not the move." >&2
    exit 1
  fi
  revert_hint
  exit 1
fi
