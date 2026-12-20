import { expect, test } from 'vitest'
import { exact } from './geocode'

const candidate = (address: string, Addr_type: string, score: number) =>
  ({ address, score, location: { x: -74.043117, y: 40.717746 }, attributes: { Addr_type } })

test('exact: addresses and corners, not streets or poor matches', () => {
  expect(exact([
    candidate('280 Grove Street, Jersey City, New Jersey, 07302', 'PointAddress', 100),
    candidate('Grove Street, Jersey City, New Jersey, 07302', 'StreetName', 100),
    candidate('Washington Street & 4th Street, Hoboken, New Jersey, 07030', 'StreetInt', 92),
    candidate('280 Grove Avenue, Edison, New Jersey, 08820', 'PointAddress', 79.5),
  ])).toEqual([
    { address: '280 Grove Street, Jersey City, NJ 07302', lat: 40.717746, lon: -74.043117 },
    { address: 'Washington Street & 4th Street, Hoboken, NJ 07030', lat: 40.717746, lon: -74.043117 },
  ])
})
