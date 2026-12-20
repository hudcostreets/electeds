# NJ legislators, governor and members of Congress

**Done 2026-12-20.** How it ended up is below; the first part is the original request.

From household-vehicles, 2026-12-19. It has a page per official and per jurisdiction, and wants to read all its officials from this DB instead of its own snapshot (`www/public/data/electeds_34.json`, built by `hhvs/electeds.py`).

## What's missing here

The DB has all 21 counties and Hudson's 12 towns. household-vehicles also shows these, which it would lose by switching today:

| who | seats | what household-vehicles has now |
|---|---|---|
| NJ Senate | 40 (one per legislative district) | only Hudson's 4 districts (29, 31, 32, 33) |
| NJ General Assembly | 80 (two per district) | only Hudson's 4 districts |
| Governor and Lieutenant Governor | 1 each | governor only |
| US House | 12 | all, from congress-legislators |
| US Senate | 2 | both, from congress-legislators |

Its legislators come from Hudson County's precinct layer, so they're names only: no term dates, and nothing outside Hudson.

## What was built

1. **Legislative districts** (40): `34-ld-<n>`, `kind: legislative_district`, parent `34`, page `/nj/legislative-district-<n>`. **Congressional districts** (12): `34-cd-<n>`, `kind: congressional_district`. Both have the Census GEOID as `geoid` (a new column, filled for every state, county and town too), since it's unique only within a kind.
2. **Seeds**: `data/34/legislature.yml` (120 legislators, 64 leadership titles), `data/34/congress.yml` (14 members, plus the three taking office 2027-01-03), `data/34/state.yml` (governor; lieutenant governor, who changed in fall 2026), and `data/people.yml` (Wikidata ids; Bioguide ids and portraits for Congress). Every term has a `start`.
3. **Boundaries** from the State's own layers, checked against the Legislature's list of towns and the official 2026 results by town. `/point` and `scope=overlapping` cover both kinds.
4. **`electeds compare`** checks the seeds against the Legislature's roster and [congress-legislators]. It replaces the `ingest/` stubs: hand-kept seeds with a check, rather than scripts that write them, because start dates, names and upcoming changes need research the sources don't have.
5. **Site**: the state page lists every district with its members; a page per district, with the counties and towns it covers; `/find` adds New Jersey and U.S. Congress sections; small districts get zoomed-in maps.

Not done: past terms (before each current member's), and contact details.

## For household-vehicles

- `/areas/34` still returns every current term in the state in one request: 380 terms, 272 KB (about 22 KB compressed).
- Office types: `governor`, `lieutenant_governor`, `state_senate`, `state_assembly`, `us_senate`, `us_house`. Seats in Congress have jurisdiction `34`.
- Match a district to Census data by `kind` and `geoid`, not by id.
- One person can have two seats (Brian P. Stack is Union City's mayor and District 33's senator), and more than one leadership title in an office.

[congress-legislators]: https://github.com/unitedstates/congress-legislators
