---
name: grill
description: Interview the user about a feature, plan or UI change before any code is written, until every decision is made. Sweeps the codebase, rules, memory, earlier plans and the official docs for the installed stack first, asks only what those cannot answer, shows visual questions as live options in an Artifact whose picks are saved, and ends with a numbered decision log that the build must follow. Use before building a feature or a UI change, when the user says "grill me", "grill", "ask me first" or "interview me", and from the ali-mode Feature and UI playbooks. Works for any project and stack.
model: fable
effort: high
---

# Grill

Adapted from Matt Pocock's grill-me: interview the user about every branch of the design until there is a shared understanding, with a recommendation on each question, and explore the code instead of asking when the code can answer.

This skill exists because planned features kept needing many corrections after the build. In one review of 35 sessions, a build rarely ignored a choice the user had made. The rework came from:

- decisions that were never asked and were made silently during the build,
- results that were never checked at real widths, themes, input methods or roles,
- options pages that showed the look but not the behaviour,
- open questions that were reported after the build instead of asked before it,
- plans that ignored an existing sibling component or contradicted an earlier decision.

The grill closes each of those gaps before any code is written.

## Model and effort

Run on the latest Fable model at high effort. The frontmatter sets this when the user types `/grill`; the `fable` alias always points to the latest Fable model. When another skill or Claude starts the grill, the session keeps its model: if the session is not on a Fable model, say so in one line and ask the user to run `/model fable` before you continue. Never use max effort. Any subagent this skill starts for judgement uses `model: fable` with high effort; searches use `Explore` (haiku).

## Hard gate

Write no code, no migration and no scaffolding until the decision log is written and the user has approved it. Mockups in an Artifact are allowed, because they are questions, not the build.

Skip the grill only for a question, a one-line edit, or a contained one-file change whose result is obvious. Say "skipping grill: <reason>" in one line when you skip it.

## Steps

### 1. Frame

Write the goal in one sentence, the smallest change that you expect to meet it, and what is out of scope. These are the first questions of round 1, not a statement.

### 2. Sweep the context

Do this before asking anything. Use up to 3 `Explore` subagents (model haiku) in parallel when the area spans many files; otherwise read it yourself with grep and line ranges.

1. Project rules and instructions: `CLAUDE.md`, `AGENTS.md`, `.ai/rules`, `.cursor/rules`, `.github/copilot-instructions.md`, a design-system file, and a project grill file (`.ai/grill.md`, `.claude/grill.md` or `docs/grill.md`) if one exists.
2. Memory for this project, and earlier plans, specs and decision logs (`docs/plans`, `docs/specs`, `docs/superpowers`, ADRs).
3. Sibling code: the components, endpoints, jobs or screens that already do something similar. Note the pattern each uses (where a toast appears, what a close button looks like, how a panel opens, how errors show). The default answer to any "how should it look or behave" question is "the same as <sibling>".
4. Recent git history of the files the feature touches, including uncommitted changes from other sessions.
5. For a feature with backend work, read the `backend-performance` skill. Record as facts the row count of each table the feature touches, how often the code runs, and the scopes that own the visibility rules. A production size that nobody knows is a question.

Write the result as two lists:

- **Facts**: what the sweep settled, each with its source (`path:line`, rule file, memory name, commit).
- **Conflicts**: an earlier decision, rule or memory that the request contradicts. Quote both sides. Every conflict becomes a question; never resolve one silently.

### 3. Read the docs

Find the stack and the installed versions from the manifests (`composer.json`/`composer.lock`, `package.json` and its lockfile, `pyproject.toml`, `Gemfile.lock`, `go.mod`, `Cargo.toml`, `pubspec.yaml`, `Package.swift`, `build.gradle`, and so on). For every library, framework or platform API the feature will use:

1. Use the project's documentation tool first when one exists (for example Laravel Boost `search-docs`, a Context7 MCP server, or a docs folder in the repo).
2. Otherwise follow the `read-the-damn-docs` skill: read the official docs for the installed major version.
3. Record each finding that changes the design as a fact with its URL or doc reference: the API to use, a version-specific limit, a built-in feature that removes custom code, a deprecated approach to avoid.

A dependency the project does not already have is always a question, with the reason it is needed and the option of building without it.

### 4. Build the decision tree

Walk every category in `references/checklist.md`, plus the project grill file if one exists. For each item, decide:

- **Fact**: the sweep or the docs answered it. Record it with the source. Do not ask.
- **N/A**: it does not apply. Record one line saying why.
- **Question**: only the user can decide it (taste, product intent, priority, a trade-off with no right answer in the code).

Order the questions by dependency, so an answer that changes later questions is asked first. Drop a question whose answer follows from an earlier answer.

### 5. Write good questions

Each question:

- states the problem and what changes for the user or the code with each option,
- has 2 to 4 real options, with exactly one marked recommended and the reason for it,
- uses the sibling pattern or an earlier decision as the recommended option when one applies, and names it,
- allows a free-text answer and a note.

Never ask:

- a question that the code, the rules, memory or the docs answer,
- a question where every option is recommended, or where only one option is reasonable,
- "keep or remove?" about something you added, after the build. Ask it before the build.
- a vague question such as "anything else?". Name the specific gap instead.

### 6. Ask in rounds on a live page

Put every question of a round on one Artifact page that saves the user's picks. Follow `references/question-page.md`.

- **Visual questions** (layout, icon, motion, spacing, colour, copy length on screen, placement) show each option live, at real size, in the real surrounding UI, with the toggles that the checklist names: widths, light and dark, hover and touch, each role, empty, long and error content. A text description or ASCII preview is never enough for a visual choice.
- **Non-visual questions** (data, rules, permissions, limits, rollout) are cards with the options and the consequence of each.
- Tell the user in one line that the round is ready and to reply "done" when they have picked. Then stop and wait.

When the user replies, read the picks with `ArtifactData` (`list` on `answers`). Read every note: a note can open a new branch or change a fact. Then:

1. Record each answer as a decision.
2. Add the follow-up questions that the answers open.
3. Republish the page with the next round, and keep the earlier rounds visible and read-only, with the picks shown.

Keep going until no question is open. There is no fixed number of rounds; a round has 12 questions at most. For a short follow-up of 1 to 4 non-visual questions, `AskUserQuestion` is fine instead of a new round.

### 7. Write the decision log

Write it to the project's plans folder (`docs/plans/<feature>.md`, or the folder the project already uses), with `references/decision-log.md` as the template. It has:

- the goal and what is out of scope,
- the facts with their sources, and the docs read,
- numbered decisions `D1`, `D2`, … with the chosen option, the reason, and the round it came from,
- the state matrix: each surface at each width, theme, input method and role, and what it shows,
- an acceptance check for each decision: how it is seen working (a test, a screenshot at a named width and theme, a command).

Some decisions outlast the feature: a rule for every surface, a pattern to reuse, a pattern to never use again. Write each of these into the project rule file that owns the area (for example a file in `.ai/rules`, or `CLAUDE.md` when the project has no rules folder). In the same edit, delete or change every line that the decision replaces, so the rules never hold both the old and the new choice. Name the rule file in the decision.

Show the log as the final message, with no tool call after it, and ask for approval in plain text. On approval, hand over to `writing-plans` (or build directly when the change is small). Every task in the plan cites the decision IDs it delivers.

## During the build

These rules hold for any session that builds from a decision log, including subagents. Put them in every subagent brief.

1. A choice that the log does not cover stops the work on that part. Ask it as one question with a recommendation, add the answer to the log as a new decision, then continue. Never decide it silently and never list it as "for you to confirm" afterwards.
2. A change to an approved decision is edited in the log first, with the date and the reason, before the code changes.
3. Before saying the work is done, run each acceptance check. Report one line per decision: `D3 pass: screenshot at 360px dark` or `D5 fail: <shortest failing line>`. A check at a different width, theme or role than the log names does not count.
