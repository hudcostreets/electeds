"""Changelog: what each commit that touched `data/` changed, from diffing the seeds before and after it.

Every commit's seeds are loaded with the current code, so a change to the seed format must keep older
commits loadable (or teach this module to skip them).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import zip_longest
from pathlib import Path, PurePosixPath
from typing import Callable, TypeVar

from electeds.seeds import PEOPLE_FILE, Area, Office, Person, Role, Seat, Seeds, SeedError, Term, load_texts

T = TypeVar("T")

ENTITIES = ("area", "office", "seat", "person", "term", "role")


class HistoryError(Exception):
    pass


@dataclass
class Commit:
    sha: str
    date: str  # committer date, UTC: '2026-12-17T15:31:19Z'
    subject: str


@dataclass
class Change:
    sha: str
    op: str  # added | removed | changed
    entity: str  # area | office | seat | person | term | role
    key: str  # entity id; terms: '<seat>/<person>'; roles: '<office>/<person>/<role or title>'
    area_id: str | None  # where it happened, for filtering by area
    person_id: str | None
    fields: dict  # added / removed: the entity's fields; changed: {field: [old, new]}


# Each entity's fields, named as in `schema.sql`.

def area_fields(a: Area) -> dict:
    return {
        "kind": a.kind, "name": a.name, "parent_id": a.parent_id, "geoid": a.geoid,
        "boundary_url": a.boundary_url, "boundary_current": a.boundary_current, "notes": a.notes,
    }


def office_fields(o: Office) -> dict:
    return {"type": o.type, "name": o.name, "jurisdiction_id": o.jurisdiction_id}


def seat_fields(s: Seat) -> dict:
    appointed = {
        k: v for k, v in {"selection": s.selection, "appointed_by": s.appointed_by, "confirmed_by": s.confirmed_by, "ex_officio": s.ex_officio}.items()
        if v
    } if s.selection != "elected" else {}
    return {"office_id": s.office_id, "area_id": s.area_id, "label": s.label, "members": s.members, **appointed}


def person_fields(p: Person) -> dict:
    return {
        "name": p.name, "last_name": p.last_name, "bioguide_id": p.bioguide_id, "ballotpedia": p.ballotpedia, "wikidata": p.wikidata,
        "wikipedia": p.wikipedia,
        "photo_url": p.photo_url, "photo_source": p.photo_source, "photo_credit": p.photo_credit, "photo_license": p.photo_license,
        "notes": p.notes,
    }


def term_fields(t: Term) -> dict:
    return {
        "person_id": t.person_id, "seat_id": t.seat_id, "party": t.party,
        "start_date": t.start, "end_date": t.end, "observed_on": t.observed,
        "basis": t.basis, "notes": t.notes, "sources": t.sources,
        # only if set, so earlier commits' terms read the same as before these fields existed
        **{k: v for k, v in {
            "acting": t.acting, "appointed_by": t.appointed_by, "nominated_on": t.nominated, "confirmed_on": t.confirmed, "expires": t.expires,
        }.items() if v},
    }


def role_fields(r: Role) -> dict:
    return {
        "person_id": r.person_id, "office_id": r.office_id, "role": r.role, "title": r.title,
        "start_date": r.start, "end_date": r.end, "observed_on": r.observed,
    }


def term_key(t: Term) -> str:
    return f"{t.seat_id}/{t.person_id}"


def role_key(r: Role) -> str:
    return f"{r.office_id}/{r.person_id}/{r.role or r.title}"


def _pairs(old: list[T], new: list[T], fields: Callable[[T], dict], order: Callable[[T], str]) -> list[tuple[T | None, T | None]]:
    """Pair one key's entries across two revisions: identical entries cancel; the rest pair up in date order."""
    old_left = list(old)
    new_left = []
    for n in new:
        same = next((i for i, o in enumerate(old_left) if fields(o) == fields(n)), None)
        if same is None:
            new_left.append(n)
        else:
            old_left.pop(same)
    return list(zip_longest(sorted(old_left, key=order), sorted(new_left, key=order)))


def _group(items: list[T], key: Callable[[T], str]) -> dict[str, list[T]]:
    groups: dict[str, list[T]] = {}
    for item in items:
        groups.setdefault(key(item), []).append(item)
    return groups


def diff(old: Seeds, new: Seeds, sha: str) -> list[Change]:
    """What changed from `old` to `new`, by entity (`ENTITIES` order), then key."""

    def seat_area(seat_id: str) -> str | None:
        seat = new.seats.get(seat_id) or old.seats.get(seat_id)
        return seat.area_id if seat else None

    def jurisdiction(office_id: str) -> str | None:
        office = new.offices.get(office_id) or old.offices.get(office_id)
        return office.jurisdiction_id if office else None

    out: list[Change] = []

    def emit(entity: str, key: str, area_id: str | None, person_id: str | None, o: dict | None, n: dict | None):
        if o is None:
            out.append(Change(sha, "added", entity, key, area_id, person_id, n))
        elif n is None:
            out.append(Change(sha, "removed", entity, key, area_id, person_id, o))
        elif o != n:
            out.append(Change(sha, "changed", entity, key, area_id, person_id, {
                k: [o.get(k), n.get(k)] for k in {**o, **n} if o.get(k) != n.get(k)
            }))

    def keyed(entity: str, olds: dict, news: dict, fields: Callable, locate: Callable):
        for key in sorted(olds.keys() | news.keys()):
            o, n = olds.get(key), news.get(key)
            area_id, person_id = locate(n or o)
            emit(entity, key, area_id, person_id, o and fields(o), n and fields(n))

    def listed(entity: str, olds: list, news: list, key: Callable, fields: Callable, order: Callable, locate: Callable):
        old_groups, new_groups = _group(olds, key), _group(news, key)
        for k in sorted(old_groups.keys() | new_groups.keys()):
            for o, n in _pairs(old_groups.get(k, []), new_groups.get(k, []), fields, order):
                area_id, person_id = locate(n or o)
                emit(entity, k, area_id, person_id, o and fields(o), n and fields(n))

    keyed("area", old.areas, new.areas, area_fields, lambda a: (a.id, None))
    keyed("office", old.offices, new.offices, office_fields, lambda o: (o.jurisdiction_id, None))
    keyed("seat", old.seats, new.seats, seat_fields, lambda s: (s.area_id, None))
    keyed("person", old.people, new.people, person_fields, lambda p: (None, p.id))
    listed(
        "term", old.terms, new.terms, term_key, term_fields,
        lambda t: t.from_date or t.end or "",
        lambda t: (seat_area(t.seat_id), t.person_id),
    )
    listed(
        "role", old.roles, new.roles, role_key, role_fields,
        lambda r: r.start or r.observed or r.end or "",
        lambda r: (jurisdiction(r.office_id), r.person_id),
    )
    return out


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def read_blobs(repo: Path, specs: list[str]) -> list[str]:
    """Contents of `<rev>:<path>` objects, via one `git cat-file --batch`."""
    out = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=repo, input="".join(f"{s}\n" for s in specs).encode(), capture_output=True, check=True,
    ).stdout
    texts = []
    pos = 0
    for spec in specs:
        nl = out.index(b"\n", pos)
        header = out[pos:nl].decode().split()
        if len(header) != 3 or header[1] != "blob":
            raise HistoryError(f"{spec}: unexpected `git cat-file` header {header}")
        start = nl + 1
        size = int(header[2])
        texts.append(out[start:start + size].decode())
        pos = start + size + 1
    return texts


def data_commits(repo: Path, data_rel: str) -> list[Commit]:
    """Commits (first-parent, oldest first) that touched `data_rel`."""
    commits = []
    for line in git(repo, "log", "--first-parent", "--reverse", "--format=%H%x1f%ct%x1f%s", "--", data_rel).splitlines():
        sha, ct, subject = line.split("\x1f")
        date = datetime.fromtimestamp(int(ct), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        commits.append(Commit(sha, date, subject))
    return commits


def seeds_at(repo: Path, sha: str, data_rel: str) -> Seeds:
    names = git(repo, "ls-tree", "-r", "-z", "--name-only", sha, "--", f"{data_rel}/").split("\0")
    paths = sorted((n for n in names if n.endswith(".yml")), key=PurePosixPath)
    texts = dict(zip(paths, read_blobs(repo, [f"{sha}:{p}" for p in paths])))
    people = f"{data_rel}/{PEOPLE_FILE}"
    return load_texts(texts, people if people in texts else None)


def history(data_dir: Path) -> tuple[list[Commit], list[Change]]:
    """The commits that touched `data_dir`, and what each changed (both oldest first)."""
    repo = Path(git(data_dir, "rev-parse", "--show-toplevel").strip())
    if git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise HistoryError(f"{repo} is a shallow clone; fetch full history (e.g. `actions/checkout` with `fetch-depth: 0`)")
    data_rel = data_dir.resolve().relative_to(repo.resolve()).as_posix()
    commits = data_commits(repo, data_rel)
    changes: list[Change] = []
    prev = Seeds()
    for c in commits:
        try:
            seeds = seeds_at(repo, c.sha, data_rel)
        except SeedError as e:
            raise HistoryError(f"{c.sha[:8]} ({c.subject}): seeds don't load with the current code:\n{e}") from e
        changes += diff(prev, seeds, c.sha)
        prev = seeds
    return commits, changes
