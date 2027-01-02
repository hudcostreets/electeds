# D1: write only what changed

## Context

Every load of the `electeds` D1 rewrites whole tables:
- `pnpm seed:remote` runs on every push to `main` (`ci.yml`'s deploy job). `electeds/sql.py`'s `render` drops all 13 tables, recreates them and reinserts every row: about 24k rows plus their index entries, roughly 65k rows written per push, even when the push changed nothing in the seeds (e.g. "Rename the site").
- `pnpm leg:remote` (`leg.yml`: weekly when a source file changed, on pushes touching `electeds/leg.py` or `schema-leg.sql`, and on dispatch) drops and reloads the `leg_*` tables and `legislators`: about 386k rows plus index entries, roughly 1.3M rows written per run, though a refresh usually changes one session's files.

Measured from Cloudflare's D1 analytics in one-day windows (multi-week windows are sampled and misattribute bulk imports):

| day | rows written | runs that day |
|---|---:|---|
| 2026-12-22 | 2.79M | 2 `Legislative records`, 4 `CI` |
| 2026-12-29 | 1.23M | 1 `Legislative records`, 18 `CI` |
| 2026-12-30 | 0.28M | 10 `CI` |
| 2026-12-31 | 0.97M | 1 `Legislative records`, 1 `CI` |
| 2027-01-01 | 0.13M | 2 `CI` |

At December's pace that is about 10M rows a month for a 38 MB database. D1's included 50M rows written per billing cycle (the 24th to the 23rd) is shared by all 23 D1 databases on the HCCS Cloudflare account, including `crashes`' (a 6M-row data load, a 7M-row index) and `ctbk-gbfs`'s (re-indexes of 5–7M rows). It costs $0 today only because the account's total stays under 50M; past it, each million is $1. `electeds` alone uses about a fifth of the allowance, almost all of it rewriting unchanged rows.

## Requirements

1. **Skip unchanged loads.** Record what each load was built from (a SHA-256 of `build/seed.sql` / `build/leg.sql`, or of their inputs) in a small D1 table, e.g. `load_meta(name TEXT PRIMARY KEY, sha256 TEXT NOT NULL, loaded_at TEXT NOT NULL)`. Before loading, read it (`wrangler d1 execute --command … --json`; reads are nearly free, with 25B a month included) and skip when it matches. A push that doesn't touch the seeds then writes 0 rows.
2. **When something changed, write only the difference.** Per table, compare the new rows with the ones in D1 and emit `DELETE` for rows that are gone and `INSERT OR REPLACE` for rows that are new or changed, keyed by the table's primary key. Two ways to get the old rows:
   - read them back from D1 (about 24k rows for the seed tables and 386k for `leg`, cheap as reads), or
   - keep the last loaded build as an artifact and diff locally, as `crashes` does: its `api/scripts/d1-import.sh --inplace` fetches the `.db` a D1 was last loaded from (by a `source_md5` stamped in D1) and `api/scripts/d1-diff.py` diffs each table with SQLite `EXCEPT`. It also caps each `INSERT` batch at 90 KB (D1 rejects statements over 100 KB) and has a `--dry-run` that prints each table's delete/upsert counts.
3. **Schema changes fall back per table.** When a table's DDL differs from D1's (`sqlite_master.sql`), drop and recreate that table alone, then load it in full. Other tables still diff.
4. **Keys for tables that lack one.** These have no primary key, so a diff can't match their rows: `roles`, `contacts`, `leg_committee_seats`, `leg_bill_actions`, `leg_sponsors`, `leg_bill_subjects`. Give each a primary key (natural or synthetic, stable across builds), or diff them by full-row equality (delete rows not in the new set, insert rows not in the old).
5. **Report what a load wrote.** Print each table's deleted/upserted counts and the total `rows_written` from D1's response, so CI logs show it.

## Implementation notes

- Both `render` functions (`electeds/sql.py`, `electeds/leg.py`) currently emit `DROP TABLE IF EXISTS` + schema + `INSERT`s. Keep a full-load mode for creating the database from scratch (the README's "recreate from scratch" path) and for local seeding.
- D1 bills one written row per inserted, updated or deleted row, plus one per index entry it touches. `leg_votes` is `WITHOUT ROWID` with a secondary index, so each changed vote costs two.
- Order matters where the Worker reads across tables: write parents before children and delete children before parents, so a reader never sees a child without its parent.
- `crashes`' scripts are in `/Users/ryan/c/hccs/crashes/api/scripts/` (`d1-import.sh`, `d1-diff.py`), and its spec `specs/done/d1-import-incremental.md` explains the design.

## Acceptance criteria

- A push to `main` that doesn't change the seeds writes 0 rows to D1 (CI log, and D1 analytics for that day).
- A one-row seed change writes that row (plus its index entries), not the table.
- A `leg` refresh that changes one session's files writes about that session's changed rows.
- Tests cover the diff (new, changed, deleted rows; a table whose schema changed; a table without a primary key).

## What landed

- **`electeds load seed|leg`** (`electeds/d1.py`), which `pnpm seed:remote` and `pnpm leg:remote` now run. `-n` prints the plan, `-f` rebuilds every table, `-d <file>` loads a SQLite file instead (a copy of the database; the tests).
  - `load_meta` holds the SHA-256 of the last loaded `.sql` (`seed`, `leg`) and of each table's definition and rows (`seed:terms`, …). A matching `.sql` skips the load after one read; a matching table is skipped unread. A full build (`electeds build`, `pnpm seed:local`) clears its load's rows, so the next `electeds load` compares every table.
  - Other tables are read back over Cloudflare's REST API (`/raw`, keyset pages of 5,000 rows; about 4 s for the seed tables, 22 s for all of `leg`), copied into SQLite with their rowids, and diffed: by primary key into `INSERT … ON CONFLICT DO UPDATE` and `DELETE … WHERE (key) IN (…)`; without one, by whole rows as multisets, deleting D1's extra copies by rowid.
  - Rebuilt in full, with every table that references them: a table whose definition changed (compared without comments or layout, so a comment edit doesn't count), a new table, and a table where a new row takes an old row's value in a `UNIQUE` column (an area keeping its path under a new id). Tables a load no longer has are dropped.
  - Statement order keeps foreign keys valid after each statement, since D1 may not run a request as one transaction (and auto mode blocked testing that on the live database): whole-row deletes, then drops (children first), then creates, inserts and upserts (parents first), then deletes by key (children first). Writes go in requests of up to 1 MB, statements under 50 KB. D1's `rows_written` is summed and printed.
  - A table whose diff would touch more rows than it holds (all new ids, say) is rebuilt instead, when nothing else in the load references it: a diff writes each such row twice (the new one and the old one's delete), a rebuild once.
  - A load first deletes the records of the tables it's about to change, so a load that fails partway is compared in full next time.
- **Stable ids** (`stable_id`: the first 52 bits of the SHA-256 of a natural key). `terms.id` from seat, person and start (a repeat gets `#2`); `sources.id` from the URL; `leg_roll_calls.id` from its `key`. `term_sources` gained `position`, and the API orders a term's sources by it (they had followed source ids); the scoped roles query gained an `ORDER BY`.
- **Tables without a primary key** (requirement 4) diff by whole rows rather than getting keys: the schema notes that the Legislature's `seq` isn't always unique, and `roles` and `contacts` have no children, so whole-row diffs need no key.
- **First run**: the new ids and `term_sources`' column make the first seed load rebuild `terms`, `sources` and `term_sources` (about 14k rows, plus their index entries), and the first `leg` load rebuild `leg_roll_calls` and `leg_votes` (about 210k rows, plus index entries); after that, loads write what changed.
- Measured before landing: against the live D1, the seed tables other than those three showed no changes, and `leg` differed from a week-old local build by 15 rows, where the last weekly refresh had rewritten over a million.
