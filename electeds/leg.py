"""The New Jersey Legislature's records, from its bulk downloads: bills and their histories, sponsors, committee seats,
and every floor and committee roll call, with each member's vote.

`fetch` mirrors a session's files into a local archive and records each file's size, date and SHA-256 in a manifest;
`load` reads a session from there; `render` turns sessions into SQL that rebuilds the `leg_*` tables in D1.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import format_datetime, parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import yaml

from electeds.paths import slug
from electeds.rosters import full_name
from electeds.seeds import Seeds
from electeds.sql import clear_load_meta, inserts, stable_ids

API = "https://www.njleg.state.nj.us/api/downloads"
PUB = "https://pub.njleg.gov"
USER_AGENT = "electeds (NJ legislative records archive; https://github.com/hudcostreets/electeds)"
ENCODING = "cp1252"
BUCKET = "electeds-archive"  # R2: every version of every mirrored file
ROSTER_KEY = re.compile(r"/legislative-roster/(\d+)/")
TALLY = re.compile(r"(?:^|\()(\d+)-(\d+)(?:-(\d+))?(?:\)|$)")  # '(28-9)', '(52-10-1)', or the whole comment
FLOOR_VOTES = {"Y": "yes", "N": "no", "A": "abstain", "": "not voting"}
COMMITTEE_VOTES = {"Yes": "yes", "No": "no", "Abstain": "abstain", "": "not voting"}
POSITIONS = {"C": "chair", "V": "vice-chair"}  # others are kept as the file gives them
SPONSOR_TYPES = {"P": "prime", "C": "co"}
# Children before parents, so drops don't trip foreign keys.
TABLES = (
    "leg_votes", "leg_roll_calls", "leg_bill_subjects", "leg_subjects", "leg_sponsors", "leg_bill_actions", "leg_bills",
    "leg_committee_seats", "leg_committees", "leg_members", "legislators",
)


class LegError(Exception):
    pass


# Mirroring


@dataclass(frozen=True)
class Mirrored:
    """One file as last mirrored."""

    size: int
    sha256: str  # of the content (`content_sha256`)
    modified: str  # the server's `Last-Modified`, as ISO 8601 UTC
    fetched: str  # the date it was downloaded


def _get(url: str, headers: dict[str, str] | None = None):
    return urlopen(Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})}), timeout=120)


def listing(download_type: str, folder: str) -> list[str]:
    """File names in a download folder (`/votes`, `/leg-databases/2024data`), as the Legislature's download page lists them."""
    host = PUB.removeprefix("https://")
    with _get(f"{API}/{folder.replace('/', '|')}/{host}/{download_type}") as r:
        return [f["FileName"] for f in json.load(r) if f["Type"] == "F"]


def session_paths(session: int, votes: Iterable[str], bill_tracking: Iterable[str]) -> list[str]:
    """The files, from the folders' listings, for the Legislature that starts in `session` (an even year)."""
    y1, y2 = session, session + 1
    by_name = {name.lower(): name for name in votes}
    wanted = [f"a{y1}.zip", f"a{y2}.zip", f"s{y1}.zip", f"s{y2}.zip", f"ca{y1}-{y2}.zip", f"cs{y1}-{y2}.zip"]
    paths = [f"votes/{by_name[w]}" for w in wanted if w in by_name]
    paths += [f"leg-databases/{y1}data/{name}" for name in bill_tracking if name.upper() == f"DB{y1}_TEXT.ZIP"]
    return paths


FLOOR_VOTES_FILE = re.compile(r"votes/[AS]\d{4}\.zip", re.I)


def content_sha256(path: str, body: bytes) -> str:
    """SHA-256 of a file's content, so that exporting the same records again isn't a new version. The Legislature
    zips its files again nightly, with new timestamps, so for a zip this hashes its members' names and contents. Its
    exports also list a committee roll call's members, and some tables' rows, in a different order each time, so a
    member's content is its lines in sorted order. Not for the floor votes, whose order is meaningful: each roll call's
    rows are together, by name (`load`)."""
    if not path.lower().endswith(".zip"):
        return sha256(body).hexdigest()
    ordered = FLOOR_VOTES_FILE.fullmatch(path) is not None
    h = sha256()
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        for name in sorted(z.namelist()):
            data = z.read(name)
            content = data if ordered else b"\n".join(sorted(data.splitlines()))
            h.update(name.encode() + b"\0" + sha256(content).digest())
    return h.hexdigest()


def read_manifest(path: Path) -> dict[str, Mirrored]:
    if not path.exists():
        return {}
    return {p: Mirrored(**{k: str(v) if k != "size" else v for k, v in m.items()}) for p, m in (yaml.safe_load(path.read_text()) or {}).items()}


def write_manifest(path: Path, files: dict[str, Mirrored], command: str = "electeds leg fetch") -> None:
    head = (
        f"# Files from the New Jersey Legislature's bulk downloads (https://pub.njleg.gov/), as `{command}` last\n"
        "# mirrored them: size, SHA-256 of the content (of a zip: its files' names and bytes), the server's Last-Modified,\n"
        "# and the date downloaded. Generated; do not edit.\n"
    )
    body = {p: {"size": m.size, "sha256": m.sha256, "modified": m.modified, "fetched": m.fetched} for p, m in sorted(files.items())}
    path.write_text(head + yaml.safe_dump(body, sort_keys=False))


def fetch(paths: Iterable[str], archive: Path, manifest: dict[str, Mirrored], today: str) -> list[str]:
    """Download each file that changed since its copy in `archive`, and update `manifest`; returns the paths that changed."""
    changed = []
    for path in paths:
        local, old = archive / path, manifest.get(path)
        headers = {}
        if old is not None and local.exists() and content_sha256(path, local.read_bytes()) == old.sha256:
            headers["If-Modified-Since"] = format_datetime(datetime.fromisoformat(old.modified), usegmt=True)
        try:
            with _get(f"{PUB}/{path}", headers) as r:
                body, modified = r.read(), parsedate_to_datetime(r.headers["Last-Modified"])
        except HTTPError as e:
            if e.code == 304:  # not modified
                continue
            raise
        finally:
            time.sleep(0.5)
        digest = content_sha256(path, body)
        if not local.exists() or content_sha256(path, local.read_bytes()) != digest:
            local.parent.mkdir(parents=True, exist_ok=True)
            tmp = local.with_name(local.name + ".tmp")
            tmp.write_bytes(body)
            tmp.replace(local)
        if old is not None and digest == old.sha256:  # an empty or stale archive, but the same file
            continue
        manifest[path] = Mirrored(len(body), digest, modified.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), today)
        changed.append(path)
    return changed


def r2_key(path: str, m: Mirrored) -> str:
    """Where a version of a file is kept in the archive bucket: by its path and content."""
    return f"njleg/{path}/{m.sha256}"


def verified(archive: Path, manifest: dict[str, Mirrored]) -> dict[str, bytes]:
    """Each manifest file's bytes from `archive`, checked against its hash."""
    out = {}
    for path, m in manifest.items():
        local = archive / path
        if not local.exists():
            raise LegError(f"{path}: not in {archive}")
        body = local.read_bytes()
        if content_sha256(path, body) != m.sha256:
            raise LegError(f"{path}: {archive} has a different copy than the manifest's")
        out[path] = body
    return out


def sessions_of(paths: Iterable[str]) -> list[int]:
    """The sessions (even years) that mirrored files belong to."""
    years = set()
    for path in paths:
        m = re.fullmatch(r"leg-databases/(\d{4})data/.*|votes/[AS](\d{4})\.zip|votes/C[AS](\d{4})-\d{4}\.zip", path, re.I)
        if m:
            year = int(next(g for g in m.groups() if g))
            years.add(year - year % 2)
    return sorted(years)


# Parsing


@dataclass
class RollCall:
    id: str
    bill: str
    date: str
    time: str | None
    house: str  # A | S
    committee: str | None  # code; None on the floor
    action: str
    votes: dict[str, str] = field(default_factory=dict)  # legislator id → yes | no | abstain | not voting
    history_seq: int | None = None  # the bill-history entry whose tally this matches

    def tally(self, vote: str) -> int:
        return sum(v == vote for v in self.votes.values())


@dataclass
class Session:
    year: int
    legislators: dict[str, tuple[str, str]] = field(default_factory=dict)  # id → (name, "Last, First M.")
    members: list[tuple] = field(default_factory=list)
    committees: list[tuple] = field(default_factory=list)
    committee_seats: list[tuple] = field(default_factory=list)
    bills: list[tuple] = field(default_factory=list)
    actions: list[tuple] = field(default_factory=list)
    sponsors: list[tuple] = field(default_factory=list)
    subjects: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    bill_subjects: list[tuple] = field(default_factory=list)
    roll_calls: list[RollCall] = field(default_factory=list)


def _rows(zf: zipfile.ZipFile, name: str) -> Iterator[dict[str, str]]:
    with zf.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding=ENCODING, newline=""))


def _member(zf: zipfile.ZipFile, name: str) -> str:
    """A zip member by name, ignoring case."""
    for n in zf.namelist():
        if n.upper() == name.upper():
            return n
    raise LegError(f"no {name} in {zf.filename or 'zip'}: {zf.namelist()}")


def _date(s: str | None) -> str | None:
    """`'1/9/2024 0:00:00'`, `'01/12/2026'` → `'2024-01-09'`, `'2026-01-12'`."""
    if not s or not s.strip():
        return None
    m, d, y = s.split()[0].split("/")
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def _time(s: str) -> str | None:
    """`'1/29/2024 13:00:00'` → `'13:00'`."""
    parts = s.split()
    return parts[1][:5].rjust(5, "0") if len(parts) > 1 else None


def _blank(s: str | None) -> str | None:
    s = (s or "").strip()
    return s or None


def _bill(s: str) -> str:
    """`'A560   '`, `'S4834 (SS)'` → `'A560'`, `'S4834'`."""
    m = re.match(r"\s*([A-Z]+)\s*(\d+)", s)
    if m is None:
        raise LegError(f"not a bill number: {s!r}")
    return f"{m[1]}{int(m[2])}"


def roster_keys(seeds: Seeds) -> dict[int, str]:
    """Person ids by Roster Key, from the roster pages the seeds' legislative terms cite."""
    keys: dict[int, str] = {}
    for t in seeds.terms:
        for url in t.sources:
            m = ROSTER_KEY.search(url)
            if m and keys.setdefault(int(m[1]), t.person_id) != t.person_id:
                raise LegError(f"Roster Key {m[1]} is cited for both {keys[int(m[1])]} and {t.person_id}")
    return keys


def load(year: int, files: dict[str, bytes], keys: dict[int, str]) -> Session:
    """One session from its files (path → bytes, as `session_paths` names them); `keys`: person ids by Roster Key."""
    s = Session(year)
    dbs = [p for p in files if re.fullmatch(rf"leg-databases/{year}data/DB{year}_TEXT\.zip", p, re.I)]
    if len(dbs) != 1:
        raise LegError(f"{year}: expected one bill-tracking file, got {dbs}")
    db = zipfile.ZipFile(io.BytesIO(files[dbs[0]]))

    # Legislators: `LEGBIO` has every Roster Key of the session, and the "Last, First M." name the other tables use.
    by_name: dict[str, list[int]] = {}
    full: dict[int, str] = {}
    for r in _rows(db, _member(db, "LEGBIO.TXT")):
        key = int(r["Roster Key"])
        by_name.setdefault(r["Legislator"].strip(), []).append(key)
        full[key] = full_name(r["First_Name"], r["Middle_Name"], r["Last_Name"], r["Suffix"])
    ids: dict[str, str] = {}  # "Last, First M." → legislator id
    key_ids: dict[int, str] = {}
    for name, ks in by_name.items():
        known = {keys[k] for k in ks if k in keys}
        if len(known) > 1:
            raise LegError(f"{year}: {name} has Roster Keys {ks} for different people: {sorted(known)}")
        id = known.pop() if known else slug(full[ks[0]])
        ids[name] = id
        s.legislators[id] = (full[ks[0]], name)
        for k in ks:
            key_ids[k] = id

    def who(name: str, where: str) -> str:
        id = ids.get(name.strip())
        if id is None:
            raise LegError(f"{year} {where}: {name!r} isn't in LEGBIO")
        return id

    for r in _rows(db, _member(db, "ROSTER.TXT")):
        key = int(r["Roster Key"])
        if key not in key_ids:
            raise LegError(f"{year} ROSTER: Roster Key {key} isn't in LEGBIO")
        s.members.append((year, key, key_ids[key], r["House"], int(r["District"]), _blank(r["Party"]), _blank(r["LegStatus"]), _blank(r["LegPos"])))

    for r in _rows(db, _member(db, "COMMITTEE.TXT")):
        s.committees.append((year, r["Code"], r["Description"].strip(), _blank(r["House"]), _blank(r["Type"])))
    for r in _rows(db, _member(db, "COMEMBER.TXT")):
        pos = _blank(r["Position_on_Committee"])
        s.committee_seats.append((
            year, r["Code"], who(r["Member"], "COMEMBER"), POSITIONS.get(pos, pos),
            r["Assignment_to_Committee"] != "R", _date(r["ModDate"]),
        ))

    for r in _rows(db, _member(db, "MAINBILL.TXT")):
        bill = f"{r['BillType'].strip()}{int(r['BillNumber'])}"
        chapter = f"P.L.{r['PamphletLaw']}, c.{r['ChapterLaw']}" if r["PamphletLaw"] and r["ChapterLaw"] else None
        s.bills.append((
            year, bill, _blank(r["ActualBillNumber"]), _blank(r["Synopsis"]), _blank(r["Abstract"]), _blank(r["CurrentStatus"]),
            _date(r["IntroDate"]), _date(r["LDOA"]), _blank(r["GovernorAction"]), _date(r["GovernorDateOfAction"]), chapter,
            _date(r["EffectiveDate"]), _blank(r["Codification"]),
            _bill(r["IdenticalBillNumber"]) if _blank(r["IdenticalBillNumber"]) else None,
            _blank(r["LastSessionFullBillNumber"]),
        ))
    bills = {b[1] for b in s.bills}

    history: dict[tuple[str, str], list[tuple[int, tuple[int, int, int | None]]]] = {}  # (bill, date) → [(seq, tally)]
    for r in _rows(db, _member(db, "BILLHIST.TXT")):
        bill, seq, when, comment = f"{r['BillType'].strip()}{int(r['BillNumber'])}", int(r["Sequence"]), _date(r["DateAction"]), _blank(r["Comment"])
        s.actions.append((year, bill, seq, when, _blank(r["House"]), r["Action"].strip(), comment))
        m = TALLY.search(comment or "")
        if m:
            history.setdefault((bill, when), []).append((seq, (int(m[1]), int(m[2]), int(m[3]) if m[3] else None)))

    for r in _rows(db, _member(db, "BILLSPON.TXT")):
        s.sponsors.append((
            year, f"{r['BillType'].strip()}{int(r['BillNumber'])}", int(r["Sequence"]), who(r["Sponsor"], "BILLSPON"),
            SPONSOR_TYPES.get(r["Type"], r["Type"]), _date(r["SponDate"]), _date(r["WithDate"]),
        ))
    for r in _rows(db, _member(db, "SUBJHEADINGS.TXT")):
        s.subjects[r["SubjAbbrev"].strip()] = (r["Description"].strip(), _blank(r["Parent"]))
    for r in _rows(db, _member(db, "BILLSUBJ.TXT")):
        s.bill_subjects.append((year, f"{r['BillType'].strip()}{int(r['BillNumber'])}", r["SubjectKey"].strip()))

    # Floor votes: a roll call is a block of rows for one bill, date and action; a name repeating starts another.
    ids_seen: dict[str, int] = {}

    def new_id(base: str) -> str:
        n = ids_seen[base] = ids_seen.get(base, 0) + 1
        return base if n == 1 else f"{base}-{n}"

    for path in sorted(files):
        if not FLOOR_VOTES_FILE.fullmatch(path):
            continue
        house = path.split("/")[1][0].upper()
        zf = zipfile.ZipFile(io.BytesIO(files[path]))
        for name in sorted(zf.namelist()):
            rc: RollCall | None = None
            for r in _rows(zf, name):
                bill, when, action = _bill(r["Bill"]), _date(r["Session_Date"]), r["Action"].strip()
                id = who(r["Full_Name"], name)
                if rc is None or (rc.bill, rc.date, rc.action) != (bill, when, action) or id in rc.votes:
                    rc = RollCall(new_id(f"{house}-{when.replace('-', '')}-{bill}-{slug(action) or 'vote'}"), bill, when, None, house, None, action)
                    s.roll_calls.append(rc)
                vote = r["Legislator_Vote"].strip()
                if vote not in FLOOR_VOTES:
                    raise LegError(f"{name}: unknown vote {vote!r}")
                rc.votes[id] = FLOOR_VOTES[vote]

    # Committee votes: the agenda's date, time, type and sequence, the committee, bill and action identify a roll call.
    for path in sorted(files):
        if not re.fullmatch(r"votes/C[AS]\d{4}-\d{4}\.zip", path, re.I):
            continue
        house = path.split("/")[1][1].upper()
        zf = zipfile.ZipFile(io.BytesIO(files[path]))
        by_key: dict[tuple, RollCall] = {}
        for name in zf.namelist():
            for r in _rows(zf, name):
                bill = f"{r['Bill_Type'].strip()}{int(r['Bill_Number'])}"
                key = (bill, r["Agenda_Date"], r["Committee_House"], r["Agenda_Type"], r["Agenda_Sequence"], r["BillAction"])
                rc = by_key.get(key)
                if rc is None:
                    when, at = _date(r["Agenda_Date"]), _time(r["Agenda_Date"])
                    seq = "" if r["Agenda_Sequence"] in ("", "0") else f"-{r['Agenda_Sequence']}"
                    base = f"{r['Committee_House']}-{when.replace('-', '')}{(at or '').replace(':', '')}{seq}-{bill}-{slug(r['BillAction']) or 'vote'}"
                    rc = by_key[key] = RollCall(new_id(base), bill, when, at, house, r["Committee_House"], r["BillAction"].strip())
                    s.roll_calls.append(rc)
                id = who(r["Name"], name)
                vote = r["LegislatorVote"].strip()
                if vote not in COMMITTEE_VOTES:
                    raise LegError(f"{name}: unknown vote {vote!r}")
                if id in rc.votes:
                    raise LegError(f"{name}: {r['Name']} votes twice in {rc.id}")
                rc.votes[id] = COMMITTEE_VOTES[vote]

    unknown = sorted({rc.bill for rc in s.roll_calls} - bills)
    if unknown:
        raise LegError(f"{year}: roll calls on bills not in MAINBILL: {unknown[:10]}")

    # Link floor roll calls to the bill-history entry that records their tally (yes-no, or yes-no-abstain).
    linked: set[tuple[str, str, int]] = set()
    for rc in s.roll_calls:
        if rc.committee is not None:
            continue
        for seq, (yes, no, abstain) in history.get((rc.bill, rc.date), []):
            if (yes, no) == (rc.tally("yes"), rc.tally("no")) and abstain in (None, rc.tally("abstain")) and (rc.bill, rc.date, seq) not in linked:
                rc.history_seq = seq
                linked.add((rc.bill, rc.date, seq))
                break
    return s


# SQL


def render(schema: str, sessions: Iterable[Session]) -> str:
    """SQL that drops the `leg_*` tables (and `legislators`), recreates them from `schema`, and loads `sessions`."""
    sessions = list(sessions)
    stmts = [f"DROP TABLE IF EXISTS {t};" for t in TABLES]
    stmts.append(schema.rstrip("\n"))
    stmts += clear_load_meta("leg")
    legislators: dict[str, tuple[str, str]] = {}
    subjects: dict[str, tuple[str, str | None]] = {}
    for s in sorted(sessions, key=lambda s: s.year):  # the latest session's names and headings win
        legislators.update(s.legislators)
        subjects.update(s.subjects)
    stmts += inserts("legislators", ("id", "name", "sort_name"), [(id, *v) for id, v in sorted(legislators.items())])
    stmts += inserts("leg_subjects", ("key", "name", "parent"), [(k, *v) for k, v in sorted(subjects.items())])
    for s in sessions:
        stmts += inserts("leg_members", ("session", "roster_key", "legislator_id", "house", "district", "party", "status", "position"), s.members)
        stmts += inserts("leg_committees", ("session", "code", "name", "house", "type"), s.committees)
        stmts += inserts("leg_committee_seats", ("session", "committee", "legislator_id", "position", "active", "updated"), s.committee_seats)
        stmts += inserts(
            "leg_bills",
            (
                "session", "bill", "version", "synopsis", "abstract", "status", "introduced", "last_action",
                "governor_action", "governor_date", "chapter", "effective", "codification", "identical", "previous",
            ),
            s.bills,
        )
        stmts += inserts("leg_bill_actions", ("session", "bill", "seq", "date", "house", "action", "comment"), s.actions)
        stmts += inserts("leg_sponsors", ("session", "bill", "seq", "legislator_id", "type", "added", "withdrawn"), s.sponsors)
        stmts += inserts("leg_bill_subjects", ("session", "bill", "subject"), s.bill_subjects)
        numbered = list(zip(stable_ids([rc.id for rc in s.roll_calls], "roll calls", unique=True), s.roll_calls, strict=True))
        stmts += inserts(
            "leg_roll_calls",
            ("id", "key", "session", "bill", "date", "time", "house", "committee", "action", "yes", "no", "abstain", "not_voting", "history_seq"),
            [
                (
                    n, rc.id, s.year, rc.bill, rc.date, rc.time, rc.house, rc.committee, rc.action,
                    rc.tally("yes"), rc.tally("no"), rc.tally("abstain"), rc.tally("not voting"), rc.history_seq,
                )
                for n, rc in numbered
            ],
        )
        stmts += inserts("leg_votes", ("roll_call", "legislator_id", "vote"), [(n, id, v) for n, rc in numbered for id, v in rc.votes.items()])
    return "-- Generated by `electeds leg build` from the Legislature's bulk downloads; do not edit.\n" + "\n".join(stmts) + "\n"
