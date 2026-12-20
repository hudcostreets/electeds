/** The State's public address finder (NJOGIS): no key, NJ addresses only, matched to address points where it has them. */
const GEOCODER = 'https://geo.nj.gov/arcgis/rest/services/Tasks/NJ_Geocode/GeocodeServer'

export interface Suggestion { text: string, magicKey: string }
export interface Place { address: string, lat: number, lon: number }

interface Candidate {
  address: string
  score: number
  location: { x: number, y: number }
  attributes: { Addr_type: string }
}

async function get<T>(op: string, params: Record<string, string>, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${GEOCODER}/${op}?${new URLSearchParams({ ...params, f: 'json' })}`, { signal })
  if (!res.ok) throw new Error(`The State’s address finder isn’t answering (HTTP ${res.status})`)
  const body = await res.json()
  if (body.error) throw new Error(`The State’s address finder isn’t answering (${body.error.message})`)
  return body
}

export const suggest = (text: string, signal: AbortSignal) =>
  get<{ suggestions?: Suggestion[] }>('suggest', { text, maxSuggestions: '6' }, signal).then(r => r.suggestions ?? [])

/** A matched spot, not somewhere along a street or in a ZIP code. */
const EXACT = ['PointAddress', 'Subaddress', 'StreetAddress', 'StreetInt']
const MIN_SCORE = 85

export function exact(candidates: Candidate[]): Place[] {
  return candidates
    .filter(c => EXACT.includes(c.attributes.Addr_type) && c.score >= MIN_SCORE)
    .map(c => ({ address: c.address.replace(', New Jersey,', ', NJ'), lat: c.location.y, lon: c.location.x }))
}

/** The spots an address could be; none if it's only matched to a street or a town. */
export const find = (text: string, magicKey?: string) =>
  get<{ candidates: Candidate[] }>('findAddressCandidates', {
    SingleLine: text, ...(magicKey && { magicKey }), outSR: '4326', outFields: 'Addr_type', maxLocations: '5',
  }).then(r => exact(r.candidates))
