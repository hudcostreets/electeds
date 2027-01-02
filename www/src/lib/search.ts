/** Matching the omnibar's query to places and people, locally. */
import type { EndpointPagination, OmnibarEntry } from 'use-kbd'

/** "cedeno" finds "Cedeño". */
const fold = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()

/**
 * What a district goes by for short, to search by: "LD31" (which "ld 31" finds too), "CD8". From a district's name, or
 * an official's title, so a senator whose page is their town's is still found by their district.
 */
const SHORT: [RegExp, string][] = [
  [/Legislative District (\d+)\b/, 'LD'],
  [/(?:Assembly Member|State Senator), District (\d+)\b/, 'LD'],
  [/Congressional District (\d+)\b/, 'CD'],
  [/Representative from New Jersey, District (\d+)\b/, 'CD'],
]
export const shortNames = (name: string): string[] =>
  [...new Set(SHORT.flatMap(([re, prefix]) => { const n = name.match(re)?.[1]; return n ? [`${prefix}${n}`] : [] }))]

/** Short names with the map they're on, to show why something matched: "LD31, 2001 map". */
export function shortNamesOnMap(name: string): string[] {
  const map = name.match(/, (\d{4} map)\b/)?.[1]
  return shortNames(name).map(s => map ? `${s}, ${map}` : s)
}

/** An entry, with what can say why it matched a query its label doesn't: most specific first. */
export type SearchEntry = OmnibarEntry & { why?: string[] }

/** About how much of a description shows before the omnibar cuts it off. */
const SHOWN = 24

/**
 * Every word must match; a name or short name that is the query comes first, then names that start with it. A hit whose
 * label and the start of its description don't show why it matched leads its description with what did: "LD31 · New
 * Jersey State Senator, District 31".
 */
export function matcher(entries: SearchEntry[]) {
  const folded = entries.map(entry => ({
    entry,
    label: fold(entry.label),
    description: fold(entry.description ?? ''),
    why: (entry.why ?? []).map(text => ({ text, folded: fold(text) })),
    keys: new Set((entry.keywords ?? []).map(k => fold(k).replace(/\s+/g, ''))),
    all: fold([entry.label, entry.description, ...(entry.keywords ?? []), ...(entry.why ?? [])].join(' ')),
  }))
  type Folded = typeof folded[number]
  const explain = (hit: Folded, words: string[]): OmnibarEntry => {
    const { why: _, ...entry } = hit.entry
    const rest = words.filter(w => !hit.label.includes(w))
    const shown = (w: string) => { const i = hit.description.indexOf(w); return i >= 0 && i < SHOWN }
    if (rest.every(shown)) return entry
    const why = hit.why.find(({ folded }) => rest.every(w => folded.includes(w))) ?? hit.why.find(({ folded }) => rest.some(w => folded.includes(w)))
    if (!why) return entry
    return { ...entry, description: entry.description ? `${why.text} · ${entry.description}` : why.text }
  }
  return (query: string, { offset, limit }: EndpointPagination) => {
    const q = fold(query.trim())
    const words = q.split(/\s+/)
    const rank = ({ label, keys }: Folded) =>
      label === q || keys.has(q.replace(/\s+/g, '')) ? 0 : label.startsWith(q) ? 1 : label.includes(q) ? 2 : 3
    const hits = folded
      .filter(({ all }) => words.every(w => all.includes(w)))
      .sort((a, b) => rank(a) - rank(b))
    return { entries: hits.slice(offset, offset + limit).map(h => explain(h, words)), total: hits.length }
  }
}
