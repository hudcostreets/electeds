/** People's accounts elsewhere: each platform's name, a handle's URL there, and how to write the handle. The platforms
 * and their order are `electeds/socials.py`'s, which checks each handle's form. */

const at = (h: string) => `@${h}`

/** `show`: a handle as a link's text, if it reads as one (a YouTube channel's id doesn't). */
export const PLATFORMS: Record<string, { name: string, url: (h: string) => string, show: (h: string) => string | null }> = {
  x: { name: 'X', url: h => `https://x.com/${h}`, show: at },
  bluesky: { name: 'Bluesky', url: h => `https://bsky.app/profile/${h}`, show: at },
  instagram: { name: 'Instagram', url: h => `https://www.instagram.com/${h}/`, show: at },
  facebook: { name: 'Facebook', url: h => `https://www.facebook.com/${h}`, show: h => h },
  threads: { name: 'Threads', url: h => `https://www.threads.net/@${h}`, show: at },
  tiktok: { name: 'TikTok', url: h => `https://www.tiktok.com/@${h}`, show: at },
  // A channel's id ("UC…"), or its @handle.
  youtube: { name: 'YouTube', url: h => h.startsWith('@') ? `https://www.youtube.com/${h}` : `https://www.youtube.com/channel/${h}`, show: h => h.startsWith('@') ? h : null },
  linkedin: { name: 'LinkedIn', url: h => `https://www.linkedin.com/in/${h}`, show: h => h },
}

const ORDER = Object.keys(PLATFORMS)

export interface Social {
  /** `x`, `bluesky`, `instagram`, `facebook`, `threads`, `tiktok`, `youtube` or `linkedin`. */
  platform: string
  /** As the platform's URLs spell it; YouTube: a channel's id or its @handle. */
  handle: string
  url: string
}

/** Rows of `socials` (in each platform's order) as `Social`s, in `PLATFORMS` order. */
export const socials = (rows: { platform: string, handle: string }[]): Social[] =>
  rows
    .filter(r => r.platform in PLATFORMS)
    .map((r, i) => ({ ...r, i }))
    .sort((a, b) => ORDER.indexOf(a.platform) - ORDER.indexOf(b.platform) || a.i - b.i)
    .map(({ platform, handle }) => ({ platform, handle, url: PLATFORMS[platform].url(handle) }))
