"""Load and check the seed files under `data/` (format: `data/README.md`)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path, PurePosixPath

import yaml

try:
    from yaml import CSafeLoader as YamlLoader
except ImportError:  # PyYAML built without libyaml: the same loader, slower
    from yaml import SafeLoader as YamlLoader

from electeds import photos
from electeds.socials import PLATFORMS, valid
from electeds.paths import RESERVED, area_path, slug

BASES = ("official", "secondary")
SELECTIONS = ("elected", "appointed", "ex_officio", "hired")  # how a seat is filled
ROLES = ("director", "deputy_director", "mayor", "deputy_mayor")
PEOPLE_FILE = "people.yml"
PERSON_ATTRS = (
    "known_as", "last_name", "bioguide_id", "ballotpedia", "wikidata", "wikipedia", *PLATFORMS, "socials_sources",
    "photo_url", "photo_source", "photo_credit", "photo_license", "photo_crop", "notes",
)

FILE_KEYS = {"area", "as_of", "basis", "sources", "notes", "areas", "offices"}
AREA_KEYS = {"id", "kind", "name", "parent", "geoid", "boundary_url", "boundary_current", "start", "end", "notes", "covers"}
APPOINTMENT_KEYS = {"selection", "appointed_by", "confirmed_by", "ex_officio"}  # on an office, for each of its seats; or on a seat
OFFICE_KEYS = {"id", "type", "name", "members", "seats", "terms"} | APPOINTMENT_KEYS
SEAT_KEYS = {"id", "label", "area", "members"} | APPOINTMENT_KEYS
TERM_KEYS = {
    "name", "person", "seat", "party", "start", "end", "observed", "basis", "roles", "sources", "notes",
    "acting", "appointed_by", "nominated", "confirmed", "expires",
}
ROLE_KEYS = {"role", "title", "start", "end", "observed"}
# A day, or only its month or year where that's all a source gives ("1934", "1934-06"). Compared as strings, a partial
# date sorts before every day in its month or year, so it counts as the first of them.
YMD_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")


def _period_end(s: str) -> str:
    """The day after a date, or after the month or year a partial one names: `'1932'` → `'1933'`, `'1932-12'` → `'1933-01'`."""
    if len(s) == 4:
        return str(int(s) + 1)
    if len(s) == 7:
        y, m = int(s[:4]), int(s[5:])
        return f"{y + m // 12}-{m % 12 + 1:02d}"
    return (date.fromisoformat(s) + timedelta(days=1)).isoformat()


def first_day(s: str) -> date:
    """The day a date, partial or not, counts as: `'1934'` → 1934-01-01, `'1934-06'` → 1934-06-01."""
    return date.fromisoformat((s + "-01-01")[:10])
CONTACTS_DIR = "contacts"  # files in a directory of this name hold contact details (`load_contacts`)
CONTACTS_FILE_KEYS = {"checked", "sources", "notes", "contacts"}
CONTACT_KEYS = {"office", "person", "web", "email", "form", "locations", "sources", "notes"}
LOCATION_KEYS = {"label", "address", "phone", "fax"}
PHONE_RE = re.compile(r"^\(\d{3}\) \d{3}-\d{4}(?: ext\. \d+)?$")  # '(201) 795-6000', '(201) 795-6001 ext. 6008'
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)
URL_RE = re.compile(r"^https?://[^\s]+$")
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
    covers: tuple[str, ...] = ()  # areas wholly inside it, for one with no boundary to compute that from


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
    known_as: str | None = None  # only if it isn't `name` without initials or suffix (`paths.short_name`)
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
    socials: dict[str, list[str]] = field(default_factory=dict)  # platform (`socials.PLATFORMS`) → their handles there
    socials_sources: list[str] = field(default_factory=list)  # pages linking accounts not from Wikidata or Congress's data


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
    selection: str = "elected"
    appointed_by: str | None = None  # an office: whose holder fills the seat (appointed), or the body that hires for it (hired)
    confirmed_by: str | None = None  # an office (a body): which must consent
    ex_officio: str | None = None  # an office: whose holder sits in this seat by virtue of holding it
    position: int = 0  # its place in its office's `seats:` list, which orders a board's seats on the site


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
    acting: bool = False  # holds the seat without its regular appointment or election (designated, or by succession)
    appointed_by: str | None = None  # an office: who put them there, if not the seat's `appointed_by` (a vacancy in an elected seat)
    nominated: str | None = None
    confirmed: str | None = None
    expires: str | None = None  # the scheduled end of a fixed term, which appointees often serve past
    since: str | None = None  # derived on load: see `_since`
    appointer_id: str | None = None  # derived on load: see `_appointers`

    @property
    def from_date(self) -> str | None:
        """First date the term counts as in effect: its start, else the date it was observed."""
        return self.start or self.observed

    def active(self, at: str) -> bool:
        return self.from_date is not None and self.from_date <= at and (self.end is None or at < self.end)

    def overlaps(self, lo: str, hi: str) -> bool:
        """In effect at some point in `[lo, hi)`."""
        return self.from_date is not None and self.from_date < hi and (self.end is None or lo < self.end)


@dataclass
class Location:
    """An office (in the other sense): where to write or call."""
    label: str | None = None  # 'District office', 'Washington office', 'Clerk of the Board'
    address: str | None = None
    phone: str | None = None
    fax: str | None = None


@dataclass
class Contact:
    """Public contact details: an office's own (`person_id` None: its page, its clerk), or its holder's while in it."""
    office_id: str
    person_id: str | None
    checked: str  # when last checked against `sources`
    sources: list[str]
    web: str | None = None  # their page on the government's site, or the office's
    email: str | None = None
    form: str | None = None  # a web contact form
    locations: list[Location] = field(default_factory=list)
    notes: str | None = None


@dataclass
class Seeds:
    areas: dict[str, Area] = field(default_factory=dict)
    people: dict[str, Person] = field(default_factory=dict)
    offices: dict[str, Office] = field(default_factory=dict)
    seats: dict[str, Seat] = field(default_factory=dict)
    terms: list[Term] = field(default_factory=list)
    roles: list[Role] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)


def _ymd(v, where: str, errors: list[str]) -> str | None:
    if v is None:
        return None
    s = v.isoformat() if isinstance(v, date) else str(v)
    try:
        if not YMD_RE.match(s):
            raise ValueError
        first_day(s)
    except ValueError:
        errors.append(f"{where}: bad date {v!r} (want YYYY-MM-DD, or YYYY-MM or YYYY where only those are known)")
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
    covers = d.get("covers") or []
    if not isinstance(covers, list):
        errors.append(f"{where}: covers is not a list")
        covers = []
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
        covers=tuple(str(c) for c in covers),
    )


def _refers(doc: dict) -> bool:
    """Whether a file's `area` is just the id of one that another file defines."""
    return isinstance(doc.get("area"), (str, int))


def _extends(doc: dict) -> bool:
    """Whether a file adds seats or terms to an office another file defines (one listed by `id` alone)."""
    return any("type" not in o for o in doc.get("offices") or [])


def _flag(v, where: str, errors: list[str]) -> bool:
    if not isinstance(v, bool):
        errors.append(f"{where}: {v!r} is not true or false")
        return False
    return v


def _appointment(seat: dict, office: dict, where: str, errors: list[str]) -> dict:
    """How a seat is filled: its own `selection`, `appointed_by` and `confirmed_by`, else its office's."""
    r = {k: seat.get(k, office.get(k)) for k in APPOINTMENT_KEYS}
    r["selection"] = r["selection"] or "elected"
    if r["selection"] not in SELECTIONS:
        errors.append(f"{where}: selection {r['selection']!r} not in {SELECTIONS}")
    # `appointed_by: null`, on the seat: by someone outside this database, whom its label names (Amtrak's seat on the
    # Gateway Development Commission).
    outside = "appointed_by" in seat and seat["appointed_by"] is None
    if (r["selection"] in ("appointed", "hired")) != (r["appointed_by"] is not None or outside):
        errors.append(f"{where}: an appointed or hired seat names who fills it (`appointed_by`), and only such a seat does")
    if r["confirmed_by"] is not None and r["appointed_by"] is None:
        errors.append(f"{where}: `confirmed_by` without `appointed_by`")
    if (r["selection"] == "ex_officio") != (r["ex_officio"] is not None):
        errors.append(f"{where}: an ex officio seat names the office whose holder sits (`ex_officio`), and only such a seat does")
    return r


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
        for k, s in enumerate(o.get("seats") or []):
            _check_keys(s, SEAT_KEYS, f"{ow} seat {s.get('id')!r}", errors)
            seat = Seat(
                id=f"{office.id}-{s['id']}",
                office_id=office.id,
                area_id=str(s.get("area") or area.id),
                label=s["label"],
                members=s.get("members", 1),
                **_appointment(s, o, f"{ow} seat {s.get('id')!r}", errors),
                position=k,
            )
            local_seats[s["id"]] = seat
            _add(seeds.seats, seat.id, seat, ow, errors)
        if not local_seats and "type" not in o:  # its seats, unless it has the one, which terms don't name
            existing = {s.id.removeprefix(f"{office.id}-"): s for s in seeds.seats.values() if s.office_id == office.id}
            local_seats = {} if list(existing) == [office.id] else existing
        elif not local_seats:
            seat = Seat(
                id=office.id, office_id=office.id, area_id=area.id, label=area.name, members=o.get("members", 1),
                **_appointment({}, o, ow, errors),
            )
            _add(seeds.seats, seat.id, seat, ow, errors)
        elif "members" in o:
            errors.append(f"{ow}: set `members` on its seats")
        if "type" not in o and APPOINTMENT_KEYS & set(o):
            errors.append(f"{ow}: set {sorted(APPOINTMENT_KEYS & set(o))} where the office is defined")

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
                acting=_flag(t.get("acting", False), f"{tw}: acting", errors),
                appointed_by=t.get("appointed_by"),
                nominated=_ymd(t.get("nominated"), f"{tw}: nominated", errors),
                confirmed=_ymd(t.get("confirmed"), f"{tw}: confirmed", errors),
                expires=_ymd(t.get("expires"), f"{tw}: expires", errors),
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
            if k not in attrs:
                continue
            if k in PLATFORMS:
                handles = attrs[k] if isinstance(attrs[k], list) else [attrs[k]]
                if bad := [h for h in handles if not isinstance(h, str) or not valid(k, h)]:
                    errors.append(f"{where}: not {k} handles: {bad}")
                person.socials[k] = handles
            else:
                setattr(person, k, attrs[k])


def is_contacts(path: str) -> bool:
    return PurePosixPath(path).parent.name == CONTACTS_DIR


def load_contacts(path: str, doc: dict, seeds: Seeds, errors: list[str]) -> None:
    """A contacts file (format: `data/README.md`). Each entry's office must exist, and its person must have held it."""
    _check_keys(doc, CONTACTS_FILE_KEYS, path, errors)
    if doc.get("checked") is None:
        errors.append(f"{path}: needs `checked`")
    checked = _ymd(doc.get("checked"), f"{path}: checked", errors)
    file_sources = doc.get("sources") or []
    held = {(t.person_id, seeds.seats[t.seat_id].office_id) for t in seeds.terms if t.seat_id in seeds.seats}
    seen = {(c.office_id, c.person_id) for c in seeds.contacts}
    for i, d in enumerate(doc.get("contacts") or []):
        office, person = d.get("office"), d.get("person")
        where = f"{path}: contacts[{i}] ({office}{f' / {person}' if person else ''})"
        _check_keys(d, CONTACT_KEYS, where, errors)
        if office not in seeds.offices:
            errors.append(f"{where}: no office {office!r}")
            continue
        if person is not None and (person, office) not in held:
            errors.append(f"{where}: {person!r} has no term in {office!r}")
        if (office, person) in seen:
            errors.append(f"{where}: listed twice")
        seen.add((office, person))
        locations = []
        for j, loc in enumerate(d.get("locations") or []):
            at = f"{where}: locations[{j}]"
            _check_keys(loc, LOCATION_KEYS, at, errors)
            if not (loc.get("address") or loc.get("phone")):
                errors.append(f"{at}: needs an address or a phone")
            for k in ("phone", "fax"):
                if loc.get(k) is not None and not PHONE_RE.match(str(loc[k])):
                    errors.append(f"{at}: bad {k} {loc[k]!r} (want '(201) 795-6000')")
            locations.append(Location(**{k: loc.get(k) for k in LOCATION_KEYS}))
        for k in ("web", "form"):
            if d.get(k) is not None and not URL_RE.match(d[k]):
                errors.append(f"{where}: bad {k} {d[k]!r}")
        if d.get("email") is not None and not EMAIL_RE.match(d["email"]):
            errors.append(f"{where}: bad email {d['email']!r}")
        if not (d.get("web") or d.get("email") or d.get("form") or locations):
            errors.append(f"{where}: no contact details")
        sources = d.get("sources") or file_sources
        if not sources:
            errors.append(f"{where}: no sources, here or for the file")
        for url in sources:
            if not URL_RE.match(url):
                errors.append(f"{where}: bad source {url!r}")
        seeds.contacts.append(Contact(
            office, person, checked or "", list(sources), d.get("web"), d.get("email"), d.get("form"), locations, d.get("notes"),
        ))


def _check_ex_officio(seeds: Seeds, errors: list[str]) -> None:
    """An ex officio seat's holder holds the office it goes with, for as long as they're in the seat."""
    for t in seeds.terms:
        seat = seeds.seats[t.seat_id]
        office = seat.ex_officio
        if seat.selection != "ex_officio" or office not in seeds.offices:
            continue
        lo = t.start or t.observed
        covers = [
            u for u in seeds.terms
            if u.person_id == t.person_id and seeds.seats[u.seat_id].office_id == office
            and (u.start is None or (lo is not None and u.start <= lo))
            and (u.end is None or (t.end is not None and t.end <= u.end))
        ]
        if not covers:
            errors.append(f"term {t.person_id} @ {t.seat_id}: an ex officio seat's holder must hold {office!r} for the whole term")


def _check_roles(seeds: Seeds, errors: list[str]) -> None:
    """A role belongs to a person and an office, not to one of their terms: one held across a reappointment is written
    once, so two of the same role at once is a mistake."""
    seen: dict[tuple, list[Role]] = {}
    for r in seeds.roles:
        k = (r.person_id, r.office_id, r.role, r.title)
        lo = r.start or r.observed
        for o in seen.get(k, []):
            o_lo = o.start or o.observed
            if (lo is None or o.end is None or lo < o.end) and (o_lo is None or r.end is None or o_lo < r.end):
                errors.append(f"role {r.title or r.role!r} of {r.person_id} on {r.office_id}: recorded twice for the same dates")
        seen.setdefault(k, []).append(r)


def check(seeds: Seeds, errors: list[str]) -> None:
    for a in seeds.areas.values():
        if a.parent_id is not None and a.parent_id not in seeds.areas:
            errors.append(f"area {a.id!r}: parent {a.parent_id!r} not defined")
    for a in seeds.areas.values():
        for c in a.covers:
            if c not in seeds.areas:
                errors.append(f"area {a.id!r}: covers {c!r}, which isn't defined")
    by_path: dict[str, str] = {}
    if not errors:  # a path needs every ancestor
        for a in seeds.areas.values():
            path = area_path(seeds.areas, a.id)
            other = by_path.setdefault(path, a.id)
            if other != a.id:
                errors.append(f"areas {other!r} and {a.id!r} share the path {path!r}")
    for id in seeds.people:  # an id is also a path to their page (`paths.person_paths`)
        if id in RESERVED or id in by_path:
            errors.append(f"person {id!r}: the site uses /{id} for something else; set `person` on their terms")
    by_geoid: dict[tuple[str, str | None, str], str] = {}
    for a in seeds.areas.values():  # unique within a kind and map: a county and a legislative district can share one
        other = by_geoid.setdefault((a.kind, a.start, a.census_geoid), a.id) if a.census_geoid else a.id
        if other != a.id:
            errors.append(f"areas {other!r} and {a.id!r} share the GEOID {a.census_geoid!r}")
    for s in seeds.seats.values():
        if s.area_id not in seeds.areas:
            errors.append(f"seat {s.id!r}: area {s.area_id!r} not defined")
        for k in ("appointed_by", "confirmed_by", "ex_officio"):
            if getattr(s, k) is not None and getattr(s, k) not in seeds.offices:
                errors.append(f"seat {s.id!r}: {k} {getattr(s, k)!r} is not an office")
    for t in seeds.terms:
        if t.appointed_by is not None and t.appointed_by not in seeds.offices:
            errors.append(f"term {t.person_id} @ {t.seat_id}: appointed_by {t.appointed_by!r} is not an office")
    _check_ex_officio(seeds, errors)
    _check_roles(seeds, errors)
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
            if not (end and t.start and (first_day(t.start) - first_day(end)).days <= CONTINUOUS_DAYS):
                since = t.start
            t.since, end = since, t.end


def _appointers(seeds: Seeds) -> None:
    """Set each appointee's `appointer_id`: who held the appointing office (the term's `appointed_by`, else its seat's)
    on the day they were nominated, else confirmed, else took office; for a date known only to its month or year, only
    if one person held the office all of it ("1932": not Governor Larson, whose term ended on January 19). None for
    acting holders, unless their term names who put them there."""
    holders: dict[str, list[Term]] = {}
    for t in seeds.terms:
        holders.setdefault(seeds.seats[t.seat_id].office_id, []).append(t)
    for t in seeds.terms:
        office = t.appointed_by or (None if t.acting else seeds.seats[t.seat_id].appointed_by)
        on = t.nominated or t.confirmed or t.start
        if office and on:
            last = (first_day(_period_end(on)) - timedelta(days=1)).isoformat()
            held = holders.get(office, [])
            ids = {h.person_id for h in held if h.overlaps(on, _period_end(on))}
            first_and_last = [{h.person_id for h in held if h.active(d)} for d in (on, last)]
            t.appointer_id = ids.pop() if len(ids) == 1 and first_and_last == [ids, ids] else None


def load_texts(texts: dict[str, str], people: str | None = None) -> Seeds:
    """Load seed files given as {path: YAML text}, in order, then `people` (one of those paths), and check them."""
    seeds = Seeds()
    errors: list[str] = []
    docs = {path: yaml.load(text, YamlLoader) or {} for path, text in texts.items()}
    attrs = docs.pop(people) if people is not None else {}
    contacts = {path: docs.pop(path) for path in list(docs) if is_contacts(path)}
    for path, doc in sorted(docs.items(), key=lambda item: (_refers(item[1]), _extends(item[1]))):  # stable: otherwise as given
        load_file(path, doc, seeds, errors)
    if people is not None:
        load_people(people, attrs, seeds, errors)
    check(seeds, errors)
    if not errors:  # contacts refer to terms
        for path, doc in contacts.items():
            load_contacts(path, doc, seeds, errors)
    if errors:
        raise SeedError(errors)
    _since(seeds)
    _appointers(seeds)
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
