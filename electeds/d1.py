"""Load a build (`build/seed.sql`, `build/leg.sql`) into D1, writing only what changed.

D1 bills a written row for every row inserted, updated or deleted (and every index entry that changes), so reloading
whole tables costs tens of thousands of rows a push. Instead:

- `load_meta` records, per table, the SHA-256 of what was last loaded (its definition and rows). A table whose hash
  matches is skipped unread; a build whose `.sql` matches the last one loaded is skipped entirely.
- A changed table is read back from D1 (reads are nearly free) and diffed: by primary key, into upserts and deletes;
  without one, by whole rows, deleting D1's copies by their `rowid`.
- A table whose definition changed is dropped and loaded in full, with every table that references it. So is one where
  a new row takes another row's value in a `UNIQUE` column (an area keeping its path under a new id), which an upsert
  can't do in place.

D1 may run each statement on its own, and enforces foreign keys, so the order keeps every reference valid after each
statement: whole-row deletes first (those tables are never referenced), then drops (children first), then creates,
inserts and upserts (parents first), then deletes by key (children first).
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tomllib
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from electeds.sql import LOAD_META, MAX_STATEMENT, literal

PAGE = 5000  # rows per read
MAX_REQUEST = 1_000_000  # bytes of SQL per write request
USER_AGENT = "electeds (NJ elected officials database; https://github.com/hudcostreets/electeds)"


class LoadError(Exception):
    pass


class D1(Protocol):
    def query(self, sql: str, params: Sequence = ()) -> list[tuple]: ...

    def execute(self, stmts: Sequence[str]) -> int:
        """Run `stmts` in order; the rows written."""
        ...


class RemoteD1:
    """D1 over Cloudflare's REST API."""

    def __init__(self, account_id: str, database_id: str, token: str):
        self.url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/d1/database/{database_id}"
        self.token = token

    @classmethod
    def from_env(cls, wrangler_toml: Path) -> RemoteD1:
        conf = tomllib.loads(wrangler_toml.read_text())
        token = os.environ.get("CLOUDFLARE_API_TOKEN")
        if not token:
            raise LoadError("CLOUDFLARE_API_TOKEN isn't set (it's in `.envrc`; CI has it as a secret)")
        account = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or conf["account_id"]
        [db] = conf["d1_databases"]
        return cls(account, db["database_id"], token)

    def _post(self, path: str, body: dict) -> list[dict]:
        req = Request(
            f"{self.url}/{path}", data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        try:
            with urlopen(req, timeout=120) as res:
                out = json.load(res)
        except HTTPError as e:
            try:
                errors = json.load(e).get("errors")
            except ValueError:
                errors = None
            raise LoadError(f"D1 {path}: HTTP {e.code}: {errors or e.reason}") from None
        if not out.get("success"):
            raise LoadError(f"D1 {path}: {out.get('errors')}")
        return out["result"]

    def query(self, sql: str, params: Sequence = ()) -> list[tuple]:
        [r] = self._post("raw", {"sql": sql, "params": list(params)})
        return [tuple(row) for row in r["results"]["rows"]]

    def execute(self, stmts: Sequence[str]) -> int:
        written = 0
        for chunk in chunks(stmts, MAX_REQUEST):
            written += sum(r["meta"]["rows_written"] for r in self._post("query", {"sql": "\n".join(chunk)}))
        return written


class LocalD1:
    """A SQLite file standing in for D1 (tests, or a copy of the database), with D1's foreign-key checks."""

    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA foreign_keys = ON")

    def query(self, sql: str, params: Sequence = ()) -> list[tuple]:
        return self.db.execute(sql, params).fetchall()

    def execute(self, stmts: Sequence[str]) -> int:
        before = self.db.total_changes
        for s in stmts:
            self.db.execute(s)
        return self.db.total_changes - before


def chunks(stmts: Sequence[str], size: int) -> Iterable[list[str]]:
    chunk: list[str] = []
    n = 0
    for s in stmts:
        if chunk and n + len(s) > size:
            yield chunk
            chunk, n = [], 0
        chunk.append(s)
        n += len(s) + 1
    if chunk:
        yield chunk


def batched(head: str, values: Iterable[str], tail: str = "", sep: str = ",\n") -> list[str]:
    """`head` + as many `values` as fit under `MAX_STATEMENT` + `tail`, per statement."""
    out: list[str] = []
    batch: list[str] = []
    size = len(head) + len(tail)
    for v in values:
        if batch and size + len(v) + len(sep) > MAX_STATEMENT:
            out.append(head + sep.join(batch) + tail)
            batch, size = [], len(head) + len(tail)
        batch.append(v)
        size += len(v) + len(sep)
    if batch:
        out.append(head + sep.join(batch) + tail)
    return out


def row_sql(row: Sequence) -> str:
    return "(" + ", ".join(literal(v) for v in row) + ")"


def normalize(ddl: str) -> str:
    """A definition without comments or layout, to compare D1's copy with the build's."""
    return re.sub(r"\s+", " ", re.sub(r"--[^\n]*", "", ddl)).replace("( ", "(").replace(" )", ")").strip().rstrip(";")


@dataclass
class Table:
    """A table's definition, as a database holds it."""
    name: str
    ddl: str
    indexes: list[str]  # `CREATE INDEX` statements
    cols: list[str]
    pk: list[str]  # primary-key columns, in order; empty: none
    rowid: bool  # False: `WITHOUT ROWID`
    parents: set[str]  # tables it references
    unique: list[list[str]]  # `UNIQUE` column sets besides the primary key
    alias: str | None = None  # an `INTEGER PRIMARY KEY`, which is the rowid

    @property
    def shape(self) -> tuple[str, tuple[str, ...]]:
        return normalize(self.ddl), tuple(sorted(normalize(i) for i in self.indexes))

    @property
    def order(self) -> str:
        return "rowid" if self.rowid else ", ".join(self.pk)


def tables_of(db: sqlite3.Connection, schema: str = "main") -> dict[str, Table]:
    master = db.execute(f"SELECT type, name, tbl_name, sql FROM {schema}.sqlite_master WHERE sql IS NOT NULL").fetchall()
    out: dict[str, Table] = {}
    for type, name, _, ddl in master:
        if type != "table" or name.startswith(("sqlite_", "_cf_")):
            continue
        info = db.execute(f"PRAGMA {schema}.table_info({name})").fetchall()
        unique: list[list[str]] = []
        for _, index, is_unique, origin, _ in db.execute(f"PRAGMA {schema}.index_list({name})").fetchall():
            if is_unique and origin != "pk":
                cols = [c for _, cid, c in db.execute(f"PRAGMA {schema}.index_info({index})").fetchall() if cid >= 0]
                unique.append(cols)
        out[name] = Table(
            name=name,
            ddl=ddl,
            indexes=[sql for type, _, tbl, sql in master if type == "index" and tbl == name],
            cols=[c[1] for c in info],
            pk=[c[1] for c in sorted((c for c in info if c[5]), key=lambda c: c[5])],
            rowid=not re.search(r"\)\s*WITHOUT\s+ROWID\s*;?\s*$", ddl, re.IGNORECASE),
            parents={r[2] for r in db.execute(f"PRAGMA {schema}.foreign_key_list({name})").fetchall()} - {name},
            unique=unique,
        )
        pk = out[name].pk
        if out[name].rowid and len(pk) == 1 and next(c[2] for c in info if c[1] == pk[0]).upper() == "INTEGER":
            out[name].alias = pk[0]
    return out


def topo(tables: dict[str, Table], names: Iterable[str]) -> list[str]:
    """`names`, parents before children."""
    names = set(names)
    out: list[str] = []
    done: set[str] = set()

    def visit(n: str, path: tuple[str, ...] = ()):
        if n in done:
            return
        if n in path:
            raise LoadError(f"foreign keys loop: {' → '.join((*path, n))}")
        for p in sorted(tables[n].parents & names):
            visit(p, (*path, n))
        done.add(n)
        out.append(n)

    for n in sorted(names):
        visit(n)
    return out


def descendants(graphs: Sequence[dict[str, Table]], roots: set[str]) -> set[str]:
    """`roots` and every table that references one, in any of `graphs`."""
    out = set(roots)
    grew = True
    while grew:
        grew = False
        for tables in graphs:
            for t in tables.values():
                if t.name not in out and t.parents & out:
                    out.add(t.name)
                    grew = True
    return out


def table_hash(db: sqlite3.Connection, t: Table) -> str:
    h = sha256(repr(t.shape).encode())
    cols = ", ".join(t.cols)
    for row in db.execute(f"SELECT {cols} FROM {t.name} ORDER BY {', '.join(str(i + 1) for i in range(len(t.cols)))}"):
        h.update(repr(row).encode())
    return h.hexdigest()


@dataclass
class TablePlan:
    name: str
    action: str  # skip | diff | rebuild | drop
    why: str = ""
    rows: int = 0  # rebuild: rows loaded
    upserts: int = 0
    deletes: int = 0

    def __str__(self) -> str:
        match self.action:
            case "skip":
                return f"{self.name}: unchanged"
            case "rebuild":
                return f"{self.name}: rebuilt ({self.why}), {self.rows} rows"
            case "drop":
                return f"{self.name}: dropped ({self.why})"
        if not self.upserts and not self.deletes:
            return f"{self.name}: no changes"
        return f"{self.name}: {self.upserts} upserted, {self.deletes} deleted"


@dataclass
class Plan:
    load: str
    skipped: bool = False
    tables: list[TablePlan] = field(default_factory=list)
    stmts: list[str] = field(default_factory=list)


def read_table(d1: D1, t: Table, db: sqlite3.Connection, schema: str = "old") -> None:
    """Copy D1's rows of `t` into `<schema>.<t>` in `db`, keeping their rowids."""
    db.execute(re.sub(r"^\s*CREATE TABLE\s+", f"CREATE TABLE {schema}.", t.ddl, count=1, flags=re.IGNORECASE))
    if t.alias or not t.rowid:
        cols, key = t.cols, [t.alias] if t.alias else t.pk
    else:
        cols, key = ["rowid", *t.cols], ["rowid"]
    at = [cols.index(c) for c in key]
    insert = f"INSERT INTO {schema}.{t.name} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    last: tuple | None = None
    while True:
        where = f"WHERE ({', '.join(key)}) > ({', '.join('?' * len(key))})" if last is not None else ""
        rows = d1.query(f"SELECT {', '.join(cols)} FROM {t.name} {where} ORDER BY {', '.join(key)} LIMIT {PAGE}", last or ())
        db.executemany(insert, rows)
        if len(rows) < PAGE:
            return
        last = tuple(rows[-1][i] for i in at)


def unique_clash(db: sqlite3.Connection, t: Table) -> list[str] | None:
    """A `UNIQUE` column set where a new row takes a value an old row (under another key) holds."""
    for cols in t.unique:
        on = " AND ".join(f"n.{c} = o.{c}" for c in cols)
        same = " AND ".join(f"n.{c} IS o.{c}" for c in t.pk)
        if db.execute(f"SELECT 1 FROM main.{t.name} n JOIN old.{t.name} o ON {on} WHERE NOT ({same}) LIMIT 1").fetchone():
            return cols
    return None


def diff(db: sqlite3.Connection, t: Table) -> tuple[list[str], list[str], int, int]:
    """Statements that turn `old.<t>` into `main.<t>`: (deletes to run first, upserts, deletes to run last, and the
    counts of rows upserted and deleted)."""
    cols = ", ".join(t.cols)
    if not t.pk:
        # Whole rows, as multisets: delete D1's extra copies by rowid, insert the missing ones.
        new = Counter(db.execute(f"SELECT {cols} FROM main.{t.name}").fetchall())
        gone: list[int] = []
        for rowid, *row in db.execute(f"SELECT rowid, {cols} FROM old.{t.name} ORDER BY rowid"):
            if new[tuple(row)] > 0:
                new[tuple(row)] -= 1
            else:
                gone.append(rowid)
        added = [row for row, n in new.items() for _ in range(n)]
        first = batched(f"DELETE FROM {t.name} WHERE rowid IN (", (str(r) for r in gone), ");", sep=", ")
        return first, batched(f"INSERT INTO {t.name} ({cols}) VALUES\n", map(row_sql, added), ";"), [], len(added), len(gone)
    on = " AND ".join(f"o.{c} = n.{c}" for c in t.pk)
    same = " AND ".join(f"n.{c} IS o.{c}" for c in t.cols)
    up = db.execute(
        f"SELECT {', '.join('n.' + c for c in t.cols)} FROM main.{t.name} n LEFT JOIN old.{t.name} o ON {on} "
        f"WHERE o.{t.pk[0]} IS NULL OR NOT ({same}) ORDER BY n.{t.order.replace(', ', ', n.')}",
    ).fetchall()
    gone = db.execute(
        f"SELECT {', '.join('o.' + c for c in t.pk)} FROM old.{t.name} o "
        f"WHERE NOT EXISTS (SELECT 1 FROM main.{t.name} n WHERE {on}) ORDER BY o.{t.order.replace(', ', ', o.')} DESC",
    ).fetchall()
    rest = [c for c in t.cols if c not in t.pk]
    conflict = f"\nON CONFLICT ({', '.join(t.pk)}) DO " + (
        "UPDATE SET " + ", ".join(f"{c} = excluded.{c}" for c in rest) if rest else "NOTHING"
    )
    upserts = batched(f"INSERT INTO {t.name} ({cols}) VALUES\n", map(row_sql, up), conflict + ";")
    if len(t.pk) == 1:
        deletes = batched(f"DELETE FROM {t.name} WHERE {t.pk[0]} IN (", (literal(k) for k, in gone), ");", sep=", ")
    else:
        deletes = batched(f"DELETE FROM {t.name} WHERE ({', '.join(t.pk)}) IN (VALUES ", map(row_sql, gone), ");", sep=", ")
    return [], upserts, deletes, len(up), len(gone)


def plan(load: str, sql: str, names: Sequence[str], d1: D1, full: bool = False) -> Plan:
    """What it takes to bring D1's `names` tables to `sql` (a full build, as `electeds build` renders it)."""
    whole = sha256(sql.encode()).hexdigest()
    master = d1.query("SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL")
    have = sqlite3.connect(":memory:")  # D1's definitions, for their foreign keys and indexes
    made = {name for type, name, _, _ in master if type == "table" and not name.startswith(("sqlite_", "_cf_"))}
    for type, name, tbl, ddl in master:
        if (type == "table" and name in made) or (type == "index" and tbl in made):
            have.execute(ddl)
    old_tables = tables_of(have)
    meta: dict[str, str] = dict(d1.query("SELECT name, sha256 FROM load_meta")) if "load_meta" in old_tables else {}
    if not full and meta.get(load) == whole and all(n in old_tables for n in names):
        return Plan(load, skipped=True)

    db = sqlite3.connect(":memory:")
    db.executescript(sql)
    db.execute("ATTACH DATABASE ':memory:' AS old")
    new_tables = tables_of(db)
    if missing := [n for n in names if n not in new_tables]:
        raise LoadError(f"the build has no table {', '.join(missing)}")
    hashes = {n: table_hash(db, new_tables[n]) for n in names}

    why: dict[str, str] = {}
    for n in names:
        if full:
            why[n] = "full load"
        elif n not in old_tables:
            why[n] = "new table"
        elif old_tables[n].shape != new_tables[n].shape:
            why[n] = "definition changed"
    # Tables an earlier load had that this one doesn't: drop them.
    gone = [m.split(":", 1)[1] for m in meta if m.startswith(f"{load}:") and m.split(":", 1)[1] not in names]
    gone = [n for n in gone if n in old_tables]
    graphs = (new_tables, old_tables)

    def cascade():
        for n in descendants(graphs, set(why) | set(gone)) - set(why) - set(gone):
            if n not in names:
                raise LoadError(f"{n} references a table this load rebuilds, but isn't part of it")
            why[n] = "references a rebuilt table"

    cascade()
    diffed: list[str] = []
    diffs: dict[str, tuple[list[str], list[str], list[str], int, int]] = {}
    while True:
        todo = [n for n in names if n not in why and n not in diffed and meta.get(f"{load}:{n}") != hashes[n]]
        if not todo:
            break
        for n in todo:
            t = new_tables[n]
            read_table(d1, t, db)
            if t.pk and (cols := unique_clash(db, t)):
                why[n] = f"a new row takes an old row's {', '.join(cols)}"
                continue
            diffs[n] = diff(db, t)
            *_, nu, nd = diffs[n]
            # Rewriting most rows (new ids, say) costs each one twice; a rebuild, once. Only for a table whose
            # dependents are rebuilt anyway, though: otherwise they'd be rebuilt too.
            if nu + nd > db.execute(f"SELECT count(*) FROM main.{n}").fetchone()[0] and descendants(graphs, {n}) <= {n} | set(why):
                why[n] = "cheaper than a diff"
            else:
                diffed.append(n)
        cascade()
        diffed = [n for n in diffed if n not in why]

    p = Plan(load)
    first: list[str] = []
    upserts: dict[str, list[str]] = {}
    last: dict[str, list[str]] = {}
    plans: dict[str, TablePlan] = {}
    for n in names:
        if n in why:
            rows = db.execute(f"SELECT count(*) FROM main.{n}").fetchone()[0]
            plans[n] = TablePlan(n, "rebuild", why[n], rows=rows)
        elif n in diffed:
            f, u, l, nu, nd = diffs[n]
            first += f
            upserts[n], last[n] = u, l
            plans[n] = TablePlan(n, "diff", upserts=nu, deletes=nd)
        else:
            plans[n] = TablePlan(n, "skip")
    p.tables = [plans[n] for n in names] + [TablePlan(n, "drop", f"no longer in the {load} build") for n in gone]

    touched = [n for n in names if n in why or plans[n].upserts or plans[n].deletes] + gone
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    # What D1 holds once this runs: every table that was rebuilt, diffed, or whose record was out of date.
    fresh = [(f"{load}:{n}", hashes[n], now) for n in names if n in why or n in diffed or meta.get(f"{load}:{n}") != hashes[n]]
    stmts: list[str] = [LOAD_META]
    if touched:
        # Until they're done, these tables match no record, so a failed load is compared in full next time.
        invalid = [load, *(f"{load}:{n}" for n in touched)]
        stmts += batched("DELETE FROM load_meta WHERE name IN (", map(literal, invalid), ");", sep=", ")
    stmts += first
    for n in reversed(topo(old_tables, [n for n in [*why, *gone] if n in old_tables])):
        stmts.append(f"DROP TABLE IF EXISTS {n};")
    for n in topo(new_tables, names):
        t = new_tables[n]
        if n in why:
            stmts += [t.ddl.rstrip(";") + ";", *(i.rstrip(";") + ";" for i in t.indexes)]
            rows = db.execute(f"SELECT {', '.join(t.cols)} FROM main.{n} ORDER BY {t.order}").fetchall()
            stmts += batched(f"INSERT INTO {n} ({', '.join(t.cols)}) VALUES\n", map(row_sql, rows), ";")
        elif n in upserts:
            stmts += upserts[n]
    for n in reversed(topo(new_tables, diffed)):
        stmts += last[n]
    stmts += [f"DELETE FROM load_meta WHERE name = {literal(f'{load}:{n}')};" for n in gone]
    stmts += batched(
        "INSERT OR REPLACE INTO load_meta (name, sha256, loaded_at) VALUES ", map(row_sql, [*fresh, (load, whole, now)]), ";", sep=", ",
    )
    p.stmts = stmts
    return p


def apply(p: Plan, d1: D1) -> int:
    """Run `p`; the rows D1 says it wrote."""
    return d1.execute(p.stmts) if p.stmts else 0
