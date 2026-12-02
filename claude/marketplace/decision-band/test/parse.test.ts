import { expect, test } from 'claude-code/testing'

import { parseLog, parseOpenDecisions } from '../hooks/register'

const log = `# Price input
Status: building

### D1 Input mode
### D2 Bounds
### D3 Errors

## Acceptance results
- D1 pass: screenshot at 360px dark
- D2 fail: max not enforced
`

test('an active log counts pass, fail and unchecked decisions', () => {
  expect(parseLog('price-input.md', log)).toEqual({ name: 'price-input', total: 3, pass: 1, fail: 1 })
})

test('a log that is not approved or building is ignored', () => {
  expect(parseLog('old.md', log.replace('building', 'done'))).toBe(null)
})

test('open decisions are read until the first blank line, and none means none', () => {
  expect(parseOpenDecisions('Report\nOPEN DECISIONS:\n- toast or inline error?\n- round to $5?\n\nfooter')).toEqual(['toast or inline error?', 'round to $5?'])
  expect(parseOpenDecisions('Report\nOPEN DECISIONS: none')).toEqual([])
  expect(parseOpenDecisions('no section')).toEqual([])
})
