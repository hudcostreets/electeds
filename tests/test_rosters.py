import json

from electeds.rosters import Member, compare, parse_congress, parse_legislature
from electeds.seeds import load
from fixtures import STATE, write


def page(**props) -> str:
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": props}})}</script></html>'


def member(house: str, district: int, first: str, middle: str | None, last: str, suffix: str | None, party: str) -> dict:
    return {
        "Roster_House": house, "Roster_District": district, "Party": party,
        "First_Name": first, "Middle_Name": middle, "Last_Name": last, "Suffix": suffix,
    }


def leader(house: str, district: int, name: str, title: str) -> dict:
    return {"Description": house, "Roster_District": district, "Full_Name": name, "Legislative_Position": title}


ROSTER = page(legrosterData=[[
    member("Senate", 22, "Nicholas", "P.", "Scutari", None, "D"),
    member("Assembly", 2, "Donald", "A.", "Guardian ", None, "R"),
    member("Assembly", 8, "Andrea", None, "Katz, Esq.", None, "D"),
]])
LEADERSHIP = page(leadershipData=[
    [leader("Senate", 22, "Nicholas P. Scutari", "Senate President")],
    [
        leader("General Assembly", 2, "Donald A. Guardian", "Minority Whip"),
        leader("General Assembly", 2, "Donald A. Guardian", "Budget Officer"),
    ],
    [{"Full_Name": "a staff member"}],
])
LEGISLATORS = [
    Member("34-state-senate-district-22", "Nicholas P. Scutari", "D", ("Senate President",)),
    Member("34-state-assembly-district-2", "Donald A. Guardian", "R", ("Minority Whip", "Budget Officer")),
    Member("34-state-assembly-district-8", "Andrea Katz", "D"),
]


def test_parse_legislature():
    assert parse_legislature(ROSTER, LEADERSHIP) == LEGISLATORS


def legislator(id: str, name: str, party: str, *terms: dict) -> dict:
    return {"id": {"bioguide": id}, "name": {"official_full": name}, "terms": [{"party": party, **t} for t in terms]}


def test_parse_congress():
    """New Jerseyans, by the seat of their latest term."""
    assert parse_congress(json.dumps([
        legislator("K000394", "Andy Kim", "Democrat", {"type": "rep", "state": "NJ", "district": 3}, {"type": "sen", "state": "NJ"}),
        legislator("V000133", "Jefferson Van Drew", "Republican", {"type": "rep", "state": "NJ", "district": 2}),
        legislator("X000001", "Someone Else", "Democrat", {"type": "rep", "state": "NY", "district": 2}),
    ])) == [
        Member("34-us-senate", "Andy Kim", "D", bioguide_id="K000394"),
        Member("34-us-house-district-2", "Jefferson Van Drew", "R", bioguide_id="V000133"),
    ]


LEGISLATURE = """\
    area: '34'
    as_of: 2026-12-19
    offices:
    - id: 34-state-senate
      type: state_senate
      name: New Jersey Senate
      seats:
      - {id: district-22, label: District 22}
      terms:
      - name: Nicholas P. Scutari
        seat: district-22
        party: D
        start: 2004-01-13
        roles:
        - {role: director, title: Senate President}
    - id: 34-state-assembly
      type: state_assembly
      name: New Jersey General Assembly
      seats:
      - {id: district-2, label: District 2, members: 2}
      - {id: district-8, label: District 8, members: 2}
      terms:
      - name: Donald A. Guardian
        seat: district-2
        party: D
        roles:
        - {title: Budget Officer}
        - {title: Deputy Whip}
      - {name: Maureen Rowan, seat: district-2, party: D, start: 2026-01-13}
    - id: 34-us-senate
      type: us_senate
      name: U.S. Senate
      members: 2
      terms:
      - {name: Andrew Kim, person: andy-kim, party: D, start: 2024-12-09}
"""
PEOPLE = "andy-kim: {bioguide_id: K000394}\n"


def test_compare(tmp_path):
    seeds = load(write(tmp_path, {"34/state.yml": STATE, "34/legislature.yml": LEGISLATURE, "people.yml": PEOPLE}))
    senator = Member("34-us-senate", "Andy Kim", "D", bioguide_id="K000394")  # matched by id, though the names differ
    assert [str(d) for d in compare(seeds, [*LEGISLATORS, senator], "2026-12-20")] == [
        "34-state-assembly-district-2: Donald A. Guardian's party is D in the seeds, R on the roster",
        "34-state-assembly-district-2: Donald A. Guardian as Deputy Whip is in the seeds, not on the roster",
        "34-state-assembly-district-2: Donald A. Guardian as Minority Whip is on the roster, not in the seeds",
        "34-state-assembly-district-2: Maureen Rowan is in the seeds, not on the roster",
        "34-state-assembly-district-8: Andrea Katz (D) is on the roster, not in the seeds",
    ]
    assert [str(d) for d in compare(seeds, [LEGISLATORS[0]], "2020-01-01")] == [  # before the others' terms: only Scutari
        "34-state-senate-district-22: Nicholas P. Scutari as Senate President is on the roster, not in the seeds",
    ]
