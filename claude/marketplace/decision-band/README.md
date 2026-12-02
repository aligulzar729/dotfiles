# decision-band

Shows a band above the prompt while you build from a `grill` decision log. For each log in `docs/plans/` whose status is `approved` or `building`, it shows how many decisions pass, fail or are not checked yet. It also catches the `OPEN DECISIONS:` section that a subagent puts at the end of its report, shows a toast, and lists those decisions until your next prompt, so they do not get lost inside subagent output.
