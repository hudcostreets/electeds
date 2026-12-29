"""Load and check the seed files under `data/` (format: `data/README.md`)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

try:
    from yaml import CSafeLoader as YamlLoader
except ImportError:  # PyYAML built without libyaml: the same loader, slower
    from yaml import SafeLoader as YamlLoader

from electeds import photos
from electeds.paths import area_path, slug

BASES = ("official", "secondary")
ROLES = ("director", "deputy_director", "mayor", "deputy_mayor")
PEOPLE_FILE = "people.yml"
PERSON_ATTRS = (
    "last_name", "bioguide_id", "ballotpedia", "wikidata", "wikipedia", "photo_url", "photo_source", "photo_credit", "photo_license", "photo_crop",
    "notes",
)

FILE_KEYS = {"area", "as_of", "basis", "sources", "notes", "areas", "offices"}
AREA_KEYS = {"id", "kind", "name", "parent", "geoid", "boundary_url", "boundary_current", "start", "end", "notes"}
OFFICE_KEYS = {"id", "type", "name", "members", "seats", "terms"}
SEAT_KEYS = {"id", "label", "area", "members"}
TERM_KEYS = {"name", "person", "seat", "party", "start", "end", "observed", "basis", "roles", "sources", "notes"}
ROLE_KEYS = {"role", "title", "start", "end", "observed"}
YMD_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Terms in one office this close together are unbroken service: a Congress's term ends on Jan 3, and until the 1980s
# the next was sometimes sworn in as late as the 15th.
CONTINUOUS_DAYS = 31


class SeedError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass
class Area:
    id: str
    kind: str
    name: str
    parent_id: str | None = None
    geoid: str | None = None
    boundary_url: str | None = None
    boundary_current: bool | None = None
    start: str | None = None  # an old map's districts: the day officials elected on it took office
    end: str | None = None  # the day the next map's did
    notes: str | None = None

    def active(self, at: str) -> bool:
        return (self.start is None or self.start <= at) and (self.end is None or at < self.end)

    @property
    def census_geoid(self) -> str | None:
        """Its `geoid`, or for a state, county or town, its id."""
        return self.geoid or (self.id if self.id.isdigit() else None)


@dataclass
class Person:
    id: str
    name: str
    last_name: str | None = None  # only if it isn't the last word of `name` (`paths.last_name`)
    bioguide_id: str | None = None
    ballotpedia: str | None = None
    wikidata: str | None = None
    wikipedia: str | None = None  # English Wikipedia article title
    photo_url: str | None = None
    photo_source: str | None = None
    photo_credit: str | None = None
    photo_license: str | None = None
    photo_crop: list[int] | None = None
    notes: str | None = None


@dataclass
class Office:
    id: str
    type: str
    name: str
    jurisdiction_id: str


@dataclass
class Seat:
    id: str
    office_id: str
    area_id: str
    label: str
    members: int = 1


@dataclass
class Role:
    person_id: str
    office_id: str
    role: str | None
    title: str | None
    start: str | None = None
    end: str | None = None
    observed: str | None = None


@dataclass
class Term:
    person_id: str
    seat_id: str
    party: str | None
    start: str | None
    end: str | None
    observed: str | None
    basis: str
    notes: str | None = None
    sources: list[str] = field(default_factory=list)
    since: str | None = None  # derived on load: see `_since`

    @property
    def from_date(self) -> str | None:
        """First date the term counts as in effect: its start, else the date it was observed."""
        return self.start or self.observed

    def active(self, at: str) -> bool:
        return self.from_date is not None and self.from_date <= at and (self.end is None or at < self.end)


@dataclass
class Seeds:
    areas: dict[str, Area] = field(default_factory=dict)
    people: dict[str, Person] = field(default_factory=dict)
    offices: dict[str, Office] = field(default_factory=dict)
    seats: dict[str, Seat] = field(default_factory=dict)
    terms: list[Term] = field(default_factory=list)
    roles: list[Role] = field(default_factory=list)


def _ymd(v, where: str, errors: list[str]) -> str | None:
    if v is None:
        return None
    s = v.isoformat() if isinstance(v, date) else str(v)
    if not YMD_RE.match(s):
        errors.append(f"{where}: bad date {v!r} (want YYYY-MM-DD)")
        return None
    return s


def _check_keys(d: dict, allowed: set[str], where: str, errors: list[str]) -> None:
    extra = set(d) - allowed
    if extra:
        errors.append(f"{where}: unknown keys {sorted(extra)}")


def _add(table: dict, key: str, value, where: str, errors: list[str]) -> None:
    if key in table:
        errors.append(f"{where}: duplicate id {key!r}")
    else:
        table[key] = value


def _area(d: dict, default_parent: str | None, where: str, errors: list[str]) -> Area | None:
    _check_keys(d, AREA_KEYS, where, errors)
    missing = [k for k in ("id", "kind", "name") if not d.get(k)]
    if missing:
        errors.append(f"{where}: missing {missing}")
        return None
    start = _ymd(d.get("start"), f"{where}: start", errors)
    end = _ymd(d.get("end"), f"{where}: end", errors)
    if start and end and not start < end:
        errors.append(f"{where}: start {start} is not before end {end}")
    return Area(
        id=str(d["id"]),
        kind=d["kind"],
        name=d["name"],
        parent_id=str(d["parent"]) if d.get("parent") else default_parent,
        geoid=str(d["geoid"]) if d.get("geoid") else None,
        boundary_url=d.get("boundary_url"),
        boundary_current=d.get("boundary_current"),
        start=start,
        end=end,
        notes=d.get("notes"),
    )


def _refers(doc: dict) -> bool:
    """Whether a file's `area` is just the id of one that another file defines."""
    return isinstance(doc.get("area"), (str, int))


def _extends(doc: dict) -> bool:
    """Whether a file adds seats or terms to an office another file defines (one listed by `id` alone)."""
    return any("type" not in o for o in doc.get("offices") or [])


def load_file(path: str, doc: dict, seeds: Seeds, errors: list[str]) -> None:
    """Add a parsed file to `seeds`; one that refers to another's area must come after it."""
    where = path
    _check_keys(doc, FILE_KEYS, where, errors)
    if _refers(doc):
        area = seeds.areas.get(str(doc["area"]))
        if area is None:
            errors.append(f"{where}: area {doc['area']!r} not defined in another file")
            return
    else:
        area = _area(doc.get("area") or {}, None, f"{where}: area", errors)
        if area is None:
            return
        _add(seeds.areas, area.id, area, f"{where}: area", errors)
    as_of = _ymd(doc.get("as_of"), f"{where}: as_of", errors)
    basis = doc.get("basis", "official")
    file_sources = list(doc.get("sources") or [])
    for i, a in enumerate(doc.get("areas") or []):
        sub = _area(a, area.id, f"{where}: areas[{i}]", errors)
        if sub:
            _add(seeds.areas, sub.id, sub, f"{where}: areas[{i}]", errors)

    for o in doc.get("offices") or []:
        ow = f"{where}: office {o.get('id')!r}"
        _check_keys(o, OFFICE_KEYS, ow, errors)
        if "type" in o:
            office = Office(id=o["id"], type=o["type"], name=o["name"], jurisdiction_id=area.id)
            _add(seeds.offices, office.id, office, ow, errors)
        else:  # more seats or terms for an office defined in another file
            office = seeds.offices.get(o["id"])
            if office is None:
                errors.append(f"{ow}: not defined in another file")
                continue
            if "name" in o or "members" in o:
                errors.append(f"{ow}: set `name` and `members` where the office is defined")
        local_seats: dict[str, Seat] = {}
        for s in o.get("seats") or []:
            _check_keys(s, SEAT_KEYS, f"{ow} seat {s.get('id')!r}", errors)
            seat = Seat(
                id=f"{office.id}-{s['id']}",
                office_id=office.id,
                area_id=str(s.get("area") or area.id),
                label=s["label"],
                members=s.get("members", 1),
            )
            local_seats[s["id"]] = seat
            _add(seeds.seats, seat.id, seat, ow, errors)
        if not local_seats and "type" not in o:  # its seats, unless it has the one, which terms don't name
            existing = {s.id.removeprefix(f"{office.id}-"): s for s in seeds.seats.values() if s.office_id == office.id}
            local_seats = {} if list(existing) == [office.id] else existing
        elif not local_seats:
            seat = Seat(id=office.id, office_id=office.id, area_id=area.id, label=area.name, members=o.get("members", 1))
            _add(seeds.seats, seat.id, seat, ow, errors)
        elif "members" in o:
            errors.append(f"{ow}: set `members` on its seats")

        for j, t in enumerate(o.get("terms") or []):
            tw = f"{ow} terms[{j}] ({t.get('name')})"
            _check_keys(t, TERM_KEYS, tw, errors)
            if not t.get("name"):
                errors.append(f"{tw}: missing name")
                continue
            person_id = t.get("person") or slug(t["name"])
            person = seeds.people.get(person_id)
            if person is None:
                seeds.people[person_id] = Person(id=person_id, name=t["name"])
            elif person.name != t["name"]:
                errors.append(f"{tw}: person {person_id!r} is also named {person.name!r}")
            if local_seats:
                seat = local_seats.get(t.get("seat"))
                if seat is None:
                    errors.append(f"{tw}: seat {t.get('seat')!r} not in {sorted(local_seats)}")
                    continue
                seat_id = seat.id
            else:
                if t.get("seat"):
                    errors.append(f"{tw}: office has a single seat; drop `seat`")
                seat_id = office.id
            start = _ymd(t.get("start"), f"{tw}: start", errors)
            end = _ymd(t.get("end"), f"{tw}: end", errors)
            # A term with no start was in effect on the file's `as_of`, unless it had already ended.
            observed = _ymd(t.get("observed"), f"{tw}: observed", errors) or (
                as_of if start is None and as_of and (end is None or as_of < end) else None
            )
            if start and end and not start < end:
                errors.append(f"{tw}: start {start} is not before end {end}")
            term_basis = t.get("basis", basis)
            if term_basis not in BASES:
                errors.append(f"{tw}: basis {term_basis!r} not in {BASES}")
            seeds.terms.append(Term(
                person_id=person_id,
                seat_id=seat_id,
                party=t.get("party"),
                start=start,
                end=end,
                observed=observed,
                basis=term_basis,
                notes=t.get("notes"),
                sources=list(t.get("sources") or file_sources),
            ))
            for k, r in enumerate(t.get("roles") or []):
                rw = f"{tw} roles[{k}]"
                _check_keys(r, ROLE_KEYS, rw, errors)
                if r.get("role") is not None and r["role"] not in ROLES:
                    errors.append(f"{rw}: role {r['role']!r} not in {ROLES}")
                if not (r.get("role") or r.get("title")):
                    errors.append(f"{rw}: needs a role or a title")
                r_start = _ymd(r.get("start"), f"{rw}: start", errors)
                seeds.roles.append(Role(
                    person_id=person_id,
                    office_id=office.id,
                    role=r.get("role"),
                    title=r.get("title"),
                    start=r_start,
                    end=_ymd(r.get("end"), f"{rw}: end", errors),
                    observed=_ymd(r.get("observed"), f"{rw}: observed", errors) or (as_of if r_start is None else None),
                ))


def load_people(path: str, doc: dict, seeds: Seeds, errors: list[str]) -> None:
    """Merge `people.yml` (id → attributes) into people found in the seeds."""
    for person_id, attrs in doc.items():
        where = f"{path}: {person_id}"
        person = seeds.people.get(person_id)
        if person is None:
            errors.append(f"{where}: no term references this person")
            continue
        _check_keys(attrs, set(PERSON_ATTRS), where, errors)
        for k in PERSON_ATTRS:
            if k in attrs:
                setattr(person, k, attrs[k])


def check(seeds: Seeds, errors: list[str]) -> None:
    for a in seeds.areas.values():
        if a.parent_id is not None and a.parent_id not in seeds.areas:
            errors.append(f"area {a.id!r}: parent {a.parent_id!r} not defined")
    if not errors:  # a path needs every ancestor
        by_path: dict[str, str] = {}
        for a in seeds.areas.values():
            path = area_path(seeds.areas, a.id)
            other = by_path.setdefault(path, a.id)
            if other != a.id:
                errors.append(f"areas {other!r} and {a.id!r} share the path {path!r}")
    by_geoid: dict[tuple[str, str | None, str], str] = {}
    for a in seeds.areas.values():  # unique within a kind and map: a county and a legislative district can share one
        other = by_geoid.setdefault((a.kind, a.start, a.census_geoid), a.id) if a.census_geoid else a.id
        if other != a.id:
            errors.append(f"areas {other!r} and {a.id!r} share the GEOID {a.census_geoid!r}")
    for s in seeds.seats.values():
        if s.area_id not in seeds.areas:
            errors.append(f"seat {s.id!r}: area {s.area_id!r} not defined")
    for t in seeds.terms:  # a seat on an old map's district can only be held while that map was in use
        seat = seeds.seats.get(t.seat_id)
        a = seat and seeds.areas.get(seat.area_id)
        if a:
            if a.start and t.from_date and t.from_date < a.start or a.end and (t.end is None or t.end > a.end):
                errors.append(f"term {t.person_id} @ {t.seat_id}: {t.from_date}–{t.end or ''} is outside {a.id}'s {a.start or ''}–{a.end or ''}")
    for t in seeds.terms:
        if t.from_date is None and t.end is None:
            errors.append(f"term {t.person_id} @ {t.seat_id}: needs start, end or observed")
    # No seat may hold more people than it has members, checked on each date a term takes effect.
    by_seat: dict[str, list[Term]] = {}
    for t in seeds.terms:
        by_seat.setdefault(t.seat_id, []).append(t)
    for seat_id, terms in by_seat.items():
        members = seeds.seats[seat_id].members
        for at in sorted({t.from_date for t in terms if t.from_date}):
            holders = [t.person_id for t in terms if t.active(at)]
            if len(holders) > members:
                errors.append(f"seat {seat_id!r} on {at}: {len(holders)} holders > {members} members: {holders}")


def _since(seeds: Seeds) -> None:
    """Set each term's `since`: the start of its holder's unbroken service in the office, through terms in any of its
    seats (an old map's districts, say) up to `CONTINUOUS_DAYS` apart. Unknown when that service's first start is."""
    chains: dict[tuple[str, str], list[Term]] = {}
    for t in seeds.terms:
        chains.setdefault((t.person_id, seeds.seats[t.seat_id].office_id), []).append(t)
    for terms in chains.values():
        since, end = None, None
        for t in sorted(terms, key=lambda t: t.from_date or t.end or ""):
            if not (end and t.start and (date.fromisoformat(t.start) - date.fromisoformat(end)).days <= CONTINUOUS_DAYS):
                since = t.start
            t.since, end = since, t.end


def load_texts(texts: dict[str, str], people: str | None = None) -> Seeds:
    """Load seed files given as {path: YAML text}, in order, then `people` (one of those paths), and check them."""
    seeds = Seeds()
    errors: list[str] = []
    docs = {path: yaml.load(text, YamlLoader) or {} for path, text in texts.items()}
    attrs = docs.pop(people) if people is not None else {}
    for path, doc in sorted(docs.items(), key=lambda item: (_refers(item[1]), _extends(item[1]))):  # stable: otherwise as given
        load_file(path, doc, seeds, errors)
    if people is not None:
        load_people(people, attrs, seeds, errors)
    check(seeds, errors)
    if errors:
        raise SeedError(errors)
    _since(seeds)
    return seeds


def load(data_dir: Path) -> Seeds:
    """Load every `*.yml` under `data_dir` (then `people.yml`, if present), and check them."""
    people = data_dir / PEOPLE_FILE
    seeds = load_texts(
        {str(path): path.read_text() for path in sorted(data_dir.rglob("*.yml"))},
        str(people) if people.exists() else None,
    )
    errors = photos.problems(seeds.people)  # not in `load_texts`: older commits' photos have no license
    if errors:
        raise SeedError(errors)
    return seeds
