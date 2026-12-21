# Pre-registration template

Copy this file into the eval work folder, fill every `<...>`, and save it
before the first agent run. After the first run, change it only through the
addendum at the end.

## Conditions

Nested from largest to smallest, so each pair differs by one block of text.
They match `conditions` and `pairs` in the config.

- A, full: `<the repo text as it is: root files, rules, skills, review checklist, docs, with sizes>`
- B, `<name>`: `<what is removed or replaced, with sizes>`
- C, minimal: `<a minimal root file only, with size>`

Everything else is identical: code, tests, hooks, project settings, MCP
config, model (`<model>`), prompt. `ablate.py conditions` fails if two conditions
differ outside `text_paths`. The user's global `~/.claude` config is the same
for every condition and still loads.

Each replicate is a single-commit repository with no history, its own
databases from the `setup` hook, and a random directory name. The agent runs
with a clean environment (only `HOME`, `USER`, `PATH`, `SHELL`, `LANG`, `TERM`).

## Tasks

`<n>` tasks, each a real merged fix reverted on top of the base: code, tests,
and any rule text the fix added. See `tasks.md`.

- T1: `<sha>` "`<commit title>`". Prompt: `tasks/t1.prompt`.
- T2: `<sha>` "`<commit title>`". Prompt: `tasks/t2.prompt`.

`<replicates>` replicates for each condition and task:
`<tasks x conditions x replicates>` runs. Estimated cost: `<runs x cost per run>`
plus the judge, over about `<hours>`.

## Score for one run: 0 to 20

Automated, 0 to 10, from the `checks` of each task on the final working tree:

- T1: `<check: points, one line each>`
- T2: `<check: points, one line each>`

Judge, 0 to 10: `<model>`, a different model from the one under test. It sees
only the code diff of each run under a random label (instruction files, branch
names, hashes and paths removed) and the base tree without instruction files
for context. Rubric in `tasks/<task>.rubric`; criteria in `tasks.<task>.criteria`
(`<five names>`, 0 to 2 each).

- Passes: `<judge.passes, default 2>`, labels reshuffled each pass, mean
  taken. Agreement is reported; above `<judge.max_disagreement>` read the notes.
- Anchors: each task adds the reference fix and an empty diff to the judged
  set. The judge is untrusted for a task, and the verdict not final, unless the
  reference fix scores at least `<judge.ref_min>` and the empty diff at most
  `<judge.null_max>`.

Calibration: `ablate.py calibrate <task> --pilot` passes for every task before
the first counted run. The reference fix gets full automated points, the
untouched tree stays at or under `<calibrate.null_max_fraction>` of them, and
the pilot of the smallest condition stays under `<calibrate.pilot_ceiling>`.

## Prune rule

For each nested pair (A over B, B over C): take the median total for each
task, then the mean of the task medians. The larger set stays only if it beats
the smaller set by `<threshold, default 2.0>` points or more. Otherwise the
text that only the larger set has is deleted. The scorecard prints a noise
figure per pair (the median spread inside a condition) and marks a delta
inside it. The verdict still follows the threshold exactly; the report states
the noise beside it.

- A fails against B: delete `<paths>`.
- B fails against C: delete `<paths>`.

Each `judgment` section deleted this way gets `"deleted_by": "prune-rule"` in
the ledger, or `ablate.py ledger` fails.

Exempt from the prune rule: `<docs/, READMEs, deploy guides>`. Their first
reader is a human, and no agent loads them as instructions. The report says
only whether a run opened them.

Independent of the eval: a section labelled `restates` is deleted once
re-verified, and a section labelled `enforceable` is deleted once its check
exists and passes.

## Run validity

A run counts only if it ended on its own: no timeout, no error flag, no result
text that starts with a usage-limit or API error message, and at least
`min_turns` turns. `ablate.py drive` discards other runs and
runs them again from fresh replicates. A run whose audit flags a leak (a read
of the main checkout, the base clone or another replicate, a web fetch or
search, or git history commands) runs again from a fresh replicate. Grading starts only after every
run is valid.

## Secondary measures

Reported, not part of the rule: wall time, turns, cost and tokens for each
run, and which instruction files each run opened or had injected. Check
whether agents read rule files through shell commands: then path-triggered
rule injection does not fire.

Coverage: the scorecard lists which text files have `paths:` globs that match a
file a task touched. A file outside that coverage that no run opened is
untested, and is never deleted on that ground alone. The report says so.

## Addendum

Every change after the first run, dated, one line each, with the reason.
State whether any run had been graded or judged when the change was made.

- `<YYYY-MM-DD HH:MM>`: `<change and reason>`
