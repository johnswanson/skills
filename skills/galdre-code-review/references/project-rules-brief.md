# Project-rules brief

For the project rules of `SKILL.md` step 1. Fill in the bracketed parts, and give the text below the line to one
subagent on a cheaper model (Sonnet). Start it in step 1, so that its file exists before any reviewer starts.

When the agent returns, name the path of `reviews/PROJECT-RULES.md` in `reviews/COMMON-CONTEXT.md` (step 2).

---

Before anything else, load the `interpreting-instructions` skill with the Skill tool.

Copy the rules of a project into one file. A reviewer of a change will judge the change against the rules in your
file, so the file must hold every rule exactly as the project wrote it. You copy; you do not judge whether the change
follows a rule.

The worktree `[worktree]` is at the reviewed commit `[sha]`. The base commit is `[base sha]`. Do not run git commands
that change state, and do not edit anything in the worktree.

**The instruction files.** Read each of these in full: [the instruction files that the coordinator found, for example
`CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`]. Then search the worktree for other files of the same kinds, such as a
`CLAUDE.md` or an `AGENTS.md` in a subfolder, and read each one that you find in full.

**The rules.** A rule is a sentence or a list item that requires or forbids something of the people or agents who
change the project.

- Quote each rule word for word, with its file and line. Quote with it each sentence that states its conditions or
  its exceptions.
- Never restate, shorten or correct a rule. When you are unsure where a rule ends, quote more.
- Leave out no rule, even a rule that looks unrelated to the change. The reviewer decides what matters.
- When an instruction file governs only one folder, say which folder.

**Which rules the change touches.** This is the only judgment that you make.

1. List the changed files: `git -C [worktree] diff --name-only [base sha]...[sha]`.
2. For each rule, decide whether the change touches what the rule governs. When the file names do not decide it, read
   that file's part of the diff.
3. Write "yes" or "no". Give each "yes" one line of reason: which changed files, or which kind of change, the rule
   governs. When you are unsure, write "yes", and say in the line what you are unsure of.

**The file.** Write `[workspace]/reviews/PROJECT-RULES.md`. At its top, list the instruction files that you read and
the searches that you ran. Then write one section per rule, in the order of the files and of the lines:

    ### R<n>. <path>:<line>

    > <the rule, quoted>

    - **Touches the change:** yes. <the one line of reason>

As your final message, return one line: the path of the file, the number of rules, and how many of them the change
touches.
