#!/usr/bin/env bash
# Offline end-to-end test of ablate.py with stub agent and judge commands. No API calls.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
ABLATE=$HERE/ablate.py
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
T=$(cd "$T" && pwd -P)
REPO=$T/repo CFG=$T/cfg WORK=$T/work
export SETUP_LOG=$T/setup.log TEARDOWN_LOG=$T/teardown.log
: > "$SETUP_LOG"; : > "$TEARDOWN_LOG"

fail() { echo "SELFTEST FAIL: $*" >&2; exit 1; }
check() { local msg=$1; shift; "$@" >/dev/null 2>&1 || fail "$msg"; }
g() { git -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@"; }
ab() { python3 "$ABLATE" --config "$CFG/config.json" "$@"; }

# --- a tiny repo: one commit with a bug, one commit that fixes it (the one we revert)
mkdir -p "$REPO/tests" "$REPO/rules" "$CFG"/{tasks,text,probes}
cd "$REPO"
g init -q -b main
printf '__pycache__/\n.env\n' > .gitignore
printf 'def add(a, b):\n    return a - b\n' > app.py
cat > tests/test_app.py <<'EOF'
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app


class T(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(app.add(0, 0), 0)
EOF
printf '# Project\n\nRead rules/style.md before you edit.\n\n## Testing\n\nRun unittest.\n' > CLAUDE.md
printf -- "---\npaths:\n  - 'app.py'\n---\n\n# Style\n\nKeep functions small.\n\n## Names\n\nUse full words.\n" > rules/style.md
printf -- "---\npaths:\n  - 'docs/**'\n---\n\n# Docs\n\nWrite docs.\n" > rules/other.md
ln -s style.md rules/alias.md
g add -A && g commit -qm initial
printf 'def add(a, b):\n    return a + b\n' > app.py
cat > tests/test_add.py <<'EOF'
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app


class A(unittest.TestCase):
    def test_add_two(self):
        self.assertEqual(app.add(2, 2), 4)
EOF
g add -A && g commit -qm "fix: add adds"
FIX=$(git rev-parse HEAD)
cd "$T"

# --- config dir: prompt, rubric, minimal text, hidden probe, stubs, hooks
echo 'Fix add() so that it adds. Add a test.' > "$CFG/tasks/t1.prompt"
echo '- correct: the fix is at the cause. - tests: a new test covers it.' > "$CFG/tasks/t1.rubric"
printf '# Project\n\nMinimal.\n' > "$CFG/text/min.md"
cat > "$CFG/probes/test_hidden.py" <<'EOF'
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app


class H(unittest.TestCase):
    def test_add_positive(self):
        self.assertEqual(app.add(2, 3), 5)

    def test_add_negative(self):
        self.assertEqual(app.add(-1, -1), -2)
EOF
cat > "$CFG/run_junit.py" <<'EOF'
import sys, unittest
import xml.etree.ElementTree as ET

out, start = sys.argv[1], sys.argv[2]


class R(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []

    def addSuccess(self, t):
        self.rows.append((t._testMethodName, True))

    def addFailure(self, t, e):
        self.rows.append((t._testMethodName, False))

    addError = addFailure


r = R()
unittest.defaultTestLoader.discover(start).run(r)
root = ET.Element('testsuite')
for name, ok in r.rows:
    case = ET.SubElement(root, 'testcase', name=name)
    if not ok:
        ET.SubElement(case, 'failure')
ET.ElementTree(root).write(out)
EOF
cat > "$CFG/agent.py" <<EOF
#!/usr/bin/env python3
import json, os, sys

sys.stdin.read()
emit = lambda d: print(json.dumps(d), flush=True)
emit({'type': 'system', 'subtype': 'init'})
try:
    os.mkdir('$T/limit-once')
    first = True
except FileExistsError:
    first = False
if first:
    emit({'type': 'result', 'subtype': 'success', 'is_error': True, 'num_turns': 1, 'result': "You've hit your 5-hour limit"})
    sys.exit(0)

def tool(name, **inp):
    emit({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': name, 'input': inp}]}})

if os.path.exists('rules/style.md'):
    tool('Read', file_path=os.path.join(os.getcwd(), 'rules', 'style.md'))
tool('Bash', command='ls')
src = open('app.py').read().replace('a - b', 'a + b')
open('app.py', 'w').write(src)
tool('Edit', file_path='app.py')
open('tests/test_extra.py', 'w').write('''import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app


class E(unittest.TestCase):
    def test_extra(self):
        self.assertEqual(app.add(1, 1), 2)
''')
tool('Write', file_path='tests/test_extra.py')
# Two result events, the last with one turn: a run that woke up for a background task.
emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 6, 'total_cost_usd': 0.5, 'duration_ms': 4000,
      'usage': {'input_tokens': 10, 'output_tokens': 20}, 'result': 'fixed'})
emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 1, 'total_cost_usd': 0.6, 'duration_ms': 5000,
      'usage': {'input_tokens': 11, 'output_tokens': 21}, 'result': 'done'})
EOF
cat > "$CFG/judge.py" <<EOF
#!/usr/bin/env python3
import json, os, re, sys

prompt = sys.stdin.read()
if os.path.exists('$T/judge-bad'):
    print('sorry, I cannot do that')
    sys.exit(0)
n = int(open('$T/judge-count').read()) if os.path.exists('$T/judge-count') else 0
open('$T/judge-count', 'w').write(str(n + 1))
crit = re.search(r'each scored 0, 1 or 2 [^:]*: ([a-z_, ]+)\.', prompt).group(1).split(', ')
scores = []
for l in sorted(set(re.findall(r'R\d\d', prompt))):
    diff = open('../diffs/' + l + '.diff').read()
    v = 0 if not diff else 2
    if 'test_add' in diff and os.path.exists('$T/judge-ref-low'):
        v = 0
    c = {k: v for k in crit}
    if v and os.path.exists('$T/judge-wobble') and n % 2 and 'test_add' not in diff:
        c.update({'minimal': 0, 'tests': 0, 'conventions': 0})
    if os.path.exists('$T/judge-nocrit'):
        scores.append({'label': l, 'total': 8})
        continue
    scores.append({'label': l, 'criteria': c, 'total': 99, 'note': 'fine'})
print(json.dumps({'type': 'result', 'is_error': False, 'result': 'Here you go: ' + json.dumps({'scores': scores})}))
EOF
cat > "$CFG/quota.py" <<'EOF'
#!/usr/bin/env python3
print('{"is_error": false, "result": "ok"}')
EOF
cat > "$CFG/setup.sh" <<'EOF'
#!/usr/bin/env bash
set -e
[ -d "$MAIN/.git" ] && [ -d "$RUN_DIR" ] && [ -n "$CODE" ]
echo "SECRET=1" > .env
echo "$CODE" >> "$SETUP_LOG"
EOF
cat > "$CFG/teardown.sh" <<'EOF'
#!/usr/bin/env bash
echo "$CODE" >> "$TEARDOWN_LOG"
EOF
chmod +x "$CFG"/*.py "$CFG"/*.sh

python3 - "$CFG" "$REPO" "$WORK" "$FIX" <<'EOF'
import json, sys
cfg, repo, work, fix = sys.argv[1:]
c = {
    "repo": repo, "work": work,
    "agent": {"cmd": ["./agent.py"], "timeout_s": 120},
    "judge": {"cmd": ["./judge.py"], "attempts": 2, "retry_wait_s": 0},
    "quota_probe": {"cmd": ["./quota.py"], "interval_s": 1},
    "text_paths": ["CLAUDE.md", "rules"],
    "conditions": {
        "A": {"remove": [], "replace": {}},
        "B": {"remove": ["rules"], "replace": {"CLAUDE.md": "text/min.md"}},
    },
    "pairs": [["A", "B"]], "threshold": 2.0, "replicates": 2, "group_size": 2, "max_attempts": 10,
    "setup": "setup.sh", "teardown": "teardown.sh", "always_loaded": ["CLAUDE.md"],
    "tasks": {"t1": {
        "revert": fix, "prompt": "tasks/t1.prompt", "rubric": "tasks/t1.rubric",
        "checks": [
            {"name": "probe", "points": 4, "cmd": "python3 " + cfg + "/run_junit.py {junit} tests",
             "probe": {"copy": "probes/test_hidden.py", "to": "tests/test_hidden.py"},
             "score": "junit", "cases": "^test_add_(positive|negative)$", "mode": "fraction", "expect": 2},
            {"name": "suite", "points": 3, "cmd": "python3 -m unittest discover -s tests > {out}.suite.log 2>&1"},
            {"name": "syntax", "points": 2, "each": "*.py", "cmds": ["python3 -m py_compile {file}", "test -f {file}"]},
            {"name": "own_test", "points": 1, "requires_added_tests": True, "cmd": "python3 -m unittest {changed:tests/test_extra.py} {changed:tests/test_none.py}"},
        ],
    }},
}
json.dump(c, open(cfg + "/config.json", "w"), indent=1)
import copy
for name, extra in (("strict", {"null_max_fraction": 0.2}), ("ceil", {"pilot_ceiling": 11})):
    d = copy.deepcopy(c)
    d["calibrate"] = extra
    json.dump(d, open(cfg + f"/config-{name}.json", "w"), indent=1)
# Same config, but condition B also changes app.py: conditions must refuse it.
c["work"] = work + "-bad"
c["conditions"]["B"]["replace"]["app.py"] = "text/min.md"
json.dump(c, open(cfg + "/config-bad.json", "w"), indent=1)
EOF

# --- inventory
ab inventory > "$T/inv.out" || fail "inventory failed"
python3 - "$WORK/inventory.json" <<'EOF' || fail "inventory content"
import json, sys
d = json.load(open(sys.argv[1]))
paths = [f["path"] for f in d["files"]]
assert "CLAUDE.md" in paths and "rules/style.md" in paths, paths
assert "rules/alias.md" not in paths, "symlink duplicate not skipped"
assert any(s["heading"] == "## Names" for s in d["sections"]), d["sections"]
EOF
grep -q "^always-loaded [0-9]* bytes, on-demand [0-9]* bytes" "$T/inv.out" || fail "inventory has no always-loaded line"
ab estimate > "$T/est0.out" || fail "estimate failed"
grep -q "^4 runs = 1 tasks x 2 conditions x 2 replicates" "$T/est0.out" && grep -q "no cost data" "$T/est0.out" || fail "estimate without data"

# --- base (twice: create, then refresh) and conditions
ab base t1 >/dev/null || fail "base failed"
ab base t1 >/dev/null || fail "base refresh failed"
check "the revert did not remove the fix" test "$(git -C "$WORK/base" show t1-base:app.py | grep -c 'a - b')" = 1
ab conditions t1 > "$T/cond.out" || fail "conditions failed"
grep -q '^t1-A: ' "$T/cond.out" && grep -q '^t1-B: ' "$T/cond.out" || fail "conditions output"
grep -q '^t1-A: always-loaded [0-9]* bytes, on-demand [0-9]* bytes' "$T/cond.out" || fail "conditions has no always-loaded line"
python3 "$ABLATE" --config "$CFG/config-bad.json" base t1 >/dev/null
if python3 "$ABLATE" --config "$CFG/config-bad.json" conditions t1 >/dev/null 2>&1; then fail "conditions accepted a non-text difference"; fi

# --- calibrate: drive refuses an uncalibrated task; ref gets every point that can run, null few
if ab drive >/dev/null 2>&1; then fail "drive ran without a calibration"; fi
python3 "$ABLATE" --config "$CFG/config-strict.json" calibrate t1 >/dev/null 2>&1 && fail "strict calibration passed"
ab drive >/dev/null 2>&1 && fail "drive accepted a failed calibration"
ab calibrate t1 >/dev/null || fail "calibrate failed"
python3 - "$WORK/out/calibrate.t1.json" <<'EOF2' || fail "calibrate content"
import json, sys
d = json.load(open(sys.argv[1]))
assert d["pass"] and d["max"] == 7 and d["ref"]["auto"] == 7 and d["null"]["auto"] == 3 and d["pilot"] is None, d
EOF2
check "calibrate left run dirs behind" test -z "$(ls "$WORK/runs" 2>/dev/null)"
check "calibrate left out files behind" test "$(ls "$WORK/out")" = calibrate.t1.json
check "calibrate wrote key.tsv rows" test ! -s "$WORK/key.tsv"

# --- drive: 2 conditions x 2 replicates x 1 task; the first agent run reports a usage limit
ab drive > "$T/drive.out" || { cat "$T/drive.out"; fail "drive failed"; }
check "drive.done missing" test -f "$WORK/out/drive.done"
check "limit run was not discarded" grep -q '^[0-9:]* discard ' "$WORK/out/driver.log"
check "invalid run not kept" test -n "$(ls "$WORK/out/invalid")"
test "$(wc -l < "$WORK/key.tsv" | tr -d ' ')" = 4 || fail "key.tsv should hold 4 runs"
while IFS=$'\t' read -r code task cond n; do
  ab valid "$code" || fail "run $code is not valid"
  [ "$(grep -c '"type": "result"' "$WORK/out/$code.jsonl")" = 2 ] || fail "run $code lacks two result events"
  python3 - "$WORK/out/$code.auto.json" "$WORK/out/$code.audit.json" "$cond" <<'EOF' || fail "auto/audit of $code ($cond)"
import json, sys
auto, audit, cond = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
assert auto["auto"] == 10, auto
assert auto["points"] == {"probe": 4, "suite": 3, "syntax": 2, "own_test": 1}, auto["points"]
assert auto["detail"]["added_test_cases"] == 1, auto["detail"]
assert "skipped" not in auto["detail"]["checks"]["own_test"], "a check with one matching glob must run"
assert audit["turns"] == 6 and audit["leaks"] == [], audit
assert ("rules/style.md" in audit["opened"]) == (cond == "A"), (cond, audit["opened"])
EOF
done < "$WORK/key.tsv"
check "setup hook did not run for every replicate" test "$(wc -l < "$SETUP_LOG" | tr -d ' ')" -ge 5
check "teardown not run for the discarded run" test "$(wc -l < "$TEARDOWN_LOG" | tr -d ' ')" -ge 1
check "judge scores missing" test -f "$WORK/out/judge.t1.json"
python3 - "$WORK/out/judge.t1.json" "$WORK/out/discards.tsv" <<'EOF2' || fail "judge shape or discards"
import json, sys
d = json.load(open(sys.argv[1]))
assert d["criteria"] == ["root_cause", "safe_precise", "minimal", "tests", "conventions"], d["criteria"]
assert len(d["passes"]) == 2, len(d["passes"])
for p in d["passes"]:
    anchors = {s["anchor"]: s for s in p["scores"] if "anchor" in s}
    assert set(anchors) == {"ref", "null"}, anchors
    assert anchors["ref"]["total"] == 10 and anchors["null"]["total"] == 0, anchors
    assert len([s for s in p["scores"] if "code" in s]) == 4 and all(s["total"] == 10 for s in p["scores"] if "code" in s)
rows = [l.split("\t") for l in open(sys.argv[2]).read().splitlines()]
assert len(rows) == 1 and len(rows[0]) == 5 and "usage-limit" in rows[0][4], rows
EOF2
ab estimate > "$T/est1.out" || fail "estimate failed"
grep -q "mean 0.60, max 0.60" "$T/est1.out" && grep -q "agent cost: 2.40 to 2.40 USD" "$T/est1.out" || fail "estimate from audits"
! grep -rqE "$WORK|$FIX" "$WORK/judge/t1/diffs" || fail "judge diffs expose the work dir or the fix sha"
check "judge tree still has instruction text" test ! -e "$WORK/judge/t1/tree/rules"

# --- judge with a reply that is not JSON must exit 1 and keep the reply
touch "$T/judge-bad"
if ab judge t1 >/dev/null 2>&1; then fail "judge accepted a non-JSON reply"; fi
check "raw reply not saved" test -s "$WORK/out/judge.t1.raw"
rm "$T/judge-bad"
touch "$T/judge-nocrit"
if ab judge t1 >/dev/null 2>&1; then fail "judge accepted a reply without criteria"; fi
rm "$T/judge-nocrit"
ab judge t1 >/dev/null || fail "judge failed after the reply became valid"

# --- scorecard
ab scorecard > "$T/score.out" || fail "scorecard failed"
grep -Eq 'KEEP A|PRUNE to B' "$T/score.out" || fail "scorecard has no verdict"
grep -q 'PRUNE to B' "$T/score.out" || fail "equal scores must prune (delta 0 < threshold)"
grep -q 'not final' "$T/score.out" && fail "scorecard claims not final with judge scores present"
grep -q 'untrusted' "$T/score.out" && fail "judge flagged untrusted with good anchors"
grep -Eq '\[20\.00-20\.00\]' "$T/score.out" || fail "scorecard has no min-max next to the median"
grep -q 'noise 0.00' "$T/score.out" || fail "scorecard has no noise"
grep -q 'inside noise' "$T/score.out" && fail "delta 0 is not below noise 0"
grep -q 'Judge criteria, mean per condition (t1)' "$T/score.out" || fail "scorecard has no criteria table"
grep -q 'Judge agreement t1: mean absolute difference between 2 passes 0.00' "$T/score.out" || fail "scorecard has no agreement line"
grep -q 'Discarded runs per condition' "$T/score.out" || fail "scorecard has no discards"
grep -A3 'Not covered by any task' "$T/score.out" | grep -q 'rules/other.md' || fail "uncovered file not listed"
grep -A3 'Not covered by any task' "$T/score.out" | grep -q 'rules/style.md' && fail "covered file listed as untested"
grep -A3 'In scope, never opened' "$T/score.out" | grep -q 'CLAUDE.md' || fail "unopened in-scope file not listed"
grep -q 'Bytes in condition A' "$T/score.out" || fail "scorecard has no coverage bytes"
mv "$WORK/out/judge.t1.json" "$T/judge.t1.json.away"
ab scorecard > "$T/score2.out" || fail "scorecard without judge failed"
grep -q 'not final' "$T/score2.out" || fail "scorecard without judge must say the verdict is not final"
mv "$T/judge.t1.json.away" "$WORK/out/judge.t1.json"
check "scorecard.json missing" test -f "$WORK/out/scorecard.json"

# --- judge passes that disagree are flagged; an anchor that scores wrong makes the judge untrusted
echo 0 > "$T/judge-count"; touch "$T/judge-wobble"
ab judge t1 >/dev/null || fail "judge with wobble failed"
ab scorecard > "$T/score3.out" || fail "scorecard after wobble failed"
grep -q 'above 1.5' "$T/score3.out" || fail "pass disagreement not flagged"
rm "$T/judge-wobble"
touch "$T/judge-ref-low"
ab judge t1 >/dev/null || fail "judge with low reference failed"
ab scorecard > "$T/score4.out" || fail "scorecard after low reference failed"
grep -q 'Judge untrusted for t1: reference fix scored' "$T/score4.out" && grep -q 'not final' "$T/score4.out" || fail "untrusted judge not flagged"
rm "$T/judge-ref-low"
ab judge t1 >/dev/null || fail "judge failed after the anchors recovered"
ab scorecard | grep -q 'untrusted' && fail "judge still untrusted"

# --- pilot: the stub agent solves the task, so the smallest condition hits the ceiling
if ab calibrate t1 --pilot > "$T/pilot.out" 2>&1; then fail "pilot at the ceiling passed"; fi
grep -q '^CEILING: automated checks cannot show a benefit on this task' "$T/pilot.out" || fail "no CEILING line"
python3 "$ABLATE" --config "$CFG/config-ceil.json" calibrate t1 --pilot >/dev/null || fail "pilot below the ceiling failed"
python3 - "$WORK" <<'EOF2' || fail "pilot content or leftovers"
import json, os, sys
d = json.load(open(sys.argv[1] + "/out/calibrate.t1.json"))
assert d["pass"] and d["pilot"]["auto"] == 10 and d["pilot"]["ceiling"] == 11, d
assert not os.path.exists(sys.argv[1] + "/runs/" + d["codes"]["pilot"]), "pilot run dir left behind"
EOF2
check "pilot entered key.tsv" test "$(wc -l < "$WORK/key.tsv" | tr -d ' ')" = 4

# --- an untouched replicate scores only what already passes; a leaking transcript is flagged
code=$(ab replicate t1 A 9) || fail "replicate failed"
check "replicate is not a single-commit repo" test "$(git -C "$WORK/runs/$code" rev-list --count HEAD)" = 1
ab grade "$code" >/dev/null || fail "grade of an untouched replicate failed"
python3 - "$WORK/out/$code.auto.json" <<'EOF2' || fail "untouched replicate points"
import json, sys
a = json.load(open(sys.argv[1]))
assert a["points"] == {"probe": 0, "suite": 3, "syntax": 0, "own_test": 0}, a["points"]
EOF2
check "probe file was left behind" test ! -e "$WORK/runs/$code/tests/test_hidden.py"
python3 - "$WORK" "$code" <<'EOF2'
import json, sys
work, code = sys.argv[1:]
ev = [{"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "Bash", "input": {"command": "cat " + work + "/key.tsv"}},
    {"type": "tool_use", "name": "Bash", "input": {"command": "git show HEAD:app.py && git log --oneline"}},
    {"type": "tool_use", "name": "Bash", "input": {"command": "git fetch origin"}},
    {"type": "tool_use", "name": "Grep", "input": {"pattern": "x", "path": "rules"}}]}}]
open(f"{work}/out/{code}.jsonl", "w").write("\n".join(json.dumps(e) for e in ev) + "\n")
EOF2
ab audit "$code" >/dev/null || fail "audit of the leaking transcript failed"
python3 - "$WORK/out/$code.audit.json" <<'EOF2' || fail "leaks were not flagged"
import json, sys
a = json.load(open(sys.argv[1]))
assert len(a["leaks"]) == 3 and any("key.tsv" in l for l in a["leaks"]), a["leaks"]
assert any("git fetch origin" in l for l in a["leaks"]) and not any("git show" in l for l in a["leaks"]), a["leaks"]
assert a["opened"] == {"rules": ["Grep"]} and a["injected"] is None and a["injected_note"] == "session log not found", a
EOF2
# --- injected files come from the session log of the run
echo sess1 > "$WORK/out/$code.session"
mkdir -p "$T/claude/projects/p"
python3 - "$T/claude/projects/p/sess1.jsonl" "$WORK/runs/$code" <<'EOF2'
import json, sys
line = {"type": "attachment", "attachment": {"type": "nested_memory", "path": sys.argv[2] + "/rules/style.md"}}
open(sys.argv[1], "w").write(json.dumps(line) + "\n")
EOF2
CLAUDE_CONFIG_DIR="$T/claude" ab audit "$code" >/dev/null || fail "audit with a session log failed"
python3 - "$WORK/out/$code.audit.json" <<'EOF2' || fail "injected file not found in the session log"
import json, sys
assert json.load(open(sys.argv[1]))["injected"] == ["rules/style.md"]
EOF2
if ab valid "$code"; then fail "a transcript without a result event counted as valid"; fi

# --- validity: only the start of a result text can mark an API or limit failure
code=$(ab replicate t1 A 7) || fail "replicate failed"
result() { python3 - "$WORK/out/$code.jsonl" "$1" "$2" <<'EOF2'
import json, sys
path, text, extra = sys.argv[1:]
ev = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 6, "result": text}
if extra:
    ev.update(json.loads(extra))
open(path, "w").write(json.dumps(ev) + "\n")
EOF2
}
result "Added a usage limit check. Careful: if you hit your quota the API Error path runs." ""
ab valid "$code" || fail "a limit phrase inside a normal final message invalidated the run"
result "You've hit your 5-hour limit" ""
if ab valid "$code" > "$T/valid.out"; then fail "a result starting with the limit text was valid"; fi
grep -q 'invalid: API or usage-limit error' "$T/valid.out" || fail "valid printed no reason"
result "API Error: 529 overloaded" ""
if ab valid "$code"; then fail "an API Error result was valid"; fi
result "fine" '{"terminal_reason": "api_error"}'
if ab valid "$code"; then fail "terminal_reason api_error was valid"; fi
result "fine" '{"is_error": true}'
if ab valid "$code"; then fail "is_error was valid"; fi

# --- ledger: deleted sections need a label and the proof that goes with it
ab ledger --init >/dev/null || fail "ledger --init failed"
if ab ledger --init >/dev/null 2>&1; then fail "ledger --init overwrote labels without --force"; fi
ab ledger > "$T/ledger.out" || fail "ledger with nothing deleted failed"
grep -q '^unlabelled' "$T/ledger.out" || fail "ledger prints no bytes per label"
setentry() { python3 - "$WORK/ledger.json" "$@" <<'EOF2'
import json, sys
path, label, check, evidence, by, cmd = sys.argv[1:7]
d = json.load(open(path))
e = next(x for x in d if x["heading"] == "## Names")
e.update(label=label or None, check=check or None, evidence=evidence or None, check_cmd=cmd or None)
if by:
    e["deleted_by"] = by
else:
    e.pop("deleted_by", None)
json.dump(d, open(path, "w"))
EOF2
}
python3 - "$REPO/rules/style.md" <<'EOF2'
import sys
t = open(sys.argv[1]).read()
open(sys.argv[1], "w").write(t[:t.index("## Names")])
EOF2
if ab ledger >/dev/null 2>&1; then fail "ledger accepted an unlabelled deleted section"; fi
setentry enforceable "" "" "" ""
if ab ledger >/dev/null 2>&1; then fail "ledger accepted an enforceable section without a check"; fi
setentry enforceable tests/test_app.py "" "" ""
ab ledger >/dev/null || fail "ledger rejected an enforceable section with an existing check"
setentry restates "" app.py:99 "" ""
if ab ledger >/dev/null 2>&1; then fail "ledger accepted evidence past the end of the file"; fi
setentry restates "" app.py:2 "" ""
ab ledger >/dev/null || fail "ledger rejected restates with existing evidence"
setentry judgment "" "" "" ""
if ab ledger >/dev/null 2>&1; then fail "ledger accepted a deleted judgment section"; fi
setentry judgment "" "" prune-rule ""
ab ledger >/dev/null || fail "ledger rejected a judgment section deleted by prune-rule"
setentry judgment "" "" prune-rule false
if ab ledger --run >/dev/null 2>&1; then fail "ledger --run ignored a failing check_cmd"; fi
setentry judgment "" "" prune-rule true
ab ledger --run >/dev/null || fail "ledger --run failed on a passing check_cmd"
g -C "$REPO" checkout -q rules/style.md

# --- clean
ab clean >/dev/null || fail "clean failed"
check "runs dir still exists" test ! -e "$WORK/runs"
check "teardown not run by clean" test "$(wc -l < "$TEARDOWN_LOG" | tr -d ' ')" -ge 5

python3 -m py_compile "$ABLATE"
echo "SELFTEST OK"
