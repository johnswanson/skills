# Deployment envelope

For a PR that changes a stored format, a protocol between processes, or a migration that runs at startup. The
question: for every mix of old and new builds that a real deployment produces, is the stored data still correct, and
can the operator go back?

Terms:

- **Old build**: the code at the true merge base of the PR. **New build**: the code at the reviewed commit.
- **Rolling deploy**: old and new processes run at the same time against one shared store, while the deploy replaces
  them one at a time.
- **One-way door**: a change after which the old build cannot run correctly on the stored data.

## 1. Checklist

Downgrade and rollback:

- What does the old build do with data in the new format? It can fail to read it, skip it, or, worst, rewrite what it
  cannot read in its own startup job.
- Does an incompatible build refuse to start (it checks a version marker in the store), or does it go on?
- After a downgrade and a second upgrade, does the new build recover the data, or does it accept what the old build
  damaged?
- Is there any rollback for a patch release, where the operator can only swap the build?

Rolling deploy, in both directions:

- Can old and new processes share the store? Check each write path: a new process writes and an old process reads; an
  old process writes and a new process reads.
- A safe format change takes two releases: readers accept both formats in the first, and writers switch in the
  second.
- A one-way door must not go into a backport or a patch release.

The startup job, if any. Check each of these:

- It works in batches by key, with a commit per batch, and it can resume after a stop.
- It holds a lock across the cluster, so that two processes do not run it at once.
- It writes a "done" marker, so that later starts skip the scan.
- A query that claims to stream really streams (a fetch size is set), so that memory stays flat.
- A kill in the middle of a transaction rolls back. The next start then runs the job again: check that a job that
  always takes longer than the readiness probe allows does not restart forever.
- Two replicas that start at once do not deadlock.

Tests:

- Does the test environment ever turn on the setting that enables the changed path? If not, a green CI run says
  nothing about it.
- A downgrade proof test copies the old build's check (from the merge base) into the test, and runs it against data
  that the new build wrote.

## 2. Rehearsal on two builds

Run it when the checklist finds a risk that only a real deploy shows. It starts two servers and one database, in two
worktrees. Do not create the two worktrees yourself: ask the coordinator, who creates them, names them to you, and
gives the resource notice first (`SKILL.md`, "The resource notice").

1. Find the true merge base with `git merge-base origin/<base> <reviewed sha>`. Check it: a stale remote ref gives a
   wrong old build.
2. Build or start the old build at the merge base and the new build at the reviewed commit, each in its own worktree,
   both on one new database.
3. Write the steps as a script before you run them: start old, write data, start new, write data, read from each,
   stop the old process in the middle of the rollout, start it again, downgrade, upgrade again.
4. After each step, save the raw stored values (the rows or files, not what the API returns).
5. At each step, read and write in both directions: old reads new, new reads old.
6. Keep apart what the PR causes from what unrelated commits between the merge base and the PR cause.
7. Tear down both servers and the database.

## Output

A table with one row per combination of builds and step: what was written, what each build read, and the stored
value. Then three lists: confirmed in the rehearsal, observed but not caused by this PR, and not rehearsed.
