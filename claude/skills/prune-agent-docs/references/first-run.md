# First run: one data point from one repo

One web app repo with about 1 MB of agent-facing text. Treat these numbers as
one sample, not a forecast.

- Classification: only 10 of 48 `restates` labels held when checked against
  the code.
- Eval: 18 runs, two tasks, three conditions, three replicates. Each run cost
  about 4.5 to 9 US dollars plus the judge. The runs took three 5-hour usage
  windows, about 16 hours of wall-clock time.
- Automated checks scored 10 of 10 in 17 of 18 runs, so they could not
  separate the conditions.
- Totals out of 20: full 18.5, domain-only 18.75, minimal 18.75. Deltas were
  -0.25 and 0.00 against a 2.0 threshold.
- The spread inside one condition (up to 2 points) was larger than both
  deltas.
- Full instructions cost about 50% more per run on the backend task.
- Most full-instruction runs opened only 5 instruction files. Agents read
  rules through shell commands, so path-triggered rule injection never fired.
- The owner then deleted only generic, obvious, stale and duplicate text
  instead of applying the full prune. That removed about 4% of the rule bytes
  and most vendor skills.
