/** Matching the omnibar's query to places and people, locally. */
import type { EndpointPagination, OmnibarEntry } from 'use-kbd'

/** "cedeno" finds "Cedeño". */
const fold = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()

/** What a district goes by for short, to search by: "LD31" (which "ld 31" finds too), "CD8". */
const SHORT: [RegExp, string][] = [[/Legislative District (\d+)\b/, 'LD'], [/Congressional District (\d+)\b/, 'CD']]
export const shortNames = (name: string): string[] =>
  SHORT.flatMap(([re, prefix]) => { const n = name.match(re)?.[1]; return n ? [`${prefix}${n}`] : [] })

/** Every word must match; a name or short name that is the query comes first, then names that start with it. */
export function matcher(entries: OmnibarEntry[]) {
  const folded = entries.map(entry => ({
    entry,
    label: fold(entry.label),
    keys: new Set((entry.keywords ?? []).map(k => fold(k).replace(/\s+/g, ''))),
    all: fold([entry.label, entry.description, ...(entry.keywords ?? [])].join(' ')),
  }))
  return (query: string, { offset, limit }: EndpointPagination) => {
    const q = fold(query.trim())
    const words = q.split(/\s+/)
    const rank = ({ label, keys }: typeof folded[number]) =>
      label === q || keys.has(q.replace(/\s+/g, '')) ? 0 : label.startsWith(q) ? 1 : label.includes(q) ? 2 : 3
    const hits = folded
      .filter(({ all }) => words.every(w => all.includes(w)))
      .sort((a, b) => rank(a) - rank(b))
    return { entries: hits.slice(offset, offset + limit).map(h => h.entry), total: hits.length }
  }
}
