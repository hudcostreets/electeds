# electeds

A shared database of **elected officials**: who held which seat, when, and what area each seat represents. Other projects (e.g. [household-vehicles], [crashes]) join their data against it for "stats during X's time in office" (crashes, vehicle ownership, auto debt) and "who represents this place".

## Architecture

- **Seed files** (YAML, [`data/`]) are the source of truth: hand-curated and reviewed as git diffs, with sources and a `basis` on each term. Format: [`data/README.md`].
- **`electeds` CLI** (Python, [`electeds/`]) checks the seeds and renders `build/seed.sql`, which drops every table, recreates it from [`schema.sql`], and loads the rows.
- **D1** (SQLite on Cloudflare) serves the data, through a **Worker** ([Hono], [`src/index.ts`]) with read-only JSON endpoints.

D1 is a derived artifact, rebuilt from the seeds on every deploy rather than edited in place, so schema changes need no migrations. Git history is the change record: D1's own ([Time Travel]) is point-in-time restore for 30 days, not a log.

## Schema

[`schema.sql`]:

| table | one row per |
|---|---|
| `areas` | state, county, muni (Census GEOID), or non-Census district (commissioner district, ward, …), with `parent_id` |
| `people` | person; external ids (Bioguide, Ballotpedia, Wikidata) and photo when known |
| `offices` | elected body or position in a jurisdiction (e.g. Hudson County's Board of County Commissioners) |
| `seats` | seat on an office, and the area it represents; at-large pools are one seat with `members` > 1 |
| `terms` | person × seat × dates, with party, `basis` (`official` \| `secondary`) and notes |
| `roles` | officer role on a body (Director, Chair, …) for a period |
| `sources`, `term_sources` | URLs backing each term |

Dates are `YYYY-MM-DD`; windows are half-open, `[start_date, end_date)`. A term with an unknown start counts as in effect from `observed_on`, the date a source confirmed it.

## Endpoints

| path | returns |
|---|---|
| `/health` | liveness |
| `/areas/:id` | the area, its ancestors and children, and the terms of seats in scope, with their officer roles |
| `/people/:id` | a person, with all their terms (and each term's sources) and roles |

`/areas/:id` params:
- `at=YYYY-MM-DD` (default: today, UTC), or `at=all` for every term, past and future.
- `scope=within` (default): seats representing the area or anything inside it (a county's district seats too). `scope=covering`: seats representing the area or anything containing it (who represents a district).

```bash
curl 'localhost:7450/areas/34017'                                     # Hudson County officials, today
curl 'localhost:7450/areas/34017?at=2027-01-02'                       # after the Jan 1 changeover
curl 'localhost:7450/areas/34017-commissioner-district-5?scope=covering'
curl 'localhost:7450/people/nick-veliky'
```

## Data

All 21 NJ counties' commissioners, county executives and sheriffs (as of 2026-12-16, including Jan 1, 2027 changes), and the commissioner districts of the three districted counties (Atlantic, Essex, Hudson). See [`data/README.md`].

## Local development

```bash
pnpm install
spd                    # Python venv (or: uv sync)
pnpm seed:local        # electeds build → build/seed.sql → local D1 (tables + rows)
pnpm dev               # http://localhost:7450
```

`electeds check` validates the seeds; `pytest` runs the tests. Re-run `pnpm seed:local` after editing `data/` or `schema.sql`.

## Deploying

Not deployed yet.

## Open questions

- **Office types**: `offices.type` is free text so far (`county_commissioner`, `county_executive`, `sheriff`); settle on a list as more levels arrive (`us_senator`, `us_rep`, `governor`, `state_senator`, `state_assembly`, `mayor`, `council`, …).
- **Redistricting**: a district whose lines change is probably a new area (e.g. with a vintage suffix), with seats moving to it; not needed until historical districts are loaded.
- **Boundaries**: areas carry a `boundary_url`, not polygons. Serve simplified polygons (R2 / static) when a consumer needs them.
- **Term starts**: most current terms have only `observed_on`; backfill `start` from election results / swearing-in records.

[household-vehicles]: https://github.com/hudcostreets/household-vehicles
[crashes]: https://github.com/hudcostreets/njdot
[Hono]: https://hono.dev
[`data/`]: data
[`data/README.md`]: data/README.md
[`electeds/`]: electeds
[`src/index.ts`]: src/index.ts
[`schema.sql`]: schema.sql
[Time Travel]: https://developers.cloudflare.com/d1/reference/time-travel/
