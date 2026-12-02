import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { LogStatus } from '../types'

const logs = atom({ plugin: 'decision-band', key: 'logs' } as const, [] as LogStatus[])
const openFromAgents = atom({ plugin: 'decision-band', key: 'openFromAgents' } as const, [] as string[])

const PLANS = 'docs/plans'
const ACTIVE = /^Status:\s*(approved|building)/im

export function parseLog(name: string, text: string): LogStatus | null {
  if (!ACTIVE.test(text)) return null
  const ids = new Set([...text.matchAll(/^###\s+(D\d+)\b/gm)].map(m => m[1]))
  if (ids.size === 0) return null
  const results = new Map([...text.matchAll(/^-\s+(D\d+)\s+(pass|fail)\b/gim)].map(m => [m[1], (m[2] ?? '').toLowerCase()]))
  const pass = [...ids].filter(id => results.get(id) === 'pass').length
  const fail = [...ids].filter(id => results.get(id) === 'fail').length
  return { name: name.replace(/\.md$/, ''), total: ids.size, pass, fail }
}

export function parseOpenDecisions(text: string): string[] {
  const at = text.lastIndexOf('OPEN DECISIONS:')
  if (at === -1) return []
  const block = text.slice(at + 'OPEN DECISIONS:'.length)
  const lines = block.split('\n').map(line => line.replace(/^[\s\-*\d.]+/, '').trim())
  const items: string[] = []
  for (const line of lines) {
    if (line === '' && items.length > 0) break
    if (line !== '' && !/^none\b/i.test(line)) items.push(line)
  }
  return items
}

async function scan($: EngineInterface): Promise<void> {
  const found: LogStatus[] = []
  if (await $.fs.exists(PLANS)) {
    for (const entry of await $.fs.list(PLANS)) {
      if (entry.kind !== 'file' || !entry.name.endsWith('.md')) continue
      const status = parseLog(entry.name, await $.fs.read(`${PLANS}/${entry.name}`))
      if (status) found.push(status)
    }
  }
  await update($, logs, () => found)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await scan($)
    return next(e)
  })

  on('tool.call', { tool: 'Write' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.file_path.includes(PLANS)) await scan($)
    return ran
  })

  on('tool.call', { tool: 'Edit' }, async ($, e, next) => {
    const ran = await next(e)
    if (e.file_path.includes(PLANS)) await scan($)
    return ran
  })

  on('tool.call', { tool: 'Agent' }, async ($, e, next) => {
    const ran = await next(e)
    const items = parseOpenDecisions(ran.text ?? '')
    if (items.length > 0) {
      await update($, openFromAgents, list => [...list, ...items])
      $.ui.toast(`${items.length} open decision${items.length === 1 ? '' : 's'} from a subagent`)
    }
    return ran
  })

  on('prompt.submit', async ($, e, next) => {
    await update($, openFromAgents, () => [])
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const active = await read($, logs)
    const open = await read($, openFromAgents)
    if (e.props.hasSurvey || (active.length === 0 && open.length === 0)) return next(e)

    const { Box, Text } = $.ui.resolve(e)

    return (
      <Box flexDirection="column">
        {active.map(log => (
          <Text dimColor={log.fail === 0}>
            {log.name}: {log.pass}/{log.total} pass
            {log.fail > 0 ? `, ${log.fail} failing` : ''}
            {log.total - log.pass - log.fail > 0 ? `, ${log.total - log.pass - log.fail} not checked` : ''}
          </Text>
        ))}
        {open.length > 0 ? (
          <Text color="yellow">
            {open.length} open decision{open.length === 1 ? '' : 's'} from subagents: {open.join(' | ').slice(0, 160)}
          </Text>
        ) : null}
      </Box>
    )
  })
}
