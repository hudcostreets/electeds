"""Past terms in the Legislature, on the districts as drawn when they were served: `data/34/history/legislature-*.yml`.

From the rosters in the Legislature's bulk downloads, one per two-year session since 1996 (dBase tables through 2012-13,
text after that, and only an Access database for 2022-23), and `sources/legislature-history.yml`: the sessions before
1996, the days members joined or left mid-session, and which roster names are people already in the seeds.
"""

from __future__ import annotations

import csv
import io
import re
import struct
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from electeds.rosters import full_name
from electeds.seeds import first_day as seeds_first_day

PUB = "https://pub.njleg.gov"
ROSTER_MANIFEST = "sources/njleg-rosters.yml"  # 1996-97 to 2022-23; later sessions are in `sources/njleg.yml`
CHANGES = "sources/legislature-history.yml"


def roster_path(session: int) -> str:
    """The bulk-download file with a session's roster (the session starts in `session`, an even year)."""
    if session < 2000:
        return f"leg-databases/{session % 100:02d}{(session + 1) % 100:02d}data/DBASE.ZIP"
    if session <= 2012:
        return f"leg-databases/{session}data/dbase.zip"
    if session == 2022:  # its text export lacks ROSTER
        return f"leg-databases/{session}data/DB{session}.zip"
    return f"leg-databases/{session}data/DB{session}_TEXT.zip"


def first_day(session: int) -> str:
    """A Legislature's first day: noon on the second Tuesday in January of an even year (N.J. Const. art. IV, § 1, ¶ 3)."""
    jan1 = date(session, 1, 1)
    first_tuesday = jan1 + timedelta(days=(1 - jan1.weekday()) % 7)
    return (first_tuesday + timedelta(days=7)).isoformat()


@dataclass(frozen=True)
class Member:
    """A roster row: someone who sat in a house, for a district, at some time in a session."""

    session: int
    house: str  # A | S
    district: int
    name: str  # "First M. Last Suffix", as the roster spells it
    party: str | None
    status: str  # Active | Resigned | Deceased | Other
    key: int | None  # Roster Key, in the rosters since 2014-15


def _dbf(body: bytes) -> list[dict[str, str]]:
    """A dBase III table's records, by upper-cased field name; deleted records are left out."""
    n, header, size = struct.unpack("<IHH", body[4:12])
    fields = [(body[i:i + 11].split(b"\0")[0].decode().upper(), body[i + 16]) for i in range(32, header - 1, 32)]
    rows = []
    for k in range(n):
        record = body[header + k * size: header + (k + 1) * size]
        if record[:1] == b"*":
            continue
        row, at = {}, 1
        for name, width in fields:
            row[name] = record[at:at + width].decode("cp1252").strip()
            at += width
        rows.append(row)
    return rows


def _mdb(body: bytes, table: str) -> list[dict[str, str]]:
    """An Access table's rows. The parser pads some numeric columns with stray values past the last row, so rows are
    counted by a text column."""
    from access_parser import AccessParser

    with tempfile.NamedTemporaryFile(suffix=".mdb") as f:
        f.write(body)
        f.flush()
        cols = AccessParser(f.name).parse_table(table)
    n = len(cols["House"])
    return [{k.upper(): "" if v[i] is None else str(v[i]).strip() for k, v in cols.items()} for i in range(n)]


def roster_rows(path: str, body: bytes) -> list[dict[str, str]]:
    """The `ROSTER` table in a session's bulk file, by upper-cased column name."""
    z = zipfile.ZipFile(io.BytesIO(body))
    names = {n.upper(): n for n in z.namelist()}
    if "ROSTER.DBF" in names:
        return _dbf(z.read(names["ROSTER.DBF"]))
    if "ROSTER.TXT" in names:
        text = z.read(names["ROSTER.TXT"]).decode("cp1252")
        return [{k.upper(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text))]
    (mdb,) = (n for n in z.namelist() if n.lower().endswith(".mdb"))
    return _mdb(z.read(mdb), "Roster")


def members(session: int, rows: list[dict[str, str]]) -> list[Member]:
    return [
        Member(
            session,
            r["HOUSE"],
            int(float(r["DISTRICT"])),
            full_name(r["FIRSTNAME"], r["MIDNAME"], r["LASTNAME"], r["SUFFIX"]),
            r["PARTY"] or None,
            r["LEGSTATUS"],
            int(float(r["ROSTER KEY"])) if r.get("ROSTER KEY") else None,
        )
        for r in rows
    ]


def read_rosters(archive: Path, manifests: list[Path], sessions: list[int]) -> dict[int, list[Member]]:
    """Each session's roster, from `archive`, checked against whichever manifest lists its file."""
    from electeds import leg

    listed = {}
    for m in manifests:
        listed |= leg.read_manifest(m)
    wanted = {roster_path(s): listed[roster_path(s)] for s in sessions}
    files = leg.verified(archive, wanted)
    return {s: members(s, roster_rows(roster_path(s), files[roster_path(s)])) for s in sessions}


# Generating the history files


class HistoryError(Exception):
    pass


@dataclass(frozen=True)
class Map:
    year: int  # of its first election
    start: str  # the day members elected on it took office
    end: str | None  # the day the next map's did; None for today's
    sessions: tuple[int, ...]
    boundary_url: str | None = None


TIGERWEB = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
PREVGENZ = "https://www2.census.gov/geo/tiger/PREVGENZ"
MAPS = (
    Map(1991, first_day(1992), first_day(2002), tuple(range(1992, 2002, 2)), f"{PREVGENZ}/su/su00shp/su34_d00_shp.zip"),
    Map(2001, first_day(2002), first_day(2012), tuple(range(2002, 2012, 2)), f"{TIGERWEB}/tigerWMS_Census2010/MapServer/68"),
    Map(2011, first_day(2012), first_day(2024), tuple(range(2012, 2024, 2)), f"{TIGERWEB}/tigerWMS_ACS2019/MapServer/54"),
    Map(2023, first_day(2024), None, (2024, 2026)),  # today's: `legislature.yml`
)
CURRENT = MAPS[-1]
DISTRICTS = 40
OFFICES = {"S": "34-state-senate", "A": "34-state-assembly"}
SEATS = {"S": 1, "A": 2}
HISTORY_DIR = "34/history"
HEADER = (
    "# Generated by `electeds history legislature` from the Legislature's rosters and `sources/legislature-history.yml`;\n"
    "# change those, not this file.\n"
)


def map_of(session: int) -> Map:
    (m,) = (m for m in MAPS if session in m.sessions)
    return m


def seat_id(m: Map, district: int) -> str:
    return f"district-{district}" if m is CURRENT else f"district-{district}@{m.year}"


@dataclass
class Stint:
    """One person in one house's seat for a district, within one session."""

    name: str  # as listed
    person: str  # id
    session: int
    house: str
    district: int
    party: str | None
    start: str
    end: str | None  # None: still serving
    sources: list[str]
    notes: str | None = None


@dataclass
class Changes:
    """`sources/legislature-history.yml`."""

    names: dict[str, str]  # roster spelling → the name the person is listed under
    people: dict[str, str]  # listed name → person id, where it isn't the name's slug
    sessions: dict[int, dict]  # rosters the bulk downloads lack: session → {sources, members}
    dates: dict[tuple[int, str, int, str], dict]  # (session, house, district, roster name) → {start, end, sources, notes}
    added: list[dict]  # people missing from a roster, with both dates and a party
    parties: dict[tuple[int, str, int, str], dict]  # the same keys → {parties: [{party, since}], sources, notes}

    @classmethod
    def read(cls, path: Path) -> Changes:
        import yaml

        doc = yaml.safe_load(path.read_text()) if path.exists() else {}
        doc = doc or {}
        dates, added = {}, []
        for c in doc.get("changes") or []:
            c = {k: v.isoformat() if isinstance(v, date) else str(v) if k in ("start", "end") else v for k, v in c.items()}
            key = (int(c["session"]), c["house"], int(c["district"]), c["name"])
            if key in dates:
                raise HistoryError(f"two changes for {key}")
            dates[key] = c
            if c.get("added"):
                added.append(c)
        parties = {}
        for c in doc.get("parties") or []:
            parties[(int(c["session"]), c["house"], int(c["district"]), c["name"])] = c
        sessions = {int(k): v for k, v in (doc.get("sessions") or {}).items()}
        return cls(doc.get("names") or {}, doc.get("people") or {}, sessions, dates, added, parties)


def _iso(v) -> str:
    return v.isoformat() if isinstance(v, date) else str(v)


def _day(s: str) -> str:
    """The day a date counts as, partial or not (`2009-03` → `2009-03-01`), for comparing."""
    return seeds_first_day(s).isoformat()


def _date(s: str) -> date | str:
    """A full date as a date (YAML writes it unquoted), a month or year as written."""
    return date.fromisoformat(s) if len(s) == 10 else s


def bulk_url(session: int) -> str:
    return f"{PUB}/{roster_path(session)}"


def all_rows(rosters: dict[int, list[Member]], changes: Changes) -> tuple[dict[int, list[Member]], dict[int, list[str]]]:
    """Every session's rows, and its sources: the bulk downloads' rosters, the sessions before them from
    `changes.sessions`, and the people `changes` adds."""
    rows: dict[int, list[Member]] = {s: list(ms) for s, ms in rosters.items()}
    sources: dict[int, list[str]] = {s: [bulk_url(s)] for s in rosters}
    for s, doc in changes.sessions.items():
        rows[s] = [Member(s, r["house"], int(r["district"]), r["name"], r.get("party"), r.get("status", "Active"), None) for r in doc["members"]]
        sources[s] = list(doc.get("sources") or [])
    for c in changes.added:
        rows.setdefault(int(c["session"]), []).append(Member(int(c["session"]), c["house"], int(c["district"]), c["name"], c.get("party"), "Added", None))
    return rows, sources


def stints(rows: dict[int, list[Member]], sources: dict[int, list[str]], changes: Changes, ids: dict[str, str], last: int) -> list[Stint]:
    """Every member's time in each seat in each session, from `rows` (`all_rows`) and the mid-session dates in
    `changes`. `ids`: listed name → person id. `last`: the current session, whose Active members are still serving."""
    out, problems, used, seen = [], [], set(), set()
    for s in sorted(rows):
        nxt = first_day(s + 2)
        for m in rows[s]:
            key = (s, m.house, m.district, m.name)
            if key in seen:  # a roster lists some members twice
                continue
            seen.add(key)
            c = changes.dates.get(key, {})
            if c:
                used.add(key)
            if c.get("served") is False:  # listed, but left before the session began
                continue
            name = changes.names.get(m.name, m.name)
            start = c.get("start") or first_day(s)
            end = c.get("end") or (None if s == last and m.status in ("Active", "Added") else nxt)
            if m.status in ("Resigned", "Deceased", "Other") and not c.get("end"):
                problems.append(f"{s} {m.house}{m.district} {m.name} ({m.status}): no end")
            if end and _day(end) <= _day(start):
                problems.append(f"{s} {m.house}{m.district} {m.name}: ends ({end}) by the day it starts ({start})")
            own = (changes.sessions.get(s) or {}).get("district_sources", {}).get(m.district, [])
            srcs = sources[s] + own
            srcs += [u for u in c.get("sources") or [] if u not in srcs]
            p = changes.parties.get(key)
            if p is None:
                # `breaks`: times the member was out of the seat mid-session (removed, then seated again)
                cuts = [start, *(d for b in c.get("breaks") or [] for d in (_iso(b["from"]), _iso(b["to"]))), end]
                for i, (a, b) in enumerate(zip(cuts[::2], cuts[1::2])):
                    if b and _day(b) <= _day(a):
                        problems.append(f"{s} {m.house}{m.district} {m.name}: `breaks` out of order")
                    out.append(Stint(name, ids[name], s, m.house, m.district, m.party, a, b, srcs, c.get("notes") if i == 0 else None))
                continue
            if c.get("breaks"):
                problems.append(f"{key}: both `breaks` and `parties`")
            used.add(key)
            # The roster gives one party, at its export; the member changed during the session.
            periods = p["parties"]
            if "since" in periods[0] or any("since" not in q for q in periods[1:]):
                problems.append(f"{key}: only `parties` after the first have `since`")
                continue
            cuts = [start] + [_iso(q["since"]) for q in periods[1:]] + [end]
            srcs += [u for u in p.get("sources") or [] if u not in srcs]
            for q, a, b in zip(periods, cuts, cuts[1:]):
                out.append(Stint(name, ids[name], s, m.house, m.district, q["party"], a, b, srcs, p.get("notes") if a == start else None))
    problems += [f"{k}: matches no roster row" for k in [*changes.dates, *changes.parties] if k not in used]

    # No more members in a seat than it has, on any day.
    by_seat: dict[tuple[int, str, int], list[Stint]] = {}
    for st in out:
        by_seat.setdefault((st.session, st.house, st.district), []).append(st)
    for (s, house, district), sts in sorted(by_seat.items()):
        days = sorted({_day(st.start) for st in sts} | {_day(st.end) for st in sts if st.end})
        for d in days:
            serving = [st.name for st in sts if _day(st.start) <= d and (st.end is None or d < _day(st.end))]
            if len(serving) > SEATS[house]:
                problems.append(f"{s} {house}{district}: {len(serving)} members on {d}: {', '.join(serving)}")
                break
    if problems:
        raise HistoryError("\n".join(problems))
    return out


@dataclass
class Term:
    name: str
    person: str
    house: str
    district: int
    map: Map
    party: str | None
    start: str
    end: str | None
    sources: list[str]
    notes: list[str]


def join(stints: list[Stint]) -> list[Term]:
    """A person's stints in one seat on one map, with one party, joined where each starts the day the last ended."""
    out: list[Term] = []
    last: dict[tuple, Term] = {}
    for st in sorted(stints, key=lambda st: (st.start, st.person, st.house)):
        m = map_of(st.session)
        key = (st.person, st.house, st.district, m.year, st.party)
        t = last.get(key)
        if t and t.end == st.start:
            t.end = st.end
            t.sources += [u for u in st.sources if u not in t.sources]
            if st.notes:
                t.notes.append(st.notes)
            continue
        t = last[key] = Term(st.name, st.person, st.house, st.district, m, st.party, st.start, st.end, list(st.sources), [st.notes] if st.notes else [])
        out.append(t)
    return out


def _term(t: Term) -> dict:
    from electeds.paths import slug

    return {
        "name": t.name,
        **({"person": t.person} if t.person != slug(t.name) else {}),
        "seat": seat_id(t.map, t.district),
        **({"party": t.party} if t.party else {}),
        "start": _date(t.start),
        **({"end": _date(t.end)} if t.end else {}),
        "sources": t.sources,
        **({"notes": " ".join(t.notes)} if t.notes else {}),
    }


def _dump(doc: dict) -> str:
    import yaml

    class Dumper(yaml.SafeDumper):
        def ignore_aliases(self, data) -> bool:  # write a repeated date out each time, not as `&id001`
            return True

    return HEADER + yaml.dump(doc, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=120)


def files(terms: list[Term], sources: dict[int, list[str]]) -> dict[str, str]:
    """`data/34/history/legislature-<map>.yml` for each earlier map (its districts, seats and members), and today's
    map's (members who have left; `legislature.yml` has those serving). `sources`: each map's, by its year."""
    out = {}
    order = lambda t: (t.district, t.start, t.name)  # noqa: E731
    for m in MAPS:
        on_map = [t for t in terms if t.map is m]
        if m is CURRENT:
            out[f"{HISTORY_DIR}/legislature-{m.year}.yml"] = _dump({
                "area": "34",
                "basis": "official",
                "sources": sources[m.year],
                "notes": f"Members elected on today's map (in use since {m.start}) who have left; those serving are in `legislature.yml`.",
                "offices": [
                    {"id": OFFICES[h], "terms": [_term(t) for t in sorted(on_map, key=order) if t.house == h and t.end]}
                    for h in ("S", "A")
                ],
            })
            continue
        start, end = date.fromisoformat(m.start), date.fromisoformat(m.end)
        out[f"{HISTORY_DIR}/legislature-{m.year}.yml"] = _dump({
            "area": "34",
            "basis": "official",
            "sources": sources[m.year],
            "notes": (
                f"The legislative districts first used in the {m.year} elections, for the Legislatures that took office "
                f"from {m.start} to {first_day(m.sessions[-1])}. Each elects one senator and two members of the General Assembly."
            ),
            "areas": [
                {
                    "id": f"34-ld-{n}@{m.year}",
                    "kind": "legislative_district",
                    "name": f"New Jersey Legislative District {n}, {m.year} map",
                    "geoid": f"34{n:03d}",
                    "boundary_url": m.boundary_url,
                    "boundary_current": True,
                    "start": start,
                    "end": end,
                }
                for n in range(1, DISTRICTS + 1)
            ],
            "offices": [
                {
                    "id": OFFICES[h],
                    "seats": [
                        {
                            "id": seat_id(m, n),
                            "label": f"District {n}, {m.year} map",
                            "area": f"34-ld-{n}@{m.year}",
                            **({"members": SEATS[h]} if SEATS[h] > 1 else {}),
                        }
                        for n in range(1, DISTRICTS + 1)
                    ],
                    "terms": [_term(t) for t in sorted(on_map, key=order) if t.house == h],
                }
                for h in ("S", "A")
            ],
        })
    return out


@dataclass
class Legislature:
    files: dict[str, str]  # path under `data/` → YAML
    current: dict[str, str]  # today's members' names → the start their term should have: on today's map, or later
    mismatches: list[str]  # today's members whose unbroken service, by these records, starts on another day than their term says


def legislature(rosters: dict[int, list[Member]], changes: Changes, seeds, last: int, today: str) -> Legislature:
    """`seeds`: without the files this writes. `last`: the current session."""
    from electeds.paths import slug

    office_of = {s.id: s.office_id for s in seeds.seats.values()}
    current = [t for t in seeds.terms if office_of.get(t.seat_id) in OFFICES.values() and (not t.end or t.end > today)]
    legislators = {t.person_id for t in current}

    rows, sources = all_rows(rosters, changes)
    problems = []
    ids: dict[str, str] = {}
    for s, ms in rows.items():
        for m in ms:
            listed = changes.names.get(m.name, m.name)
            pid = changes.people.get(listed) or slug(listed)
            ids[listed] = pid
            if pid in seeds.people and pid not in legislators and listed not in changes.people:
                problems.append(f"{s} {m.house}{m.district} {m.name}: {pid!r} is someone in the seeds; confirm in `people`, or rename")
    for m in rosters.get(last, []):
        pid = ids[changes.names.get(m.name, m.name)]
        seat = f"{OFFICES[m.house]}-district-{m.district}"
        if m.status == "Active" and not any(t.person_id == pid and t.seat_id == seat for t in current):
            problems.append(f"{last} {m.house}{m.district} {m.name}: {pid!r} isn't serving in that seat in `legislature.yml`")
    if problems:
        raise HistoryError("\n".join(problems))

    all_terms = join(stints(rows, sources, changes, ids, last))
    by_map = {
        m.year: [f"{PUB}/leg-databases/", *dict.fromkeys(u for s in m.sessions for u in (changes.sessions.get(s) or {}).get("sources") or [])]
        for m in MAPS
    }
    out = files(all_terms, by_map)

    # Today's members: their terms start on today's map, or later; their service before is in the files above.
    starts, mismatches = {}, []
    for t in current:
        person = seeds.people[t.person_id]
        house = next(h for h, o in OFFICES.items() if o == office_of[t.seat_id])
        starts[person.name] = max(CURRENT.start, t.start)
        run = t.start if t.start < CURRENT.start else None  # the file's start, if it's on an earlier map
        if run is None:
            continue
        chain = sorted((x for x in all_terms if x.person == t.person_id and x.house == house and x.end), key=lambda x: x.start)
        first = CURRENT.start
        for x in reversed(chain):
            if x.end and 0 <= (date.fromisoformat(first) - seeds_first_day(x.end)).days <= 31:
                first = x.start
        if first != run:
            mismatches.append(f"{person.name} ({house}): `legislature.yml` says {run}; the rosters, {first}")
    return Legislature(out, starts, mismatches)


# Wikidata's items for membership of each house, and a query for every statement of them, with the item's names.
WIKIDATA_HOUSES = {"Q18536527": "A", "Q19385767": "S"}
WIKIDATA_QUERY = """
SELECT ?item ?pos ?start ?end ?districtLabel (GROUP_CONCAT(DISTINCT ?label; separator="|") AS ?name) (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?alts) WHERE {
  VALUES ?pos { %s }
  ?item p:P39 ?st . ?st ps:P39 ?pos .
  OPTIONAL { ?st pq:P580 ?start }
  OPTIONAL { ?st pq:P582 ?end }
  OPTIONAL { ?st pq:P768 ?district . ?district rdfs:label ?districtLabel . FILTER(LANG(?districtLabel) = "en") }
  OPTIONAL { ?item rdfs:label ?label . FILTER(LANG(?label) IN ("en", "mul")) }
  OPTIONAL { ?item skos:altLabel ?alt . FILTER(LANG(?alt) IN ("en", "mul")) }
}
GROUP BY ?item ?st ?pos ?start ?end ?districtLabel
""" % " ".join(f"wd:{q}" for q in WIKIDATA_HOUSES)
NAME_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "edd", "esq", "md", "phd", "rev"}
SURNAME_PARTICLES = {"da", "de", "del", "della", "der", "di", "du", "la", "le", "st", "van", "von"}  # `Daniel Van Pelt`


@dataclass(frozen=True)
class Held:
    """One Wikidata statement that someone held a seat in a house."""
    qid: str
    names: tuple[str, ...]
    house: str
    district: int | None
    start: str | None
    end: str | None


def held(rows: list[dict[str, str]]) -> list[Held]:
    """`WIKIDATA_QUERY`'s rows."""
    out = []
    for r in rows:
        d = re.match(r"(\d+)", r.get("districtLabel", ""))
        names = tuple(dict.fromkeys(n for n in [*r.get("name", "").split("|"), *r.get("alts", "").split("|")] if n))  # English and `mul` labels
        out.append(Held(
            r["item"].rsplit("/", 1)[1], names, WIKIDATA_HOUSES[r["pos"].rsplit("/", 1)[1]],
            int(d[1]) if d else None, r.get("start", "")[:10] or None, r.get("end", "")[:10] or None,
        ))
    return out


def _words(name: str) -> list[str]:
    """Lowercase ASCII words, without quoted nicknames or punctuation: `Nancy F. Muñoz` → nancy, f, munoz."""
    name = unicodedata.normalize("NFKD", re.sub(r'"[^"]*"', " ", name)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", name).split()  # `Cruz-Perez` → `cruzperez`


def _parts(name: str) -> tuple[str, str, str, str]:
    """(first, middle initial, last, suffix), any of the middle ones possibly empty."""
    w = _words(name)
    suffix = w.pop() if len(w) > 2 and w[-1] in NAME_SUFFIXES else ""
    if len(w) > 2 and w[-1] in NAME_SUFFIXES:
        w.pop()
    if not w:
        return "", "", "", suffix
    if len(w[0]) == 1 and len(w) > 2:  # `C. William Haines`, `M. Teresa Ruiz`: known by the middle name
        w = w[1:]
    return w[0], w[1][0] if len(w) > 2 and w[1] not in SURNAME_PARTICLES else "", w[-1], suffix


def match_wikidata(legislators: dict[str, tuple[str, list[tuple[str, int, str, str | None]]]], statements: list[Held]) -> tuple[dict[str, str], dict[str, list[str]], list[str]]:
    """Each legislator's Wikidata item: one with a name of the same first and last words, no other suffix or middle
    initial, and a statement of a seat in the same house, its district (where it gives one) the same and its dates (where
    it gives them) overlapping. Where several items fit, those whose statements say more (district and dates, then dates)
    and whose names agree on more (middle initial, then suffix) are kept. `legislators`: person id → (name, [(house,
    district, start, end)]). Returns those with one item, those with several (and which), and those with none."""
    by_name: dict[tuple[str, str], list[Held]] = {}
    for h in statements:
        for key in {_parts(n)[0::2] for n in h.names}:
            by_name.setdefault(key, []).append(h)
    one, several, none = {}, {}, []
    for pid, (name, served) in sorted(legislators.items()):
        first, middle, last, suffix = _parts(name)
        rank: dict[str, tuple[int, bool, bool]] = {}
        for h in by_name.get((first, last), ()):
            names = [p for p in map(_parts, h.names) if (p[0], p[2]) == (first, last)]
            if not any(p[1] in ("", middle) or not middle for p in names) or not any(p[3] in ("", suffix) or not suffix for p in names):
                continue
            fits = [
                h.house == house and h.district in (None, district)
                and (h.start or "0000") < (end or "9999") and start < (h.end or "9999")
                for house, district, start, end in served
            ]
            if any(fits):
                says = (h.district is not None) + bool(h.start or h.end)
                r = (says, any(p[1] == middle for p in names), any(p[3] == suffix for p in names))
                rank[h.qid] = max(rank.get(h.qid, r), r)
        best = [q for q, r in rank.items() if r == max(rank.values())]
        if len(best) == 1:
            one[pid] = best[0]
        elif best:
            several[pid] = sorted(best)
        else:
            none.append(pid)
    return one, several, none
