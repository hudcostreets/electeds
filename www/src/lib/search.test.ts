import { expect, test } from 'vitest'
import type { OmnibarEntry } from 'use-kbd'
import { matcher, shortNames } from './search'

test('shortNames: legislative and congressional districts, on any map', () => {
  expect([
    'New Jersey Legislative District 31',
    'New Jersey Legislative District 31, 2001 map',
    'New Jersey Congressional District 8',
    'Atlantic County Commissioner District 4',
    'Jersey City',
  ].map(shortNames)).toEqual([['LD31'], ['LD31'], ['CD8'], [], []])
})

test('matcher: "ld 31" and "ld31" find a district by its short name; an exact short name comes first', () => {
  const place = (name: string): OmnibarEntry => ({ id: name, label: name, keywords: shortNames(name), handler: () => {} })
  const search = matcher(['Fairfield', 'New Jersey Legislative District 13', 'New Jersey Legislative District 3', 'New Jersey Legislative District 31', 'New Jersey Congressional District 3'].map(place))
  const find = (q: string) => search(q, { offset: 0, limit: 10 }).entries.map(e => e.label)
  expect(['ld 31', 'LD31', 'ld 3', 'cd 3', 'district 3'].map(find)).toEqual([
    ['New Jersey Legislative District 31'],
    ['New Jersey Legislative District 31'],
    ['New Jersey Legislative District 3', 'New Jersey Legislative District 13', 'New Jersey Legislative District 31'],
    ['New Jersey Congressional District 3'],
    // Those with the query in their names first.
    ['New Jersey Legislative District 3', 'New Jersey Legislative District 31', 'New Jersey Congressional District 3', 'New Jersey Legislative District 13'],
  ])
})
