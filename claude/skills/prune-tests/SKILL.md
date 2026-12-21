---
name: prune-tests
description: Find tests that add run time but catch no bug another test misses, prove it by breaking the code, and remove them only after approval. Covers PHP (Pest, PHPUnit) and JS/TS (Vitest, Jest, Playwright). Also reports focused, skipped, sleeping and assertion-free tests. Use when the user says "prune tests", "bs tests", "duplicate tests", "remove useless tests", "the suite is slow", or asks which tests can go.
---

# Prune tests

A test can go only when another test that stays fails on the same bug. The scanner finds suspects; a fault you inject proves each cut. Similar text alone never proves one.

## 1. Scan (read-only)

From the repository root:

```sh
s=~/.claude/skills/prune-tests/scripts/scan.mjs
node $s                                   # summary: counts by kind
node $s --view warnings                   # quality warnings, highest first
node $s --view candidates --kind body-prefix
node $s --view candidates --kind identical-body
node $s --view candidates --kind identical-assertions --limit 20 --offset 0
```

`--lang php|js` and `--path tests/Feature/Billing` narrow a run. The scanner reads files with PHP's tokenizer and the project's own `typescript` package; it runs no project code.

Candidate kinds, strongest first:

| Kind | Meaning | Usual verdict |
|---|---|---|
| `body-prefix` | Test A is the opening of test B in the same file; B then does more | Remove A, unless A's name documents a rule B's name hides |
| `identical-body` | Same statements | Keep one, or merge into a dataset |
| `identical-assertions` | Different setup, same assertions | Mostly distinct scenarios. A duplicate only when the setups differ in a value the code ignores |

Warnings: `focused-test` (`->only()`, `.only`), `discarded-async-assertion`, `real-sleep` / `fixed-wait`, `skipped-test`, `no-assertion`. A warning is a fix to make, not a reason to delete. `no-assertion` misses assertions inside helpers; read the helper first.

## 2. Look past the scanner

The scanner sees text, not behaviour. While reading a candidate's file, also check:

- A browser or feature test that re-checks a rule a unit test already pins (validation message, rounding, formatting). Keep the higher test for wiring and what the user sees; drop only the duplicated rule check.
- Tests that pin implementation: a private method, a mock call count, a query count with no budget behind it, a snapshot nobody reads.
- Tests for framework behaviour (`$fillable`, a route existing, a relation returning its model).
- One test per enum case or role where a dataset row would do.

Write each suspect as: the test, the bug it catches, the test that stays and also catches it.

## 3. Prove each cut with a fault

For each proposed cut:

1. Name one concrete fault in the app code the test exists for (flip a condition, drop a guard, return early).
2. Copy the app file to the scratchpad. Never use `git checkout` or `git stash` to restore: other sessions share the tree.
3. Inject the fault. Run only the two tests: `vendor/bin/pest --filter='name one|name two'` or `npx vitest run file -t 'name'`.
4. Both must fail. Restore the file from the copy, confirm `diff` prints nothing, and rerun: both pass.
5. If the test that stays still passes with the fault in place, the cut is wrong. Keep the test, and say why.

Do not prove cuts in parallel test runs against one database. Run one at a time.

## 4. Report, then wait

Start read-only. For each proposal give: file:line of the test to remove, the fault you injected, the test that still fails on it, and the run output line. List what you kept and why. Also list warnings with file:line and the fix.

End with one line: `Approve removing: <tests>` or `Nothing to approve.` Delete or merge tests only after the user approves, then run the affected test files and report the counts before and after.
