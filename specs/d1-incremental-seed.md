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
