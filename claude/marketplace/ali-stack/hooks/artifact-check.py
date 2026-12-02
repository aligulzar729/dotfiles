#!/usr/bin/env python3
"""Blocks an Artifact publish whose HTML page throws an uncaught error when it loads."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHROMES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]
UNCAUGHT = re.compile(r'CONSOLE[^\]]*\] "(Uncaught [^"]*)", source: [^(]*\((\d+)\)')
# window.claude exists only inside claude.ai, so a local load cannot reach it.
RUNTIME_ONLY = re.compile(r"\bclaude\b")


def chrome():
    for name in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser"):
        if found := shutil.which(name):
            return found
    return next((path for path in CHROMES if Path(path).exists()), None)


def main():
    event = json.load(sys.stdin)
    tool = event.get("tool_input") or {}
    if tool.get("action", "publish") != "publish" or tool.get("asset"):
        return
    page = Path(tool.get("file_path") or "")
    if page.suffix.lower() != ".html" or not page.is_file():
        return
    binary = chrome()
    if not binary:
        return

    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run(
            [binary, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}", "--enable-logging=stderr",
             "--v=0", "--virtual-time-budget=3000", "--dump-dom", page.resolve().as_uri()],
            capture_output=True, text=True, timeout=25,
        )

    errors = [f"line {line}: {message}" for message, line in UNCAUGHT.findall(result.stderr) if not RUNTIME_ONLY.search(message)]
    if errors:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"{page.name} throws when it loads, so the published page would be broken. Fix these first:\n" + "\n".join(errors[:5]),
        }}))


try:
    main()
except Exception:
    sys.exit(0)
