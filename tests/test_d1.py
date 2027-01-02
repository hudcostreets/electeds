import json
import re
import sqlite3
from pathlib import Path

from electeds.d1 import LocalD1, apply, normalize, plan
from electeds.sql import clear_load_meta, inserts

SCHEMA = """
CREATE TABLE areas (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  parent_id TEXT REFERENCES areas(id),
  path TEXT NOT NULL UNIQUE
);
CREATE TABLE people (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE terms (
  id INTEGER PRIMARY KEY,
  person_id TEXT NOT NULL REFERENCES people(id),
  area_id TEXT NOT NULL REFERENCES areas(id),
  start TEXT
);
CREATE INDEX idx_terms_person ON terms(person_id);
CREATE TABLE votes (
  term_id INTEGER NOT NULL REFERENCES terms(id),
  bill TEXT NOT NULL,
  vote TEXT NOT NULL,
  PRIMARY KEY (term_id, bill)
) WITHOUT ROWID;
CREATE TABLE notes (area_id TEXT NOT NULL REFERENCES areas(id), text TEXT NOT NULL);
"""
TABLES = ("notes", "votes", "terms", "people", "areas")
COLS = {
    "areas": ("id", "name", "parent_id", "path"),
    "people": ("id", "name"),
    "terms": ("id", "person_id", "area_id", "start"),
    "votes": ("term_id", "bill", "vote"),
    "notes": ("area_id", "text"),
}
ROWS = {
    "areas": [("nj", "New Jersey", None, "nj"), ("hud", "Hudson", "nj", "nj/hudson"), ("jc", "Jersey City", "hud", "nj/hudson/jc")],
    "people": [("ann", "Ann"), ("bo", "Bo")],
    "terms": [(1, "ann", "hud", "2024-01-01"), (2, "bo", "jc", None)],
    "votes": [(1, "A1", "yes"), (1, "A2", "no"), (2, "A1", "yes")],
    "notes": [("hud", "a county"), ("jc", "a city")],
}


def build(rows: dict[str, list[tuple]], schema: str = SCHEMA, cols: dict = COLS) -> str:
    stmts = [f"DROP TABLE IF EXISTS {t};" for t in TABLES] + [schema.strip()] + clear_load_meta("test")
    for t in reversed(TABLES):
        stmts += inserts(t, cols[t], rows[t])
    return "\n".join(stmts) + "\n"


def changed(**tables: list[tuple]) -> dict[str, list[tuple]]:
    return {**ROWS, **tables}


def state(d1: LocalD1) -> dict[str, list[tuple]]:
    return {t: sorted(d1.query(f"SELECT * FROM {t}"), key=repr) for t in TABLES}


def expected(rows: dict[str, list[tuple]]) -> dict[str, list[tuple]]:
    return {t: sorted(rows[t], key=repr) for t in TABLES}


def data(stmts: list[str]) -> list[str]:
    """The statements that change tables other than `load_meta`."""
    return [s for s in stmts if "load_meta" not in s]


def loaded(tmp_path, rows=ROWS) -> LocalD1:
    d1 = LocalD1(tmp_path / "d1.sqlite")
    apply(plan("test", build(rows), TABLES, d1), d1)
    return d1


def lines(p) -> list[str]:
    return [str(t) for t in p.tables]


def test_first_load_then_skip(tmp_path):
    d1 = LocalD1(tmp_path / "d1.sqlite")
    p = plan("test", build(ROWS), TABLES, d1)
    assert lines(p) == [
        "notes: rebuilt (new table), 2 rows",
        "votes: rebuilt (new table), 3 rows",
        "terms: rebuilt (new table), 2 rows",
        "people: rebuilt (new table), 2 rows",
        "areas: rebuilt (new table), 3 rows",
    ]
    apply(p, d1)
    assert state(d1) == expected(ROWS)
    again = plan("test", build(ROWS), TABLES, d1)
    assert (again.skipped, again.stmts) == (True, [])


def test_rows(tmp_path):
    """One row changed, one added, one deleted; a table without a primary key diffs by whole rows."""
    d1 = loaded(tmp_path)
    rows = changed(
        people=[("ann", "Ann A."), ("bo", "Bo")],
        terms=[*ROWS["terms"], (3, "ann", "jc", "2026-01-01")],
        votes=[(1, "A1", "yes"), (2, "A1", "yes")],
        notes=[("hud", "a county"), ("jc", "the second city")],
    )
    p = plan("test", build(rows), TABLES, d1)
    assert lines(p) == [
        "notes: 1 upserted, 1 deleted",
        "votes: 0 upserted, 1 deleted",
        "terms: 1 upserted, 0 deleted",
        "people: 1 upserted, 0 deleted",
        "areas: unchanged",
    ]
    assert data(p.stmts) == [
        "DELETE FROM notes WHERE rowid IN (2);",
        "INSERT INTO notes (area_id, text) VALUES\n('jc', 'the second city');",
        "INSERT INTO people (id, name) VALUES\n('ann', 'Ann A.')\nON CONFLICT (id) DO UPDATE SET name = excluded.name;",
        "INSERT INTO terms (id, person_id, area_id, start) VALUES\n(3, 'ann', 'jc', '2026-01-01')\n"
        "ON CONFLICT (id) DO UPDATE SET person_id = excluded.person_id, area_id = excluded.area_id, start = excluded.start;",
        "DELETE FROM votes WHERE (term_id, bill) IN (VALUES (1, 'A2'));",
    ]
    apply(p, d1)
    assert state(d1) == expected(rows)
    assert plan("test", build(rows), TABLES, d1).skipped


def test_references_move(tmp_path):
    """A row moves to a new parent and its old parent goes, with D1's foreign keys checked after each statement."""
    d1 = loaded(tmp_path)
    rows = changed(
        areas=[ROWS["areas"][0], ROWS["areas"][1], ("bay", "Bayonne", "hud", "nj/hudson/bay")],
        terms=[(1, "ann", "hud", "2024-01-01"), (2, "bo", "bay", None)],
        notes=[("hud", "a county")],
    )
    p = plan("test", build(rows), TABLES, d1)
    assert lines(p) == [
        "notes: 0 upserted, 1 deleted",
        "votes: unchanged",
        "terms: 1 upserted, 0 deleted",
        "people: unchanged",
        "areas: 1 upserted, 1 deleted",
    ]
    apply(p, d1)
    assert state(d1) == expected(rows)


def test_definition_changed(tmp_path):
    """A table whose definition changed is rebuilt, with the tables that reference it; the rest still diff."""
    d1 = loaded(tmp_path)
    schema = SCHEMA.replace("  path TEXT NOT NULL UNIQUE\n", "  path TEXT NOT NULL UNIQUE,\n  geoid TEXT\n")
    cols = {**COLS, "areas": (*COLS["areas"], "geoid")}
    rows = changed(areas=[(*a, None) for a in ROWS["areas"]], people=[("ann", "Ann"), ("bo", "Bo B.")])
    p = plan("test", build(rows, schema, cols), TABLES, d1)
    assert lines(p) == [
        "notes: rebuilt (references a rebuilt table), 2 rows",
        "votes: rebuilt (references a rebuilt table), 3 rows",
        "terms: rebuilt (references a rebuilt table), 2 rows",
        "people: 1 upserted, 0 deleted",
        "areas: rebuilt (definition changed), 3 rows",
    ]
    assert [s for s in data(p.stmts) if s.startswith("DROP")] == [
        "DROP TABLE IF EXISTS votes;", "DROP TABLE IF EXISTS terms;", "DROP TABLE IF EXISTS notes;", "DROP TABLE IF EXISTS areas;",
    ]
    apply(p, d1)
    assert state(d1) == expected(rows)


def test_unique_clash(tmp_path):
    """An area that keeps its path under a new id can't be upserted in place: its table is rebuilt."""
    d1 = loaded(tmp_path)
    rows = changed(
        areas=[ROWS["areas"][0], ROWS["areas"][1], ("jcity", "Jersey City", "hud", "nj/hudson/jc")],
        terms=[(1, "ann", "hud", "2024-01-01"), (2, "bo", "jcity", None)],
        notes=[("hud", "a county"), ("jcity", "a city")],
    )
    p = plan("test", build(rows), TABLES, d1)
    assert lines(p) == [
        "notes: rebuilt (references a rebuilt table), 2 rows",
        "votes: rebuilt (references a rebuilt table), 3 rows",
        "terms: rebuilt (references a rebuilt table), 2 rows",
        "people: unchanged",
        "areas: rebuilt (a new row takes an old row's path), 3 rows",
    ]
    apply(p, d1)
    assert state(d1) == expected(rows)


def test_cheaper_to_rebuild(tmp_path):
    """A diff that would touch more rows than the table holds rebuilds it instead, if nothing references it."""
    d1 = loaded(tmp_path)
    rows = changed(votes=[(1, "B1", "yes"), (1, "B2", "no"), (2, "B1", "yes")], people=[("ann", "Ann"), ("bo", "Bo"), ("cy", "Cy")])
    p = plan("test", build(rows), TABLES, d1)
    assert lines(p) == [
        "notes: unchanged",
        "votes: rebuilt (cheaper than a diff), 3 rows",
        "terms: unchanged",
        "people: 1 upserted, 0 deleted",
        "areas: unchanged",
    ]
    apply(p, d1)
    assert state(d1) == expected(rows)


def test_duplicate_rows(tmp_path):
    """Without a primary key, identical rows count: two copies down to one deletes one."""
    d1 = loaded(tmp_path, changed(notes=[("hud", "a county"), ("hud", "a county"), ("jc", "a city")]))
    p = plan("test", build(ROWS), TABLES, d1)
    assert data(p.stmts) == ["DELETE FROM notes WHERE rowid IN (2);"]
    apply(p, d1)
    assert state(d1) == expected(ROWS)


def test_failed_load_compares_in_full(tmp_path):
    """A table whose write failed has no record, so the next load reads it back even if the build reverted."""
    d1 = loaded(tmp_path)
    p = plan("test", build(changed(people=[("ann", "Ann A."), ("bo", "Bo")])), TABLES, d1)
    d1.execute([s for s in p.stmts if not s.startswith("INSERT OR REPLACE INTO load_meta")])  # the last statement fails
    back = plan("test", build(ROWS), TABLES, d1)
    assert lines(back) == [
        "notes: unchanged", "votes: unchanged", "terms: unchanged", "people: 1 upserted, 0 deleted", "areas: unchanged",
    ]
    apply(back, d1)
    assert state(d1) == expected(ROWS)


def test_normalize():
    assert normalize("CREATE TABLE t (\n  id TEXT PRIMARY KEY,  -- an id\n  name TEXT\n);") == "CREATE TABLE t (id TEXT PRIMARY KEY, name TEXT)"


def test_statements_fit():
    """Long tables split into statements under D1's size cap."""
    rows = changed(people=[(f"p{i}", "x" * 200) for i in range(600)])
    d1 = LocalD1(":memory:")
    p = plan("test", build(rows), TABLES, d1)
    people = [s for s in p.stmts if s.startswith("INSERT INTO people")]
    assert (len(people), max(len(s) for s in p.stmts) < 100_000) == (3, True)
    assert re.findall(r"rebuilt \(new table\), (\d+) rows", lines(p)[3]) == ["600"]


def test_sqlite_parses_floats_exactly():
    """A load hashes and diffs the build's rows as this machine's SQLite parses them, so loads from different machines
    agree only if it parses decimals to the nearest double, as Python does. Some system SQLites are off by a unit in the
    last place (CI's was, for one of these); `python-preference` in `pyproject.toml` keeps to uv's own Pythons."""
    index = json.loads((Path(__file__).parent.parent / "www/public/geo/boundaries.json").read_text())
    coords = [c for a in index["areas"].values() for c in a["bbox"]]
    db = sqlite3.connect(":memory:")
    parsed = [v for v, in db.execute("SELECT column1 FROM (VALUES " + ", ".join(f"({c!r})" for c in coords) + ")")]
    assert (len(coords) > 1000, [(c, v) for c, v in zip(coords, parsed) if c != v]) == (True, [])
