#!/usr/bin/env python3
"""Run with `python3 -B test_hooks.py`. Exits non-zero when a hook decision is wrong."""
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent


def run(hook, event):
    return subprocess.run([sys.executable, "-B", str(HERE / hook)], input=json.dumps(event), capture_output=True, text=True).stdout


def transcript(*ages):
    now = datetime.now(timezone.utc)
    lines = [json.dumps({"type": "user", "timestamp": (now - age).isoformat(), "message": {"content": "prompt"}}) for age in ages]
    path = Path(tempfile.mkstemp(suffix=".jsonl")[1])
    path.write_text("\n".join(lines))
    return str(path)


failures = []
for command, denied in {
    "cat app/Foo.php": True,
    "cd x && cat -n src/a.tsx | head": True,
    "cat <<'EOF' > a.py": False,
    "cat > a.py": False,
    "cat README.md": False,
}.items():
    if ("deny" in run("read-gate.py", {"tool_input": {"command": command}})) != denied:
        failures.append(f"read-gate: {command}")

day, now = timedelta(days=1), timedelta(0)
if "NEW DAY" not in run("session-limit.py", {"transcript_path": transcript(day, now)}):
    failures.append("session-limit: first prompt of a new day")
if run("session-limit.py", {"transcript_path": transcript(timedelta(minutes=5), now)}):
    failures.append("session-limit: fresh session")

for model, description, denied in [
    ("fable", "Fix the button", True),
    ("fable", "judge the page", False),
    ("opus", "Fix the button", True),
    ("sonnet", "Fix the button", False),
]:
    event = {"tool_input": {"model": model, "description": description, "subagent_type": "worker"}, "transcript_path": transcript(now)}
    if ("deny" in run("agent-gate.py", event)) != denied:
        failures.append(f"agent-gate: {model} {description}")

def session(*messages):
    path = Path(tempfile.mkstemp(suffix=".jsonl")[1])
    path.write_text("\n".join(json.dumps(message) for message in messages))
    return str(path)


query = "return Post::query()->where('author_id', $id)->get();"
empty = session({"type": "user", "message": {"content": "prompt"}})
loaded = session({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "backend-performance"}}]}})
denied_once = session({"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": "[backend-gate] This edit writes backend code"}]}})
for label, file_path, text, transcript_path, denied in [
    ("query in a new session", "/app/app/Queries/PostQuery.php", query, empty, True),
    ("migration in a new session", "/app/database/migrations/2026_01_01_create_posts.php", "<?php", empty, True),
    ("skill already loaded", "/app/app/Queries/PostQuery.php", query, loaded, False),
    ("second attempt after a deny", "/app/app/Queries/PostQuery.php", query, denied_once, False),
    ("php file with no backend code", "/app/app/Support/Money.php", "return $a + $b;", empty, False),
    ("test file", "/app/tests/Feature/PostTest.php", query, empty, False),
    ("frontend file", "/app/resources/js/pages/feed.tsx", "items.where(x)", empty, False),
]:
    event = {"tool_input": {"file_path": file_path, "new_string": text}, "transcript_path": transcript_path}
    if ("deny" in run("backend-gate.py", event)) != denied:
        failures.append(f"backend-gate: {label}")

bad = Path(tempfile.mkstemp(suffix=".html")[1])
bad.write_text("<p>x</p><script>const a = ;</script>")
good = Path(tempfile.mkstemp(suffix=".html")[1])
good.write_text("<p>x</p><script>window.claude?.use?.('db'); document.body.dataset.ok = '1'</script>")
for page, denied in [(bad, True), (good, False)]:
    if ("deny" in run("artifact-check.py", {"tool_input": {"file_path": str(page)}})) != denied:
        failures.append(f"artifact-check: {page.name} denied={not denied}")

print("\n".join(failures) or "ok")
sys.exit(1 if failures else 0)
