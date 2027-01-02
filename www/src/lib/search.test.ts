import { expect, test } from 'vitest'
import type { OmnibarEntry } from 'use-kbd'
import { matcher, shortNames, shortNamesOnMap, type SearchEntry } from './search'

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

test('shortNames: from officials’ titles too, once each', () => {
  expect([
    'New Jersey State Senator, District 31',
    'Mayor of Union City and New Jersey State Senator, District 33',
    'Former New Jersey Assembly Member, District 31, 2001 map',
    'U.S. Representative from New Jersey, District 8',
    'Hudson County Commissioner, District 4',
  ].map(shortNames)).toEqual([['LD31'], ['LD33'], ['LD31'], ['CD8'], []])
  expect(shortNamesOnMap('New Jersey Legislative District 31, 2001 map')).toEqual(['LD31, 2001 map'])
})

test('matcher: a hit its label and the start of its description don’t explain leads with what matched', () => {
  const person = (label: string, name: string, title: string, area: string): SearchEntry => ({
    id: label, label, description: title, handler: () => {},
    keywords: [name, area, ...shortNames(area), ...shortNames(title)],
    why: [...new Set([...shortNamesOnMap(title), ...shortNamesOnMap(area), area, name])],
  })
  const search = matcher([
    person('Angela McKnight', 'Angela V. McKnight', 'New Jersey State Senator, District 31', 'New Jersey Legislative District 31'),
    person('Anthony Chiappone', 'Anthony Chiappone', 'Former New Jersey Assembly Member, District 31, 2001 map', 'New Jersey Legislative District 31, 2001 map'),
    person('Brian Stack', 'Brian P. Stack', 'Mayor of Union City and New Jersey State Senator, District 33', 'Union City'),
  ])
  const find = (q: string) => search(q, { offset: 0, limit: 10 }).entries.map(e => [e.label, e.description])
  expect(find('ld31')).toEqual([
    ['Angela McKnight', 'LD31 · New Jersey State Senator, District 31'],
    ['Anthony Chiappone', 'LD31, 2001 map · Former New Jersey Assembly Member, District 31, 2001 map'],
  ])
  // Stack's page is Union City's, but his title has his district.
  expect(find('ld 33')).toEqual([['Brian Stack', 'LD33 · Mayor of Union City and New Jersey State Senator, District 33']])
  // Shown already: in the label, or early in the description.
  expect(find('mcknight')).toEqual([['Angela McKnight', 'New Jersey State Senator, District 31']])
  expect(find('union city')).toEqual([['Brian Stack', 'Mayor of Union City and New Jersey State Senator, District 33']])
  // A middle initial only the full name has.
  expect(find('angela v.')).toEqual([['Angela McKnight', 'Angela V. McKnight · New Jersey State Senator, District 31']])
})
