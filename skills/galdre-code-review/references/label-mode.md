# The label mode

Read this file only for a skill that uses this builder with labels of its own. A code review
and a self-review do not read it.

The build reads findings in one of two modes. A code review uses the axes mode, which `references/page-format.md`
describes: a finding carries rated axes, and the build computes its suggested priority (`references/classification.md`).
A config that gives `labels` is read in the label mode, for a skill that uses this builder with labels of its own; "The
label mode" below says what differs there.

## The vocabulary keys

- **The vocabulary keys**, all optional:
  - `review_kind`: the kind of review, in the page header and in a finding's Copy text. Default: `Code review`.
  - `failing_status`: the Evidence value whose tests fail on the reviewed commit, counted as "N failing tests" at the
    top. Default: `Test fails`. The build accepts the key in both modes, and in both the page counts the tests of each
    finding whose Evidence (in the label mode, whose Status) is this value, or starts with this value and a space. In
    the label mode a qualified status such as "Confirmed (one half)" therefore counts under
    `"failing_status": "Confirmed"`. In the axes mode the build refuses a qualified Evidence value, so a finding there
    has one of the Evidence values exactly.
  - `status_notes`: `{"<value>": "<text>"}`, the sentence that the Copy button of a finding puts above its tests, for
    each Evidence value. It adds to, and replaces entries of, the built-in notes for `Test fails` and `Gap test`.

## The label mode

In the label mode a finding carries one label and no axes:

- **The heading** is `### N.M [Label] Title`, with a name from `labels`, or no label for a finding that is not a
  request. A standalone section is a finding if its heading carries a label.
- **The first bullet** is `**Severity:** High. **Status:** Test fails. **Base:** NEW.` Status is how the review knows;
  Base is the base-commit class, where a check gave one. With `first_key` in the config, the bullet starts with that
  key in place of `Severity`; the page still reads the status from its `**Status:**`.
- **`### 1.3 Labels`** gives the label definitions, then a table with a header cell `Label` whose second column lists
  section numbers. Its rows: `[<name>]` for each label, in the order of `labels`; then `Settled` (findings whose
  behavior the owner chose; no label) and `No label` (only disproven findings and information).
- **`labels`**: the finding labels in order, each `{"name": "Cleanup", "cls": "nit"}`. `cls` is the colour slot: `rqd`
  (red, solid), `eye` (purple), `req` (orange), `opt` (blue) or `nit` (grey). Each label needs its own slot; a name
  holds letters, digits, spaces and hyphens. In `howto`, define a label in a paragraph that holds
  `<span class="label <cls>">`: the Copy button takes the definition from there.
- **`glance_labels`**: the names of the labels that the table at the top shows at first. Default: those of Open
  Question, Required and Requested that `labels` has, or, with none of them, the first two labels.
- **`howto`** is required: the build's standard paragraphs and the standard rows of the Terms table belong to the
  axes mode.
- **`first_key`**: the bold key of a finding's first bullet, and the header of its column in the table at the top.
  Default: `Severity`.

The build refuses `glance_labels` or `first_key` in a config without `labels`, and `priority_rules` in a config with
`labels`. The generated status block counts by label and leaves out a finding that has no grade, the prfind block and
the Merge order tab count by label, and the report has no ratings block.
