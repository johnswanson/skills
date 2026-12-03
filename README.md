# skills

A [Claude Code](https://claude.com/claude-code) plugin (`jds`) packaging the personal skills I use across machines, kept in version control.

Currently focused on the **jds-wiki** pattern (an LLM-maintained personal wiki). Skills:

- **`jds:ingest`** — `/jds:ingest <url-or-path>` — fetch a source, stage it in the wiki's `raw/`, then write/update wiki pages.
- **`jds:lint`** — `/jds:lint` — read-only health check (contradictions, orphans, gaps).
- **`jds:ask`** — `/jds:ask <question>` — answer from the wiki, with citations; offer to file the synthesis back.
- **`jds:research`** — `/jds:research <question>` — investigate a question against the codebase at the current working directory using parallel exploration; offers to file the synthesis to the wiki.

The wiki-touching skills resolve the wiki path from `~/.config/jds-wiki/config.yml` (single field: `wiki: <path>`). Default if missing: `~/Obsidian/Wiki`.

## Issue workflow

- **`jds:stage`** — `/jds:stage <issue>... [--onto <branch>]` — implement an issue in a worktree through a Herdr-managed agent, adversarially review it, and stage it running for inspection before merge.
- **`jds:stage-feature`** — `/jds:stage-feature <feature> [--onto <branch>]` — implement every issue in a feature, one worktree and review cycle per issue, merge them onto an integration branch, and stage that branch for inspection before merge.
- **`jds:frontier`** — `/jds:frontier` — find the issue tracker's frontier issue — the first unblocked, non-terminal ticket in shipping order — and route it to the right next move.
- **`jds:workspace`** — `/jds:workspace <task naming a branch or PR>` — open a branch or PR in its own worktree and Herdr workspace, start a Claude agent there, hand it the task, and return.

## Other skills

- **`jds:split-pr`** — `/jds:split-pr` — break a very large pull request into a stack of small, independently-reviewable vertical slices whose cumulative diff is byte-identical to the original PR.
- **`jds:mbql-dictator`** — `/jds:mbql-dictator` — review a Clojure/ClojureScript diff for MBQL introspection: queries, clauses, refs, and column metadata may only be inspected or built through the public Lib API, never by digging into query data outside of Lib or the QP.
- **`jds:simplified`** — `/jds:simplified` — explain the provided input, or the last message in the conversation, in ASD-STE100 Simplified Technical English, with a little context.
- **`jds:srs-prompts`** — `/jds:srs-prompts <passage or source>` — write spaced repetition prompts (Q/A flashcards) following Andy Matuschak's "How to write good prompts", then have an Opus reviewer check them and revise.

## Songwriting

- **`jds:lyrics`** — `/jds:lyrics <brief>` — write song lyrics in the chat, shaped on a reference song and formatted for Suno (every annotation in `[brackets]`).
- **`jds:suno-style`** — `/jds:suno-style` — write a Suno style prompt for the song in the conversation, describing references in place of artist names.
- **`jds:writers-room`** — `/jds:writers-room <song>` — run a writers' room for one song: about ten subagents draft lyrics and a Suno style from one brief, an editor critiques every line, and the best five are rewritten and polished into ranked finals.

## From galdre/skillz

Copied from [galdre/skillz](https://github.com/galdre/skillz) by Timothy Dean, under the MIT license. Each of these folders carries a copy of that `LICENSE`.

- **`jds:galdre-code-review`** — multi-agent review of a PR, branch or commit; findings proven or disproven by tests, rated on five axes, rendered as one tabbed page.
- **`jds:chokepoint-audit`** — answer "is X impossible in this code?" by tracing every primitive that can break the property to the one place no path bypasses.
- **`jds:galdre-self-review`** — the same review for your own branch before you share it; no checkpoints, ratings set without asking.
- **`jds:chokepoint-audit`** — answer "is X impossible in this code?" by tracing every primitive that can break the property to the one place no path bypasses.
- **`jds:legacy-refactoring`** — improve tangled code through small behavior-preserving moves, each verified mechanically and committed alone.
- **`jds:abstraction-discovery`** — find code that is the same algorithm with different details (by anti-unification) or the same job in different code.
- **`jds:writing-tests`** — write tests whose result means something: a test proves a claim only if it could have come out the other way.
- **`jds:docstrings`** — rules for docstrings (the caller's contract) and comments (a local "why").
- **`jds:clojure-nrepl`** — start, use and tear down your own nREPL; run clojure.test there; know how a warm REPL misleads.
- **`jds:machine-resources`** — cap memory-heavy processes and how many run at once, so a runaway job dies and the session survives.
- **`jds:diagrams`** — draw box-and-line diagrams in reladraw, with mermaid as the fallback.
- **`jds:design-doc`** — write a design, review or report: the design first, then choices with one recommendation each, then reasons and evidence.
- **`jds:interpreting-instructions`** — decide what a superior's words require: what binds, what advises, when to act, ask or stop.
- **`jds:clear-communication`** — write prose a reader cannot misread, and repair prose that can be.
- **`jds:concise-prose`** — write new, concise prose with no meta-commentary for anything that outlives the session.
- **`jds:precis`** — condense an existing text, such as a subagent's report, to about a third of its length, keeping its logic and emphasis.

## Bootstrap on a new machine

```bash
# 1. Clone the repo
git clone <this-repo> ~/projects/skills
```

Then inside Claude Code:

```
/plugin marketplace add ~/projects/skills
/plugin install jds@jds
```

Finally, point the skills at your wiki on this machine:

```bash
mkdir -p ~/.config/jds-wiki
cat > ~/.config/jds-wiki/config.yml <<'EOF'
wiki: /absolute/path/to/your/wiki
EOF
```

The config file is per-machine and **not** part of the repo — filesystem layouts differ across machines.

## Layout

```
skills/                       # repo root
├── .claude-plugin/
│   ├── plugin.json           # plugin manifest (name: "jds")
│   └── marketplace.json      # marketplace manifest
└── skills/                   # default skills directory
    ├── stage/                # SKILL.md + worker-prompt.md + herdr-recipes.md + review-lenses.md, agents/
    ├── stage-feature/        # SKILL.md, agents/
    ├── frontier/SKILL.md
    ├── workspace/SKILL.md
    ├── split-pr/             # SKILL.md + REFERENCE.md, scripts/
    ├── mbql-dictator/        # SKILL.md + PATTERNS.md
    ├── simplified/SKILL.md
    ├── lyrics/SKILL.md
    └── suno-style/SKILL.md
```

Each folder under `skills/` containing a `SKILL.md` becomes a skill in the `jds:` namespace.

## Adding a new skill

1. Create `skills/<name>/SKILL.md` with the standard frontmatter (`name`, `description`, `user-invocable: true`).
2. Commit and push.
3. On each machine: `/plugin update jds@jds`.
