import re
from pathlib import Path

import pytest

from electeds.paths import RESERVED, area_path, last_name, person_paths, short_name, slug
from electeds.seeds import Area, Contact, Location, Office, Person, Role, Seat, SeedError, Term, load
from electeds.sql import LOAD_META, IdCollision, render, stable_id, stable_ids
from fixtures import COUNTY, STATE, write


@pytest.mark.parametrize("name, expected", [
    ('William "Bill" O\'Dea', "william-odea"),
    ("Fanny Cedeño", "fanny-cedeno"),
    ('Arthur L. "Art" Marchand II', "arthur-l-marchand-ii"),
    ("Aleksandra Tasić", "aleksandra-tasic"),
])
def test_slug(name, expected):
    assert slug(name) == expected


@pytest.mark.parametrize("name, expected", [
    ("Fanny Cedeño", "Cedeño"),
    ("Thomas H. Kean, Jr.", "Kean"),
    ("William B. Sampson IV", "Sampson"),
])
def test_last_name(name, expected):
    assert last_name(name) == expected


@pytest.mark.parametrize("name, expected", [
    ("Declan J. O'Scanlon, Jr.", "Declan O'Scanlon"),
    ('William "Bill" O\'Dea', "Bill O'Dea"),
    ('Arthur L. "Art" Marchand II', "Art Marchand"),
    ('J. "Jay" Smith', "Jay Smith"),
    ("E. Junior Maldonado", "Junior Maldonado"),
    ("Peter H. B. Frelinghuysen Jr.", "Peter Frelinghuysen"),
    ("Bonnie Watson Coleman", "Bonnie Watson Coleman"),
    ("Lewis Van Blarcom", "Lewis Van Blarcom"),
    ("J. Smith", "J. Smith"),  # one word left: keep it all
])
def test_short_name(name, expected):
    assert short_name(name) == expected


def test_person_paths():
    """A short name of one's own is a path; one that's shared, taken, or another person's id isn't."""
    people = [
        Person("declan-j-oscanlon-jr", "Declan J. O'Scanlon, Jr."),
        Person("donald-m-payne", "Donald M. Payne"),
        Person("donald-m-payne-jr", "Donald M. Payne Jr."),
        Person("thomas-h-kean-jr", "Thomas H. Kean Jr.", known_as="Tom Kean Jr."),
        Person("john-kelly", "John Kelly"),
        Person("john-kelly-2", "John P. Kelly", known_as="Jack Kelly"),
        Person("ann-b-lee", "Ann B. Lee"),
        Person("ann-lee", "Ann Lee (the other)", known_as="Annie Lee"),
        Person("port-x-district", "Port X. District"),
    ]
    assert person_paths(people, taken=["nj", "port-district"]) == {
        "declan-j-oscanlon-jr": ("declan-oscanlon", "Declan O'Scanlon", "Declan O'Scanlon", "declan-oscanlon"),
        "donald-m-payne": ("donald-m-payne", "Donald M. Payne", "Donald Payne", "donald-payne"),
        "donald-m-payne-jr": ("donald-m-payne-jr", "Donald M. Payne Jr.", "Donald Payne", "donald-payne"),
        "thomas-h-kean-jr": ("tom-kean-jr", "Tom Kean Jr.", "Tom Kean Jr.", "tom-kean-jr"),
        "john-kelly": ("john-kelly", "John Kelly", "John Kelly", "john-kelly"),
        "john-kelly-2": ("jack-kelly", "Jack Kelly", "Jack Kelly", "jack-kelly"),
        "ann-b-lee": ("ann-b-lee", "Ann B. Lee", "Ann Lee", "ann-lee"),  # `ann-lee` is someone's id
        "ann-lee": ("annie-lee", "Annie Lee", "Annie Lee", "annie-lee"),
        "port-x-district": ("port-x-district", "Port X. District", "Port District", "port-district"),  # an area's
    }


def test_reserved_paths():
    """Every top-level path the site serves that isn't an area's or a person's is reserved."""
    root = Path(__file__).parent.parent
    routes = re.findall(r'<Route path="/([^/":*]+)"', (root / "www/src/App.tsx").read_text())
    worker = re.findall(r"pathname\.startsWith\('/([^/']+)/'\)", (root / "src/index.ts").read_text())
    assets = re.findall(r'"!/([^/"*]+)/\*"', (root / "wrangler.toml").read_text())
    assert sorted({*routes, *worker, *assets}) == sorted(RESERVED - {"people"})  # `/people/<id>` redirects


def test_load(tmp_path):
    seeds = load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY}))
    # Files load in path order (`counties/…` before `state.yml`); `render` puts parents first.
    assert list(seeds.areas.values()) == [
        Area(id="34017", kind="county", name="Hudson County", parent_id="34"),
        Area(
            id="34017-commissioner-district-5",
            kind="commissioner_district",
            name="Hudson County Commissioner District 5",
            parent_id="34017",
            boundary_current=True,
        ),
        Area(id="34", kind="state", name="New Jersey"),
    ]
    assert list(seeds.offices.values()) == [
        Office(id="34017-commissioner", type="county_commissioner", name="Hudson County Board of County Commissioners", jurisdiction_id="34017"),
        Office(id="34017-sheriff", type="sheriff", name="Hudson County Sheriff", jurisdiction_id="34017"),
    ]
    assert list(seeds.seats.values()) == [
        Seat(id="34017-commissioner-district-5", office_id="34017-commissioner", area_id="34017-commissioner-district-5", label="District 5"),
        Seat(id="34017-commissioner-at-large", office_id="34017-commissioner", area_id="34017", label="At-large", members=2, position=1),
        Seat(id="34017-sheriff", office_id="34017-sheriff", area_id="34017", label="Hudson County"),
    ]
    assert list(seeds.people.values()) == [
        Person(id="anthony-l-romano", name="Anthony L. Romano"),
        Person(id="ron-bautista", name="Ron Bautista"),
        Person(id="fanny-cedeno", name="Fanny Cedeño"),
        Person(id="james-m-davis", name="James M. Davis"),
    ]
    board = ["https://example.gov/board"]
    # No `start`: observed on the file's `as_of`. Sources default to the file's.
    assert seeds.terms == [
        Term("anthony-l-romano", "34017-commissioner-district-5", "D", None, "2027-01-01", "2026-12-16", "official", sources=board),
        Term(
            "ron-bautista", "34017-commissioner-district-5", "D", "2027-01-01", None, None, "official",
            sources=["https://example.gov/results"], since="2027-01-01",
        ),
        Term("fanny-cedeno", "34017-commissioner-at-large", "D", None, None, "2026-12-16", "secondary", sources=board),  # since: unknown
        Term("james-m-davis", "34017-sheriff", "D", "2026-01-01", None, None, "official", sources=board, since="2026-01-01"),
    ]
    assert seeds.roles == [
        Role("anthony-l-romano", "34017-commissioner", "director", "Chair", None, "2027-01-01", "2026-12-16"),
    ]


def test_overfilled_seat(tmp_path):
    county = COUNTY.replace(
        "        start: 2027-01-01\n        sources:",
        "        start: 2026-12-01\n        sources:",
    )
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": county}))
    assert e.value.errors == [
        "seat '34017-commissioner-district-5' on 2026-12-16: 2 holders > 1 members: ['anthony-l-romano', 'ron-bautista']",
    ]


def test_bad_refs(tmp_path):
    county = COUNTY.replace("        seat: district-5\n        party: D\n        start:", "        seat: district-6\n        party: D\n        start:")
    county = county.replace("  parent: '34'", "  parent: '36'")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/counties/017-hudson.yml": county}))
    assert e.value.errors == [
        f"{tmp_path}/34/counties/017-hudson.yml: office '34017-commissioner' terms[1] (Ron Bautista): seat 'district-6' not in ['at-large', 'district-5']",
        "area '34017': parent '36' not defined",
    ]


APPOINTED = """\
    area:
      id: '34'
      kind: state
      name: New Jersey
    sources:
    - https://example.gov/governor
    offices:
    - id: 34-governor
      type: governor
      name: Governor of New Jersey
      terms:
      - name: Phil Murphy
        start: 2018-01-16
        end: 2026-01-20
      - name: Mikie Sherrill
        start: 2026-01-20
    - id: 34-state-senate
      type: state_senate
      name: New Jersey Senate
    - id: 34-attorney-general
      type: attorney_general
      name: Attorney General of New Jersey
      selection: appointed
      appointed_by: 34-governor
      confirmed_by: 34-state-senate
      terms:
      - name: Jennifer Davenport
        start: 2026-01-20
        nominated: 2025-12-09
        confirmed: 2026-02-24
      - name: Pat Acting
        start: 2025-12-01
        end: 2026-01-20
        acting: true
    - id: 34-lieutenant-governor
      type: lieutenant_governor
      name: Lieutenant Governor of New Jersey
      terms:
      - name: Lee Elected
        start: 2026-01-20
        end: 2026-11-01
      - name: Sam Appointed
        start: 2026-11-15
        appointed_by: 34-governor
"""


def test_appointed(tmp_path):
    """An appointed seat names who appoints it; who did is whoever held that office when they were nominated."""
    seeds = load(write(tmp_path, {"34/state.yml": APPOINTED}))
    assert seeds.seats["34-attorney-general"] == Seat(
        "34-attorney-general", "34-attorney-general", "34", "New Jersey", 1, "appointed", "34-governor", "34-state-senate", None,
    )
    assert seeds.seats["34-governor"].selection == "elected"
    assert [
        (t.person_id, t.acting, t.appointed_by, t.nominated, t.confirmed, t.appointer_id)
        for t in seeds.terms if t.seat_id in ("34-attorney-general", "34-lieutenant-governor")
    ] == [
        ("jennifer-davenport", False, None, "2025-12-09", "2026-02-24", "phil-murphy"),
        ("pat-acting", True, None, None, None, None),
        ("lee-elected", False, None, None, None, None),
        ("sam-appointed", False, "34-governor", None, None, "mikie-sherrill"),
    ]


@pytest.mark.parametrize("nominated, appointer", [
    ("2025-12", "phil-murphy"),  # Murphy held the office all of December 2025
    ("2025", "phil-murphy"),  # and all of 2025
    ("2026-01", None),  # not all of January 2026: Sherrill took office on the 20th
    ("2026", None),
    ("2026-02", "mikie-sherrill"),
])
def test_appointer_partial_date(tmp_path, nominated, appointer):
    """A date known only to its month or year credits the appointer only if one person held the office all of it."""
    state = APPOINTED.replace("        nominated: 2025-12-09\n", f"        nominated: '{nominated}'\n")
    seeds = load(write(tmp_path, {"34/state.yml": state}))
    assert [t.appointer_id for t in seeds.terms if t.person_id == "jennifer-davenport"] == [appointer]


def test_appointed_errors(tmp_path):
    state = APPOINTED.replace("      appointed_by: 34-governor\n      confirmed_by", "      confirmed_by")
    state = state.replace("        acting: true", "        acting: yes please")
    state = state.replace("        appointed_by: 34-governor\n", "        appointed_by: 34-mayor\n")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": state}))
    where = f"{tmp_path}/34/state.yml: office"
    assert e.value.errors == [
        f"{where} '34-attorney-general': an appointed or hired seat names who fills it (`appointed_by`), and only such a seat does",
        f"{where} '34-attorney-general': `confirmed_by` without `appointed_by`",
        f"{where} '34-attorney-general' terms[1] (Pat Acting): acting: 'yes please' is not true or false",
        "term sam-appointed @ 34-lieutenant-governor: appointed_by '34-mayor' is not an office",
    ]


BOARD = """\
    area: '34'
    sources:
    - https://example.gov/board
    offices:
    - id: 34-transportation-commissioner
      type: state_cabinet
      name: Commissioner of Transportation
      selection: appointed
      appointed_by: 34-governor
      confirmed_by: 34-state-senate
      terms:
      - name: Priya Jain
        start: 2026-01-20
    - id: 34-transit-board
      type: authority_board
      name: Transit Board
      seats:
      - id: commissioner
        label: Commissioner of Transportation (ex officio)
        selection: ex_officio
        ex_officio: 34-transportation-commissioner
      - id: public
        label: Public member
        members: 2
        selection: appointed
        appointed_by: 34-governor
        confirmed_by: 34-state-senate
      terms:
      - name: Priya Jain
        seat: commissioner
        start: 2026-01-20
      - name: Kiabi D. Carson
        seat: public
        start: 2023-01-01
        confirmed: 2022-12-19
        expires: 2026-12-06
    - id: 34-transit-ceo
      type: authority_executive
      name: Transit President and CEO
      selection: hired
      appointed_by: 34-transit-board
      terms:
      - name: Pat Chief
        start: 2026-03-01
"""


def test_board(tmp_path):
    """A board's seats: one held by whoever holds another office, ones the governor fills; its chief, hired by it."""
    seeds = load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": BOARD}))
    assert [
        (s.id, s.selection, s.appointed_by, s.confirmed_by, s.ex_officio)
        for s in seeds.seats.values() if s.office_id in ("34-transit-board", "34-transit-ceo")
    ] == [
        ("34-transit-board-commissioner", "ex_officio", None, None, "34-transportation-commissioner"),
        ("34-transit-board-public", "appointed", "34-governor", "34-state-senate", None),
        ("34-transit-ceo", "hired", "34-transit-board", None, None),
    ]
    assert [(t.person_id, t.seat_id, t.appointer_id) for t in seeds.terms if t.seat_id.startswith("34-transit")] == [
        ("priya-jain", "34-transit-board-commissioner", None),
        ("kiabi-d-carson", "34-transit-board-public", "phil-murphy"),
        ("pat-chief", "34-transit-ceo", None),  # a board, not one person, hires
    ]


def test_appointed_outside(tmp_path):
    """`appointed_by: null` on a seat: appointed by someone outside the database (Amtrak); only an appointed seat says so."""
    outside = "      - id: amtrak\n        label: Amtrak\n        selection: appointed\n        appointed_by: null\n"
    board = BOARD.replace("      terms:\n      - name: Priya Jain\n        seat:", f"{outside}      terms:\n      - name: Pat Coscia\n        seat: amtrak\n        start: 2021-03-05\n      - name: Priya Jain\n        seat:")
    seeds = load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": board}))
    assert seeds.seats["34-transit-board-amtrak"] == Seat(
        "34-transit-board-amtrak", "34-transit-board", "34", "Amtrak", 1, "appointed", None, None, None, 2,
    )
    assert [(t.person_id, t.appointer_id) for t in seeds.terms if t.seat_id == "34-transit-board-amtrak"] == [("pat-coscia", None)]

    elected = board.replace("        selection: appointed\n        appointed_by: null\n", "        appointed_by: null\n")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": elected}))
    assert e.value.errors == [
        f"{tmp_path}/34/authorities/transit.yml: office '34-transit-board' seat 'amtrak': "
        "an appointed or hired seat names who fills it (`appointed_by`), and only such a seat does",
    ]


def test_ex_officio_holder(tmp_path):
    """An ex officio seat's holder must hold its office for the whole term, and a seat names that office only if ex officio."""
    board = BOARD.replace("      - name: Priya Jain\n        seat: commissioner\n        start: 2026-01-20",
                          "      - name: Priya Jain\n        seat: commissioner\n        start: 2025-06-01")
    board = board.replace("        selection: appointed\n        appointed_by: 34-governor\n        confirmed_by: 34-state-senate\n      terms",
                          "        selection: appointed\n        appointed_by: 34-governor\n        ex_officio: 34-governor\n      terms")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": board}))
    assert e.value.errors == [
        f"{tmp_path}/34/authorities/transit.yml: office '34-transit-board' seat 'public': "
        "an ex officio seat names the office whose holder sits (`ex_officio`), and only such a seat does",
        "term priya-jain @ 34-transit-board-commissioner: an ex officio seat's holder must hold '34-transportation-commissioner' for the whole term",
    ]


def test_role_once(tmp_path):
    """A role belongs to a person and an office, so one held across a reappointment is written once, not on each term."""
    carson = """\
      - name: Kiabi D. Carson
        seat: public
        start: 2023-01-01
        confirmed: 2022-12-19
        expires: 2026-12-06
"""
    twice = """\
      - name: Kiabi D. Carson
        seat: public
        start: 2023-01-01
        end: 2026-12-06
        roles:
        - role: deputy_director
          title: Vice Chair
          start: 2023-06-14
      - name: Kiabi D. Carson
        seat: public
        start: 2026-12-06
        expires: 2032-12-06
        roles:
        - role: deputy_director
          title: Vice Chair
"""
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": BOARD.replace(carson, twice)}))
    assert e.value.errors == ["role 'Vice Chair' of kiabi-d-carson on 34-transit-board: recorded twice for the same dates"]
    once = twice.replace("        roles:\n        - role: deputy_director\n          title: Vice Chair\n          start: 2023-06-14\n", "")
    once = once.replace("          title: Vice Chair\n", "          title: Vice Chair\n          start: 2023-06-14\n")
    seeds = load(write(tmp_path, {"34/state.yml": APPOINTED, "34/authorities/transit.yml": BOARD.replace(carson, once)}))
    assert [(r.person_id, r.title, r.start, r.end) for r in seeds.roles] == [("kiabi-d-carson", "Vice Chair", "2023-06-14", None)]

NEW_YORK = """\
    area:
      id: '36'
      kind: state
      name: New York
    sources:
    - https://example.gov/ny
    offices: []
"""

BOTH = """\
    area:
      id: nynj
      kind: states
      name: New York and New Jersey
      covers: ['36', '34']
    sources:
    - https://example.gov/gateway
    offices: []
"""


def test_covers(tmp_path):
    """An area with no boundary names the places wholly inside it; they're written as overlaps of the whole place."""
    seeds = load(write(tmp_path, {"34/state.yml": STATE, "36/state.yml": NEW_YORK, "nynj/gateway.yml": BOTH}))
    assert seeds.areas["nynj"] == Area(id="nynj", kind="states", name="New York and New Jersey", covers=("36", "34"))
    assert area_path(seeds.areas, "nynj") == "ny-nj"
    sql = render(seeds, "", boundaries=None).split("\n")
    i = sql.index("INSERT INTO overlaps (area_id, district_id, share) VALUES")
    assert sql[i + 1:i + 3] == ["('36', 'nynj', 1.0),", "('34', 'nynj', 1.0);"]
    with pytest.raises(SeedError) as e:
        load(write(tmp_path / "no-ny", {"34/state.yml": STATE, "nynj/gateway.yml": BOTH}))
    assert e.value.errors == ["area 'nynj': covers '36', which isn't defined"]


CONTACTS = """\
    checked: 2026-12-29
    sources:
    - https://example.gov/board
    contacts:
    - office: 34017-commissioner
      locations:
      - label: Clerk of the Board
        address: 567 Pavonia Avenue, Jersey City, NJ 07306
        phone: (201) 795-6000
    - office: 34017-commissioner
      person: anthony-l-romano
      web: https://example.gov/board/romano
      email: aromano@example.gov
      sources:
      - https://example.gov/board/romano
"""


def test_contacts(tmp_path):
    seeds = load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY, "34/contacts/017-hudson.yml": CONTACTS}))
    assert seeds.contacts == [
        Contact(
            "34017-commissioner", None, "2026-12-29", ["https://example.gov/board"],
            locations=[Location("Clerk of the Board", "567 Pavonia Avenue, Jersey City, NJ 07306", "(201) 795-6000")],
        ),
        Contact(
            "34017-commissioner", "anthony-l-romano", "2026-12-29", ["https://example.gov/board/romano"],
            web="https://example.gov/board/romano", email="aromano@example.gov",
        ),
    ]


def test_contact_errors(tmp_path):
    contacts = """\
        checked: 2026-12-29
        contacts:
        - office: 34017-commissioner
          person: james-m-davis
          email: jdavis at example.gov
          sources: [https://example.gov/sheriff]
        - office: 34017-sheriff
          locations:
          - {label: Front desk, phone: 201-795-6000}
          - {label: Nowhere}
        - office: 34017-sheriff
          person: james-m-davis
        - office: 34017-clerk
          web: https://example.gov/clerk
    """
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY, "34/contacts/017-hudson.yml": contacts}))
    path = f"{tmp_path}/34/contacts/017-hudson.yml"
    assert e.value.errors == [
        f"{path}: contacts[0] (34017-commissioner / james-m-davis): 'james-m-davis' has no term in '34017-commissioner'",
        f"{path}: contacts[0] (34017-commissioner / james-m-davis): bad email 'jdavis at example.gov'",
        f"{path}: contacts[1] (34017-sheriff): locations[0]: bad phone '201-795-6000' (want '(201) 795-6000')",
        f"{path}: contacts[1] (34017-sheriff): locations[1]: needs an address or a phone",
        f"{path}: contacts[1] (34017-sheriff): no sources, here or for the file",
        f"{path}: contacts[2] (34017-sheriff / james-m-davis): no contact details",
        f"{path}: contacts[2] (34017-sheriff / james-m-davis): no sources, here or for the file",
        f"{path}: contacts[3] (34017-clerk): no office '34017-clerk'",
    ]


def test_area_paths(tmp_path):
    muni = """\
        area: {id: '3401736000', kind: muni, name: Jersey City, parent: '34017'}
        areas:
        - {id: 3401736000-ward-e, kind: ward, name: Jersey City Ward E}
    """
    files = {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY, "34/munis/3401736000-jersey-city.yml": muni}
    areas = load(write(tmp_path, files)).areas
    assert {id: area_path(areas, id) for id in areas} == {
        "34": "nj",
        "34017": "nj/hudson",
        "34017-commissioner-district-5": "nj/hudson/commissioner-district-5",
        "3401736000": "nj/hudson/jersey-city",
        "3401736000-ward-e": "nj/hudson/jersey-city/ward-e",
    }


def test_person_id_reserved(tmp_path):
    """An id is also a path to someone's page, so it can't be an area's or the site's."""
    county = COUNTY.replace("- name: James M. Davis\n", "- name: James M. Davis\n        person: changes\n")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": county}))
    assert e.value.errors == ["person 'changes': the site uses /changes for something else; set `person` on their terms"]


def test_duplicate_path(tmp_path):
    muni = "area: {{id: '{id}', kind: muni, name: Union, parent: '34017'}}\n"
    files = {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY}
    files |= {f"34/munis/{id}.yml": muni.format(id=id) for id in ("3401774480", "3401774510")}
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, files))
    assert e.value.errors == ["areas '3401774480' and '3401774510' share the path 'nj/hudson/union'"]


SENATE = """\
    area: '34'
    as_of: 2026-12-19
    areas:
    - {id: 34-ld-17, kind: legislative_district, name: New Jersey Legislative District 17, geoid: '34017'}
    offices:
    - id: 34-us-senate
      type: us_senate
      name: U.S. Senate
      members: 2
      terms:
      - {name: Andy Kim, party: D, start: 2024-12-09}
      - {name: Cory A. Booker, party: D, start: 2013-10-31}
"""


def test_area_in_another_file(tmp_path):
    """A file can add offices and areas to a jurisdiction defined elsewhere, even in a file that sorts after it."""
    seeds = load(write(tmp_path, {"34/congress.yml": SENATE, "34/counties/017-hudson.yml": COUNTY, "34/state.yml": STATE}))
    assert {a.id: (a.parent_id, a.census_geoid) for a in seeds.areas.values()} == {
        "34": (None, "34"),
        "34017": ("34", "34017"),
        "34017-commissioner-district-5": ("34017", None),
        "34-ld-17": ("34", "34017"),  # the same GEOID as Hudson County's
    }
    assert seeds.offices["34-us-senate"] == Office(id="34-us-senate", type="us_senate", name="U.S. Senate", jurisdiction_id="34")
    assert seeds.seats["34-us-senate"] == Seat(id="34-us-senate", office_id="34-us-senate", area_id="34", label="New Jersey", members=2)


def test_undefined_area(tmp_path):
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/congress.yml": SENATE}))
    assert e.value.errors == [f"{tmp_path}/34/congress.yml: area '34' not defined in another file"]


def test_duplicate_geoid(tmp_path):
    senate = SENATE.replace("    offices:\n", "    - {id: 34-ld-18, kind: legislative_district, name: District 18, geoid: '34017'}\n    offices:\n")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/state.yml": STATE, "34/congress.yml": senate}))
    assert e.value.errors == ["areas '34-ld-17' and '34-ld-18' share the GEOID '34017'"]


def test_render(tmp_path):
    people = "anthony-l-romano:\n  x: AnthonyRomanoNJ\n  instagram: [romano4hudson, anthony.romano]\n"
    files = {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY, "34/contacts/017-hudson.yml": CONTACTS, "people.yml": people}
    seeds = load(write(tmp_path, files))
    schema = "CREATE TABLE areas (…);\nCREATE TABLE people (…);\n"
    boundaries = {
        "areas": {"34017": {"bbox": [-74.2, 40.6, -73.9, 40.9], "source": "https://example.gov/layer", "edited": "2026-02-05"}},
        "overlaps": [["34017", "34017-commissioner-district-5", 0.5]],
    }
    # Ids derive from each row's natural key: a term's seat, person and start; a source's URL.
    romano, bautista = stable_id("34017-commissioner-district-5|anthony-l-romano|"), stable_id("34017-commissioner-district-5|ron-bautista|2027-01-01")
    cedeno, davis = stable_id("34017-commissioner-at-large|fanny-cedeno|"), stable_id("34017-sheriff|james-m-davis|2026-01-01")
    board, results = stable_id("https://example.gov/board"), stable_id("https://example.gov/results")
    assert render(seeds, schema, boundaries=boundaries).split("\n") == [
        "-- Generated by `electeds build` from `data/`; do not edit.",
        "DROP TABLE IF EXISTS changes;",
        "DROP TABLE IF EXISTS commits;",
        "DROP TABLE IF EXISTS socials;",
        "DROP TABLE IF EXISTS contacts;",
        "DROP TABLE IF EXISTS term_sources;",
        "DROP TABLE IF EXISTS roles;",
        "DROP TABLE IF EXISTS terms;",
        "DROP TABLE IF EXISTS sources;",
        "DROP TABLE IF EXISTS seats;",
        "DROP TABLE IF EXISTS offices;",
        "DROP TABLE IF EXISTS people;",
        "DROP TABLE IF EXISTS overlaps;",
        "DROP TABLE IF EXISTS boundaries;",
        "DROP TABLE IF EXISTS areas;",
        "CREATE TABLE areas (…);",
        "CREATE TABLE people (…);",
        LOAD_META,
        "DELETE FROM load_meta WHERE name = 'seed' OR name LIKE 'seed:%';",
        "INSERT INTO areas (id, kind, name, parent_id, path, geoid, boundary_url, boundary_current, start_date, end_date, notes) VALUES",
        "('34', 'state', 'New Jersey', NULL, 'nj', '34', NULL, NULL, NULL, NULL, NULL),",
        "('34017', 'county', 'Hudson County', '34', 'nj/hudson', '34017', NULL, NULL, NULL, NULL, NULL),",
        "('34017-commissioner-district-5', 'commissioner_district', 'Hudson County Commissioner District 5', '34017', 'nj/hudson/commissioner-district-5', NULL, NULL, 1, NULL, NULL, NULL);",
        "INSERT INTO boundaries (area_id, west, south, east, north, source, edited) VALUES",
        "('34017', -74.2, 40.6, -73.9, 40.9, 'https://example.gov/layer', '2026-02-05');",
        "INSERT INTO overlaps (area_id, district_id, share) VALUES",
        "('34017', '34017-commissioner-district-5', 0.5);",
        "INSERT INTO people (id, name, handle, label, short_name, short_key, last_name, bioguide_id, ballotpedia, wikidata, "
        "wikipedia, photo_url, photo_source, photo_credit, photo_license, photo_license_url, notes) VALUES",
        "('anthony-l-romano', 'Anthony L. Romano', 'anthony-romano', 'Anthony Romano', 'Anthony Romano', 'anthony-romano', "
        "'Romano', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('ron-bautista', 'Ron Bautista', 'ron-bautista', 'Ron Bautista', 'Ron Bautista', 'ron-bautista', "
        "'Bautista', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('fanny-cedeno', 'Fanny Cedeño', 'fanny-cedeno', 'Fanny Cedeño', 'Fanny Cedeño', 'fanny-cedeno', "
        "'Cedeño', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('james-m-davis', 'James M. Davis', 'james-davis', 'James Davis', 'James Davis', 'james-davis', "
        "'Davis', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);",
        "INSERT INTO offices (id, type, name, jurisdiction_id) VALUES",
        "('34017-commissioner', 'county_commissioner', 'Hudson County Board of County Commissioners', '34017'),",
        "('34017-sheriff', 'sheriff', 'Hudson County Sheriff', '34017');",
        "INSERT INTO seats (id, office_id, area_id, label, members, selection, appointed_by, confirmed_by, ex_officio, position) VALUES",
        "('34017-commissioner-district-5', '34017-commissioner', '34017-commissioner-district-5', 'District 5', 1, 'elected', NULL, NULL, NULL, 0),",
        "('34017-commissioner-at-large', '34017-commissioner', '34017', 'At-large', 2, 'elected', NULL, NULL, NULL, 1),",
        "('34017-sheriff', '34017-sheriff', '34017', 'Hudson County', 1, 'elected', NULL, NULL, NULL, 0);",
        "INSERT INTO terms (id, person_id, seat_id, party, start_date, end_date, observed_on, since, basis, notes, "
        "acting, appointed_by, nominated_on, confirmed_on, expires, appointer_id) VALUES",
        f"({romano}, 'anthony-l-romano', '34017-commissioner-district-5', 'D', NULL, '2027-01-01', '2026-12-16', NULL, 'official', NULL, 0, NULL, NULL, NULL, NULL, NULL),",
        f"({bautista}, 'ron-bautista', '34017-commissioner-district-5', 'D', '2027-01-01', NULL, NULL, '2027-01-01', 'official', NULL, 0, NULL, NULL, NULL, NULL, NULL),",
        f"({cedeno}, 'fanny-cedeno', '34017-commissioner-at-large', 'D', NULL, NULL, '2026-12-16', NULL, 'secondary', NULL, 0, NULL, NULL, NULL, NULL, NULL),",
        f"({davis}, 'james-m-davis', '34017-sheriff', 'D', '2026-01-01', NULL, NULL, '2026-01-01', 'official', NULL, 0, NULL, NULL, NULL, NULL, NULL);",
        "INSERT INTO roles (person_id, office_id, role, title, start_date, end_date, observed_on) VALUES",
        "('anthony-l-romano', '34017-commissioner', 'director', 'Chair', NULL, '2027-01-01', '2026-12-16');",
        "INSERT INTO contacts (office_id, person_id, web, email, form, locations, sources, checked, notes) VALUES",
        "('34017-commissioner', NULL, NULL, NULL, NULL, "
        "'[{\"label\":\"Clerk of the Board\",\"address\":\"567 Pavonia Avenue, Jersey City, NJ 07306\",\"phone\":\"(201) 795-6000\",\"fax\":null}]', "
        "'[\"https://example.gov/board\"]', '2026-12-29', NULL),",
        "('34017-commissioner', 'anthony-l-romano', 'https://example.gov/board/romano', 'aromano@example.gov', NULL, '[]', "
        "'[\"https://example.gov/board/romano\"]', '2026-12-29', NULL);",
        "INSERT INTO socials (person_id, platform, handle, position) VALUES",
        "('anthony-l-romano', 'x', 'AnthonyRomanoNJ', 0),",
        "('anthony-l-romano', 'instagram', 'romano4hudson', 0),",
        "('anthony-l-romano', 'instagram', 'anthony.romano', 1);",
        "INSERT INTO sources (id, url) VALUES",
        f"({board}, 'https://example.gov/board'),",
        f"({results}, 'https://example.gov/results');",
        "INSERT INTO term_sources (term_id, source_id, position) VALUES",
        f"({romano}, {board}, 0),",
        f"({bautista}, {results}, 0),",
        f"({cedeno}, {board}, 0),",
        f"({davis}, {board}, 0);",
        "",
    ]


HISTORY = """\
    area: '34'
    areas:
    - id: 34-ld-17@2011
      kind: legislative_district
      name: New Jersey Legislative District 17, 2011 map
      geoid: '34017'
      start: 2012-01-10
      end: 2024-01-09
    offices:
    - id: 34-us-senate
      terms:
      - {name: Frank R. Lautenberg, party: D, start: 2003-01-03, end: 2013-06-03}
    - id: 34-state-senate
      seats:
      - {id: district-17@2011, label: District 17, area: 34-ld-17@2011}
      terms:
      - {name: Bob Smith, seat: district-17@2011, party: D, start: 2012-01-10, end: 2024-01-09}
"""
STATE_SENATE = SENATE.replace("""    offices:
""", """    offices:
    - id: 34-state-senate
      type: state_senate
      name: New Jersey Senate
      seats:
      - {id: district-17, label: District 17, area: 34-ld-17}
      terms:
      - {name: Bob Smith, seat: district-17, party: D, start: 2024-01-09}
""")


def test_history(tmp_path):
    """A file can add an old map's districts, seats on them, and past terms to offices defined in another file."""
    seeds = load(write(tmp_path, {"34/history.yml": HISTORY, "34/congress.yml": STATE_SENATE, "34/state.yml": STATE}))
    assert seeds.areas["34-ld-17@2011"] == Area(
        id="34-ld-17@2011", kind="legislative_district", name="New Jersey Legislative District 17, 2011 map", parent_id="34",
        geoid="34017", start="2012-01-10", end="2024-01-09",
    )
    assert [(a.id, a.active("2023-06-01"), a.active("2024-06-01")) for a in seeds.areas.values() if a.kind == "legislative_district"] == [
        ("34-ld-17", True, True),  # no dates: in effect whenever terms say
        ("34-ld-17@2011", True, False),
    ]
    assert sorted(seeds.seats) == ["34-state-senate-district-17", "34-state-senate-district-17@2011", "34-us-senate"]
    assert [(t.person_id, t.seat_id, t.start, t.end, t.since) for t in seeds.terms] == [
        ("bob-smith", "34-state-senate-district-17", "2024-01-09", None, "2012-01-10"),  # in the Senate since the old map
        ("andy-kim", "34-us-senate", "2024-12-09", None, "2024-12-09"),
        ("cory-a-booker", "34-us-senate", "2013-10-31", None, "2013-10-31"),
        ("frank-r-lautenberg", "34-us-senate", "2003-01-03", "2013-06-03", "2003-01-03"),
        ("bob-smith", "34-state-senate-district-17@2011", "2012-01-10", "2024-01-09", "2012-01-10"),
    ]


@pytest.mark.parametrize("old, since", [
    ("party: R, start: 2012-01-10, end: 2024-01-09", "2012-01-10"),  # a change of party isn't a break in service
    ("party: D, start: 2012-01-10, end: 2023-12-09", "2012-01-10"),  # 31 days apart: still unbroken
    ("party: D, start: 2012-01-10, end: 2023-12-08", "2024-01-09"),  # 32: a new start
])
def test_since(tmp_path, old, since):
    history = HISTORY.replace("party: D, start: 2012-01-10, end: 2024-01-09", old)
    seeds = load(write(tmp_path, {"34/history.yml": history, "34/congress.yml": STATE_SENATE, "34/state.yml": STATE}))
    assert [t.since for t in seeds.terms if t.seat_id == "34-state-senate-district-17"] == [since]


@pytest.mark.parametrize("next_start, since", [
    ("2001-01-15", "1982"),  # 14 days after January 1: unbroken
    ("2001-02-15", "2001-02-15"),  # 45 days: a new start
])
def test_partial_dates(tmp_path, next_start, since):
    """A date may be just a year, or a year and month, where that's all a source gives: it counts from their first day."""
    history = HISTORY.replace(
        "{name: Frank R. Lautenberg, party: D, start: 2003-01-03, end: 2013-06-03}",
        f"{{name: Frank R. Lautenberg, party: D, start: 1982, end: 2001-01}}\n      - {{name: Frank R. Lautenberg, party: D, start: {next_start}, end: 2013-06-03}}",
    )
    seeds = load(write(tmp_path, {"34/history.yml": history, "34/congress.yml": STATE_SENATE, "34/state.yml": STATE}))
    assert [(t.start, t.end, t.since) for t in seeds.terms if t.person_id == "frank-r-lautenberg"] == [
        ("1982", "2001-01", "1982"),
        (next_start, "2013-06-03", since),
    ]
    first = next(t for t in seeds.terms if t.start == "1982")
    assert [first.active("1981-12-31"), first.active("1982-01-01"), first.active("2000-12-31"), first.active("2001-01-01")] == [
        False, True, True, False,
    ]


def test_bad_dates(tmp_path):
    history = HISTORY.replace("start: 2012-01-10, end: 2024-01-09}", "start: 2012-13, end: 20240109}")
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/history.yml": history, "34/congress.yml": STATE_SENATE, "34/state.yml": STATE}))
    want = "(want YYYY-MM-DD, or YYYY-MM or YYYY where only those are known)"
    assert e.value.errors[:2] == [
        f"{tmp_path}/34/history.yml: office '34-state-senate' terms[0] (Bob Smith): start: bad date '2012-13' {want}",
        f"{tmp_path}/34/history.yml: office '34-state-senate' terms[0] (Bob Smith): end: bad date 20240109 {want}",
    ]


def test_history_errors(tmp_path):
    history = HISTORY.replace("start: 2012-01-10, end: 2024-01-09}", "start: 2008-01-08, end: 2012-01-10}").replace(
        "    - id: 34-us-senate\n", "    - id: 34-us-house\n",
    )
    with pytest.raises(SeedError) as e:
        load(write(tmp_path, {"34/history.yml": history, "34/congress.yml": STATE_SENATE, "34/state.yml": STATE}))
    assert e.value.errors == [
        f"{tmp_path}/34/history.yml: office '34-us-house': not defined in another file",
        "term bob-smith @ 34-state-senate-district-17@2011: 2008-01-08–2012-01-10 is outside 34-ld-17@2011's 2012-01-10–2024-01-09",
    ]



def test_stable_ids():
    """A key seen again is numbered; where keys must be unique, a repeat is an error."""
    assert stable_ids(["a", "b", "a"], "terms") == [stable_id("a"), stable_id("b"), stable_id("a#2")]
    with pytest.raises(IdCollision) as e:
        stable_ids(["a", "a"], "sources", unique=True)
    assert str(e.value) == "two sources are both 'a'"
