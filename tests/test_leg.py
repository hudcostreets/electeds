import csv
import io
import sqlite3
import zipfile
from pathlib import Path

from electeds import leg
from electeds.sql import stable_id

ROOT = Path(__file__).resolve().parent.parent


def table(header: list[str], *rows: list) -> str:
    out = io.StringIO()
    w = csv.writer(out, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(header)
    w.writerows(rows)
    return out.getvalue()


def zipped(**members: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in members.items():
            z.writestr(name.replace("_", "."), text.encode(leg.ENCODING))
    return out.getvalue()


BIO = ["Roster Key", "Last_Name", "First_Name", "Middle_Name", "Suffix", "Legislator"]
ROSTER = ["District", "House", "LastName", "Firstname", "MidName", "Suffix", "Party", "LegStatus", "LegPos", "Roster Key"]
MAINBILL = [
    "BillType", "BillNumber", "CurrentStatus", "LDOA", "IntroDate", "ActualBillNumber", "GovernorAction", "GovernorDateOfAction",
    "PamphletLaw", "ChapterLaw", "EffectiveDate", "Codification", "Synopsis", "IdenticalBillNumber", "LastSessionFullBillNumber", "Abstract",
]
FLOOR = ["Bill", "Full_Name", "Session_Date", "CurrentStatus", "Abstract", "Action", "Legislator_Vote"]
COMMITTEE = ["Bill_Type", "Bill_Number", "Abstract", "Agenda_Date", "Committee_House", "Agenda_Type", "Agenda_Sequence", "BillAction", "Name", "Party", "LegislatorVote"]

DB = zipped(
    LEGBIO_TXT=table(
        BIO,
        [237, "Scutari", "Nicholas", "P.", "", "Scutari, Nicholas P."],
        [347, "Wimberly", "Benjie", "E.", "", "Wimberly, Benjie E."],  # in the Assembly, then
        [499, "Wimberly", "Benjie", "E.", "", "Wimberly, Benjie E."],  # in the Senate
        [251, "Lampitt", "Pamela", "R.", "", "Lampitt, Pamela R."],
    ),
    ROSTER_TXT=table(
        ROSTER,
        [22, "S", "Scutari", "Nicholas", "P.", "", "D", "Active", "Senate President", 237],
        [35, "A", "Wimberly", "Benjie", "", "", "D", "Resigned", "Speaker Pro Tempore", 347],
        [35, "S", "Wimberly", "Benjie", "", "", "D", "Active", "", 499],
        [6, "A", "Lampitt", "Pamela", "R.", "", "D", "Resigned", "Deputy Speaker", 251],
    ),
    COMMITTEE_TXT=table(["Code", "Description", "House", "Group", "Type"], ["STR", "Transportation", "S", "3", "Standing Reference"]),
    COMEMBER_TXT=table(
        ["Code", "Member", "Position_on_Committee", "Assignment_to_Committee", "ModDate"],
        ["STR", "Wimberly, Benjie E.", "C", "P", "1/23/2024 0:00:00"],
        ["STR", "Lampitt, Pamela R.", "", "R", "1/8/2025 0:00:00"],
    ),
    MAINBILL_TXT=table(
        MAINBILL,
        ["S  ", 4834, "APP", "1/19/2026 0:00:00", "11/6/2025 0:00:00", "S4834 ScaSsAa (SS/1R)", "APP", "1/19/2026 0:00:00", 2025, 285,
         "1/19/2026 0:00:00", "39:6A-4.8 et al", "Regulates certain electric bicycles.", "A6235  ", "", "Motorized bicycles-regulate"],
        ["AR ", 130, "FSS", "5/18/2026 0:00:00", "1/13/2026 0:00:00", "AR130", "", "", "", "", "", "", "Urges something.", "", "AR25", "Something-urges"],
    ),
    BILLHIST_TXT=table(
        ["BillType", "BillNumber", "Sequence", "DateAction", "Action", "Comment", "House"],
        ["S", 4834, 1, "11/6/2025 0:00:00", "INT 1RS REF STR", "", "S"],
        ["S", 4834, 2, "1/12/2026 0:00:00", "PS", "(2-1)", "S"],
        ["S", 4834, 3, "1/12/2026 0:00:00", "PS PBH", "(1-1)", "S"],
        ["AR", 130, 1, "5/18/2026 0:00:00", "PA FILE", "1-0-0", "A"],
    ),
    BILLSPON_TXT=table(
        ["BillType", "BillNumber", "Sequence", "Sponsor", "Type", "Status", "SponDate", "WithDate"],
        ["S", 4834, 1, "Scutari, Nicholas P.", "P", "A", "11/6/2025 0:00:00", ""],
        ["S", 4834, 2, "Wimberly, Benjie E.", "C", "W", "11/7/2025 0:00:00", "12/1/2025 0:00:00"],
    ),
    SUBJHEADINGS_TXT=table(["SubjAbbrev", "SubOrTopic", "Description", "Parent"], ["TRANSPORT", "S", "TRANSPORTATION", ""]),
    BILLSUBJ_TXT=table(["BillType", "BillNumber", "SubjectKey"], ["S", 4834, "TRANSPORT"]),
)
SENATE_2025 = zipped(
    S2025_txt=table(FLOOR),
    S2025End_txt=table(
        FLOOR,
        # Two roll calls with the same bill, date and action: separate blocks, in file order.
        ["S4834  ", "Scutari, Nicholas P.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", "Y"],
        ["S4834  ", "Wimberly, Benjie E.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", "Y"],
        ["S4834  ", "Lampitt, Pamela R.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", "N"],
        ["S4834  ", "Scutari, Nicholas P.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", "Y"],
        ["S4834  ", "Wimberly, Benjie E.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", ""],
        ["S4834  ", "Lampitt, Pamela R.", "01/12/2026", "APP", "Motorized bicycles-regulate", "3RDG FINAL PASSAGE", "N"],
    ),
)
ASSEMBLY_2026 = zipped(A2026_txt=table(FLOOR, ["AR130  ", "Lampitt, Pamela R.", "05/18/2026", "FSS", "Something-urges", "3RDG FINAL PASSAGE", "Y"]))
SENATE_COMMITTEES = zipped(
    CS2024_2025_txt=table(
        COMMITTEE,
        ["S", 4834, "Motorized bicycles-regulate", "12/4/2025 11:00:00", "STR", "M", 0, "r/Sca", "Wimberly, Benjie E.", "D", "Yes"],
        ["S", 4834, "Motorized bicycles-regulate", "12/4/2025 11:00:00", "STR", "M", 0, "r/Sca", "Scutari, Nicholas P.", "D", "Abstain"],
        ["S", 4834, "Motorized bicycles-regulate", "12/4/2025 11:00:00", "STR", "M", 0, "r/Sca", "Lampitt, Pamela R.", "D", ""],
    ),
)
FILES = {
    "leg-databases/2024data/DB2024_TEXT.zip": DB,
    "votes/S2025.zip": SENATE_2025,
    "votes/A2026.zip": ASSEMBLY_2026,
    "votes/CS2024-2025.zip": SENATE_COMMITTEES,
}
KEYS = {237: "nicholas-p-scutari", 499: "benjie-e-wimberly"}


def test_session_paths():
    votes = ["A2024.zip", "A2025.zip", "S2024.zip", "s2025.zip", "CA2024-2025.zip", "CS2024-2025.zip", "A2026.zip", "_Readme.txt"]
    assert leg.session_paths(2024, votes, ["DB2024.zip", "DB2024_TEXT.zip", "Readme.txt"]) == [
        "votes/A2024.zip", "votes/A2025.zip", "votes/S2024.zip", "votes/s2025.zip",
        "votes/CA2024-2025.zip", "votes/CS2024-2025.zip", "leg-databases/2024data/DB2024_TEXT.zip",
    ]
    assert leg.session_paths(2026, votes, []) == ["votes/A2026.zip"]


def test_sessions_of():
    assert leg.sessions_of([*FILES, "votes/s1992.zip", "votes/_Readme.txt"]) == [1992, 2024, 2026]


def test_manifest(tmp_path):
    files = {"votes/A2024.zip": leg.Mirrored(147701, "ab" * 32, "2025-01-07T13:30:06Z", "2026-12-21")}
    leg.write_manifest(tmp_path / "njleg.yml", files)
    assert leg.read_manifest(tmp_path / "njleg.yml") == files


def test_load():
    s = leg.load(2024, {p: b for p, b in FILES.items() if leg.sessions_of([p]) == [2024]}, KEYS)
    assert s.legislators == {
        "nicholas-p-scutari": ("Nicholas P. Scutari", "Scutari, Nicholas P."),
        "benjie-e-wimberly": ("Benjie E. Wimberly", "Wimberly, Benjie E."),  # both Roster Keys: one person
        "pamela-r-lampitt": ("Pamela R. Lampitt", "Lampitt, Pamela R."),  # not in the seeds: a slug of their name
    }
    assert s.members == [
        (2024, 237, "nicholas-p-scutari", "S", 22, "D", "Active", "Senate President"),
        (2024, 347, "benjie-e-wimberly", "A", 35, "D", "Resigned", "Speaker Pro Tempore"),
        (2024, 499, "benjie-e-wimberly", "S", 35, "D", "Active", None),
        (2024, 251, "pamela-r-lampitt", "A", 6, "D", "Resigned", "Deputy Speaker"),
    ]
    assert s.committee_seats == [
        (2024, "STR", "benjie-e-wimberly", "chair", True, "2024-01-23"),
        (2024, "STR", "pamela-r-lampitt", None, False, "2025-01-08"),
    ]
    assert s.bills == [
        (2024, "S4834", "S4834 ScaSsAa (SS/1R)", "Regulates certain electric bicycles.", "Motorized bicycles-regulate", "APP",
         "2025-11-06", "2026-01-19", "APP", "2026-01-19", "P.L.2025, c.285", "2026-01-19", "39:6A-4.8 et al", "A6235", None),
        (2024, "AR130", "AR130", "Urges something.", "Something-urges", "FSS", "2026-01-13", "2026-05-18", None, None, None, None, None, None, "AR25"),
    ]
    assert s.sponsors == [
        (2024, "S4834", 1, "nicholas-p-scutari", "prime", "2025-11-06", None),
        (2024, "S4834", 2, "benjie-e-wimberly", "co", "2025-11-07", "2025-12-01"),
    ]
    assert s.bill_subjects == [(2024, "S4834", "TRANSPORT")]
    assert [(rc.id, rc.date, rc.time, rc.house, rc.committee, rc.action, rc.votes, rc.history_seq) for rc in s.roll_calls] == [
        (
            "S-20260112-S4834-3rdg-final-passage", "2026-01-12", None, "S", None, "3RDG FINAL PASSAGE",
            {"nicholas-p-scutari": "yes", "benjie-e-wimberly": "yes", "pamela-r-lampitt": "no"}, 2,
        ),
        (
            "S-20260112-S4834-3rdg-final-passage-2", "2026-01-12", None, "S", None, "3RDG FINAL PASSAGE",
            {"nicholas-p-scutari": "yes", "benjie-e-wimberly": "not voting", "pamela-r-lampitt": "no"}, 3,
        ),
        (
            "STR-202512041100-S4834-r-sca", "2025-12-04", "11:00", "S", "STR", "r/Sca",
            {"benjie-e-wimberly": "yes", "nicholas-p-scutari": "abstain", "pamela-r-lampitt": "not voting"}, None,
        ),
    ]


def test_bare_tally():
    """A tally written without parentheses, as the whole comment."""
    s = leg.load(2026, {"leg-databases/2026data/DB2026_TEXT.zip": DB, "votes/A2026.zip": ASSEMBLY_2026}, KEYS)
    assert [(rc.id, rc.history_seq) for rc in s.roll_calls] == [("A-20260518-AR130-3rdg-final-passage", 1)]


def test_render():
    s = leg.load(2024, {p: b for p, b in FILES.items() if leg.sessions_of([p]) == [2024]}, KEYS)
    db = sqlite3.connect(":memory:")
    db.executescript(leg.render((ROOT / "schema-leg.sql").read_text(), [s]))
    # Ids derive from the keys, so they don't change when other roll calls come and go.
    second = stable_id("S-20260112-S4834-3rdg-final-passage-2")
    assert db.execute("SELECT id, key, yes, no, abstain, not_voting, history_seq FROM leg_roll_calls ORDER BY key").fetchall() == [
        (stable_id("S-20260112-S4834-3rdg-final-passage"), "S-20260112-S4834-3rdg-final-passage", 2, 1, 0, 0, 2),
        (second, "S-20260112-S4834-3rdg-final-passage-2", 1, 1, 0, 1, 3),
        (stable_id("STR-202512041100-S4834-r-sca"), "STR-202512041100-S4834-r-sca", 1, 0, 1, 1, None),
    ]
    assert db.execute("SELECT roll_call, legislator_id, vote FROM leg_votes WHERE roll_call = ? ORDER BY legislator_id", (second,)).fetchall() == [
        (second, "benjie-e-wimberly", "not voting"),
        (second, "nicholas-p-scutari", "yes"),
        (second, "pamela-r-lampitt", "no"),
    ]
    assert db.execute("SELECT * FROM legislators ORDER BY id").fetchall() == [
        ("benjie-e-wimberly", "Benjie E. Wimberly", "Wimberly, Benjie E."),
        ("nicholas-p-scutari", "Nicholas P. Scutari", "Scutari, Nicholas P."),
        ("pamela-r-lampitt", "Pamela R. Lampitt", "Lampitt, Pamela R."),
    ]
    # The SQL rebuilds the tables, so it can be loaded again.
    db.executescript(leg.render((ROOT / "schema-leg.sql").read_text(), [s]))
    assert db.execute("SELECT COUNT(*) FROM leg_votes").fetchone() == (9,)


class Server:
    """A stand-in for pub.njleg.gov: serves `files`, honoring `If-Modified-Since`; records each request."""

    def __init__(self, files: dict[str, tuple[bytes, str]]):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread

        self.files, self.requests = files, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body, modified = outer.files[self.path.lstrip("/")]
                since = self.headers.get("If-Modified-Since")
                outer.requests.append((self.path, since))
                if since == modified:
                    self.send_response(304)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Last-Modified", modified)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}"


def stamped(text: str, when: tuple, name: str = "A2024.txt") -> bytes:
    """A zip of one file, with this timestamp."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo(name, when), text)
    return out.getvalue()


def test_content_sha256():
    """The Legislature zips its files again nightly: new timestamps, same content."""
    a, b = stamped("v1", (2026, 12, 21, 19, 30, 0)), stamped("v1", (2026, 12, 22, 19, 30, 0))
    assert a != b
    assert leg.content_sha256("votes/A2024.zip", a) == leg.content_sha256("votes/A2024.zip", b)
    assert leg.content_sha256("votes/A2024.zip", a) != leg.content_sha256("votes/A2024.zip", stamped("v2", (2026, 12, 21, 19, 30, 0)))


def test_content_sha256_order():
    """Committee votes come in a different order each export; floor votes' order is meaningful."""
    when = (2026, 12, 21, 19, 30, 0)
    committee = [leg.content_sha256("votes/CA2026-2027.zip", stamped(f"header\n{rows}\n", when, "CA2026-2027.txt")) for rows in ("a\nb", "b\na", "a\nc")]
    assert committee[0] == committee[1] != committee[2]
    floor = [leg.content_sha256("votes/A2024.zip", stamped(f"header\n{rows}\n", when)) for rows in ("a\nb", "b\na")]
    assert floor[0] != floor[1]


def test_fetch(tmp_path, monkeypatch):
    jan, feb, mar = "Tue, 07 Jan 2025 13:30:06 GMT", "Sat, 01 Feb 2025 13:30:06 GMT", "Sat, 01 Mar 2025 13:30:06 GMT"
    v1_zip = stamped("v1", (2025, 1, 7, 8, 30, 0))
    server = Server({"votes/A2024.zip": (v1_zip, jan)})
    monkeypatch.setattr(leg, "PUB", server.url)
    monkeypatch.setattr(leg.time, "sleep", lambda s: None)
    archive, manifest = tmp_path / "archive", {}
    v1 = leg.Mirrored(len(v1_zip), leg.content_sha256("votes/A2024.zip", v1_zip), "2025-01-07T13:30:06Z", "2026-12-21")

    assert leg.fetch(["votes/A2024.zip"], archive, manifest, "2026-12-21") == ["votes/A2024.zip"]
    assert manifest == {"votes/A2024.zip": v1}
    assert (archive / "votes/A2024.zip").read_bytes() == v1_zip

    # Unchanged: asked "if modified since", and told it wasn't.
    assert leg.fetch(["votes/A2024.zip"], archive, manifest, "2026-12-28") == []

    # An empty archive (a new CI runner): downloaded again, but the same file, so no change.
    (archive / "votes/A2024.zip").unlink()
    assert leg.fetch(["votes/A2024.zip"], archive, manifest, "2026-12-28") == []
    assert manifest == {"votes/A2024.zip": v1}
    assert (archive / "votes/A2024.zip").read_bytes() == v1_zip

    # Zipped again, with a new date: the same content, so no change.
    server.files["votes/A2024.zip"] = (stamped("v1", (2025, 2, 1, 8, 30, 0)), feb)
    assert leg.fetch(["votes/A2024.zip"], archive, manifest, "2027-01-04") == []
    assert manifest == {"votes/A2024.zip": v1}

    # A new version.
    v2_zip = stamped("v2", (2025, 3, 1, 8, 30, 0))
    server.files["votes/A2024.zip"] = (v2_zip, mar)
    assert leg.fetch(["votes/A2024.zip"], archive, manifest, "2027-01-11") == ["votes/A2024.zip"]
    assert manifest == {"votes/A2024.zip": leg.Mirrored(len(v2_zip), leg.content_sha256("votes/A2024.zip", v2_zip), "2025-03-01T13:30:06Z", "2027-01-11")}
    assert (archive / "votes/A2024.zip").read_bytes() == v2_zip
    assert server.requests == [
        ("/votes/A2024.zip", None),
        ("/votes/A2024.zip", jan),
        ("/votes/A2024.zip", None),
        ("/votes/A2024.zip", jan),
        ("/votes/A2024.zip", jan),
    ]
