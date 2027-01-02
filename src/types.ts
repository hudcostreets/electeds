/** API response shapes, shared by the Worker and the site (`www/`). */

import type { Social } from './socials'

export interface Area {
  id: string
  kind: string
  name: string
  parent_id: string | null
  /** Page path, without the leading slash: `nj/hudson/jersey-city/ward-e`. */
  path: string
  /** Census GEOID, unique only within a kind: Salem County and Legislative District 33 are both `34033`. */
  geoid: string | null
  boundary_url: string | null
  boundary_current: number | null
  /** When it came into use (an earlier map's district: the day members elected on that map took office); null: always. */
  start_date: string | null
  /** When the next map's members took office; null: in use. */
  end_date: string | null
  notes: string | null
}

export type AreaRef = Pick<Area, 'id' | 'name' | 'path'>
export type AreaSummary = Pick<Area, 'id' | 'kind' | 'name' | 'parent_id' | 'path' | 'geoid' | 'start_date' | 'end_date'>

export interface Role {
  role: string | null
  title: string | null
  start_date: string | null
  end_date: string | null
  observed_on: string | null
}

export interface PersonRef {
  id: string
  /** Their full name, as official records give it: "Declan J. O'Scanlon, Jr.". */
  name: string
  /** Their page is `/<handle>`: their short name's slug ('declan-oscanlon'), or their id where others go by the same. */
  handle: string
  /** What lists call them: their short name, or their full name where others go by the same ('Donald M. Payne Jr.'). */
  label: string
  /** What they go by: 'Declan O'Scanlon', 'Donald Payne'. */
  short_name: string
  /** For short labels: "Watson Coleman". */
  last_name: string
  /** Our cropped copy of their photo (320×400, or smaller). Its credit and license are on their page. */
  headshot_url: string | null
  /** Their English Wikipedia article, if Wikidata knows one. */
  wikipedia_url: string | null
  ballotpedia_url: string | null
}

/** Where to write or call: an office, in the other sense. Phones look like '(201) 795-6001 ext. 6008'. */
export interface Location {
  /** 'District office', 'Washington office', 'Mobile', 'Clerk of the Board'; null when it's just their number. */
  label: string | null
  address: string | null
  phone: string | null
  fax: string | null
}

/** Public contact details, as the government (or Congress's data) publishes them for reaching an official or office. */
export interface Contact {
  /** Their page on the government's site, or the office's. */
  web: string | null
  email: string | null
  /** A web contact form. */
  form: string | null
  locations: Location[]
  /** Where these were read. */
  sources: string[]
  /** When they were last checked against `sources`. */
  checked: string
  notes: string | null
}

/** An office or a person, by name. */
export interface Named {
  id: string
  name: string
}

/** A person, by name, with what a link to their page needs. */
export type PersonName = Pick<PersonRef, 'id' | 'name' | 'handle' | 'label'>

/** How an appointee got their seat. */
export interface Appointment {
  /**
   * The office that appoints them ("Governor of New Jersey"), or the body that hires them: their term's own, else their
   * seat's. Null: not known (an acting holder's), or an ex officio seat.
   */
  by: Named | null
  /** An ex officio seat's office: they sit by virtue of holding it ("Commissioner of Transportation"). */
  ex_officio: Named | null
  /** Who held it when they were nominated (else confirmed, else took office). */
  appointer: Named | null
  /** The body that consents ("New Jersey Senate"); null: none. */
  confirmed_by: Named | null
  nominated_on: string | null
  confirmed_on: string | null
  /** When the fixed term is (or was) due to end; appointees often serve past it, until a successor takes office. */
  expires: string | null
}

/** When a term (or role) is in effect; `observed_on` stands in for an unknown start. */
export type Window = Pick<Role, 'start_date' | 'end_date' | 'observed_on'>

/** How a seat is filled. */
export type Selection = 'elected' | 'appointed' | 'ex_officio' | 'hired'

export interface Term extends Window {
  id: number
  person: PersonRef
  /** "Hudson County Commissioner, District 5" */
  title: string
  party: string | null
  /**
   * When the holder's unbroken service in the office began, across its seats: a House member's districts as redrawn
   * each decade, say, where `start_date` is when this term (on this map) began. Null if unknown.
   */
  since: string | null
  basis: string
  notes: string | null
  /** Holds the seat without its regular appointment or election: designated (an acting prosecutor), or by succession. */
  acting: boolean
  /** An appointed, ex officio or hired seat's term, a vacancy filled by appointment, or an acting holder's; null for an elected term. */
  appointment: Appointment | null
  /** `contact`: the body's own (its page, its clerk). */
  office: { id: string, type: string, name: string, jurisdiction_id: string, jurisdiction: AreaRef, contact: Contact | null }
  /** `position`: its place in its office's list of seats in the seeds, which orders a board's seats. */
  seat: { id: string, label: string, members: number, position: number, area_id: string, area: AreaRef, selection: Selection }
  roles: Role[]
  /** The holder's, in this office (the same for each of their terms in it). */
  contact: Contact | null
  sources?: string[]
}

/**
 * `within`: seats representing the area or anything inside it. `covering`: the area or anything containing it.
 * `overlapping`: those, and the districts the area is at least partly in.
 */
export type Scope = 'within' | 'covering' | 'overlapping'

/** A district and a place that overlap, seen from either one. `share`: of the place's extent that's in the district. */
export type Overlap = AreaRef & Pick<Area, 'kind' | 'start_date' | 'end_date'> & { share: number }

export interface AreaResponse {
  area: Area
  ancestors: Area[]
  children: Area[]
  /** A place's districts, or a district's places; largest share first. */
  overlaps: Overlap[]
  at: string | null
  scope: Scope
  terms: Term[]
}

export interface PointResponse {
  lat: number
  lon: number
  at: string | null
  /** How close a line counts as near, in metres. */
  margin: number
  /** The areas the point is in, broadest first. */
  areas: Area[]
  /** Areas just across a line from it, nearest first: check which side the point is really on. */
  near: { area: Area, meters: number }[]
  terms: Term[]
}

export interface Person extends PersonRef {
  bioguide_id: string | null
  ballotpedia: string | null
  wikidata: string | null
  /** English Wikipedia article title. */
  wikipedia: string | null
  /** The original. */
  photo_url: string | null
  /** The page the photo and its license are on. */
  photo_source: string | null
  photo_credit: string | null
  /** `public domain`, `CC BY-SA 4.0`, … */
  photo_license: string | null
  /** Null for the public domain. */
  photo_license_url: string | null
  notes: string | null
  /** Their accounts elsewhere, by platform (`src/socials.ts`), each platform's in the order the seeds give. */
  socials: Social[]
}

export interface PersonResponse {
  person: Person
  /** Others who go by the same name: Donald M. Payne, for Donald M. Payne Jr. */
  namesakes: PersonSummary[]
  terms: Term[]
  /** The terms of those they appointed (as of when they were nominated), whether or not still in office. */
  appointees: Term[]
}

export interface PersonSummary extends PersonRef {
  party: string | null
  /** Their current seat (else the next, else the last). */
  title: string
  area: AreaRef
  status: Status
}

export interface TurnoverResponse {
  from: string
  to: string
  terms: Term[]
}

export interface Commit {
  sha: string
  date: string
  subject: string
  url: string
}

export type Op = 'added' | 'removed' | 'changed'
export type Entity = 'area' | 'office' | 'seat' | 'person' | 'term' | 'role'

export interface Change {
  id: number
  commit: Commit
  op: Op
  entity: Entity
  key: string
  area_id: string | null
  person_id: string | null
  area: AreaRef | null
  person: PersonName | null
  /** The seat or office involved, if it still exists: "Hudson County Commissioner, District 5". */
  title: string | null
  /** added / removed: the entity's fields; changed: `{field: [old, new]}`. */
  fields: Record<string, unknown>
}

export interface ChangesResponse {
  changes: Change[]
  next: number | null
}

export interface CommitsResponse {
  commits: (Commit & { counts: Partial<Record<Entity, Partial<Record<Op, number>>>> })[]
}

export type Status = 'current' | 'upcoming' | 'unconfirmed' | 'past'
