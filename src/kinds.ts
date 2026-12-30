/** Kinds of area, in words. */

export const KIND: Record<string, string> = {
  state: 'State',
  county: 'County',
  muni: 'Municipality',
  ward: 'Ward',
  commissioner_district: 'Commissioner district',
  legislative_district: 'Legislative district',
  congressional_district: 'Congressional district',
  port_district: 'Port District',
  states: 'Two states',
  transportation_district: 'Transportation district',
}

export const KIND_PLURAL: Record<string, string> = {
  county: 'Counties',
  muni: 'Towns',
  ward: 'Wards',
  commissioner_district: 'Commissioner districts',
  legislative_district: 'Legislative districts',
  congressional_district: 'Congressional districts',
  port_district: 'Port Districts',
  transportation_district: 'Transportation districts',
}

/** The order to list an area's parts in. */
const ORDER = ['county', 'muni', 'ward', 'commissioner_district', 'congressional_district', 'legislative_district']
export const byKind = (a: string, b: string): number => ORDER.indexOf(a) - ORDER.indexOf(b)

/** A state's districts: they cross county lines, and some are tiny on a map of the state. */
export const STATE_DISTRICTS = ['congressional_district', 'legislative_district']

/** Districts that cross the lines of the places in them; a ward is part of one town. The Port District crosses states;
 * the MTA's district is New York's. */
export const DISTRICTS = ['commissioner_district', ...STATE_DISTRICTS, 'port_district', 'transportation_district']

/** An area New Jersey shares with New York (the two states together, the Port District), whose seeds are in `data/nynj/`. */
export const interstate = (id: string) => id === 'nynj' || id.startsWith('nynj-')
