import struct

import pytest

from electeds.leg_history import (
    Changes, Held, HistoryError, MAPS, Member, Stint, all_rows, first_day, held, join, match_wikidata, members,
    roster_path, stints, _dbf, _parts,
)


def test_first_day():
    """Noon on the second Tuesday in January of an even year."""
    assert [first_day(s) for s in (1992, 1996, 2002, 2012, 2024, 2026)] == [
        "1992-01-14", "1996-01-09", "2002-01-08", "2012-01-10", "2024-01-09", "2026-01-13",
    ]


def test_roster_path():
    assert [roster_path(s) for s in (1996, 1998, 2000, 2012, 2014, 2022, 2024)] == [
        "leg-databases/9697data/DBASE.ZIP",
        "leg-databases/9899data/DBASE.ZIP",
        "leg-databases/2000data/dbase.zip",
        "leg-databases/2012data/dbase.zip",
        "leg-databases/2014data/DB2014_TEXT.zip",
        "leg-databases/2022data/DB2022.zip",
        "leg-databases/2024data/DB2024_TEXT.zip",
    ]


def test_maps():
    assert [(m.year, m.start, m.end, m.sessions) for m in MAPS] == [
        (1991, "1992-01-14", "2002-01-08", (1992, 1994, 1996, 1998, 2000)),
        (2001, "2002-01-08", "2012-01-10", (2002, 2004, 2006, 2008, 2010)),
        (2011, "2012-01-10", "2024-01-09", (2012, 2014, 2016, 2018, 2020, 2022)),
        (2023, "2024-01-09", None, (2024, 2026)),
    ]


def dbf(fields: list[tuple[str, int]], records: list[tuple[bool, list[str]]]) -> bytes:
    """A dBase III table of character fields; `records`: (deleted, values)."""
    header = 32 + 32 * len(fields) + 1
    size = 1 + sum(width for _, width in fields)
    out = bytearray(struct.pack("<BBBBIHH20x", 3, 126, 1, 1, len(records), header, size))
    for name, width in fields:
        out += struct.pack("<11sc4xBB14x", name.encode(), b"C", width, 0)
    out += b"\r"
    for deleted, values in records:
        out += b"*" if deleted else b" "
        for (_, width), v in zip(fields, values):
            out += v.encode("cp1252").ljust(width)
    return bytes(out)


def test_dbf_members():
    fields = [("DISTRICT", 8), ("HOUSE", 1), ("LASTNAME", 12), ("FIRSTNAME", 8), ("MIDNAME", 4), ("SUFFIX", 4), ("LEGSTATUS", 9), ("PARTY", 1)]
    body = dbf(fields, [
        (False, ["8.00000", "S", "Bark", "Martha", "W.", "", "Active", "R"]),
        (True, ["8.00000", "A", "Nobody", "No", "", "", "Active", "R"]),
        (False, ["35.00000", "A", "Pascrell", "William", "J.", "Jr.", "Resigned", "D"]),
    ])
    assert members(1996, _dbf(body)) == [
        Member(1996, "S", 8, "Martha W. Bark", "R", "Active", None),
        Member(1996, "A", 35, "William J. Pascrell Jr.", "D", "Resigned", None),
    ]


BULK = "https://pub.njleg.gov/leg-databases/{}data/dbase.zip"


def changes(dates: list[dict], names: dict[str, str] | None = None) -> Changes:
    return Changes(names or {}, {}, {}, {(c["session"], c["house"], c["district"], c["name"]): c for c in dates}, [], {})


def run(rosters: dict[int, list[Member]], ch: Changes, last: int = 2026) -> list[Stint]:
    rows, sources = all_rows(rosters, ch)
    sources = {s: [BULK.format(s)] for s in sources}
    ids = {ch.names.get(m.name, m.name): ch.names.get(m.name, m.name).lower().replace(" ", "-").replace(".", "") for ms in rows.values() for m in ms}
    return stints(rows, sources, ch, ids, last)


def test_stints_join():
    """Adler leaves mid-session and Beach takes his seat; Beach's two sessions join into one term on the 2001 map. Diane
    Allen is spelled two ways."""
    rosters = {
        2008: [
            Member(2008, "S", 6, "John H. Adler", "D", "Resigned", None),
            Member(2008, "S", 6, "James Beach", "D", "Active", None),
            Member(2008, "S", 7, "Diane Allen", "R", "Active", None),
        ],
        2010: [
            Member(2010, "S", 6, "James Beach", "D", "Active", None),
            Member(2010, "S", 7, "Diane B. Allen", "R", "Active", None),
        ],
    }
    ch = changes(
        [
            {"session": 2008, "house": "S", "district": 6, "name": "John H. Adler", "end": "2009-01-03", "sources": ["digest-a"]},
            {"session": 2008, "house": "S", "district": 6, "name": "James Beach", "start": "2009-01-13", "sources": ["digest-b"], "notes": "Sworn in."},
        ],
        {"Diane Allen": "Diane B. Allen"},
    )
    terms = join(run(rosters, ch))
    assert [(t.name, t.person, t.house, t.district, t.map.year, t.party, t.start, t.end, t.sources, t.notes) for t in terms] == [
        ("Diane B. Allen", "diane-b-allen", "S", 7, 2001, "R", "2008-01-08", "2012-01-10", [BULK.format(2008), BULK.format(2010)], []),
        ("John H. Adler", "john-h-adler", "S", 6, 2001, "D", "2008-01-08", "2009-01-03", [BULK.format(2008), "digest-a"], []),
        ("James Beach", "james-beach", "S", 6, 2001, "D", "2009-01-13", "2012-01-10", [BULK.format(2008), "digest-b", BULK.format(2010)], ["Sworn in."]),
    ]


def test_stints_current():
    """In the current session, Active members are still serving."""
    rosters = {2026: [Member(2026, "S", 1, "Michael L. Testa Jr.", "R", "Active", None)]}
    (st,) = run(rosters, changes([]))
    assert (st.start, st.end) == ("2026-01-13", None)


def test_stints_problems():
    rosters = {
        2018: [
            Member(2018, "S", 1, "Jeff Van Drew", "D", "Resigned", None),
            Member(2018, "S", 1, "Bob Andrzejczak", "D", "Resigned", None),
            Member(2018, "S", 1, "Michael L. Testa Jr.", "R", "Active", None),
            Member(2018, "A", 25, "Aura Dunn", "R", "Active", None),
            Member(2018, "A", 25, "Aura Dunn", "R", "Active", None),  # a roster's duplicate row
        ],
    }
    ch = changes([
        {"session": 2018, "house": "S", "district": 1, "name": "Jeff Van Drew", "end": "2019-01-03"},
        {"session": 2018, "house": "S", "district": 2, "name": "Nobody", "end": "2019-01-03"},
    ])
    with pytest.raises(HistoryError) as e:
        run(rosters, ch)
    assert str(e.value).split("\n") == [
        "2018 S1 Bob Andrzejczak (Resigned): no end",
        "(2018, 'S', 2, 'Nobody'): matches no roster row",
        "2018 S1: 3 members on 2018-01-09: Jeff Van Drew, Bob Andrzejczak, Michael L. Testa Jr.",
    ]


def test_stints_parties():
    """A member who changed party mid-session: the roster gives only the party at its export."""
    rosters = {
        2002: [Member(2002, "A", 38, "Matt Ahearn", "G", "Active", None)],
        2004: [Member(2004, "A", 38, "Matt Ahearn", "G", "Active", None)],
    }
    ch = changes([])
    ch.parties[(2002, "A", 38, "Matt Ahearn")] = {
        "parties": [{"party": "D"}, {"party": "G", "since": "2003-01-24"}], "sources": ["news"], "notes": "Left the Democrats.",
    }
    terms = join(run(rosters, ch))
    assert [(t.party, t.start, t.end, t.sources, t.notes) for t in terms] == [
        ("D", "2002-01-08", "2003-01-24", [BULK.format(2002), "news"], ["Left the Democrats."]),
        ("G", "2003-01-24", "2006-01-10", [BULK.format(2002), "news", BULK.format(2004)], []),
    ]


def test_parts():
    assert [_parts(n) for n in ("Nancy F. Muñoz", "Daniel Van Pelt", "Nilsa I. Cruz-Perez", "C. William Haines", "John A. Lynch, Jr.", "Anthony Mark Bucco")] == [
        ("nancy", "f", "munoz", ""),
        ("daniel", "", "pelt", ""),
        ("nilsa", "i", "cruzperez", ""),
        ("william", "", "haines", ""),
        ("john", "a", "lynch", "jr"),
        ("anthony", "m", "bucco", ""),
    ]


def test_held():
    assert held([
        {"item": "http://www.wikidata.org/entity/Q7174848", "pos": "http://www.wikidata.org/entity/Q19385767", "start": "2016-01-12T00:00:00Z", "end": "2016-04-25T00:00:00Z", "districtLabel": "18th Legislative District", "name": "Peter J. Barnes III", "alts": ""},
        {"item": "http://www.wikidata.org/entity/Q7174847", "pos": "http://www.wikidata.org/entity/Q18536527", "name": "Peter J. Barnes II", "alts": "Peter J. Barnes"},
    ]) == [
        Held("Q7174848", ("Peter J. Barnes III",), "S", 18, "2016-01-12", "2016-04-25"),
        Held("Q7174847", ("Peter J. Barnes II", "Peter J. Barnes"), "A", None, None, None),
    ]


def test_match_wikidata():
    statements = [
        # The Buccos: father (no middle initial on Wikidata) and son, both in District 25.
        Held("Q4772169", ("Anthony Bucco",), "S", 25, "2016-01-12", "2019-09-16"),
        Held("Q4772169", ("Anthony Bucco",), "A", None, "1995-01-23", "1998-01-13"),
        Held("Q7821974", ("Anthony M. Bucco", "Anthony Mark Bucco", "Tony Bucco"), "A", 25, "2010-01-12", "2019-10-24"),
        Held("Q7821974", ("Anthony M. Bucco", "Anthony Mark Bucco", "Tony Bucco"), "S", 25, "2019-10-24", None),
        # Peter J. Barnes Jr. and III: the father's item has no dates or district.
        Held("Q7174847", ("Peter J. Barnes II", "Peter J. Barnes"), "A", None, None, None),
        Held("Q7174848", ("Peter J. Barnes III",), "S", 18, "2016-01-12", "2016-04-25"),
        Held("Q7174848", ("Peter J. Barnes III",), "A", None, None, None),
        # Carol A. Murphy (D, A7), and Carol J. Murphy (R, A26), whose item says only "Carol Murphy".
        Held("Q47230362", ("Carol A. Murphy",), "A", 7, "2018-01-09", None),
        Held("Q5044484", ("Carol Murphy",), "A", None, None, None),
        Held("Q5218963", ("Daniel Van Pelt",), "A", None, None, None),
        Held("Q1", ("Jane Roe",), "S", 3, "1992-01-14", "1998-01-13"),
    ]
    legislators = {
        "anthony-r-bucco": ("Anthony R. Bucco", [("A", 25, "1994-01-11", "1998-01-13"), ("S", 25, "1998-01-13", "2019-09-16")]),
        "anthony-m-bucco": ("Anthony M. Bucco", [("A", 25, "2010-01-12", "2019-10-24"), ("S", 25, "2019-10-24", None)]),
        "peter-j-barnes-jr": ("Peter J. Barnes Jr.", [("A", 18, "1992-01-14", "1996-01-09")]),
        "peter-j-barnes-iii": ("Peter J. Barnes III", [("A", 18, "2008-01-08", "2016-01-12"), ("S", 18, "2016-01-12", "2016-04-25")]),
        "carol-a-murphy": ("Carol A. Murphy", [("A", 7, "2018-01-09", None)]),
        "carol-j-murphy": ("Carol J. Murphy", [("A", 26, "1996-01-09", "2002-01-08")]),
        "daniel-m-van-pelt": ("Daniel M. Van Pelt", [("A", 9, "2008-01-08", "2009-07-30")]),
        "jane-roe": ("Jane Roe", [("S", 3, "2002-01-08", "2004-01-13")]),  # Wikidata's Jane Roe left before
    }
    assert match_wikidata(legislators, statements) == (
        {
            "anthony-m-bucco": "Q7821974",
            "anthony-r-bucco": "Q4772169",
            "carol-a-murphy": "Q47230362",
            "carol-j-murphy": "Q5044484",
            "daniel-m-van-pelt": "Q5218963",
            "peter-j-barnes-iii": "Q7174848",
            "peter-j-barnes-jr": "Q7174847",
        },
        {},
        ["jane-roe"],
    )


def test_stints_breaks():
    """Conners was removed by court order in September 1998 and seated again in November; Faulkner held the seat between."""
    rosters = {1998: [
        Member(1998, "A", 7, "Jack Conners", "D", "Active", None),
        Member(1998, "A", 7, "Kenneth W. Faulkner", "R", "Other", None),
    ]}
    ch = changes([
        {"session": 1998, "house": "A", "district": 7, "name": "Jack Conners", "breaks": [{"from": "1998-09", "to": "1998-11-23"}]},
        {"session": 1998, "house": "A", "district": 7, "name": "Kenneth W. Faulkner", "start": "1998-09-17", "end": "1998-11-23"},
    ])
    assert [(st.name, st.party, st.start, st.end) for st in run(rosters, ch)] == [
        ("Jack Conners", "D", "1998-01-13", "1998-09"),
        ("Jack Conners", "D", "1998-11-23", "2000-01-11"),
        ("Kenneth W. Faulkner", "R", "1998-09-17", "1998-11-23"),
    ]
