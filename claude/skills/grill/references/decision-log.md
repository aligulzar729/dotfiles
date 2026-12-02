# Decision log template

Copy this into the project's plans folder as `<feature>.md`. Keep it the single source of truth: the build cites it, and changes go here first.

```markdown
# <Feature name>

Status: grilling | approved on <YYYY-MM-DD> | building | done
Question page: <Artifact URL>

## Goal

<One sentence.> Out of scope: <list>.

## Facts

Settled by the code, rules, memory or docs. Not asked.

- F1 <fact>. Source: `<path:line>` / <rule file> / <doc URL>.

## Docs read

- <Library> <installed version>: <URL or doc reference>. <What it changed in the design.>

## Decisions

### D1 <short name>

Chosen: <option>. Why: <the user's reason or the recommendation they accepted>. Round <n>.
Acceptance: <test name, or "screenshot of <surface> at <width> in <theme> as <role>", or a command>.

<!-- A changed decision keeps its ID: -->
<!-- Changed <YYYY-MM-DD>: <old> to <new>, because <reason>. -->

## State matrix

| Surface | Role | Width | Theme | State | Shows |
|---|---|---|---|---|---|
| <card> | guest | 360px | dark | before vote | <what is visible> |

## N/A

- <Checklist item>: <why it does not apply>.

## Acceptance results

Filled in at the end of the build.

- D1 pass: <evidence>.
```
