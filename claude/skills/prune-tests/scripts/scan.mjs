#!/usr/bin/env node
// Lists tests worth reviewing for removal, and test quality warnings, in a
// git checkout. Reads PHP tests (Pest, PHPUnit) with extract-php.php and JS/TS
// tests (Vitest, Jest, Playwright) with the project's own `typescript`
// package. It never runs project code and never edits files.
//
// Usage: node scan.mjs [--repo DIR] [--view summary|candidates|warnings]
//          [--kind KIND] [--lang php|js] [--path SUBSTRING] [--limit N] [--offset N]

import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const args = Object.fromEntries(
  process.argv.slice(2).reduce((pairs, a, i, all) => {
    if (a.startsWith('--')) pairs.push([a.slice(2), all[i + 1]?.startsWith('--') ? true : (all[i + 1] ?? true)])
    return pairs
  }, []),
)
if (args.help) {
  console.log(readFileSync(fileURLToPath(import.meta.url), 'utf8').split('\n').slice(1, 9).join('\n').replace(/^\/\/ ?/gm, ''))
  process.exit(0)
}
const repo = resolve(args.repo === true || !args.repo ? '.' : args.repo)
const view = args.view ?? 'summary'
const limit = Number(args.limit ?? 20)
const offset = Number(args.offset ?? 0)
const here = dirname(fileURLToPath(import.meta.url))

const files = execFileSync('git', ['-C', repo, 'ls-files', '-co', '--exclude-standard'], { encoding: 'utf8', maxBuffer: 1 << 28 })
  .split('\n')
  .filter(f => f && !/(^|\/)(vendor|node_modules)\//.test(f))
const phpFiles = files.filter(f => /(^|\/)tests?\/.*\.php$/i.test(f) && !/\/(Fixtures|fixtures|Support|Concerns|Datasets)\//.test(f))
const jsFiles = files.filter(f => /\.(test|spec)\.[cm]?[jt]sx?$/.test(f))

let tests = []
const notes = []

for (let i = 0; i < phpFiles.length; i += 200) {
  const out = execFileSync('php', [join(here, 'extract-php.php'), ...phpFiles.slice(i, i + 200)], { cwd: repo, encoding: 'utf8', maxBuffer: 1 << 28 })
  tests.push(...JSON.parse(out))
}

if (jsFiles.length) {
  let ts
  try {
    ts = createRequire(join(repo, 'package.json'))('typescript')
  } catch {
    notes.push(`Skipped ${jsFiles.length} JS/TS test files: the project has no typescript package to parse them.`)
  }
  if (ts) for (const file of jsFiles) tests.push(...extractJs(ts, file))
}

function extractJs(ts, file) {
  const source = ts.createSourceFile(file, readFileSync(join(repo, file), 'utf8'), ts.ScriptTarget.Latest, true)
  const found = []
  // it / test / it.only / test.each(...) / test.describe.only ...
  const calleeName = expr => {
    if (ts.isIdentifier(expr)) return [expr.text]
    if (ts.isPropertyAccessExpression(expr)) return [...calleeName(expr.expression), expr.name.text]
    if (ts.isCallExpression(expr)) return calleeName(expr.expression)
    return []
  }
  const visit = node => {
    if (ts.isCallExpression(node)) {
      const parts = calleeName(node.expression)
      const fn = node.arguments.at(-1)
      if (['it', 'test'].includes(parts[0]) && !parts.includes('describe') && fn && (ts.isArrowFunction(fn) || ts.isFunctionExpression(fn))) {
        const stmts = ts.isBlock(fn.body) ? fn.body.statements.map(s => s.getText(source)) : [fn.body.getText(source)]
        const norm = stmts.map(s => s.replace(/\/\/.*$/gm, '').replace(/\s+/g, ' ').trim())
        const name = node.arguments[0] && ts.isStringLiteralLike(node.arguments[0]) ? node.arguments[0].text : ''
        const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1
        const all = norm.join(' ')
        const warnings = []
        if (parts.includes('only')) warnings.push({ level: 'high', kind: 'focused-test', file, line, fix: 'Remove .only so the rest of the suite runs.' })
        if (norm.some(s => /^expect\s*\(.*\)\s*\.\s*(resolves|rejects)\b/.test(s))) warnings.push({ level: 'high', kind: 'discarded-async-assertion', file, line, fix: 'Await or return the resolves/rejects assertion.' })
        if (/waitForTimeout\s*\(|new Promise\s*\(\s*\(?\s*\w+\s*\)?\s*=>\s*setTimeout/.test(all)) warnings.push({ level: 'medium', kind: 'fixed-wait', file, line, fix: 'Wait for the visible result or event, or use fake timers.' })
        if (parts.includes('skip') || parts.includes('todo')) warnings.push({ level: 'review', kind: 'skipped-test', file, line, fix: 'Fix it or delete it.' })
        found.push({
          lang: 'js', file, line, name, dataset: parts.includes('each'), throws: false,
          statements: norm,
          assertions: norm.filter(s => /\bexpect\w*\s*\(|\bassert\w*\s*[.(]|toHave\w*\(|toBe\w*\(/.test(s)),
          warnings,
        })
        return
      }
    }
    ts.forEachChild(node, visit)
  }
  visit(source)
  return found
}

if (args.lang) tests = tests.filter(t => t.lang === args.lang)
if (args.path) tests = tests.filter(t => t.file.includes(args.path))

const hash = s => createHash('sha1').update(s).digest('hex')
const ref = t => ({ file: t.file, line: t.line, name: t.name })
const key = t => `${t.file}:${t.line}`
const groupBy = (items, by) => {
  const map = new Map()
  for (const item of items) map.set(by(item), [...(map.get(by(item)) ?? []), item])
  return [...map.values()]
}
const candidates = []

// Same body, so any fault fails all of them. Dataset tests are left out: their rows differ.
for (const g of groupBy(tests.filter(t => !t.dataset && t.statements.length), t => hash(t.statements.join('\n'))))
  if (g.length > 1) candidates.push({ kind: 'identical-body', tests: g.map(ref), why: 'The bodies are the same after whitespace and comments are removed.' })

// Same assertions after different setup. Only a duplicate when both setups reach the same state.
const seen = new Set(candidates.flatMap(c => c.tests.map(key)))
for (const g of groupBy(tests.filter(t => !seen.has(key(t)) && t.assertions.join('').length >= 60), t => hash(t.assertions.join('\n'))))
  if (g.length > 1) candidates.push({ kind: 'identical-assertions', tests: g.map(ref), why: 'Different setup, the same assertions. Compare what each setup changes.' })

// One test's body is the start of a longer test in the same file: the longer
// test runs the same steps on the same state, then does more.
for (const group of groupBy(tests.filter(t => !t.dataset), t => t.file)) {
  for (const short of group) {
    if (!short.assertions.length) continue
    const long = group.find(l => l !== short && l.statements.length > short.statements.length
      && short.statements.every((s, i) => s === l.statements[i]))
    if (long) candidates.push({ kind: 'body-prefix', tests: [ref(short), ref(long)], why: 'The first test is the opening of the second, which keeps going.' })
  }
}

const warnings = tests.flatMap(t => t.warnings)
for (const t of tests)
  if (!t.assertions.length && !t.throws && t.statements.length)
    warnings.push({ level: 'review', kind: 'no-assertion', file: t.file, line: t.line, fix: 'Check that a helper asserts. If nothing does, add the assertion or delete the test.' })
const order = { high: 0, medium: 1, review: 2 }
warnings.sort((a, b) => order[a.level] - order[b.level])

const count = (list, field) => list.reduce((m, x) => ({ ...m, [x[field]]: (m[x[field]] ?? 0) + 1 }), {})

if (view === 'summary') {
  console.log(JSON.stringify({
    repo, tests: tests.length, byLang: count(tests, 'lang'),
    candidates: candidates.length, candidatesByKind: count(candidates, 'kind'),
    warnings: warnings.length, warningsByLevel: count(warnings, 'level'), warningsByKind: count(warnings, 'kind'),
    notes,
  }, null, 1))
} else {
  const list = (view === 'warnings' ? warnings : candidates).filter(x => !args.kind || x.kind === args.kind)
  console.log(JSON.stringify({ total: list.length, offset, items: list.slice(offset, offset + limit) }, null, 1))
}
