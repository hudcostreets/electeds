# electeds

Cross-project shared resource for **elected officials** with their
tenures. Other projects (e.g. [household-vehicles], [crashes]) join
their data against this DB to surface "stats during X's time in
office" — crashes-during-tenure, vehicle-ownership-during-tenure, and
similar.

[household-vehicles]: https://github.com/hudcostreets/household-vehicles
[crashes]: https://github.com/hudcostreets/njdot

## Architecture

- **D1** SQLite DB on Cloudflare hosting the schema below.
- **CFW** (Hono) HTTP API exposing read endpoints for downstream
  consumers.
- Ingest scripts (Python, under `ingest/`) populate the DB.

## Schema

| table     | role                                                |
|-----------|-----------------------------------------------------|
| officials | one row per person — name + stable identifiers      |
| terms     | one row per (office, jurisdiction, date-range) held |
| sources   | provenance for ingested batches                     |

`terms.jurisdiction_geoid` matches Census FIPS where applicable
(2-char state, 5-char county, 7-char place). NULL for federal.

See `migrations/0001_init.sql`.

## Endpoints

| method | path                          | use                                    |
|--------|-------------------------------|----------------------------------------|
| GET    | `/health`                     | liveness                               |
| GET    | `/by-geoid/:geoid`            | all terms (current + historical)       |
| GET    | `/by-geoid/:geoid?at=YYYY-MM-DD` | terms active on that date           |
| GET    | `/officials/:id`              | one official + all their terms         |

A write API is intentionally absent; ingest goes through `wrangler d1
execute --file=...` for now.

## Local development

```bash
pnpm install
wrangler d1 create electeds          # one-time; copy database_id into wrangler.toml
pnpm migrate:local
pnpm dev                             # http://localhost:8787

curl http://localhost:8787/health
curl http://localhost:8787/by-geoid/34
```

## Open questions

- Office types: free-form text vs enum? (probably enum once the set
  stabilizes — `us_senator`, `us_rep`, `governor`, `state_senator`,
  `state_rep`, `mayor`, `councilmember`, …)
- Term overlap: dual-officeholders (e.g. governor → senator midstream).
- Multi-jurisdiction: ward-level seats (e.g. NJ legislative districts
  cross municipal boundaries) — current schema is one geoid per term.
- District remappings: state legislative district lines change after
  redistricting; encode as new term rows or a `term_history` table?
