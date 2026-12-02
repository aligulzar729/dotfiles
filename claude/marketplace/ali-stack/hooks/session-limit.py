#!/usr/bin/env python3
import json
import sys
from datetime import datetime, timezone

from transcript import entries, is_real_prompt

MAX_CONTEXT = 400_000
MAX_PROMPTS = 40
MAX_IDLE_SECONDS = 3600


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def main():
    event = json.load(sys.stdin)
    prompts, context, first, last, last_prompt = 0, 0, None, None, None
    for entry in entries(event.get("transcript_path")):
        stamp = entry.get("timestamp")
        if stamp and not entry.get("isSidechain"):
            first = first or stamp
            last = stamp
        if is_real_prompt(entry):
            prompts += 1
            if stamp and (datetime.now(timezone.utc) - parse_time(stamp)).total_seconds() > 60:
                # Skip the prompt this hook fires for, in case it is already in the transcript.
                last_prompt = stamp
        usage = (entry.get("message") or {}).get("usage") if entry.get("type") == "assistant" else None
        if usage and not entry.get("isSidechain"):
            context = usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)

    now = datetime.now(timezone.utc)
    reasons = []
    if context > MAX_CONTEXT:
        reasons.append(f"context is {context // 1000}k tokens (limit {MAX_CONTEXT // 1000}k)")
    if prompts >= MAX_PROMPTS:
        reasons.append(f"{prompts} user prompts (limit {MAX_PROMPTS})")
    if last and (now - parse_time(last)).total_seconds() > MAX_IDLE_SECONDS:
        reasons.append("the user was idle for more than 1 hour")
    if first and parse_time(first).astimezone().date() != now.astimezone().date():
        reasons.append("the session started on an earlier day")
    if not reasons:
        return

    today = now.astimezone().date()
    if last_prompt and parse_time(last_prompt).astimezone().date() != today:
        message = (
            "NEW DAY IN AN OLD SESSION: " + "; ".join(reasons) + ". "
            "Do not start on the prompt. Write a handoff with the `handoff` skill, quote the prompt in "
            "its next step, and tell the user to start a new session."
        )
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}))
        return

    message = (
        "SESSION LIMIT PASSED: " + "; ".join(reasons) + ". "
        "If this session is building from an approved plan or decision log, mention the limit in "
        "one line, keep the plan's status current and continue. Otherwise, answer the current "
        "prompt only if it is a small follow-up, or write a handoff with the `handoff` skill and "
        "tell the user to start a new session."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}))


try:
    main()
except Exception:
    sys.exit(0)
