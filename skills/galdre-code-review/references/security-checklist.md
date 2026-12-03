# Security perspective

The first question of the security perspective about a security fix is whether the fix closes the class of defect, or
only the reported instance. Its first question about new code is whether the code gives a party a capability that no
earlier path gave it.

Terms:

- **Class**: every input, path and actor that can produce the same defect. An instance is one of them.
- **Sink**: the place where untrusted data takes effect: a query, a file path, a template, a permission decision, text
  that a model reads.
- **Newly exposed**: a capability that existed by another path before the PR, and that the PR makes reachable here.
  **New**: a capability that no earlier path gave.

## 1. Threat model, in one line

State the actor, the actor's privilege, and what the actor wants. Say for each finding whether it needs write access,
read access, or none.

## 2. The code's own claims

Collect the security argument that the code states about itself (a namespace docstring, a design note, the PR
description). Split it into single claims. Give each a verdict (holds, holds in a narrower form, false), with how you
know. Check that the conclusion follows from the claims. A false claim is a finding even after the code is correct.

## 3. Class closure

For a PR that fixes or touches a security boundary:

- Does the fix close the class, or narrow the input? Try the reported input, then inputs that differ in one property
  (spacing, case, encoding, a nested structure, a second statement).
- Is a predicate borrowed from another sink? It must fit this sink's grammar.
- Is the guarantee in the fix, or in an ambient setting (a formatter option, a driver default, a framework
  configuration) that another deployment can change?
- Does any guard fail open? Look for a caught exception that lets the request through, and for a check whose verdict
  comes from the presence of an artifact that can be absent (deleted, never written, lost on restart).
- Is a sweep complete? Enumerate the endpoints, handlers or tools at runtime from the registry or metadata, not by
  text search, and compare the list with the PR's.
- Are sibling paths with the same defect still open (the create path when the update path is fixed)?
- Do the predicates agree? For each concept that a check and the code that it guards both decide ("a new record",
  "already attached", "shown", "readable"), find each predicate, put the predicates side by side, and run an input
  that one accepts and the other does not. Once one pair disagrees, sweep every such pair in the change (for example,
  a filter that keeps ids of one shape while the writer creates rows of another).
- For a question of the form "can this ever happen?", use the `chokepoint-audit` skill: list every primitive that can
  break the property, trace every call site, and name the one place that no path bypasses.

## 4. New or newly exposed

For each read or write that new code performs, find the existing entry point that serves the same data, and compare:

- the check that each one applies (which permission, on which object);
- the input shapes that each transport can carry (a query string cannot carry a nested structure that a JSON body
  can).

Drive the same input through both. The same result means that the finding is inherited: the fault is in the older
code, and the new entry point is one more route to it. Report it, marked inherited; its class is WORSE, or SAME when
the new route changes nothing about the problem. A different result means that the fault is in the new code: the
finding is NEW.

## 5. Where protected data goes

- **Read paths.** List every reader of the protected data: tables, search indexes, events and audit logs, exports,
  public views, background jobs, logs, text sent to a model or another third party. One row each: file and line, what
  it reads, gated or not. List the confirmed non-paths too.
- **Absent values.** "Absent key means unrestricted" is correct for a containment rule and wrong for a partition. "No
  evidence means visible" fails open.
- **Group keys.** When one representative's verdict applies to a group (a deduplication key, a cache key, a batch),
  the key must be at least as fine as every input that the verdict reads. Try to build two inputs that share a key and
  differ in what the verdict reads.
- **Write responses.** An endpoint that writes and returns the stored object can return data that the read endpoint
  withholds.
- **Output filtering.** A response schema that does not remove unknown keys passes them through. Check by running the
  encoder, not by reading the schema.
- **Uneven defenses.** One step catches an error and denies; a sibling step lets the error escape. Each is a finding
  where it differs from the rest.
- **Background identity.** Work queued for later runs as whom? A message that carries only ids can outlive the user's
  access.
- **Text a model reads.** For each string interpolated into tool output or a prompt: its channel (inside a JSON value,
  a trailing instruction line, an error), its escaping, and who can write it at what privilege. Test the escaping with
  hostile strings (newline, quote, backtick, U+2028).

## 6. Proof

A security finding gets a test with three parts: a control assertion (the same actor, in a state where the code is
correct), precondition assertions (the setup produced the state that the attack needs), and the security assertion,
which fails on the reviewed commit. The `writing-tests` skill has the rules for controls.

## Output

The threat model line, the claims table (section 2), the read-path table when data is protected, the findings, and the
list of what was checked and found clean.
