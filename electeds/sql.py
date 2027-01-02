"""Render loaded seeds as SQL that rebuilds the D1 DB: drop every table, recreate it from `schema.sql`, load the rows.
`electeds load` writes only what changed (`electeds/d1.py`)."""

from __future__ import annotations

import json
from collections import Counter
from hashlib import sha256
from collections.abc import Sequence
from dataclasses import asdict

from electeds.changes import Change, Commit
from electeds.paths import area_path, last_name, person_paths
from electeds.photos import LICENSES
from electeds.seeds import Seeds

# Children before parents, so drops don't trip foreign keys.
TABLES = (
    "changes", "commits", "socials", "contacts", "term_sources", "roles", "terms", "sources", "seats", "offices", "people", "overlaps", "boundaries",
    "areas",
)
MAX_STATEMENT = 50_000  # bytes; D1 caps a statement at 100 KB
# What `electeds load` last loaded into D1, per table (`electeds/d1.py`). A full load clears its rows, so the next
# `electeds load` compares every table with D1.
LOAD_META = "CREATE TABLE IF NOT EXISTS load_meta (name TEXT PRIMARY KEY, sha256 TEXT NOT NULL, loaded_at TEXT NOT NULL);"


def clear_load_meta(load: str) -> list[str]:
    return [LOAD_META, f"DELETE FROM load_meta WHERE name = '{load}' OR name LIKE '{load}:%';"]


class IdCollision(Exception):
    pass


def stable_id(key: str) -> int:
    """A row id from the row's natural key, so it stays put when other rows come and go: the first 52 bits of its
    SHA-256, exact as a JavaScript number."""
    return int(sha256(key.encode()).hexdigest()[:13], 16)


def stable_ids(keys: Sequence[str], what: str, unique: bool = False) -> list[int]:
    """`stable_id` for each key; a key seen again gets `#2`, `#3`, … (or, `unique`, is an error)."""
    seen: Counter[str] = Counter()
    ids: list[int] = []
    owner: dict[int, str] = {}
    for key in keys:
        seen[key] += 1
        if seen[key] > 1 and unique:
            raise IdCollision(f"two {what} are both {key!r}")
        k = key if seen[key] == 1 else f"{key}#{seen[key]}"
        i = stable_id(k)
        if owner.setdefault(i, k) != k:
            raise IdCollision(f"{what} {owner[i]!r} and {k!r} hash to the same id")
        ids.append(i)
    return ids


def _json(v) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def literal(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def inserts(table: str, cols: tuple[str, ...], rows: list[tuple]) -> list[str]:
    """Multi-row `INSERT`s, split to stay under `MAX_STATEMENT`."""
    head = f"INSERT INTO {table} ({', '.join(cols)}) VALUES\n"
    out: list[str] = []
    batch: list[str] = []
    size = len(head)
    for row in rows:
        values = "(" + ", ".join(literal(v) for v in row) + ")"
        if batch and size + len(values) + 2 > MAX_STATEMENT:
            out.append(head + ",\n".join(batch) + ";")
            batch, size = [], len(head)
        batch.append(values)
        size += len(values) + 2
    if batch:
        out.append(head + ",\n".join(batch) + ";")
    return out


def _depth(seeds: Seeds, area_id: str) -> int:
    depth = 0
    parent = seeds.areas[area_id].parent_id
    while parent is not None:
        depth += 1
        parent = seeds.areas[parent].parent_id
    return depth


def render(
    seeds: Seeds,
    schema: str,
    commits: Sequence[Commit] = (),
    changes: Sequence[Change] = (),
    boundaries: dict | None = None,
) -> str:
    """`boundaries`: the index `electeds boundaries` writes."""
    stmts = [f"DROP TABLE IF EXISTS {t};" for t in TABLES]
    stmts.append(schema.rstrip("\n"))
    stmts += clear_load_meta("seed")
    areas = sorted(seeds.areas.values(), key=lambda a: _depth(seeds, a.id))
    stmts += inserts(
        "areas",
        ("id", "kind", "name", "parent_id", "path", "geoid", "boundary_url", "boundary_current", "start_date", "end_date", "notes"),
        [
            (
                a.id, a.kind, a.name, a.parent_id, area_path(seeds.areas, a.id), a.census_geoid,
                a.boundary_url, a.boundary_current, a.start, a.end, a.notes,
            )
            for a in areas
        ],
    )
    if boundaries is not None:
        stmts += inserts(
            "boundaries",
            ("area_id", "west", "south", "east", "north", "source", "edited"),
            [(id, *b["bbox"], b["source"], b["edited"]) for id, b in boundaries["areas"].items()],
        )
        stmts += inserts("overlaps", ("area_id", "district_id", "share"), [tuple(o) for o in boundaries["overlaps"]])
    # An area with no boundary names the places wholly inside it (the Port District: Hudson County, …).
    stmts += inserts("overlaps", ("area_id", "district_id", "share"), [(c, a.id, 1.0) for a in areas for c in a.covers])
    paths = person_paths(seeds.people.values(), taken=[p for a in areas if "/" not in (p := area_path(seeds.areas, a.id))])
    stmts += inserts(
        "people",
        (
            "id", "name", "handle", "label", "short_name", "short_key", "last_name", "bioguide_id", "ballotpedia", "wikidata",
            "wikipedia", "photo_url", "photo_source", "photo_credit", "photo_license", "photo_license_url", "notes",
        ),
        [
            (
                p.id, p.name, *paths[p.id], p.last_name or last_name(p.name), p.bioguide_id, p.ballotpedia, p.wikidata,
                p.wikipedia, p.photo_url, p.photo_source, p.photo_credit, p.photo_license, LICENSES.get(p.photo_license), p.notes,
            )
            for p in seeds.people.values()
        ],
    )
    stmts += inserts(
        "offices",
        ("id", "type", "name", "jurisdiction_id"),
        [(o.id, o.type, o.name, o.jurisdiction_id) for o in seeds.offices.values()],
    )
    stmts += inserts(
        "seats",
        ("id", "office_id", "area_id", "label", "members", "selection", "appointed_by", "confirmed_by", "ex_officio", "position"),
        [
            (s.id, s.office_id, s.area_id, s.label, s.members, s.selection, s.appointed_by, s.confirmed_by, s.ex_officio, s.position)
            for s in seeds.seats.values()
        ],
    )
    term_ids = stable_ids([f"{t.seat_id}|{t.person_id}|{t.start or ''}" for t in seeds.terms], "terms")
    urls = list(dict.fromkeys(url for t in seeds.terms for url in t.sources))
    source_ids = dict(zip(urls, stable_ids(urls, "sources", unique=True), strict=True))
    term_sources: list[tuple[int, int, int]] = []
    for term_id, t in zip(term_ids, seeds.terms, strict=True):
        term_sources += [(term_id, source_ids[url], i) for i, url in enumerate(dict.fromkeys(t.sources))]
    stmts += inserts(
        "terms",
        (
            "id", "person_id", "seat_id", "party", "start_date", "end_date", "observed_on", "since", "basis", "notes",
            "acting", "appointed_by", "nominated_on", "confirmed_on", "expires", "appointer_id",
        ),
        [
            (
                i, t.person_id, t.seat_id, t.party, t.start, t.end, t.observed, t.since, t.basis, t.notes,
                int(t.acting), t.appointed_by, t.nominated, t.confirmed, t.expires, t.appointer_id,
            )
            for i, t in zip(term_ids, seeds.terms, strict=True)
        ],
    )
    stmts += inserts(
        "roles",
        ("person_id", "office_id", "role", "title", "start_date", "end_date", "observed_on"),
        [(r.person_id, r.office_id, r.role, r.title, r.start, r.end, r.observed) for r in seeds.roles],
    )
    stmts += inserts(
        "contacts",
        ("office_id", "person_id", "web", "email", "form", "locations", "sources", "checked", "notes"),
        [
            (
                c.office_id, c.person_id, c.web, c.email, c.form, _json([asdict(loc) for loc in c.locations]), _json(c.sources),
                c.checked, c.notes,
            )
            for c in seeds.contacts
        ],
    )
    stmts += inserts(
        "socials",
        ("person_id", "platform", "handle", "position"),
        [(p.id, platform, h, i) for p in seeds.people.values() for platform, hs in p.socials.items() for i, h in enumerate(hs)],
    )
    stmts += inserts("sources", ("id", "url"), [(i, url) for url, i in source_ids.items()])
    stmts += inserts("term_sources", ("term_id", "source_id", "position"), term_sources)
    stmts += inserts("commits", ("sha", "date", "subject"), [(c.sha, c.date, c.subject) for c in commits])
    stmts += inserts(
        "changes",
        ("id", "sha", "op", "entity", "key", "area_id", "person_id", "fields"),
        [
            (i, c.sha, c.op, c.entity, c.key, c.area_id, c.person_id, _json(c.fields))
            for i, c in enumerate(changes, 1)
        ],
    )
    return "-- Generated by `electeds build` from `data/`; do not edit.\n" + "\n".join(stmts) + "\n"
