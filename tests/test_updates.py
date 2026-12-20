from textwrap import dedent

import pytest

from electeds.rosters import Member
from electeds.seeds import Seeds, load
from electeds.updates import vet
from fixtures import STATE, write

AT = "2027-02-08"
OFFICES = """\
    area: '34'
    as_of: 2026-12-20
    sources:
    - https://example.gov/roster
    offices:
    - id: 34-state-senate
      type: state_senate
      name: New Jersey Senate
      seats:
      - {id: district-22, label: District 22}
      terms:
      - {name: Ann Lee, seat: district-22, party: D, start: 2004-01-13}
    - id: 34-state-assembly
      type: state_assembly
      name: New Jersey General Assembly
      seats:
      - {id: district-19, label: District 19, members: 2}
      terms:
"""
STAYS = "{name: Bo Ruiz, seat: district-19, party: D, start: 2016-01-12}"
LEAVES = "{name: Cy Hart, seat: district-19, party: D, start: 2018-01-09}"
LEFT = "{name: Cy Hart, seat: district-19, party: D, start: 2018-01-09, end: 2027-01-01}"
JOINS = "{name: Di Moss, seat: district-19, party: D, start: 2027-01-28, sources: ['https://example.gov/digest']}"
ROSTER = [
    Member("34-state-senate-district-22", "Ann Lee", "D"),
    Member("34-state-assembly-district-19", "Bo Ruiz", "D"),
    Member("34-state-assembly-district-19", "Di Moss", "D"),
]


@pytest.fixture
def seeds(tmp_path):
    """Seeds with these Assembly terms, after any text `replace`ments; `people`: people.yml."""
    n = iter(range(9))

    def make(*terms: str, replace: dict[str, str] = {}, people: str = "{}") -> Seeds:
        text = dedent(OFFICES) + "".join(f"  - {t}\n" for t in terms)
        for old, new in replace.items():
            assert text.count(old) == 1
            text = text.replace(old, new)
        return load(write(tmp_path / str(next(n)), {"34/state.yml": STATE, "34/legislature.yml": text, "people.yml": people}))

    return make


def test_successor(seeds):
    """A member who left gets an end, and their successor a term and a Wikidata id."""
    assert vet(seeds(STAYS, LEAVES), seeds(STAYS, LEFT, JOINS, people="di-moss: {wikidata: Q1}"), ROSTER, AT) == []


def test_part_settled(seeds):
    """Settling some differences is enough, if it adds none."""
    assert vet(seeds(STAYS, LEAVES), seeds(STAYS, LEFT), ROSTER, AT) == []


def test_settles_nothing(seeds):
    old = seeds(STAYS, LEAVES)
    assert vet(old, old, ROSTER, AT) == ["settles no difference"]


@pytest.mark.parametrize("replace, people, problems", [
    (  # someone the rosters don't differ on
        {"start: 2004-01-13": "start: 2004-01-13, end: 2027-01-12"}, "{}",
        [
            "new difference: 34-state-senate-district-22: Ann Lee (D) is on the roster, not in the seeds",
            "changed term 34-state-senate-district-22/ann-lee: the rosters don't differ on them",
        ],
    ),
    (
        {"2018-01-09, end": "2018-01-10, end"}, "{}",
        ["changed term 34-state-assembly-district-19/cy-hart: changes when a known term started"],
    ),
    (
        {"https://example.gov/digest": "https://electeds.hccs.dev/nj"}, "{}",
        ["added term 34-state-assembly-district-19/di-moss: can't cite https://electeds.hccs.dev/nj"],
    ),
    ({"label: District 19": "label: 19th District"}, "{}", ["changed seat 34-state-assembly-district-19: seats don't change when members do"]),
    (
        {},
        "di-moss: {photo_url: 'https://example.com/a.jpg', photo_source: 'https://example.com/a', photo_credit: A, photo_license: CC0}",
        ["added person di-moss: sets photo_credit, photo_license, photo_source, photo_url"],
    ),
])
def test_does_more(seeds, replace, people, problems):
    assert vet(seeds(STAYS, LEAVES), seeds(STAYS, LEFT, JOINS, replace=replace, people=people), ROSTER, AT) == problems


def test_removed_term(seeds):
    """History stays: a departed member's term can't just go."""
    assert vet(seeds(STAYS, LEAVES), seeds(STAYS, JOINS), ROSTER, AT) == [
        "removed person cy-hart: past terms and people stay; a term that's over gets an `end`",
        "removed term 34-state-assembly-district-19/cy-hart: past terms and people stay; a term that's over gets an `end`",
    ]
