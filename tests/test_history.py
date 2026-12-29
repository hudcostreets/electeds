from electeds.cli import set_starts
from electeds.history import Span, display_name, spans


def test_display_name():
    assert [display_name(n) for n in (
        {"first": "William", "middle": "Warren", "last": "Bradley", "nickname": "Bill"},
        {"first": "Frank", "middle": "J.", "last": "Pallone", "suffix": "Jr.", "official_full": "Frank Pallone, Jr."},
        {"first": "Clifford", "middle": "Philip", "last": "Case"},
        {"first": "Peter", "middle": "Hood Ballantine", "last": "Frelinghuysen", "suffix": "Jr."},
        {"first": "Henry", "last": "Helstoski"},
    )] == ["Bill Bradley", "Frank Pallone Jr.", "Clifford P. Case", "Peter H. B. Frelinghuysen Jr.", "Henry Helstoski"]


def rep(start: str, end: str, district: int, party: str = "Democrat", **kw) -> dict:
    return {"type": "rep", "state": "NJ", "start": start, "end": end, "district": district, "party": party, **kw}


def legislator(bioguide: str, *terms: dict) -> dict:
    return {"id": {"bioguide": bioguide}, "terms": list(terms)}


def test_spans():
    """Terms in one seat join up, across gaps of days; each map's district is its own seat."""
    assert spans([
        legislator(
            "S000522",  # Chris Smith: three maps' District 4, then today's
            rep("1981-01-05", "1983-01-03", 4, "Republican"), rep("1983-01-03", "1985-01-03", 4, "Republican"),
            rep("1985-01-03", "1987-01-03", 4, "Republican"), rep("1987-01-06", "1989-01-03", 4, "Republican"),
            rep("2021-01-03", "2023-01-03", 4, "Republican"), rep("2023-01-03", "2025-01-03", 4, "Republican"),
        ),
        legislator(
            "V000133",  # Van Drew: a switch of party in the middle of a term
            rep("2019-01-03", "2021-01-03", 2, party_affiliations=[
                {"start": "2019-01-03", "end": "2019-12-18", "party": "Democrat"},
                {"start": "2019-12-19", "end": "2021-01-03", "party": "Republican"},
            ]),
        ),
        legislator("L000123", {"type": "sen", "state": "NJ", "start": "1997-01-07", "end": "2001-01-03", "party": "Democrat"}),
        legislator("X000001", rep("1961-01-03", "1963-01-03", 9)),  # ended before the 1972 map
        legislator("X000002", {**rep("2001-01-03", "2003-01-03", 1), "state": "NY"}),
    ]) == [
        Span("S000522", "district-4@1972", "R", "1981-01-05", "1983-01-03"),
        Span("S000522", "district-4@1982", "R", "1983-01-03", "1985-01-03"),
        Span("S000522", "district-4@1984", "R", "1985-01-03", "1989-01-03"),
        Span("S000522", "district-4@2012", "R", "2021-01-03", "2023-01-03"),
        Span("S000522", "district-4", "R", "2023-01-03", "2025-01-03"),
        Span("V000133", "district-2@2012", "D", "2019-01-03", "2019-12-18"),
        Span("V000133", "district-2@2012", "R", "2019-12-19", "2021-01-03"),
        Span("L000123", "senate", "D", "1997-01-07", "2001-01-03"),
    ]


def test_spans_corrections():
    """congress-legislators has Howard serving past his death, and Pallone in District 6 for his term."""
    assert spans([
        legislator("H000840", rep("1985-01-03", "1987-01-03", 3), rep("1987-01-06", "1989-01-03", 3)),
        legislator("P000034", rep("1987-01-06", "1989-01-03", 6), rep("1989-01-03", "1991-01-03", 3)),
    ]) == [
        Span("H000840", "district-3@1984", "D", "1985-01-03", "1988-03-25"),
        Span("P000034", "district-3@1984", "D", "1988-11-08", "1991-01-03"),
    ]


def test_set_starts(tmp_path):
    """Only the named office's terms, by holder's name; comments and other lines kept."""
    path = tmp_path / "congress.yml"
    path.write_text(
        "offices:\n"
        "- id: 34-us-senate\n"
        "  terms:\n"
        "  - name: Chris Smith\n"
        "    start: 1981-01-05\n"
        "- id: 34-us-house\n"
        "  terms:\n"
        "  - name: Chris Smith  # since 1981\n"
        "    seat: district-4\n"
        "    start: 1981-01-05\n"
        "  - name: Josh Gottheimer\n"
        "    start: 2023-01-03\n"
    )
    assert set_starts(path, "34-us-house", {"Chris Smith": "2023-01-03", "Josh Gottheimer": "2023-01-03"}) == ["Chris Smith"]
    assert path.read_text().splitlines() == [
        "offices:",
        "- id: 34-us-senate",
        "  terms:",
        "  - name: Chris Smith",
        "    start: 1981-01-05",
        "- id: 34-us-house",
        "  terms:",
        "  - name: Chris Smith  # since 1981",
        "    seat: district-4",
        "    start: 2023-01-03",
        "  - name: Josh Gottheimer",
        "    start: 2023-01-03",
    ]
