import { expect, test } from 'vitest'
import { inUse, sameMap, shownAt } from './areas'

const district = (start_date: string | null, end_date: string | null) =>
  ({ parent_id: '34', kind: 'congressional_district', start_date, end_date })
const map1992 = district('1993-01-03', '2003-01-03')
const today = district('2023-01-03', null)
const ward = district(null, null)

test('inUse: half-open, like terms', () => {
  const at = ['1993-01-02', '1993-01-03', '2003-01-02', '2003-01-03', '2026-12-19']
  expect([map1992, today, ward].map(a => at.map(d => inUse(a, d)))).toEqual([
    [false, true, true, false, false],
    [false, false, false, false, true],
    [true, true, true, true, true],
  ])
})

test('sameMap: same parent, kind and map', () => {
  expect([
    sameMap(map1992, district('1993-01-03', '2003-01-03')),
    sameMap(map1992, today),
    sameMap(today, { ...today, kind: 'legislative_district' }),
    sameMap(today, { ...today, parent_id: '34017' }),
  ]).toEqual([true, false, false, false])
})

test('shownAt: an earlier map opens on its last day', () => {
  expect([
    shownAt(map1992, '2026-12-19'), shownAt(map1992, '1999-06-01'), shownAt(today, '2026-12-19'),
    shownAt(district('2003-01-03', '2013-01-03'), '2013-01-03'), shownAt(district('1985-01-03', '2024-03-01'), '2026-12-19'),
  ]).toEqual(['2003-01-02', '1999-06-01', '2026-12-19', '2013-01-02', '2024-02-29'])
})
