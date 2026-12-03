#!/usr/bin/env python3
"""Denies the first backend edit of a session until the backend-performance skill is loaded.

It denies once per transcript. A second attempt passes even without the skill,
so an agent that has no Skill tool is never locked out of editing.
"""
import glob
import json
import os
import re
import sys

from transcript import entries

SKILL = "backend-performance"
MARKER = "[backend-gate]"
SKIPPED_PATH = re.compile(r"/(vendor|node_modules|tests?|resources/views|lang|config|stubs)/|\.blade\.php$")
MIGRATION_PATH = re.compile(r"/database/migrations/")
BACKEND_CODE = re.compile(
    r"::query\(|\bDB::|\bSchema::|\bCache::|\bRedis::"
    r"|->where[A-Z]?\w*\(|->orWhere\w*\(|->with(Count|Exists|Sum|Avg|Max|Min)?\(\s*\[?\s*['\"]"
    r"|->(paginate|cursorPaginate|simplePaginate|chunk|chunkById|lazy|lazyById|cursor|upsert|insert|increment|decrement)\("
    r"|->remember(Forever)?\(|->flexible\(|#\[Scope\]|function scope[A-Z]|implements ShouldQueue"
)


def written_text(tool):
    parts = [tool.get("content"), tool.get("new_string")]
    parts += [edit.get("new_string") for edit in tool.get("edits") or [] if isinstance(edit, dict)]
    return "\n".join(part for part in parts if isinstance(part, str))


def is_backend_edit(path, text):
    if not path.endswith(".php") or SKIPPED_PATH.search(path):
        return False
    return bool(MIGRATION_PATH.search(path) or BACKEND_CODE.search(text))


def transcripts(event):
    """The transcript of the agent that makes the edit. With no agent ID, every transcript of the session."""
    main = event.get("transcript_path") or ""
    subagents = os.path.join(main.removesuffix(".jsonl"), "subagents")
    agent = event.get("agent_id")
    own = os.path.join(subagents, f"agent-{agent}.jsonl")
    if agent and os.path.exists(own):
        return [own]
    return [main, *glob.glob(os.path.join(subagents, "*.jsonl"))]


def already_handled(path):
    """True when this transcript loaded the skill, or the gate already denied once in it."""
    for entry in entries(path):
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            if f"<command-name>/{SKILL}" in content:
                return True
            continue
        for part in content or []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == "Skill":
                if str((part.get("input") or {}).get("skill", "")).endswith(SKILL):
                    return True
            if part.get("type") == "tool_result" and MARKER in json.dumps(part.get("content")):
                return True
    return False


def main():
    event = json.load(sys.stdin)
    tool = event.get("tool_input") or {}
    if not is_backend_edit(tool.get("file_path") or "", written_text(tool)):
        return
    if any(already_handled(path) for path in transcripts(event)):
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": f"{MARKER} This edit writes backend code (a query, a scope, a migration, a cache call or a job). Load the `{SKILL}` skill with the Skill tool, apply its checks to this change, then make the edit again. This gate fires once per session.",
    }}))


try:
    main()
except Exception:
    sys.exit(0)
