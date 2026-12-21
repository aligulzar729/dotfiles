---
name: prune-agent-docs
description: Audits a repo's agent-facing text (CLAUDE.md, AGENTS.md, rule files, skills, review checklists, docs). Moves every rule a machine can check into a lint, type or test, deletes prose that restates code, and on request runs a blinded ablation eval to decide whether the remaining instructions earn their place. Use for "prune docs", "audit CLAUDE.md", "are these rules worth it", "are these skills worth it", "ablation eval", "too many rules", or instruction bloat.
---

# Prune agent docs

The tool is `scripts/ablate.py`. Below, `ab` means
`python3 ~/.claude/skills/prune-agent-docs/scripts/ablate.py` with
`ABLATE_CONFIG` set to a scratchpad copy of
`references/examples/config.example.json`. `references/first-run.md` has one
earlier result.

1. **Inventory and label.** `ab inventory` lists every file and `##` section
   under `text_paths`, with always-loaded and on-demand bytes. `ab ledger
   --init` writes one ledger entry per section. Sonnet subagents label batches
   with `references/classify.md`; copy labels into the ledger. Re-verify every
   `restates` label against the code before you delete.
2. **Convert and delete.** For each `enforceable` section, write the check, see
   it pass on the current code, record `check` and `check_cmd`, then delete
   the prose. Prefer, in order: compiler or type, linter rule, architecture
   test, source-scan test, behaviour test. If a tool generates the
   instruction files, edit its source or the text comes back. The phase is
   done when `ab ledger --run` passes.
3. **Eval (opt-in).** `ab estimate` gives runs and cost. Tell the user and wait
   for a yes.
   1. Fill `references/prereg.md` and write tasks with `references/tasks.md`
      before any run.
   2. `ab base <task>`, then `ab conditions <task>`: it fails unless the
      conditions differ only under `text_paths`.
   3. Write the `setup` and `teardown` hooks (example in
      `references/examples/`). `ab calibrate <task> --pilot`. A task whose
      pilot hits the ceiling gets replaced, or the user hears that the eval
      can only measure cost.
   4. `ab drive` runs agents on single-commit replicates, discards runs that
      did not end on their own, waits out usage limits, then grades, audits
      and judges. Rerun it to resume.
4. **Report.** `ab scorecard`, then `ab clean`. Read the noise figure, the
   coverage section and any "not final" or "untrusted" note before the verdict.

## Rules that do not bend

- Never fix app code or weaken a check to make it fit a rule.
- Never run replicates or their tests in the main checkout. Each replicate
  gets its own databases through the `setup` hook.
- Pre-register before the first run. Change it only by a dated addendum.
- Grade only after every run is valid. Never look at condition labels while
  you judge. The judge is a different model from the agent.
- Apply the pre-registered prune rule exactly.
- Human docs (docs/, READMEs) are exempt: report only whether runs opened them.
- A file no run opened that no task covers is untested, not useless. Never
  delete it on that ground alone.
- These go to the user as decisions, never fixed silently: a rule the code
  breaks, a defect the runs or the judge found in the reference code, and two
  instruction files that contradict each other.
- The main session plans and judges. Sonnet subagents label and edit.
- Never commit or push. Never revert changes made by other sessions.

## Report shape

1. Bytes before and after, per file, and the ledger totals.
2. Rules turned into checks, with paths. The decisions above.
3. Eval only: scorecard, verdict per pair, files never opened, where extra
   text helped or hurt, and what each failed pair deletes.
4. Failure modes seen in two or more runs, each turned into a check.
5. Limits: headless runs, where path-triggered rule injection may not fire,
   and the user's global config loads in every condition (an isolated config
   dir cannot authenticate).
