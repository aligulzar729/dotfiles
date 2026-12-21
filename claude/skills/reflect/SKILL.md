---
name: reflect
description: Weekly review of how Claude Code was used. Runs a scan of the session logs (context size, prompts, subagent models, Bash habits, corrections), finds what to change, and proposes concrete edits to CLAUDE.md, skills, hooks and memory. Use when the user says "reflect", "/reflect", or the ali-stack hook says the weekly reflect is due.
---

# Reflect

1. Run the scan. Use the number of days since the last reflect, 7 by default:

   ```bash
   python3 ~/.claude/skills/reflect/scan.py 7
   ```

2. Compare the numbers with the limits in `~/.claude/CLAUDE.md` (Usage section): 400k context, 40 prompts, one day per session, subagent model split, file-read rules.
3. Find the user's corrections from the last 7 days: `grep` the session logs in `~/.claude/projects/*/` for prompts that start with "no", "wrong", "still", "again" or "I said". Read the lines around them. Group the corrections into classes. A class counts when it happened twice.
   Also count the corrections that came after an approved decision log or plan (`docs/plans/*.md` with `Status: approved`). Sort them with these causes: built differently from the pick, a decision never asked, a misread request, a visual result not checked, an existing pattern ignored, scope, and a new idea from the user. Approved plans may be deleted after the build, so also look for the approval in the session logs. Show the counts next to the last reflect's counts, which are the last entry in `~/.claude/state/reflect-counts.md`. A cause that does not go down names a `grill` checklist item to add or sharpen.
4. For each class, propose one edit, strongest first:
   - a check in the repo (lint, type, test): use `/correct`;
   - a hook in `~/Projects/dotfiles/claude/marketplace/ali-stack/hooks`;
   - a line in a skill or in CLAUDE.md;
   - a memory, only for a preference that no rule can hold.
5. Check memory: each `MEMORY.md` under `~/.claude/projects/*/memory/` must stay under 6,000 bytes. Propose deletes for memories that a rule or the code already holds.
6. Prune: rules, checks and `.md` files only grow unless someone deletes them. Propose deletes as well as additions:
   - a CLAUDE.md line or a skill step that no correction in the last 30 days relates to, and that a lint, a type or a hook now enforces;
   - a skill that no session loaded in the last 30 days (`grep` the logs for its name);
   - a `REVIEW.md` checklist item whose trigger path no longer exists in the repo;
   - a flaky or skipped test that a project `verify` skill still lists.
7. Show the numbers and the proposals as one numbered list. Ask the user which to apply. Apply only the approved ones.
8. Append an entry to `~/.claude/state/reflect-counts.md`: the date, the number of days, the scan numbers, the count for each correction class and cause, and the proposals that were applied. Write "not counted" for a number you did not measure.
9. Write the stamp so the hook stops the reminder:

   ```bash
   mkdir -p ~/.claude/state && touch ~/.claude/state/last-reflect
   ```
