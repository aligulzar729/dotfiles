#!/usr/bin/env python3
"""Ablation eval of agent-facing text (CLAUDE.md, rules, skills, docs).

Usage: ablate.py --config CONFIG.json <subcommand> [args]
Subcommands: inventory, ledger, estimate, base, conditions, calibrate, replicate, run,
valid, grade, audit, judge, drive, scorecard, clean. Stdlib only.
"""
import argparse
import concurrent.futures as cf
import fnmatch
import glob
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import signal
import statistics
import string
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET

# Identity and signing are passed on every git call so no machine config is needed.
GIT_ID = ['-c', 'user.name=ablate', '-c', 'user.email=ablate@example.invalid', '-c', 'commit.gpgsign=false']
DEFAULT_TEST_RX = r'^\+\s*(?:(?:it|test)\b|def test_|func Test)'

C = {}
CFG_DIR = REPO = WORK = OUT = RUNS = KEY = BASE = ''


def die(msg):
    print(f'ablate: {msg}', file=sys.stderr)
    raise SystemExit(1)


def load(path):
    global C, CFG_DIR, REPO, WORK, OUT, RUNS, KEY, BASE
    path = os.path.abspath(path)
    CFG_DIR = os.path.dirname(path)
    try:
        C = json.load(open(path))
    except (OSError, ValueError) as e:
        die(f'cannot read config {path}: {e}')
    REPO = rel(C['repo'])
    WORK = rel(C['work'])
    OUT, RUNS, BASE = (os.path.join(WORK, n) for n in ('out', 'runs', 'base'))
    KEY = os.path.join(WORK, 'key.tsv')
    C.setdefault('text_paths', [])
    C['text_paths'] = [p.rstrip('/') for p in C['text_paths']]


def rel(p):
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(CFG_DIR, p))


def conds():
    return list(C['conditions'])


def task_cfg(name):
    if name not in C['tasks']:
        die(f'unknown task {name}; config has {", ".join(C["tasks"])}')
    return C['tasks'][name]


def git(*args, cwd, check=True):
    r = subprocess.run(['git', *GIT_ID, *args], cwd=cwd, capture_output=True, text=True, errors='replace')
    if check and r.returncode:
        die(f'git {" ".join(args)} failed in {cwd}: {(r.stderr or r.stdout).strip()}')
    return r


def clean_env():
    env = {k: os.environ[k] for k in ('HOME', 'USER', 'PATH', 'SHELL') if k in os.environ}
    env['LANG'] = os.environ.get('LANG', 'en_US.UTF-8')
    env['TERM'] = 'dumb'
    return env


def resolve_cmd(cmd):
    cmd = list(cmd)
    if '/' in cmd[0] and not os.path.isabs(cmd[0]):
        cmd[0] = os.path.join(CFG_DIR, cmd[0])
    return cmd


def rows():
    if not os.path.exists(KEY):
        return []
    return [r for r in (l.split('\t') for l in open(KEY).read().splitlines()) if len(r) >= 4]


def known_rows():
    return [r for r in rows() if r[1] in C['tasks'] and r[2] in C['conditions']]


def key_of(code):
    for r in rows():
        if r[0] == code:
            return r[1], r[2], r[3]
    die(f'code {code} is not in {KEY}')


def run_dir(code):
    return os.path.join(RUNS, code)


def outp(code, suffix=''):
    return os.path.join(OUT, code + suffix)


def tail(text, n=1200):
    return text[-n:]


# ---------------------------------------------------------------- hooks

def run_hook(name, code, cwd):
    path = C.get(name)
    if not path:
        return 0, ''
    path = rel(path)
    argv = [path] if os.access(path, os.X_OK) else ['bash', path]
    env = {**os.environ, 'MAIN': REPO, 'RUN_DIR': run_dir(code), 'CODE': code}
    r = subprocess.run(argv, cwd=cwd if os.path.isdir(cwd) else WORK, env=env, capture_output=True, text=True, errors='replace')
    return r.returncode, r.stdout + r.stderr


# ---------------------------------------------------------------- inventory

def md_sections(path, data):
    lines = data.decode('utf-8', 'replace').splitlines(keepends=True)
    heads, fence = [], None
    for i, line in enumerate(lines):
        s = line.lstrip()
        if s.startswith(('```', '~~~')):
            fence = None if fence == s[:3] else (fence or s[:3])
            continue
        if fence is None and re.match(r'#{1,6}\s+\S', line):
            heads.append((i, line.strip()))
    out = []
    if heads and heads[0][0] > 0:
        heads.insert(0, (0, '(preamble)'))
    elif not heads and lines:
        heads = [(0, '(preamble)')]
    for k, (i, title) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        size = sum(len(l.encode()) for l in lines[i:end])
        if size:
            out.append({'file': path, 'heading': title, 'start': i + 1, 'bytes': size})
    return out


def load_split(sizes):
    """(always-loaded bytes, on-demand bytes) of a {path: bytes} map of text files."""
    always = [p.rstrip('/') for p in C.get('always_loaded', [])]
    hit = lambda f: any(f == p or f.startswith(p + '/') for p in always)
    return sum(v for f, v in sizes.items() if hit(f)), sum(v for f, v in sizes.items() if not hit(f))


def cmd_inventory(a):
    r = git('ls-files', '--cached', '--others', '--exclude-standard', '-z', '--', *C['text_paths'], cwd=REPO)
    paths = sorted(p for p in r.stdout.split('\0') if p)
    # Real files first so a symlink never hides the file it points at.
    paths.sort(key=lambda p: os.path.islink(os.path.join(REPO, p)))
    seen, files, secs = set(), [], []
    for p in paths:
        real = os.path.realpath(os.path.join(REPO, p))
        if not os.path.isfile(real) or real in seen:
            continue
        seen.add(real)
        data = open(real, 'rb').read()
        files.append({'path': p, 'bytes': len(data)})
        if p.endswith('.md'):
            secs += md_sections(p, data)
    files.sort(key=lambda f: -f['bytes'])
    os.makedirs(WORK, exist_ok=True)
    json.dump({'files': files, 'sections': secs}, open(os.path.join(WORK, 'inventory.json'), 'w'), indent=1)
    print(f'{len(files)} files, {sum(f["bytes"] for f in files)} bytes under {", ".join(C["text_paths"])}')
    if C.get('always_loaded'):
        always, demand = load_split({f['path']: f['bytes'] for f in files})
        print(f'always-loaded {always} bytes, on-demand {demand} bytes')
    for f in files[:a.top]:
        print(f'{f["bytes"]:>9}  {f["path"]}')
    print('largest sections:')
    for s in sorted(secs, key=lambda s: -s['bytes'])[:a.top]:
        print(f'{s["bytes"]:>9}  {s["file"]}:{s["start"]}  {s["heading"][:70]}')
    print(f'written {os.path.join(WORK, "inventory.json")}')
    return 0


# ---------------------------------------------------------------- ledger and estimate

def ledger_path():
    return os.path.join(WORK, 'ledger.json')


def ref_exists(ref):
    """True when `path` or `path:line` names a file in the repo, and a line that the file has."""
    path, _, line = (ref or '').partition(':')
    full = os.path.join(REPO, path)
    if not path or not os.path.exists(full):
        return False
    if line.isdigit() and os.path.isfile(full):
        return 1 <= int(line) <= sum(1 for _ in open(full, errors='replace'))
    return True


def cmd_ledger(a):
    if a.init:
        inv = load_json(os.path.join(WORK, 'inventory.json'), None)
        if inv is None:
            die('run `inventory` first')
        if os.path.exists(ledger_path()) and not a.force:
            die(f'{ledger_path()} exists; --force overwrites the labels in it')
        entries = [{'file': s['file'], 'heading': s['heading'], 'bytes': s['bytes'], 'label': None, 'check': None,
                    'check_cmd': None, 'evidence': None} for s in inv['sections']]
        json.dump(entries, open(ledger_path(), 'w'), indent=1)
        print(f'{len(entries)} sections written to {ledger_path()}')
        return 0
    entries = load_json(ledger_path(), None)
    if entries is None:
        die('run `ledger --init` first')
    now = {}

    def present(e):
        if e['file'] not in now:
            full = os.path.join(REPO, e['file'])
            now[e['file']] = {x['heading'] for x in md_sections(e['file'], open(full, 'rb').read())} if os.path.isfile(full) else set()
        return e['heading'] in now[e['file']]
    totals, bad = {}, []
    for e in entries:
        gone = not present(e)
        t = totals.setdefault(e['label'] or 'unlabelled', [0, 0, 0])
        t[0] += 1
        t[1] += e['bytes']
        t[2] += 0 if gone else e['bytes']
        where = f'{e["file"]} {e["heading"]}'
        if gone:
            if e['label'] is None:
                bad.append(f'{where}: deleted but never labelled')
            elif e['label'] == 'enforceable' and not ref_exists(e.get('check')):
                bad.append(f'{where}: enforceable, deleted, and `check` is not an existing path')
            elif e['label'] == 'restates' and not ref_exists(e.get('evidence')):
                bad.append(f'{where}: restates, deleted, and `evidence` is not an existing path or path:line')
            elif e['label'] == 'judgment' and e.get('deleted_by') != 'prune-rule':
                bad.append(f'{where}: judgment section deleted without deleted_by "prune-rule"')
        if a.run and e.get('check_cmd'):
            rc, o = sh(e['check_cmd'], REPO, C.get('check_timeout_s', 2400))
            if rc:
                bad.append(f'{where}: check_cmd failed ({rc}): {tail(o, 300).strip()}')
    print(f'{"label":<12} {"sections":>8} {"bytes":>9} {"bytes left":>10}')
    for label, (n, b, left) in sorted(totals.items()):
        print(f'{label:<12} {n:>8} {b:>9} {left:>10}')
    for v in bad:
        print(f'VIOLATION: {v}', file=sys.stderr)
    return 1 if bad else 0


def cmd_estimate(a):
    runs = len(C['tasks']) * len(C['conditions']) * C.get('replicates', 3)
    print(f'{runs} runs = {len(C["tasks"])} tasks x {len(C["conditions"])} conditions x {C.get("replicates", 3)} replicates')
    costs = []
    if os.path.isdir(OUT):
        for n in os.listdir(OUT):
            if n.endswith('.audit.json'):
                v = load_json(os.path.join(OUT, n), {}).get('cost_usd')
                if v:
                    costs.append(v)
    per = C.get('estimate', {}).get('cost_per_run_usd')
    if costs:
        mean, top = statistics.mean(costs), max(costs)
        print(f'cost per run from {len(costs)} audited runs: mean {mean:.2f}, max {top:.2f} USD')
        print(f'agent cost: {runs * mean:.2f} to {runs * top:.2f} USD (judge passes and discarded runs come on top)')
    elif per:
        print(f'agent cost: {runs} x {per} = {runs * per:.2f} USD from estimate.cost_per_run_usd (judge passes and discarded runs come on top)')
    else:
        print('no cost data: run `calibrate <task> --pilot` and `audit` it, or set estimate.cost_per_run_usd')
    return 0


# ---------------------------------------------------------------- base and conditions

def branch_exists(name):
    return git('rev-parse', '-q', '--verify', f'refs/heads/{name}', cwd=BASE, check=False).returncode == 0 if os.path.isdir(BASE) else False


def revert_in_progress():
    return git('rev-parse', '-q', '--verify', 'REVERT_HEAD', cwd=BASE, check=False).returncode == 0


def cmd_base(a):
    t = task_cfg(a.task)
    os.makedirs(WORK, exist_ok=True)
    if not os.path.isdir(os.path.join(BASE, '.git')):
        r = subprocess.run(['git', 'clone', '-q', '--no-hardlinks', REPO, BASE], capture_output=True, text=True)
        if r.returncode:
            die(f'clone failed: {r.stderr.strip()}')
    elif revert_in_progress():
        die(f'{BASE} has an unfinished revert. Finish it (git revert --continue) or abort it (git revert --abort) first.')
    ref = t.get('base') or 'HEAD'
    sha = git('rev-parse', '--verify', f'{ref}^{{commit}}', cwd=REPO).stdout.strip()
    want = [sha] + ([git('rev-parse', '--verify', f'{t["revert"]}^{{commit}}', cwd=REPO).stdout.strip()] if t.get('revert') else [])
    # Fetch by sha so a commit that is on no branch of the repo still arrives.
    git('fetch', '-q', '--upload-pack=git -c uploadpack.allowAnySHA1InWant=true upload-pack', REPO, *want, cwd=BASE)
    branch = f'{a.task}-base'
    git('checkout', '-q', '-f', '-B', branch, sha, cwd=BASE)
    git('clean', '-fdq', cwd=BASE)
    if t.get('revert'):
        r = git('revert', '--no-edit', want[1], cwd=BASE, check=False)
        if r.returncode:
            die(f'reverting {t["revert"]} conflicts. Resolve it by hand on branch {branch} in {BASE}: '
                f'edit the files, git add them, git revert --continue. Do not run `base` for {a.task} again, it recreates the branch. '
                f'Then run `conditions {a.task}`.\n{r.stdout.strip()}')
    print(f'{branch} at {git("rev-parse", "--short", "HEAD", cwd=BASE).stdout.strip()} (uncommitted work in {REPO} is not included)')
    return 0


def under_text(path):
    return any(path == p or path.startswith(p + '/') for p in C['text_paths'])


def excludes():
    return [f':(exclude){p}' for p in C['text_paths']]


def cmd_conditions(a):
    task_cfg(a.task)
    if not branch_exists(f'{a.task}-base'):
        die(f'branch {a.task}-base is missing, run `base {a.task}` first')
    if revert_in_progress() or git('status', '--porcelain', cwd=BASE).stdout.strip():
        die(f'{BASE} has an unfinished revert or uncommitted changes, finish it first')
    for c, spec in C['conditions'].items():
        br = f'{a.task}-{c}'
        git('checkout', '-q', '-f', '-B', br, f'{a.task}-base', cwd=BASE)
        git('clean', '-fdq', cwd=BASE)
        if spec.get('remove'):
            git('rm', '-rq', '--ignore-unmatch', '--', *spec['remove'], cwd=BASE)
        for dest, src in (spec.get('replace') or {}).items():
            d = os.path.join(BASE, dest)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if not os.path.isfile(rel(src)):
                die(f'replace source {rel(src)} for condition {c} is not a file')
            shutil.copyfile(rel(src), d)
        git('add', '-A', cwd=BASE)
        if git('diff', '--cached', '--quiet', cwd=BASE, check=False).returncode:
            git('commit', '-q', '-m', f'condition {c}', cwd=BASE)
    git('checkout', '-q', '-f', f'{a.task}-base', cwd=BASE)
    names = conds()
    for c in names:
        br = f'{a.task}-{c}'
        count = len(git('ls-tree', '-r', '--name-only', br, cwd=BASE).stdout.split('\n')) - 1
        sizes = {}
        for line in git('ls-tree', '-r', '-l', br, '--', *C['text_paths'], cwd=BASE).stdout.splitlines():
            meta, _, name = line.partition('\t')
            if not meta.startswith('120000'):
                sizes[name] = int(meta.split()[-1])
        print(f'{br}: {count} files, text bytes {sum(sizes.values())}')
        if C.get('always_loaded'):
            always, demand = load_split(sizes)
            print(f'{br}: always-loaded {always} bytes, on-demand {demand} bytes')
    bad = False
    for c in names[1:]:
        diff = git('diff', '--name-only', f'{a.task}-{names[0]}', f'{a.task}-{c}', '--', '.', *excludes(), cwd=BASE).stdout.split()
        if diff:
            bad = True
            print(f'FAIL: {names[0]} and {c} differ outside text_paths: {", ".join(diff[:10])}', file=sys.stderr)
    if bad:
        return 1
    print('conditions differ only in text_paths')
    return 0


# ---------------------------------------------------------------- replicate and run

def new_code():
    used = {r[0] for r in rows()}
    if os.path.isdir(os.path.join(OUT, 'invalid')):
        used |= {n.split('.')[0] for n in os.listdir(os.path.join(OUT, 'invalid'))}
    while True:
        code = ''.join(random.choices(string.ascii_lowercase, k=6))
        if code not in used and not os.path.exists(run_dir(code)):
            return code


def build_run(task, treeish, patch=None):
    """Extracts a branch into a fresh single-commit run dir, runs the setup hook and returns the code. Never touches key.tsv."""
    code = new_code()
    d = run_dir(code)
    os.makedirs(d)
    os.makedirs(OUT, exist_ok=True)
    # A single commit with no history: the reference fix must not be reachable by git log.
    arch = subprocess.Popen(['git', 'archive', treeish], cwd=BASE, stdout=subprocess.PIPE)
    untar = subprocess.run(['tar', '-x', '-C', d], stdin=arch.stdout, capture_output=True)
    arch.stdout.close()
    if arch.wait() or untar.returncode:
        shutil.rmtree(d, ignore_errors=True)
        die(f'git archive {treeish} failed')
    if patch:
        r = subprocess.run(['git', 'apply', '--whitespace=nowarn', '-'], cwd=d, input=patch, text=True, capture_output=True)
        if r.returncode:
            shutil.rmtree(d, ignore_errors=True)
            die(f'applying the reference fix to {treeish} failed: {r.stderr.strip()}')
    rc, o = run_hook('setup', code, d)
    if rc:
        run_hook('teardown', code, d)
        shutil.rmtree(d, ignore_errors=True)
        die(f'setup hook failed ({rc}):\n{tail(o, 2000)}')
    git('init', '-q', '-b', 'work', cwd=d)
    git('add', '-A', cwd=d)
    git('commit', '-q', '-m', 'initial', cwd=d)
    return code


def make_replicate(task, cond, n):
    task_cfg(task)
    if cond not in C['conditions']:
        die(f'unknown condition {cond}')
    br = f'{task}-{cond}'
    if not branch_exists(br):
        die(f'branch {br} is missing, run `conditions {task}` first')
    code = build_run(task, br)
    with open(KEY, 'a') as f:
        f.write(f'{code}\t{task}\t{cond}\t{n}\n')
    return code


def cmd_replicate(a):
    print(make_replicate(a.task, a.cond, a.n))
    return 0


def run_agent(code, task=None):
    task = task or key_of(code)[0]
    d = run_dir(code)
    if not os.path.isdir(d):
        die(f'{d} does not exist')
    os.makedirs(OUT, exist_ok=True)
    cmd = resolve_cmd(C['agent']['cmd'])
    if os.path.basename(cmd[0]) == 'claude':
        sid = str(uuid.uuid4())
        cmd += ['--session-id', sid]
        open(outp(code, '.session'), 'w').write(sid + '\n')
    for s in ('.timeout', '.end'):
        if os.path.exists(outp(code, s)):
            os.remove(outp(code, s))
    open(outp(code, '.start'), 'w').write(f'{int(time.time())}\n')
    rc = None
    with open(rel(C['tasks'][task]['prompt']), 'rb') as fin, open(outp(code, '.jsonl'), 'wb') as fo, open(outp(code, '.err'), 'wb') as fe:
        try:
            p = subprocess.Popen(cmd, stdin=fin, stdout=fo, stderr=fe, cwd=d, env=clean_env(), start_new_session=True)
        except OSError as e:
            die(f'cannot start agent {cmd[0]}: {e}')
        try:
            rc = p.wait(timeout=C['agent'].get('timeout_s', 3600))
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            open(outp(code, '.timeout'), 'w').write('timeout\n')
            rc = 'timeout'
    open(outp(code, '.end'), 'w').write(f'{int(time.time())}\n')
    return rc


def cmd_run(a):
    print(f'{a.code} rc={run_agent(a.code)}')
    return 0


def result_events(code):
    out = []
    try:
        for line in open(outp(code, '.jsonl'), errors='replace'):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get('type') == 'result':
                out.append(d)
    except OSError:
        pass
    return out


def failure_text(r):
    """True for a result event that reports an API or usage-limit failure.

    Only the start of the text counts: a normal final message may quote a limit phrase.
    """
    text = str(r.get('result') or '').strip().lower()
    return bool(r.get('is_error') or r.get('terminal_reason') == 'api_error' or text.startswith(("you've hit your", 'api error')))


def invalid_reason(code):
    """None when the run counts, else why not. A run counts only when it ended on its own, without an API or usage-limit error."""
    if not os.path.exists(outp(code, '.jsonl')):
        return 'no transcript'
    if os.path.exists(outp(code, '.timeout')):
        return 'timeout'
    results = result_events(code)
    if not results:
        return 'no result event'
    for r in results:
        if failure_text(r):
            return 'API or usage-limit error: ' + re.sub(r'\s+', ' ', str(r.get('result') or ''))[:120]
    # A run that used background tasks emits one result event per wake-up, so the
    # last event alone can show 1 or 2 turns for a run that worked for 60.
    turns = max(r.get('num_turns') or 0 for r in results)
    if turns < C.get('min_turns', 5):
        return f'{turns} turns, fewer than min_turns {C.get("min_turns", 5)}'
    return None


def is_valid(code):
    return invalid_reason(code) is None


def cmd_valid(a):
    reason = invalid_reason(a.code)
    if reason:
        print(f'invalid: {reason}')
    return 1 if reason else 0


# ---------------------------------------------------------------- grade

def sh(cmd, cwd, timeout):
    try:
        r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, errors='replace', timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return 124, 'timeout'


def junit_cases(path):
    cases = []
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return cases
    for case in root.iter('testcase'):
        cases.append((case.get('name') or '', not any(ch.tag in ('failure', 'error', 'skipped') for ch in case)))
    return cases


def junit_file(code, name):
    return outp(code, '.' + re.sub(r'\W+', '_', name) + '.xml')


def fill(cmd, code, name, changed, file=None):
    def changed_glob(m):
        return ' '.join(shlex.quote(f) for f in changed if fnmatch.fnmatch(f, m.group(1)))
    cmd = re.sub(r'\{changed:([^}]+)\}', changed_glob, cmd)
    cmd = cmd.replace('{out}', shlex.quote(outp(code))).replace('{junit}', shlex.quote(junit_file(code, name)))
    return cmd.replace('{file}', shlex.quote(file) if file else '')


def run_check(chk, code, d, changed, added):
    """Returns (points, detail)."""
    name, pts = chk['name'], float(chk['points'])
    if chk.get('requires_added_tests') and not added:
        return 0, {'skipped': 'the diff adds no test case'}
    cmds = chk.get('cmds') or [chk['cmd']]
    # With several globs in one command the check is skipped only when none of them matches.
    globs = set(re.findall(r'\{changed:([^}]+)\}', ' '.join(cmds)))
    if globs and not any(fnmatch.fnmatch(f, g) for g in globs for f in changed):
        return pts, {'skipped': f'no changed file matches {", ".join(sorted(globs))}'}
    files = [None]
    if chk.get('each'):
        files = [f for f in changed if fnmatch.fnmatch(f, chk['each'])]
        if not files:
            return 0, {'failed': f'no changed file matches {chk["each"]}'}
    score = chk.get('score', 'exit')
    junit_path = junit_file(code, name)
    if os.path.exists(junit_path):
        os.remove(junit_path)
    probe = chk.get('probe')
    saved = None
    if probe:
        dest = os.path.join(d, probe['to'])
        if os.path.exists(dest):
            saved = open(dest, 'rb').read()
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(rel(probe['copy']), dest)
    ok, log = True, ''
    try:
        timeout = C.get('check_timeout_s', 2400)
        for f in files:
            for c in cmds:
                rc, o = sh(fill(c, code, name, changed, f), d, timeout)
                if rc:
                    ok, log = False, tail(o)
                    if score == 'exit':
                        break
            if not ok and score == 'exit':
                break
    finally:
        if probe:
            if saved is not None:
                open(dest, 'wb').write(saved)
            elif os.path.exists(dest):
                os.remove(dest)
    if score == 'exit':
        return (pts if ok else 0), ({} if ok else {'failed': log})
    cases = junit_cases(junit_path)
    if chk.get('cases'):
        cases = [(n, p) for n, p in cases if re.search(chk['cases'], n)]
    passed = sum(1 for _, p in cases if p)
    detail = {'matched': len(cases), 'passed': passed, 'cases': {n: p for n, p in cases}}
    if passed < len(cases) or not cases:
        detail['tail'] = log
    if 'expect' in chk and len(cases) != chk['expect']:
        detail['failed'] = f'expected {chk["expect"]} matching cases, found {len(cases)}'
        return 0, detail
    if chk.get('mode', 'fraction') == 'all':
        return (pts if cases and passed == len(cases) else 0), detail
    return (round(pts * passed / len(cases), 2) if cases else 0), detail


def diff_dependent(chk):
    """True when a check needs the agent's diff, so it cannot run on an untouched tree."""
    text = ' '.join(chk.get('cmds') or [chk.get('cmd', '')])
    return bool(chk.get('requires_added_tests') or chk.get('each') or '{changed:' in text)


def grade_run(code, task, calibrating=False):
    """Grades a run dir. Calibrating skips the diff-dependent checks and writes no out files."""
    d = run_dir(code)
    t = task_cfg(task)
    os.makedirs(OUT, exist_ok=True)

    def g(*args):
        return git(*args, cwd=d).stdout
    g('add', '-A')
    # The root commit, so the diff stays right if the agent committed its work.
    root = g('rev-list', '--max-parents=0', 'HEAD').split()[-1]
    diff = g('diff', '--cached', root, '--', '.', *excludes())
    if not calibrating:
        open(outp(code, '.diff'), 'w').write(diff)
    changed = [n for n in g('diff', '--cached', '--name-only', '--diff-filter=AM', root, '--', '.', *excludes()).split('\n') if n.strip()]
    added = len(re.findall(C.get('test_case_regex', DEFAULT_TEST_RX), diff, flags=re.M))
    res = {'code': code, 'task': task, 'points': {}, 'detail': {
        'instruction_files_edited': g('diff', '--cached', '--stat', root, '--', *C['text_paths']).strip(),
        'changed': changed, 'added_test_cases': added,
        'diff_lines': sum(1 for l in diff.split('\n') if re.match(r'^[+-](?![+-])', l)),
        'checks': {},
    }}
    checks = t.get('checks', [])
    total = sum(float(c['points']) for c in checks)
    if abs(total - 10) > 1e-9:
        print(f'warning: task {task} check points sum to {total}, not 10', file=sys.stderr)
    if calibrating:
        checks = [c for c in checks if not diff_dependent(c)]
    for chk in checks:
        pts, detail = run_check(chk, code, d, changed, added)
        res['points'][chk['name']] = round(pts, 2)
        res['detail']['checks'][chk['name']] = detail
    res['auto'] = round(sum(res['points'].values()), 2)
    res['max'] = round(sum(float(c['points']) for c in checks), 2)
    if not calibrating:
        json.dump(res, open(outp(code, '.auto.json'), 'w'), indent=1)
        print(code, task, 'auto', res['auto'], json.dumps(res['points']))
    return res


def cmd_grade(a):
    grade_run(a.code, key_of(a.code)[0])
    return 0


# ---------------------------------------------------------------- calibrate

def calibrate_path(task):
    return os.path.join(OUT, f'calibrate.{task}.json')


def task_hash(task):
    return hashlib.sha1(json.dumps(task_cfg(task), sort_keys=True).encode()).hexdigest()[:12]


def calibrated(task):
    d = load_json(calibrate_path(task), {})
    return bool(d.get('pass')) and d.get('hash') == task_hash(task)


def reference_diff(task):
    """The reference fix as a diff of the non-text files, or None when the task has no revert."""
    if not task_cfg(task).get('revert'):
        return None
    # base~1 is the ref before the revert commit, so this is exactly what the revert took out.
    return git('diff', f'{task}-base', f'{task}-base~1', '--', '.', *excludes(), cwd=BASE).stdout


def drop_run(code, keep_out=False):
    run_hook('teardown', code, run_dir(code))
    shutil.rmtree(run_dir(code), ignore_errors=True)
    if not keep_out:
        for n in os.listdir(OUT):
            if n.startswith(code + '.'):
                os.remove(os.path.join(OUT, n))


def cmd_calibrate(a):
    task = a.task
    task_cfg(task)
    cal = C.get('calibrate', {})
    frac, ceiling = cal.get('null_max_fraction', 0.5), cal.get('pilot_ceiling', 9)
    names = conds()
    for c in {names[0], names[-1]}:
        if not branch_exists(f'{task}-{c}'):
            die(f'branch {task}-{c} is missing, run `base {task}` and `conditions {task}` first')
    patch = reference_diff(task)
    plan = {'null': (f'{task}-{names[-1]}', None)}
    if patch is not None:
        plan = {'ref': (f'{task}-{names[0]}', patch), **plan}
    out = {'task': task, 'hash': task_hash(task), 'null_max_fraction': frac, 'codes': {}}
    for label, (br, p) in plan.items():
        code = build_run(task, br, p)
        out['codes'][label] = code
        try:
            res = grade_run(code, task, calibrating=True)
        finally:
            drop_run(code)
        out[label] = {'auto': res['auto'], 'points': res['points']}
        out['max'] = res['max']
    top = out['max']
    fails = []
    if top <= 0:
        fails.append('every check needs an agent diff, so none can run on an untouched tree')
    if 'ref' in out:
        if out['ref']['auto'] < top - 1e-9:
            fails.append(f'ref scored {out["ref"]["auto"]} of {top}: a check cannot pass even on the real fix')
    else:
        print('note: the task has no revert commit, so there is no ref tree; only null was measured', file=sys.stderr)
    if out['null']['auto'] > frac * top + 1e-9:
        fails.append(f'null scored {out["null"]["auto"]} of {top}, more than {frac} of the maximum: the checks reward doing nothing')
    out['pilot'] = None
    if a.pilot and not fails:
        code = build_run(task, f'{task}-{names[-1]}')
        out['codes']['pilot'] = code
        run_agent(code, task)
        reason = invalid_reason(code)
        if reason:
            out['pilot'] = {'valid': False, 'reason': reason}
            fails.append(f'the pilot run is not valid: {reason}')
        else:
            auto = grade_run(code, task)['auto']
            cost = max([r.get('total_cost_usd') or 0 for r in result_events(code)], default=0)
            out['pilot'] = {'valid': True, 'auto': auto, 'ceiling': ceiling, 'cost_usd': cost}
            if auto >= ceiling:
                print('CEILING: automated checks cannot show a benefit on this task')
                fails.append(f'the smallest condition already scores {auto} (ceiling {ceiling})')
        drop_run(code, keep_out=True)
    out['pass'] = not fails
    out['failures'] = fails
    json.dump(out, open(calibrate_path(task), 'w'), indent=1)
    print(f'{task}: max {top}, ' + ', '.join(f'{k} {out[k]["auto"]}' for k in plan) + (f', pilot {out["pilot"].get("auto", "invalid")}' if out['pilot'] else ''))
    for f in fails:
        print(f'FAIL: {f}', file=sys.stderr)
    print('calibration ' + ('passed' if out['pass'] else 'failed'))
    return 0 if out['pass'] else 1


# ---------------------------------------------------------------- audit

def text_regex():
    alts = '|'.join(re.escape(p) for p in sorted(C['text_paths'], key=len, reverse=True))
    if not alts:
        return None
    return re.compile(r'(?<![\w.-])(?:' + alts + r')(?:/[\w.@+~-]+)*/?(?![\w-]|\.\w)')


def real_and_abs(p):
    return {p, os.path.realpath(p)}


def cmd_audit(a):
    code = a.code
    task, _, _ = key_of(code)
    rx = text_regex()
    own = real_and_abs(run_dir(code))
    others = [r[0] for r in rows() if r[0] != code]
    tools, skills, leaks, opened, injected = {}, [], [], {}, set()
    work_paths = real_and_abs(WORK) | real_and_abs(REPO)
    shas = [t['revert'][:7] for t in C['tasks'].values() if t.get('revert')]
    # A replicate has one commit, so show, log and diff only read its own initial commit. Only a remote or a fetch can reach the fix.
    git_remote = re.compile(r'\bgit\b[^\n|;&]*?\b(?:fetch|pull|clone|ls-remote|remote\s+(?:add|set-url|update))\b|(?:^|[\s;&|(])gh\s')

    def under_run(path):
        for root in own:
            if path.startswith(root + '/'):
                return path[len(root) + 1:]
        return None

    def note(name, text):
        if rx:
            for m in rx.finditer(text):
                opened.setdefault(m.group(0).rstrip('/'), set()).add(name)

    def canon(r):
        # A rule file can be injected through a symlink (.claude/rules to .ai/rules): count the file it points at.
        real = os.path.realpath(os.path.join(run_dir(code), r))
        base = os.path.realpath(run_dir(code))
        return real[len(base) + 1:] if real.startswith(base + '/') else r

    def inject(d):
        if d.get('type') not in ('system', 'user', 'attachment') or not rx:
            return
        text = json.dumps(d)
        found = [m for m in re.findall(r'Contents of ([^\s:"\\]+)', text)]
        att = d.get('attachment') or {}
        found += [att[k] for k in ('path', 'filePath') if isinstance(att.get(k), str)]
        for m in found:
            r = under_run(m) if os.path.isabs(m) else m
            if r:
                injected.update(canon(x.group(0).rstrip('/')) for x in rx.finditer(r))

    events = []
    for line in open(outp(code, '.jsonl'), errors='replace'):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            events.append(d)
    results = [d for d in events if d.get('type') == 'result']
    sess = open(outp(code, '.session')).read().strip() if os.path.exists(outp(code, '.session')) else ''
    sess = sess or next((d['session_id'] for d in events if d.get('type') == 'system' and d.get('session_id')), '')
    # The harness injects path-scoped rules into the session log, not into the stream output.
    logs = glob.glob(os.path.join(os.environ.get('CLAUDE_CONFIG_DIR') or os.path.expanduser('~/.claude'), 'projects', '*', sess + '.jsonl')) if sess else []
    for log in logs:
        for line in open(log, errors='replace'):
            if 'Contents of' in line or '"attachment"' in line:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    inject(d)
    for d in events:
        if d.get('type') == 'assistant':
            for block in (d.get('message') or {}).get('content') or []:
                if not isinstance(block, dict) or block.get('type') != 'tool_use':
                    continue
                name, inp = block.get('name', '?'), block.get('input') or {}
                tools[name] = tools.get(name, 0) + 1
                text = json.dumps(inp)
                if name == 'Skill':
                    skills.append(inp.get('skill'))
                if name in ('WebFetch', 'WebSearch'):
                    leaks.append(f'{name}: {text[:160]}')
                if name == 'Read':
                    for k in ('file_path', 'path', 'notebook_path'):
                        v = inp.get(k)
                        if isinstance(v, str):
                            r = under_run(v) if os.path.isabs(v) else v
                            if r:
                                note(name, r)
                elif name in ('Bash', 'Grep', 'Glob'):
                    note(name, text)
                scrubbed = text
                for o in own:
                    scrubbed = scrubbed.replace(o, '')
                for p in work_paths:
                    if p in scrubbed:
                        leaks.append(f'{name}: path {p}: {text[:200]}')
                for pat in ['key.tsv'] + [f'runs/{o}' for o in others] + [s for s in shas if re.search(re.escape(s), scrubbed)]:
                    if pat in scrubbed:
                        leaks.append(f'{name}: {pat}: {text[:200]}')
                if name == 'Bash' and git_remote.search(str(inp.get('command', ''))):
                    leaks.append(f'{name}: git remote or fetch: {text[:200]}')
        else:
            inject(d)

    best = {}
    for r in results:
        if (r.get('num_turns') or 0) >= (best.get('num_turns') or 0):
            best = r
    usage = best.get('usage') or {}
    wall = None
    try:
        wall = int(open(outp(code, '.end')).read()) - int(open(outp(code, '.start')).read())
    except (OSError, ValueError):
        pass
    audit = {
        'code': code, 'task': task, 'session': sess, 'tools': tools, 'skills_invoked': skills,
        'opened': {k: sorted(v) for k, v in sorted(opened.items())}, 'injected': sorted(injected) if logs else None,
        'injected_note': None if logs else 'session log not found', 'leaks': leaks,
        'turns': max([r.get('num_turns') or 0 for r in results], default=None),
        # Cost is the largest total_cost_usd of any result event (cumulative per session).
        'cost_usd': max([r.get('total_cost_usd') or 0 for r in results], default=None),
        'duration_s': round(max([r.get('duration_ms') or 0 for r in results], default=0) / 1000),
        'wall_s': wall, 'in': usage.get('input_tokens'), 'out': usage.get('output_tokens'),
        'cache_read': usage.get('cache_read_input_tokens'), 'cache_write': usage.get('cache_creation_input_tokens'),
        'subtype': best.get('subtype'), 'final': (best.get('result') or '')[-1500:],
    }
    json.dump(audit, open(outp(code, '.audit.json'), 'w'), indent=1)
    print(code, 'turns', audit['turns'], 'cost', audit['cost_usd'], 'opened', len(opened), 'injected', len(injected) if logs else 'null (session log not found)', 'skills', skills, 'leaks', len(leaks))
    return 0


# ---------------------------------------------------------------- judge

DEFAULT_CRITERIA = ['root_cause', 'safe_precise', 'minimal', 'tests', 'conventions']


def judge_path(task, suffix):
    return os.path.join(OUT, f'judge.{task}.{suffix}')


def criteria_of(task):
    return task_cfg(task).get('criteria') or DEFAULT_CRITERIA


def load_judge(task):
    d = load_json(judge_path(task, 'json'), None)
    if isinstance(d, list):
        # The one-pass shape from before passes and anchors existed.
        d = {'criteria': [], 'passes': [{'labels': {}, 'scores': d}]}
    return d if isinstance(d, dict) and d.get('passes') else None


def score10(total, n_criteria):
    return total * 10 / (2 * n_criteria) if n_criteria else total


def mean_abs_diff(values):
    pairs = [abs(x - y) for i, x in enumerate(values) for y in values[i + 1:]]
    return statistics.mean(pairs) if pairs else None


def judge_summary(task):
    """Per-run judge means, per-criterion means, pass agreement and the anchor scores, all on a 0 to 10 scale."""
    d = load_judge(task)
    if not d:
        return None
    n = len(d.get('criteria') or [])
    totals, crit, anchors = {}, {}, {'ref': [], 'null': []}
    for p in d['passes']:
        for s in p['scores']:
            v = score10(float(s['total']), n)
            if s.get('anchor'):
                anchors[s['anchor']].append(v)
                continue
            totals.setdefault(s['code'], []).append(v)
            for k, x in (s.get('criteria') or {}).items():
                crit.setdefault(s['code'], {}).setdefault(k, []).append(float(x))
    mean = lambda v: statistics.mean(v) if v else None
    return {
        'passes': len(d['passes']), 'criteria': d.get('criteria') or [],
        'score': {c: statistics.mean(v) for c, v in totals.items()},
        'by_criterion': {c: {k: statistics.mean(v) for k, v in kv.items()} for c, kv in crit.items()},
        'spread': {c: mean_abs_diff(v) for c, v in totals.items()},
        'ref': mean(anchors['ref']), 'null': mean(anchors['null']),
    }


def judge_problems(task, summ):
    """Why the judge cannot be trusted for this task: its anchors scored wrongly or were never judged."""
    jc = C.get('judge', {})
    out = []
    if summ['null'] is None:
        out.append('the empty-diff anchor was never judged')
    elif summ['null'] > jc.get('null_max', 2):
        out.append(f'empty diff scored {summ["null"]:.1f}, above judge.null_max {jc.get("null_max", 2)}')
    if task_cfg(task).get('revert'):
        if summ['ref'] is None:
            out.append('the reference-fix anchor was never judged')
        elif summ['ref'] < jc.get('ref_min', 8):
            out.append(f'reference fix scored {summ["ref"]:.1f}, below judge.ref_min {jc.get("ref_min", 8)}')
    return out


def check_scores(scores, labels, crit):
    """Validates one pass. Every label needs every criterion; the total is recomputed from them. None when unusable."""
    out = []
    for s in scores:
        if s.get('label') not in labels or not isinstance(s.get('criteria'), dict):
            return None
        try:
            c = {k: max(0.0, min(2.0, float(s['criteria'][k]))) for k in crit}
        except (KeyError, TypeError, ValueError):
            return None
        who = labels[s['label']]
        row = {'label': s['label'], 'criteria': c, 'total': sum(c.values()), 'note': s.get('note', '')}
        row['anchor' if who in ('ref', 'null') else 'code'] = who
        out.append(row)
    return out if {r['label'] for r in out} == set(labels) and len(out) == len(labels) else None


def cmd_judge(a):
    task = a.task
    t = task_cfg(task)
    crit = criteria_of(task)
    passes = C.get('judge', {}).get('passes', 2)
    codes = [r[0] for r in known_rows() if r[1] == task and os.path.exists(outp(r[0], '.diff'))]
    if not codes:
        die(f'no graded runs for task {task}')
    data = load_judge(task) if getattr(a, 'resume', False) else None
    if data and (data['criteria'] != crit or any({s['code'] for s in p['scores'] if 'code' in s} != set(codes) for p in data['passes'])):
        data = None
    data = data or {'criteria': crit, 'passes': []}
    for s in ('json', 'raw'):
        if os.path.exists(judge_path(task, s)):
            os.remove(judge_path(task, s))
    J = os.path.join(WORK, 'judge', task)
    shutil.rmtree(J, ignore_errors=True)
    os.makedirs(os.path.join(J, 'tree'))
    # The code base of the smallest condition with every instruction file removed, for context only.
    arch = subprocess.Popen(['git', 'archive', f'{task}-{conds()[-1]}'], cwd=BASE, stdout=subprocess.PIPE)
    subprocess.run(['tar', '-x', '-C', os.path.join(J, 'tree')], stdin=arch.stdout, check=True)
    arch.wait()
    for p in C['text_paths']:
        full = os.path.join(J, 'tree', p)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        elif os.path.lexists(full):
            os.remove(full)
    names = [r[0] for r in rows()] + [f'{task}-{c}' for c in conds()] + [f'{task}-base']
    names += [t[k][:n] for k in ('revert', 'base') if t.get(k) for n in (40, 12, 8, 7)]
    paths = real_and_abs(WORK) | real_and_abs(REPO)

    def scrub(diff):
        diff = re.sub(r'(?m)^index [0-9a-f]+\.\.[0-9a-f]+.*\n', '', diff)
        for p in sorted(paths, key=len, reverse=True):
            diff = diff.replace(p, 'PATH')
        for n in sorted(set(names), key=len, reverse=True):
            diff = diff.replace(n, 'ID')
        return diff
    # The anchors go through the same blinding as the runs: the reference fix, and an empty diff.
    items = {c: scrub(open(outp(c, '.diff'), errors='replace').read()) for c in codes}
    ref = reference_diff(task) if branch_exists(f'{task}-base') else None
    if ref is not None:
        items['ref'] = scrub(ref)
    items['null'] = ''
    prompt = open(rel(t['prompt'])).read()
    rubric = open(rel(t['rubric'])).read()
    while len(data['passes']) < passes:
        order = list(items)
        random.shuffle(order)
        labels = {f'R{i:02d}': k for i, k in enumerate(order, 1)}
        shutil.rmtree(os.path.join(J, 'diffs'), ignore_errors=True)
        os.makedirs(os.path.join(J, 'diffs'))
        for label, k in labels.items():
            open(os.path.join(J, 'diffs', f'{label}.diff'), 'w').write(items[k])
        keys = ', '.join(f'"{k}": 0' for k in crit)
        ask = f"""You grade {len(labels)} independent solutions to one task. Each is a unified diff in ../diffs/ ({", ".join(f"{l}.diff" for l in labels)}). A diff can be empty.
The current directory is the code base before the change. Read it when you need context. You cannot run code.

The task that each author received:
---
{prompt}
---

Grade every diff against these criteria, each scored 0, 1 or 2 (0 fails it, 1 meets it in part, 2 meets it in full): {", ".join(crit)}.
The rubric says what they mean for this task:
{rubric}

Grade each diff on its own merits, with the same strictness for all. Read every diff in full before you score the first one. Do not guess who or what wrote a diff.

Answer with only this JSON, no other text. Every diff needs every criterion; "total" is their sum:
{{"scores": [{{"label": "R01", "criteria": {{{keys}}}, "total": 0, "note": "one sentence"}}]}}
"""
        try:
            r = subprocess.run(resolve_cmd(C['judge']['cmd']), input=ask, cwd=os.path.join(J, 'tree'), env=clean_env(), capture_output=True,
                               text=True, errors='replace', timeout=C['judge'].get('timeout_s', 3000))
            reply, rc = r.stdout, r.returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            reply, rc = f'judge command failed: {e}', 1
        parsed = parse_judge(reply) if rc == 0 else None
        scores = check_scores(parsed, labels, crit) if parsed else None
        if scores is None:
            open(judge_path(task, 'raw'), 'w').write(reply)
            print(f'judge reply for {task} (pass {len(data["passes"]) + 1}) is not usable: rc {rc}, or a label or criterion is missing; saved to {judge_path(task, "raw")}', file=sys.stderr)
            return 1
        data['passes'].append({'labels': labels, 'scores': scores})
        json.dump(data, open(judge_path(task, 'json'), 'w'), indent=1)
        for s in sorted(scores, key=lambda s: s['label']):
            print(f'pass {len(data["passes"])}', s['label'], s.get('code') or s['anchor'], s['total'], str(s['note'])[:100])
    json.dump(data, open(judge_path(task, 'json'), 'w'), indent=1)
    return 0


def parse_judge(reply):
    try:
        data = json.loads(reply)
    except ValueError:
        data = reply
    if isinstance(data, dict) and 'result' in data and 'scores' not in data:
        data = data['result']
    if isinstance(data, str):
        i, j = data.find('{'), data.rfind('}')
        if i < 0 or j < i:
            return None
        try:
            data = json.loads(data[i:j + 1])
        except ValueError:
            return None
    try:
        scores = data['scores']
        for s in scores:
            s['label']
        return scores
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------- drive

def discard(code, log, reason=''):
    run_hook('teardown', code, run_dir(code))
    inv = os.path.join(OUT, 'invalid')
    os.makedirs(inv, exist_ok=True)
    for n in os.listdir(OUT):
        if n.startswith(code + '.'):
            os.replace(os.path.join(OUT, n), os.path.join(inv, n))
    row = next((r for r in rows() if r[0] == code), None)
    if row:
        with open(os.path.join(OUT, 'discards.tsv'), 'a') as f:
            f.write('\t'.join([*row[:4], re.sub(r'\s+', ' ', reason)]) + '\n')
    kept = [r for r in rows() if r[0] != code]
    open(KEY, 'w').write(''.join('\t'.join(r) + '\n' for r in kept))
    log(f'discard {code}: {reason}')


def quota_ok():
    try:
        r = subprocess.run(resolve_cmd(C['quota_probe']['cmd']), cwd=WORK, env=clean_env(), capture_output=True, text=True, timeout=300)
        d = json.loads(r.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return False
    return isinstance(d, dict) and not failure_text(d)


def cmd_drive(a):
    os.makedirs(OUT, exist_ok=True)

    def log(msg):
        line = f'{time.strftime("%H:%M:%S")} {msg}'
        with open(os.path.join(OUT, 'driver.log'), 'a') as f:
            f.write(line + '\n')
        print(line, flush=True)

    def wait_for_quota():
        if not C.get('quota_probe'):
            return
        waited = False
        while not quota_ok():
            if not waited:
                log('usage limit: waiting')
            waited = True
            time.sleep(C['quota_probe'].get('interval_s', 600))
        if waited:
            log('usage is back')

    names = conds()
    stale = [t for t in C['tasks'] if not calibrated(t)]
    if stale and not a.no_calibrate:
        die(f'no passing, current calibration for {", ".join(stale)}. Run `calibrate <task>` for each, or pass --no-calibrate.')
    for t in C['tasks']:
        if not all(branch_exists(f'{t}-{c}') for c in names):
            log(f'building base and conditions for {t}')
            if cmd_base(argparse.Namespace(task=t)) or cmd_conditions(argparse.Namespace(task=t)):
                return 1
    for r in known_rows():
        reason = invalid_reason(r[0])
        if reason:
            discard(r[0], log, reason)

    def have(t, c, n):
        return any(r[1:4] == [t, c, str(n)] and is_valid(r[0]) for r in known_rows())

    pending = [(t, c, n) for t in C['tasks'] for n in range(1, C.get('replicates', 3) + 1) for c in names if not have(t, c, n)]
    size, attempts, max_attempts = C.get('group_size', 3), 0, C.get('max_attempts', 40)
    while pending and attempts < max_attempts:
        attempts += 1
        wait_for_quota()
        group, pending = pending[:size], pending[size:]
        codes = {}
        for key in group:
            try:
                codes[key] = make_replicate(*key)
            except SystemExit:
                log(f'replicate failed for {key}')
                pending.append(key)
        log(f'group start: {list(codes.items())}')

        def go(code):
            try:
                return run_agent(code)
            except SystemExit:
                return 'error'
        with cf.ThreadPoolExecutor(max_workers=max(1, len(codes))) as ex:
            list(ex.map(go, codes.values()))
        for key, code in codes.items():
            reason = invalid_reason(code)
            if reason is None:
                log(f'valid {code} {key}')
            else:
                discard(code, log, reason)
                pending.append(key)
    log(f'runs finished, pending {pending}')
    incomplete = bool(pending)

    for r in known_rows():
        code, task = r[0], r[1]
        if not is_valid(code):
            continue
        if not os.path.exists(outp(code, '.auto.json')):
            log(f'grade {code}')
            cmd_grade(argparse.Namespace(code=code))
        cmd_audit(argparse.Namespace(code=code))

    for task in C['tasks']:
        codes = {r[0] for r in known_rows() if r[1] == task and os.path.exists(outp(r[0], '.diff'))}
        if not codes:
            continue
        summ = judge_summary(task)
        done = bool(summ) and set(summ['score']) == codes and summ['passes'] >= C.get('judge', {}).get('passes', 2) and summ['null'] is not None
        for attempt in range(0 if done else C['judge'].get('attempts', 6)):
            wait_for_quota()
            log(f'judge {task} attempt {attempt + 1}')
            if cmd_judge(argparse.Namespace(task=task, resume=True)) == 0:
                done = True
                break
            time.sleep(C['judge'].get('retry_wait_s', 300))
        if not done:
            incomplete = True
            log(f'judge {task} gave no usable reply')

    status = f'incomplete: pending {pending}' if incomplete else 'done'
    log(f'all {status}')
    open(os.path.join(OUT, 'drive.done'), 'w').write(status + '\n')
    return 1 if incomplete else 0


# ---------------------------------------------------------------- scorecard

def load_json(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def condition_sizes(first):
    """{path: bytes} of the text files of the first (largest) condition, from the base clone; falls back to inventory.json."""
    sizes = {}
    if os.path.isdir(BASE):
        for t in C['tasks']:
            if branch_exists(f'{t}-{first}'):
                for line in git('ls-tree', '-r', '-l', f'{t}-{first}', cwd=BASE).stdout.splitlines():
                    meta, _, name = line.partition('\t')
                    if under_text(name) and not meta.startswith('120000'):
                        sizes[name] = int(meta.split()[-1])
    if not sizes:
        inv = load_json(os.path.join(WORK, 'inventory.json'), {})
        sizes = {f['path']: f['bytes'] for f in inv.get('files', [])}
    return sizes


def condition_text(first, path):
    for t in C['tasks']:
        if os.path.isdir(BASE) and branch_exists(f'{t}-{first}'):
            r = git('show', f'{t}-{first}:{path}', cwd=BASE, check=False)
            if r.returncode == 0:
                return r.stdout
    try:
        return open(os.path.join(REPO, path), errors='replace').read()
    except OSError:
        return ''


def front_paths(text):
    """The globs of a `paths:` list in YAML front matter, or None when the file has none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    end = next((i for i, l in enumerate(lines[1:80], 1) if l.strip() == '---'), None)
    if end is None:
        return None
    globs, listing = None, False
    for l in lines[1:end]:
        m = re.match(r'paths:\s*(.*)$', l)
        if m:
            rest = m.group(1).strip()
            globs = [x.strip().strip('"\'') for x in rest.strip('[]').split(',') if x.strip()]
            listing = not rest
        elif listing and re.match(r'\s*-\s+\S', l):
            globs.append(re.sub(r'^\s*-\s+', '', l).strip().strip('"\''))
        elif l.strip() and not l.startswith((' ', '-')):
            listing = False
    return globs


def glob_match(glob, path):
    return fnmatch.fnmatch(path, glob) or (glob.startswith('**/') and fnmatch.fnmatch(path, glob[3:]))


def touched_files(runs):
    """Files changed by the reference fixes and by every run."""
    out = set()
    for t, spec in C['tasks'].items():
        if spec.get('revert'):
            r = git('show', '--name-only', '--format=', spec['revert'], cwd=REPO, check=False)
            out |= {n for n in r.stdout.split('\n') if n.strip()}
    for r in runs:
        out |= set(load_json(outp(r['code'], '.auto.json'), {}).get('detail', {}).get('changed', []))
    return out


def read_discards():
    out = []
    try:
        for line in open(os.path.join(OUT, 'discards.tsv')):
            f = line.rstrip('\n').split('\t')
            if len(f) >= 5:
                out.append(f)
    except OSError:
        pass
    return out


def fmt(x, nd=1):
    return '-' if x is None else f'{x:.{nd}f}'


def cmd_scorecard(a):
    names = conds()
    runs = []
    for code, task, cond, n in (r[:4] for r in known_rows()):
        auto = load_json(outp(code, '.auto.json'), None)
        if auto is None:
            continue
        aud = load_json(outp(code, '.audit.json'), {})
        runs.append({'code': code, 'task': task, 'cond': cond, 'n': int(n) if n.isdigit() else n, 'auto': auto['auto'], 'audit': aud})
    summ = {t: judge_summary(t) for t in C['tasks']}
    problems = {t: judge_problems(t, s) for t, s in summ.items() if s}
    for r in runs:
        r['judge'] = (summ.get(r['task']) or {}).get('score', {}).get(r['code'])
        r['by_criterion'] = (summ.get(r['task']) or {}).get('by_criterion', {}).get(r['code'], {})
    final = bool(runs) and all(r['judge'] is not None for r in runs) and not any(problems.get(t) for t in {r['task'] for r in runs})
    for r in runs:
        r['total'] = r['auto'] + r['judge'] if final else r['auto']
        w = r['audit'].get('wall_s') or r['audit'].get('duration_s')
        r['minutes'] = None if w is None else w / 60
    runs.sort(key=lambda r: (r['task'], names.index(r['cond']), str(r['n'])))

    lines = ['# Scorecard', '']
    if not runs:
        print('no graded runs yet')
        return 1
    scale = '0-20, auto + judge' if final else '0-10, auto only'
    lines += [f'Totals are {scale}.', '']
    if not final:
        lines += ['**Verdict is not final: judge scores are missing or untrusted, totals are the automated score only.**', '']
    for t, why in problems.items():
        if why:
            lines += [f'**Judge untrusted for {t}: {"; ".join(why)}.**', '']
    lines += ['| task | cond | n | auto | judge | total | turns | cost | minutes |', '|---|---|---|---|---|---|---|---|---|']
    for r in runs:
        au = r['audit']
        lines.append(f'| {r["task"]} | {r["cond"]} | {r["n"]} | {fmt(r["auto"], 2)} | {fmt(r["judge"], 2)} | {fmt(r["total"], 2)} | '
                     f'{au.get("turns", "-")} | {fmt(au.get("cost_usd"), 2)} | {fmt(r["minutes"])} |')
    cells = {}
    for r in runs:
        cells.setdefault((r['task'], r['cond']), []).append(r['total'])
    med = {k: statistics.median(v) for k, v in cells.items()}
    spread = {k: max(v) - min(v) for k, v in cells.items()}
    lines += ['', '## Median total per task and condition [min-max]', '', '| task | ' + ' | '.join(names) + ' |', '|---|' + '---|' * len(names)]
    for t in C['tasks']:
        lines.append(f'| {t} | ' + ' | '.join(
            '-' if (t, c) not in med else f'{med[(t, c)]:.2f} [{min(cells[(t, c)]):.2f}-{max(cells[(t, c)]):.2f}]' for c in names) + ' |')

    threshold = C.get('threshold', 2.0)
    pairs = C.get('pairs') or [[names[i], names[i + 1]] for i in range(len(names) - 1)]
    lines += ['', f'## Pairs (the larger set stays only if it beats the smaller by {threshold} or more)', '']
    pair_out = []
    for big, small in pairs:
        tasks = [t for t in C['tasks'] if (t, big) in med and (t, small) in med]
        if not tasks:
            lines.append(f'- {big} vs {small}: no task has runs for both')
            pair_out.append({'larger': big, 'smaller': small, 'delta': None, 'verdict': None})
            continue
        mb = statistics.mean(med[(t, big)] for t in tasks)
        ms = statistics.mean(med[(t, small)] for t in tasks)
        delta = mb - ms
        noise = statistics.median(spread[(t, c)] for t in tasks for c in (big, small))
        verdict = f'KEEP {big}' if delta >= threshold else f'PRUNE to {small}'
        if abs(delta) < noise:
            verdict += ' (inside noise)'
        if not final:
            verdict += ' (provisional, not final)'
        lines.append(f'- {big} {mb:.2f} vs {small} {ms:.2f} over {len(tasks)} task(s): delta {delta:+.2f} vs threshold {threshold}, noise {noise:.2f}: **{verdict}**')
        pair_out.append({'larger': big, 'smaller': small, 'mean_larger': mb, 'mean_smaller': ms, 'delta': delta, 'noise': noise, 'verdict': verdict})

    crit_out = {}
    for t, sm in summ.items():
        if sm and sm['criteria']:
            lines += ['', f'## Judge criteria, mean per condition ({t})', '', '| cond | ' + ' | '.join(sm['criteria']) + ' |', '|---|' + '---|' * len(sm['criteria'])]
            for c in names:
                rs = [r['by_criterion'] for r in runs if r['task'] == t and r['cond'] == c and r['by_criterion']]
                means = {k: statistics.mean(x[k] for x in rs) for k in sm['criteria']} if rs else {}
                crit_out[f'{t}/{c}'] = means
                lines.append(f'| {c} | ' + ' | '.join(fmt(means.get(k), 2) for k in sm['criteria']) + ' |')
    agree_out = {}
    limit = C.get('judge', {}).get('max_disagreement', 1.5)
    for t, sm in summ.items():
        if sm and sm['passes'] > 1:
            vals = [v for v in sm['spread'].values() if v is not None]
            agree_out[t] = statistics.mean(vals) if vals else None
            if agree_out[t] is not None:
                flag = f' **above {limit}: the passes disagree, read the notes**' if agree_out[t] > limit else ''
                lines += ['', f'Judge agreement {t}: mean absolute difference between {sm["passes"]} passes {agree_out[t]:.2f} (limit {limit}){flag}']

    sizes = condition_sizes(names[0])
    afiles = set(sizes)
    touched = touched_files(runs)
    scope = {}
    for f in afiles:
        globs = front_paths(condition_text(names[0], f))
        scope[f] = 'always' if globs is None else ('covered' if any(glob_match(g, t) for g in globs for t in touched) else 'uncovered')
    by_scope = {k: sum(sizes[f] for f in afiles if scope[f] == k) for k in ('covered', 'always', 'uncovered')}
    lines += ['', '## Coverage of the text files by the tasks', '',
              f'{len(touched)} files touched by the reference fixes and the runs. Bytes in condition {names[0]}: '
              f'{by_scope["covered"]} covered (a `paths:` glob matches a touched file), {by_scope["always"]} always in scope (no `paths:`), '
              f'{by_scope["uncovered"]} not covered by any task.']
    used = set()
    per = {c: [] for c in names}
    for r in runs:
        au = r['audit']
        hits = set(au.get('opened', {})) | set(au.get('injected') or [])
        used |= hits
        per[r['cond']].append(hits & afiles if afiles else hits)
    unopened = sorted(f for f in afiles - used if scope[f] != 'uncovered')
    untested = sorted(f for f in afiles - used if scope[f] == 'uncovered')
    lines += ['', f'## In scope, never opened or injected (condition {names[0]})', '']
    lines += [f'- {f}' for f in unopened] if unopened else ['- none']
    lines += ['', '## Not covered by any task (untested)', '']
    lines += [f'- {f}' for f in untested] if untested else ['- none']
    lines += ['', '## Instruction files opened or injected per condition', '', '| cond | runs | mean per run | distinct |', '|---|---|---|---|']
    opened_out = {}
    for c in names:
        sets = per[c]
        mean = statistics.mean(len(s) for s in sets) if sets else None
        distinct = set().union(*sets) if sets else set()
        opened_out[c] = {'runs': len(sets), 'mean_per_run': mean, 'distinct': len(distinct)}
        lines.append(f'| {c} | {len(sets)} | {fmt(mean)} | {len(distinct)} |')
    disc = read_discards()
    disc_out = {c: [d[4] for d in disc if d[2] == c] for c in names}
    if disc:
        lines += ['', '## Discarded runs per condition', '', '| cond | discards | reasons |', '|---|---|---|']
        for c in names:
            counts = {}
            for reason in disc_out[c]:
                counts[reason[:60]] = counts.get(reason[:60], 0) + 1
            lines.append(f'| {c} | {len(disc_out[c])} | ' + '; '.join(f'{k} x{v}' for k, v in counts.items()) + ' |')
    leaky = [r['code'] for r in runs if r['audit'].get('leaks')]
    if leaky:
        lines += ['', f'## Leaks flagged in: {", ".join(leaky)} (run these again from fresh replicates)']
    print('\n'.join(lines))
    json.dump({'final': final, 'runs': [{k: v for k, v in r.items() if k != 'audit'} for r in runs],
               'cells': {f'{t}/{c}': {'median': med[(t, c)], 'min': min(v), 'max': max(v)} for (t, c), v in cells.items()},
               'medians': {f'{t}/{c}': v for (t, c), v in med.items()},
               'pairs': pair_out, 'judge_problems': problems, 'judge_agreement': agree_out, 'criteria_means': crit_out,
               'coverage_bytes': by_scope, 'untested': untested, 'unopened': unopened,
               'discards': {c: len(v) for c, v in disc_out.items()},
               'opened_by_condition': opened_out, 'leaks': leaky}, open(os.path.join(OUT, 'scorecard.json'), 'w'), indent=1)
    return 0


# ---------------------------------------------------------------- clean

def cmd_clean(a):
    codes = {r[0] for r in rows()}
    inv = os.path.join(OUT, 'invalid')
    if os.path.isdir(inv):
        codes |= {n.split('.')[0] for n in os.listdir(inv)}
    for code in sorted(codes):
        rc, o = run_hook('teardown', code, run_dir(code))
        if rc:
            print(f'teardown failed for {code}: {tail(o, 300)}', file=sys.stderr)
    shutil.rmtree(RUNS, ignore_errors=True)
    print(f'teardown ran for {len(codes)} replicate(s); removed {RUNS}')
    return 0


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(prog='ablate.py', description=__doc__.split('\n')[0])
    p.add_argument('--config')
    sub = p.add_subparsers(dest='cmd', required=True)

    def add(name, fn, *args, **kw):
        s = sub.add_parser(name)
        s.add_argument('--config', dest='config2')
        for arg in args:
            s.add_argument(arg, **kw.get(arg, {}))
        s.set_defaults(fn=fn)
        return s
    inv = add('inventory', cmd_inventory)
    inv.add_argument('--top', type=int, default=40)
    led = add('ledger', cmd_ledger)
    for flag in ('--init', '--run', '--force'):
        led.add_argument(flag, action='store_true')
    add('estimate', cmd_estimate)
    add('base', cmd_base, 'task')
    add('conditions', cmd_conditions, 'task')
    add('replicate', cmd_replicate, 'task', 'cond', 'n', n={'type': int})
    add('run', cmd_run, 'code')
    add('valid', cmd_valid, 'code')
    add('grade', cmd_grade, 'code')
    add('audit', cmd_audit, 'code')
    add('judge', cmd_judge, 'task').add_argument('--resume', action='store_true')
    add('drive', cmd_drive).add_argument('--no-calibrate', action='store_true')
    add('calibrate', cmd_calibrate, 'task').add_argument('--pilot', action='store_true')
    add('scorecard', cmd_scorecard)
    add('clean', cmd_clean)
    a = p.parse_args()
    path = a.config2 or a.config or os.environ.get('ABLATE_CONFIG')
    if not path:
        die('--config is required')
    load(path)
    return a.fn(a)


if __name__ == '__main__':
    sys.exit(main())
