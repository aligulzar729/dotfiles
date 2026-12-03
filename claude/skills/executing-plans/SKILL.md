---
name: executing-plans
description: Use when you have a written implementation plan to execute in a separate session with review checkpoints
---

# Executing Plans

## Overview

Load plan, review critically, execute all tasks, report when complete.

**Announce at start:** "I'm using the executing-plans skill to implement this plan."


## The Process

### Step 1: Load and Review Plan
1. Read plan file
2. Review critically - identify any questions or concerns about the plan
3. If concerns: Raise them with your human partner before starting
4. If no concerns: Create TodoWrite and proceed

### Step 2: Execute Tasks

For each task:
1. Mark as in_progress
2. Follow each step exactly (plan has bite-sized steps)
3. Run verifications as specified
4. Mark as completed

### Step 3: Complete Development

After all tasks complete and verified:
- Follow "Before you say a change is done" in the project CLAUDE.md
- Do not commit or push unless the user asks

## Decision log

When the plan comes from a `grill` decision log, the log is the source of truth:

- A choice that the log does not cover stops work on that part. Ask it as one question with a recommendation, add the answer to the log as a new decision, then continue. Never decide it silently, and never list it afterwards as "for you to confirm".
- A change to an approved decision goes into the log first, with the date and the reason, before the code changes.
- Put these two rules in every subagent brief, and ask each subagent to end its report with an `OPEN DECISIONS:` section (or `OPEN DECISIONS: none`). Ask the user each open decision before the next task starts.
- Before you say the work is done, run each decision's acceptance check and report one line per decision (`D3 pass: screenshot at 360px dark`). A check at another width, theme or role than the log names does not count.

## When to Stop and Ask for Help

**STOP executing immediately when:**
- Hit a blocker (missing dependency, test fails, instruction unclear)
- Plan has critical gaps preventing starting
- You don't understand an instruction
- Verification fails repeatedly

**Ask for clarification rather than guessing.**

## When to Revisit Earlier Steps

**Return to Review (Step 1) when:**
- Partner updates the plan based on your feedback
- Fundamental approach needs rethinking

**Don't force through blockers** - stop and ask.

## Remember
- Review plan critically first
- Follow plan steps exactly
- Don't skip verifications
- Reference skills when plan says to
- Stop when blocked, don't guess
- Never start implementation on main/master branch without explicit user consent

## Integration

**Required workflow skills:**
- **writing-plans** - Creates the plan this skill executes
- **backend-performance** - Load it before a task that writes a query, a scope, a migration, a cache call or a job, even when the plan does not name it
- Project CLAUDE.md "Before you say a change is done" - Complete development after all tasks
