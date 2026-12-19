# electeds

**https://electeds.hccs.dev**

![Electeds preview card: a map of New Jersey's counties](https://electeds.hccs.dev/og/home.png)

A shared database of **elected officials**: who held which seat, when, and what area each seat represents, with a site to browse it. Other projects (e.g. [household-vehicles], [crashes]) join their data against it for "stats during X's time in office" (crashes, vehicle ownership, auto debt) and "who represents this place".

## Architecture

- **Seed files** (YAML, [`data/`]) are the source of truth: hand-curated and reviewed as git diffs, with sources and a `basis` on each term. Format: [`data/README.md`].
- **`electeds` CLI** (Python, [`electeds/`]) checks the seeds and renders `build/seed.sql`, which drops every table, recreates it from [`schema.sql`], and loads the rows, plus a changelog diffed from git history.
- **D1** (SQLite on Cloudflare) serves the data, through a **Worker** ([`src/index.ts`]) with two hosts:
  - https://electeds-api.hccs.dev: read-only JSON ([Hono], [`src/api.ts`]).
  - https://electeds.hccs.dev: the site ([`www/`]; React, built to `dist/`), and the same API under `/api/`. The Worker sets each page's title, description and preview image, and draws those images on request (`/og/<page path>.png`, [`src/og/`]).

D1 is a derived artifact, rebuilt from the seeds on every deploy rather than edited in place, so schema changes need no migrations. Git history is the change record (D1's own [Time Travel] is point-in-time restore for 30 days, not a log), and the build turns it into one: `electeds build` loads the seeds at every commit that touched `data/`, diffs each against the one before, and loads the result into `commits` and `changes`, served at `/changes`.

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
| `commits`, `changes` | changelog: each commit to `data/`, and each entity it added, removed or changed (`fields`: JSON, `{field: [old, new]}` for changes) |

Dates are `YYYY-MM-DD`; windows are half-open, `[start_date, end_date)`. A term with an unknown start counts as in effect from `observed_on`, the date a source confirmed it.

## Endpoints

| path | returns |
|---|---|
| `/health` | liveness |
| `/areas` | every area: id, kind, name, parent, page path |
| `/areas/:id` | the area, its ancestors and children, and the terms of seats in scope, with their officer roles |
| `/people` | everyone, each with the seat that best identifies them (current, else next, else last) |
| `/people/:id` | a person, with all their terms (and each term's sources) and roles |
| `/turnover` | terms that start or end between `from` (default: today) and `to` (default: 90 days later); `area` limits it to that area and everything under it |
| `/commits` | commits in the changelog, newest first, with how many changes each made; same `area`, `person`, `entity` filters as `/changes` |
| `/changes` | changelog, newest first: each added / removed / changed area, office, seat, person, term or role, with its commit |

`/areas/:id` params:
- `at=YYYY-MM-DD` (default: today, UTC), or `at=all` for every term, past and future.
- `scope=within` (default): seats representing the area or anything inside it (a county's district seats too). `scope=covering`: seats representing the area or anything containing it (who represents a district).

`/changes` params: `area` (that area and everything under it), `person`, `entity` (`area` \| `office` \| `seat` \| `person` \| `term` \| `role`), `sha` (one commit), `limit` (default 100, max 1000), `before` (the previous page's `next`).

```bash
curl 'https://electeds-api.hccs.dev/areas/34017'                                     # Hudson County officials, today
curl 'https://electeds-api.hccs.dev/areas/34017?at=2027-01-02'                       # after the Jan 1 changeover
curl 'https://electeds-api.hccs.dev/areas/34017-commissioner-district-5?scope=covering'
curl 'https://electeds-api.hccs.dev/people/nick-veliky'
curl 'https://electeds-api.hccs.dev/changes?area=34017&entity=term'                  # Hudson term edits, newest first
```

## Data

All 21 NJ counties' commissioners, county executives and sheriffs (as of 2026-12-16, including Jan 1, 2027 changes), and the commissioner districts of the three districted counties (Atlantic, Essex, Hudson). The mayors and councils of Hudson County's 12 towns, with their wards (as of 2026-12-19). See [`data/README.md`].

## Local development

```bash
pnpm install
spd                    # Python venv (or: uv sync)
pnpm seed:local        # electeds build → build/seed.sql → local D1 (tables + rows)
pnpm worker            # API (`/api/`) and preview images, on http://localhost:7450; also the last `pnpm build` of the site
pnpm dev               # the site, live-reloading, on http://localhost:7451 (proxies to the Worker)
```

`electeds check` validates the seeds; `electeds changes` prints the changelog (`-n 3`: the last 3 commits); `pytest` and `pnpm test` run the tests. Re-run `pnpm seed:local` after editing `data/` or `schema.sql`; the changelog covers committed edits only.

The changelog loads every past commit's seeds with the current code, so a seed-format change must keep older commits loading (the build fails if they don't). It also needs full history: CI checks out with `fetch-depth: 0`, and `electeds build -H` skips the changelog where there's no clone.

After adding areas, run `electeds shapes`: it rewrites [`www/public/geo/areas.json`] (the outlines behind the site's maps and preview images) from a sibling [household-vehicles] clone, which builds them from Census TIGER, NJOGIS ward lines and Hudson County GIS. It lists areas it found no outline for; their pages show the surrounding area instead.

## Deploying

[`wrangler.toml`] declares everything deployed: the Worker, the site's files, the D1 binding, the two custom domains (wrangler creates their DNS records), and logs. CI ([`.github/workflows/ci.yml`]) tests every push; on `main` it runs `pnpm run deploy` (build the site, `wrangler deploy`), then `pnpm seed:remote` to rebuild D1, then a smoke test.

CI deploys once the repo has a Cloudflare API token (secret `CLOUDFLARE_API_TOKEN`) and the HCCS account id (variable `CLOUDFLARE_ACCOUNT_ID`). The token (account-owned, "electeds deploy") has, on the HCCS account: Workers Scripts Edit, D1 Edit, Account Settings Read; on the `hccs.dev` zone: Workers Routes Edit, DNS Edit, Zone Read.

To recreate from scratch (e.g. in another account): remove `database_id` from `wrangler.toml`, then `wrangler deploy` creates the D1 database and binds it; put its id back in `wrangler.toml` (`wrangler d1 list`), then `pnpm seed:remote`.

## Open questions

- **Office types**: `offices.type` is free text so far (`county_commissioner`, `county_executive`, `sheriff`, `mayor`, `municipal_council`, `municipal_commission`); settle on a list as more levels arrive (`us_senator`, `us_rep`, `governor`, `state_senator`, `state_assembly`, …).
- **Redistricting**: a district whose lines change is probably a new area (e.g. with a vintage suffix), with seats moving to it; not needed until historical districts are loaded.
- **Boundaries**: the site has simplified outlines, good for locator maps but not for deciding which district a point near a line is in. A point lookup needs full-resolution polygons. Atlantic's and Essex's commissioner districts have no outline yet.
- **Term starts**: most current terms have only `observed_on`; backfill `start` from election results / swearing-in records.

[household-vehicles]: https://github.com/hudcostreets/household-vehicles
[crashes]: https://github.com/hudcostreets/njdot
[Hono]: https://hono.dev
[`data/`]: data
[`data/README.md`]: data/README.md
[`electeds/`]: electeds
[`src/index.ts`]: src/index.ts
[`src/api.ts`]: src/api.ts
[`src/og/`]: src/og
[`www/`]: www
[`www/public/geo/areas.json`]: www/public/geo/areas.json
[`schema.sql`]: schema.sql
[`wrangler.toml`]: wrangler.toml
[`.github/workflows/ci.yml`]: .github/workflows/ci.yml
[Time Travel]: https://developers.cloudflare.com/d1/reference/time-travel/
