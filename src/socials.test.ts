import { expect, test } from 'vitest'
import { socials } from './socials'

test('socials: in PLATFORMS order, each platform’s as given; URLs by platform; unknown platforms left out', () => {
  expect(socials([
    { platform: 'youtube', handle: 'UC6FlymqNS1VettnVZa7goPA' },
    { platform: 'youtube', handle: '@SenatorBooker' },
    { platform: 'x', handle: 'SenBooker' },
    { platform: 'myspace', handle: 'tom' },
    { platform: 'bluesky', handle: 'corybooker.com' },
    { platform: 'x', handle: 'CoryBooker' },
  ])).toEqual([
    { platform: 'x', handle: 'SenBooker', url: 'https://x.com/SenBooker' },
    { platform: 'x', handle: 'CoryBooker', url: 'https://x.com/CoryBooker' },
    { platform: 'bluesky', handle: 'corybooker.com', url: 'https://bsky.app/profile/corybooker.com' },
    { platform: 'youtube', handle: 'UC6FlymqNS1VettnVZa7goPA', url: 'https://www.youtube.com/channel/UC6FlymqNS1VettnVZa7goPA' },
    { platform: 'youtube', handle: '@SenatorBooker', url: 'https://www.youtube.com/@SenatorBooker' },
  ])
})
