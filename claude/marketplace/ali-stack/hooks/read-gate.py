#!/usr/bin/env python3
import json
import re
import sys

# `cat` straight onto a source file. Heredocs and redirects (`cat <<EOF`, `cat > x.py`) do not match.
CAT_SOURCE = re.compile(r"(?:^|[;&|(]|\s)cat\s+(?:-\S+\s+)*[^\s<>|;&]+\.(?:php|tsx?|jsx?|py|vue)\b")


def main():
    event = json.load(sys.stdin)
    command = (event.get("tool_input") or {}).get("command") or ""
    if CAT_SOURCE.search(command):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Do not cat a source file. Find the lines with `grep -n`, then read only them with Read (offset and limit) or `sed -n 'A,Bp'`, 150 lines at most.",
        }}))


try:
    main()
except Exception:
    sys.exit(0)
