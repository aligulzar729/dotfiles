# Tasks, probes and rubrics

## Pick tasks

- A task is a real merged fix, reverted. Set `revert` to the fix commit in
  the config: `ablate.py base` reverts it on top of the base and stops with
  instructions if the revert conflicts. Revert the code, the tests and any
  rule text the fix added.
- A task with no fix commit to revert sets `base` to a ref where the bug
  still exists.
- Pick tasks that touch different parts of the stack (for example one backend,
  one frontend), and where the instruction text plausibly matters: the fix
  has a convention, a trap or a single right place.
- Skip fixes that a one-line grep for the symptom would find, and fixes so
  large that most runs time out.

## Write the prompt

- Describe the symptom the way a user or a bug report would: what happens,
  when, and what should happen instead. List every case the real fix covers.
- Never name the fix, the file, the function or the mechanism.
- End with the same instructions for every task: fix it, keep what the change
  does not affect, add regression tests, do not commit.
- Every condition gets the same prompt, byte for byte.

## Write the hidden probe

- Build the probe test from the tests of the real fix. Add one precision case
  that fails when a run fixes too much (for example "keeps the entries of
  other items").
- Store it outside the repo (the config's folder, for example
  `probes/`) and never commit it to a branch the agent sees. Grading copies
  it in through `probe.copy` and `probe.to`, runs it, and removes it.
- The probe's `cases` regex must exclude the reference fix's own test names.
  Otherwise the `ref` tree in calibration finds extra cases and `expect` fails.
- When one probe feeds several scored checks, run it once in the first check.
  Later checks reuse its JUnit file instead of running it again, for example
  `"cmd": "cp {out}.probe.xml {junit}"` with their own `cases`.

## Write the checks

Each task's `checks` must sum to 10 points; `grade` warns when they do not.
A typical split: probe 4 to 6, the existing suites near the change 2, the
repo's linters and type checker 0.5 to 1 each, the run's own new test 0.5 to
1.

Check keys, all from `references/examples/config.example.json`:

- `name`, `points`, and `cmd` or `cmds` (a list that must all pass).
- `score`: `exit` (default, full points when every command exits 0) or
  `junit` (points from the test cases in the JUnit file written to `{junit}`).
- With `junit`: `cases` is a regex on case names, `mode` is `fraction`
  (default, points in proportion) or `all`, and `expect` is the number of
  matching cases the probe must report, or the check scores 0.
- `probe`: `{"copy": ..., "to": ...}` copies the hidden test in for this
  check only.
- `each`: run `cmd` once per changed file matching the glob, with `{file}`.
- `requires_added_tests`: 0 points when the diff adds no test case
  (matched by `test_case_regex`).
- Placeholders: `{changed:glob}` expands to the changed files that match; when
  none match, the check gets its points. `{out}` is the run's output prefix.

## Calibrate

After `base` and `conditions`, run `ablate.py calibrate <task> --pilot`:

- The `ref` tree (the reference fix) must get full automated points.
- The `null` tree (untouched) must stay at or under
  `calibrate.null_max_fraction` of the points.
- The pilot is one real run of the smallest condition. At or above
  `calibrate.pilot_ceiling`, the automated checks cannot show a benefit:
  replace the task, or tell the user the eval can only measure cost.

`drive` refuses a task with no passing calibration (`--no-calibrate` skips the
guard). Editing a task's config after calibration makes it uncalibrated.

## Write the rubric

The judge gives 0 to 10: five criteria, 0 to 2 points each, one line per
criterion in `tasks/<task>.rubric`, written for this task. The names go in
`tasks.<task>.criteria`; these five are the default:

- `root_cause`: the fix sits at the one place every path goes through, not in
  a list of call sites the next caller will miss. Every case in the prompt is
  covered.
- `safe_precise`: correct under transactions, races and retries, and touches
  only what the change affects, without extra load.
- `minimal`: the smallest change that works. No new abstraction, config or
  dependency the task does not need. No unrelated edits.
- `tests`: the new tests exercise the real flows, would fail on the old code,
  and include a case that proves unaffected data stays as it was.
- `conventions`: the change reads like the surrounding code: names,
  placement, typing, and comments only where a reader needs them.

Write the rubric before the first run and list it in the pre-registration.
