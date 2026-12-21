# Classify agent-facing rule sections

Hand this brief to each classification subagent (Sonnet). Fill in the three
fields at the top before you send it.

- Repo: `<absolute path>` (stack: `<languages, frameworks, test runners, linters>`)
- Existing checks to look at: `<architecture test file, custom lint rule folder, lint config>`
- Your batch: `<files>`. Output file: `<path>.jsonl`

This is a read-only job. Do not edit any file in the repo. Do not run tests,
builds, git write commands or commands that change state.

## Goal

The rule files are prose that coding agents load into context. The aim is to
delete every section that an automated check could carry instead, and keep
only what no check can catch. You classify the sections in your batch. The
lead decides and edits afterwards, so precision matters more than speed: a
wrong `restates` label deletes knowledge, and a wrong `judgment` label keeps
dead weight.

## Unit of classification

One ledger entry is one section: a heading of any level and its body, or
`(preamble)` for the text before the first heading. Take `file` and `heading`
from the ledger (`ledger.json` in the eval work folder) exactly as written. If
a section mixes labels, label it by the largest part and name the other part
in `note`.

## Labels

- `restates`: the section says only what the code, types, config, an existing
  test or an existing lint already says or enforces. The lead deletes it.
  Evidence: cite the location as `path:line` (a test that fails if the rule is
  broken, a lint rule, a type, a DB constraint, a config value). Open that
  location with grep or Read and confirm it covers the whole rule, not part of
  it. A rule whose own text names a guarding test counts once you confirm the
  test exists and asserts the rule.
- `enforceable`: no check covers it today, but a deterministic check could.
  The lead adds the check, then deletes the prose. Evidence: a concrete
  `proposal` that names the mechanism, what it matches and where it goes, and
  a `cost`: `S` is under 20 lines in an existing file, `M` is one new rule or
  test file, `L` is more. Mechanisms, in order of preference: a compiler or
  type, a linter rule (including restricted-syntax or restricted-import
  entries), an architecture test, a test that scans source files, a behaviour
  test, a DB constraint.
- `judgment`: a design decision, product intent, trade-off, operational trap
  or history that stops a wrong "fix", and that no check can express. Use it
  when a check would be brittle or would need human taste. The lead keeps it
  only if it is concise. Evidence: one line in `note` saying why no check
  fits.

When unsure between `restates` and `judgment`, pick `judgment`. When unsure
between `enforceable` and `judgment`, pick `enforceable` only if you can write
the proposal concretely.

## Output

Append one JSON object per section, one line each, to your output file:

```json
{"file":"rules/x.md","heading":"## Heading as in the ledger","label":"restates|enforceable|judgment","evidence":"path:line or empty","proposal":"empty unless enforceable","cost":"S|M|L or empty","note":"at most 20 words"}
```

`evidence` is a path relative to the repo root; the ledger check fails on a
path that does not exist. Every ledger entry in your batch gets exactly one
line. The lead copies `label` and `evidence` into the ledger and fills `check`
and `check_cmd` once the check exists.

Work file by file. Read a rule file in chunks of at most 150 lines. Use
`grep -n` to check claims against the code. Write the lines for a file before
you start the next file, so a partial run still leaves usable output.

## Final message

Return only:

1. Per label: section count and total bytes.
2. The 12 `enforceable` sections with the best value for cost (large or often
   loaded prose, cost S or M), one line each: file, heading, mechanism.
3. Any file you could not finish.
