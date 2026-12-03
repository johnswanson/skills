#!/bin/sh
# The recorded oracle: record the original code's behavior once, then replay it against the current code.
#
#   oracle.sh record [-b BASE] [-n N] [-s SEED]   run oracle/spec.clj on the commit BASE, in a temporary worktree,
#                                                 and write oracle/recording.edn
#   oracle.sh record -w                           record the working tree's code, with the recording's own N and
#                                                 seed (refactor change, for an approved behavior change)
#   oracle.sh base                                print the commit a record without -b would record from
#   oracle.sh replay [-n N | -f]                  run oracle/spec.clj on the working tree against the recording;
#                                                 exit 0 and print ORACLE-PASSED only when every case agrees;
#                                                 -f replays only the spec's fixed cases (recorded first)
#
#   oracle.sh perf record [-b BASE]               run oracle/perf.clj on the commit BASE (as record chooses it), in a
#                                                 temporary worktree, and write oracle/perf.edn (perf.clj)
#   oracle.sh perf check                          the working tree's speed against oracle/perf.edn; exit 0 and print
#                                                 PERF-PASSED only when no shape is slower beyond the tolerance
#
#   oracle.sh launcher COMMAND                    store the project's Clojure command, for this worktree
#
# When the run has entities (`refactor entity`), replay also runs the entity check (entity.clj) in the same JVM, on
# the same cases, and writes its report to $(git rev-parse --git-path refactor/entity). When the replay diverges only
# with the check on, the check changed behavior: replay says so, counts nothing, and passes on the plain replay.
#
# BASE defaults to the commit named in an existing recording (so a new recording, with new generators or a new seed,
# still comes from the original code), else HEAD. A recording made before the run in progress began (an earlier run's,
# by the setup base `refactor init` recorded) does not count: a new run records from HEAD. N defaults to 1000 when recording, all cases when replaying. Each
# command runs in a JVM of its own. The project's Clojure command is $ORACLE_CLJ, else the stored launcher, else
# "clojure -M". Give it the alias the project needs and test.check, for example
#   oracle.sh launcher 'clojure -Sdeps "{:deps {org.clojure/test.check {:mvn/version \"1.1.1\"}}}" -M:test'
# It is read by sh, so quotes and spaces work. It can be any command that takes clojure.main's arguments (oracle.sh
# only appends -i and -m), so a project without deps.edn sets its own launcher, for example
#   oracle.sh launcher 'java -cp "$(cat classpath.txt)" clojure.main -i tools/fake-server.clj'
# The launcher lives in the repository's git directory ($(git rev-parse --git-path refactor/oracle-clj)), one per
# worktree, and is never committed; every later record, replay, prove-break and finish uses it.
#
# With oracle/spec.ts in place of oracle/spec.clj, the oracle is TypeScript's (recording.mjs), the recording is
# oracle/recording.jsonl, and record, record -w and replay work as above. Each runs in a process of $ORACLE_TS
# (default "bun"; any runtime that imports TypeScript, such as ORACLE_TS="npx tsx"). `record` copies oracle/ into the
# temporary worktree, so the spec's relative imports reach the original code, and installs the dependencies there with
# $ORACLE_INSTALL (default: from the lockfile, such as "bun install --frozen-lockfile"). perf, launcher and the entity
# check are Clojure only.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
recording_clj="$here/recording.clj"
root=$(git rev-parse --show-toplevel)
spec="$root/oracle/spec.clj"
out="$root/oracle/recording.edn"
stored=$(git rev-parse --path-format=absolute --git-path refactor/oracle-clj)
entities=$(git rev-parse --path-format=absolute --git-path refactor/entities)
report_dir=$(git rev-parse --path-format=absolute --git-path refactor/entity)
lang=clojure
if [ -f "$root/oracle/spec.ts" ]; then
  lang=typescript
  spec="$root/oracle/spec.ts"
  out="$root/oracle/recording.jsonl"
  ts=${ORACLE_TS:-bun}
fi

# The command that installs a JavaScript project's dependencies exactly as its lockfile pins them.
install_command() {
  if [ -n "${ORACLE_INSTALL:-}" ]; then echo "$ORACLE_INSTALL"
  elif [ -f bun.lock ] || [ -f bun.lockb ]; then echo "bun install --frozen-lockfile"
  elif [ -f pnpm-lock.yaml ]; then echo "pnpm install --frozen-lockfile"
  elif [ -f yarn.lock ]; then echo "yarn install --frozen-lockfile"
  elif [ -f package-lock.json ]; then echo "npm ci"
  else echo "npm install"
  fi
}

cmd=${1:-}; [ -n "$cmd" ] && shift
if [ "$cmd" = launcher ]; then
  [ $# -eq 1 ] || { echo "usage: oracle.sh launcher COMMAND" >&2; exit 2; }
  mkdir -p "$(dirname "$stored")" && printf '%s\n' "$1" > "$stored"
  echo "Stored the oracle's Clojure command for this worktree: $1"; exit 0
fi
if [ -n "${ORACLE_CLJ:-}" ]; then clj=$ORACLE_CLJ
elif [ -s "$stored" ]; then clj=$(cat "$stored")
else clj="clojure -M"; fi
# The command is read by sh, so a stored launcher keeps its quotes; oracle.sh's own arguments follow it.
run_clj() { sh -c "$clj \"\$@\"" oracle-clj "$@"; }
sub=""
if [ "$cmd" = perf ]; then sub=${1:-}; [ -n "$sub" ] && shift; fi
base=""; n=""; seed=42; worktree=""
while getopts b:n:s:fw opt; do
  case $opt in
    f) n=fixed ;;
    w) worktree=yes ;;
    b) base=$OPTARG ;;
    n) n=$OPTARG ;;
    s) seed=$OPTARG ;;
    *) exit 2 ;;
  esac
done
[ -f "$spec" ] || { echo "No oracle spec at $spec: write it first (references/verification.md)." >&2; exit 2; }

# The setup base of the run in progress in this worktree (refactor init), or nothing.
run_base() {
  state=$(git -C "$root" rev-parse --path-format=absolute --git-path refactor/state.json)
  [ -f "$state" ] || return 0
  python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print("" if s.get("finished") else s.get("setup_base", ""))' "$state"
}

# The commit a record starts from: -b, else the recording's own base (after a behavior change, that change's commit)
# when the run in progress made that recording, else HEAD. A recording from before the run began (an earlier run's)
# records anew from HEAD: the code as this run found it.
record_base() {
  b=$base
  if [ -z "$b" ] && [ -f "$out" ]; then
    if [ "$lang" = typescript ]; then
      b=$(head -n 1 "$out" | sed -n 's/.*"baseCommit":"\([0-9a-f]*\)".*/\1/p')
    else
      b=$(head -n 1 "$out" | sed -n 's/.*:base-commit "\([0-9a-f]*\)".*/\1/p')
    fi
    if head -n 1 "$out" | grep -q -e ':behavior-change true' -e '"behaviorChange":true'; then
      # recorded from a behavior change on top of $b: its commit is the first one after $b
      b=$(git -C "$root" rev-list --reverse --ancestry-path "$b..HEAD" | head -n 1)
      [ -n "$b" ] || { echo "The recording is of an uncommitted behavior change: commit it first (refactor change)." >&2; return 2; }
    fi
    rb=$(run_base)
    if [ -n "$b" ] && [ -n "$rb" ] && ! git -C "$root" merge-base --is-ancestor "$rb" "$b" 2>/dev/null; then
      echo "oracle/$(basename "$out") was recorded from $(git -C "$root" rev-parse --short "$b" 2>/dev/null || echo "$b"), before this run began at $(git -C "$root" rev-parse --short "$rb"): recording from HEAD instead (-b overrides)." >&2
      b=""
    fi
  fi
  printf '%s\n' "${b:-$(git rev-parse HEAD)}"
}

case "$cmd" in
  perf)
    [ "$lang" = clojure ] || { echo "The performance oracle is Clojure only." >&2; exit 2; }
    perf_spec="$root/oracle/perf.clj"; perf_out="$root/oracle/perf.edn"
    [ -f "$perf_spec" ] || { echo "No performance spec at $perf_spec (references/verification.md, \"Performance\")." >&2; exit 2; }
    case "$sub" in
      record)
        base=$(record_base) || exit 2
        tmpbase=$(git -C "$root" rev-parse --path-format=absolute --git-path refactor/tmp); mkdir -p "$tmpbase"
        wt=$(mktemp -d "$tmpbase/perf.XXXXXX")
        trap 'git -C "$root" worktree remove --force "$wt/base" >/dev/null 2>&1; rm -rf "$wt"' EXIT
        git -C "$root" worktree add -q --detach "$wt/base" "$base"
        (cd "$wt/base" && run_clj -i "$here/perf.clj" -i "$perf_spec" -m contract.perf record "$wt/perf.edn")
        mkdir -p "$root/oracle" && mv "$wt/perf.edn" "$perf_out"
        echo "recorded from $(git -C "$root" rev-parse --short "$base") into oracle/perf.edn" ;;
      check)
        [ -f "$perf_out" ] || { echo "No performance recording: run oracle.sh perf record first." >&2; exit 2; }
        cd "$root" && run_clj -i "$here/perf.clj" -i "$perf_spec" -m contract.perf check "$perf_out" ;;
      *) echo "usage: oracle.sh perf record [-b BASE] | perf check" >&2; exit 2 ;;
    esac ;;
  record)
    tmpbase=$(git -C "$root" rev-parse --path-format=absolute --git-path refactor/tmp); mkdir -p "$tmpbase"
    if [ -n "$worktree" ]; then
      [ -f "$out" ] || { echo "No recording to re-record: oracle.sh record -w keeps an existing recording's N and seed." >&2; exit 2; }
      head=$(head -n 1 "$out")
      tmp=$(mktemp "$tmpbase/recording.XXXXXX")
      if [ "$lang" = typescript ]; then
        n=$(printf '%s' "$head" | sed -n 's/.*"n":\([0-9]*\).*/\1/p'); seed=$(printf '%s' "$head" | sed -n 's/.*"seed":\([0-9-]*\).*/\1/p')
        (cd "$root" && $ts "$here/recording.mjs" record oracle/spec.ts "$tmp" "$n" "$seed")
        sed -i.bak '1s/}$/,"behaviorChange":true}/' "$tmp" && rm -f "$tmp.bak" && mv "$tmp" "$out"
      else
        n=$(printf '%s' "$head" | sed -n 's/.*:n \([0-9]*\).*/\1/p'); seed=$(printf '%s' "$head" | sed -n 's/.*:seed \([0-9-]*\).*/\1/p')
        (cd "$root" && run_clj -i "$recording_clj" -i "$spec" -m contract.recording record oracle.spec "$tmp" "$n" "$seed")
        # The header names the commit below the change; the change's own commit is the base of a later record.
        # -i.bak: BSD sed (macOS) takes -i's argument as the backup suffix; GNU sed takes it attached, as here.
        sed -i.bak '1s/}$/ :behavior-change true}/' "$tmp" && rm -f "$tmp.bak" && mv "$tmp" "$out"
      fi
      sha256sum "$spec" | cut -d' ' -f1 > "$root/oracle/spec.sha256"
      echo "recorded the working tree's code into oracle/$(basename "$out") ($n cases, seed $seed)"; exit 0
    fi
    base=$(record_base) || exit 2
    # Scratch space in the repository's git directory, not /tmp: never committed, and on the project's own disk.
    wt=$(mktemp -d "$tmpbase/oracle.XXXXXX")
    trap 'git -C "$root" worktree remove --force "$wt/base" >/dev/null 2>&1; rm -rf "$wt"' EXIT
    git -C "$root" worktree add -q --detach "$wt/base" "$base"
    tmp="$wt/$(basename "$out")"
    if [ "$lang" = typescript ]; then
      mkdir -p "$wt/base/oracle" && cp -R "$root/oracle/." "$wt/base/oracle/"
      (cd "$wt/base" && inst=$(install_command) && $inst >"$wt/install.log" 2>&1) ||
        { cat "$wt/install.log" >&2; echo "installing the dependencies of $base failed" >&2; exit 2; }
      (cd "$wt/base" && $ts "$here/recording.mjs" record oracle/spec.ts "$tmp" "${n:-1000}" "$seed")
    else
      (cd "$wt/base" && run_clj -i "$recording_clj" -i "$spec" -m contract.recording record oracle.spec "$tmp" "${n:-1000}" "$seed")
    fi
    mkdir -p "$root/oracle" && mv "$tmp" "$out"
    sha256sum "$spec" | cut -d' ' -f1 > "$root/oracle/spec.sha256"   # a later change to the spec makes the recording stale
    echo "recorded from $(git -C "$root" rev-parse --short "$base") into oracle/$(basename "$out")" ;;
  base)
    b=$(record_base) || exit 2
    git -C "$root" rev-parse --short "$b" ;;
  replay)
    [ -f "$out" ] || { echo "No recording: run oracle.sh record first." >&2; exit 2; }
    cd "$root"
    if [ "$lang" = typescript ]; then
      $ts "$here/recording.mjs" replay oracle/spec.ts "$out" $n; exit $?
    fi
    if [ -s "$entities" ]; then
      # Declaration paths are relative to the root and contain no spaces (design/entities/<name>.clj).
      set +e
      run_clj -i "$recording_clj" -i "$here/entity.clj" -i "$spec" -m contract.entity replay oracle.spec "$out" \
        "${n:-all}" "$report_dir" $(cat "$entities")
      status=$?
      set -e
      [ $status -eq 3 ] || exit $status
      echo "The replay diverged with the entity check on. Replaying without it:"
      if run_clj -i "$recording_clj" -i "$spec" -m contract.recording replay oracle.spec "$out" $n; then
        echo "ENTITY-CHECK-BLIND: the plain replay passes, so tracking changed behavior (the divergence above). The"
        echo "entity check counts nothing for this replay; the gate refuses a move while this lasts."
        exit 0
      fi
      exit 1
    fi
    run_clj -i "$recording_clj" -i "$spec" -m contract.recording replay oracle.spec "$out" $n ;;
  *)
    echo "usage: oracle.sh record [-b BASE] [-n N] [-s SEED] | record -w | base | replay [-n N | -f] | perf record|check | launcher COMMAND" >&2; exit 2 ;;
esac
