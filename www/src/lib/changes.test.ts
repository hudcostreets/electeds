import { expect, test } from 'vitest'
import type { Change } from '../../../src/types'
import { fieldChanges, summarize, tidy, total } from './changes'

test('fieldChanges', () => {
  expect(fieldChanges({
    end_date: [null, '2027-01-01'],
    party: ['D', 'R'],
    sources: [['a', 'b'], ['b', 'c', 'd']],
    boundary_current: [true, false],
  })).toEqual([
    'end: none → Jan 1, 2027',
    'party: D → R',
    'sources: +2 −1',
    'boundary is current: true → false',
  ])
})

test('summarize, total', () => {
  const counts = { area: { added: 1 }, term: { changed: 1, added: 12 }, person: { added: 10, removed: 2 } }
  expect(summarize(counts)).toBe('12 terms added, 1 term changed, 10 people added, 2 people removed, 1 area added')
  expect(total(counts)).toBe(26)
})

test('tidy folds a new person into their term', () => {
  const change = (id: number, entity: Change['entity'], op: Change['op'], person_id: string | null): Change => ({
    id, entity, op, person_id, key: String(id), area_id: null, area: null, person: null, title: null, fields: {},
    commit: { sha: 'abc', date: '2026-12-19T00:00:00Z', subject: 'x', url: '' },
  })
  const changes = [
    change(1, 'area', 'added', null),
    change(2, 'person', 'added', 'pam-johnson'),
    change(3, 'person', 'changed', 'craig-guy'),
    change(4, 'term', 'added', 'pam-johnson'),
  ]
  expect(tidy(changes).map(c => c.id)).toEqual([4, 3, 1])
})
