# Inventory brief

For the inventory of `SKILL.md` step 2. Fill in the bracketed parts, and give the text below the line to one subagent
on a cheaper model (Sonnet), started together with the reviewers.

The reviewers whose procedures enumerate the class get the path of the inventory file.

- Start the inventory agent and the reviewers together. Tell each of those reviewers to set up its runtime first, and
  then to wait until the inventory file exists before it starts to enumerate: the inventory agent gives the file its
  final name only when the inventory is complete.
- Tell each of those reviewers to read the tables, to look up only the code blocks that it needs, to use the inventory
  in place of its own enumeration, and to add and report any site that its class closure finds missing.
- Tell each of those reviewers to read the code at every site before it judges that site: the inventory says where
  the code is, not what the code does.

---

Before anything else, load the `interpreting-instructions` skill with the Skill tool.

Build a mechanical inventory of code in the worktree `[worktree]` (at commit `[sha]`). Do not run git commands that
change state, and do not edit anything in the worktree. You judge nothing: the reviewers judge, from your inventory.

The reviewers wait for the file `[workspace]/reviews/INVENTORY-[class].md`. So write the inventory to
`[workspace]/reviews/INVENTORY-[class].md.part`, and rename that file to the final name only when the inventory is
complete. The inventory lists:

1. **Primitives.** Every function, method or statement that [the class: for example "inserts or updates the `settings`
   column of the `reports` table"], in [the source folders; not tests].
2. **Callers, one step back.** For each primitive, every call site: `path:line` and the enclosing function or endpoint
   (with its route when it has one). For a caller that is not an endpoint, as a second step, its own callers in the
   API layers.
3. **Checks.** Every definition and every call of [the check functions: for example `check-write-permission`]. For
   each call: `path:line`, the enclosing function, and the argument expression passed in, verbatim.
4. **Code.** For each call site of parts 2 and 3, the code from the start of the enclosing form to the call (at most
   25 lines), verbatim, under a heading `### <path>:<line>`.

Put the tables first (parts 1 to 3) and the code blocks after them. At the top, write the exact search commands that
you ran, and the line on which the code blocks start. Mark any site that you could not classify. Batch independent
searches into one turn or one shell command. As your final message, return one line: the file path, the line where the
code blocks start, and the count of rows per part.
