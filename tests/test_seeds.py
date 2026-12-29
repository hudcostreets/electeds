import pytest

from electeds.paths import area_path, last_name, slug
from electeds.seeds import Area, Office, Person, Role, Seat, SeedError, Term, load
from electeds.sql import render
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
        Seat(id="34017-commissioner-at-large", office_id="34017-commissioner", area_id="34017", label="At-large", members=2),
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
        Term("ron-bautista", "34017-commissioner-district-5", "D", "2027-01-01", None, None, "official", sources=["https://example.gov/results"]),
        Term("fanny-cedeno", "34017-commissioner-at-large", "D", None, None, "2026-12-16", "secondary", sources=board),
        Term("james-m-davis", "34017-sheriff", "D", "2026-01-01", None, None, "official", sources=board),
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
    seeds = load(write(tmp_path, {"34/state.yml": STATE, "34/counties/017-hudson.yml": COUNTY}))
    schema = "CREATE TABLE areas (…);\nCREATE TABLE people (…);\n"
    boundaries = {
        "areas": {"34017": {"bbox": [-74.2, 40.6, -73.9, 40.9], "source": "https://example.gov/layer", "edited": "2026-02-05"}},
        "overlaps": [["34017", "34017-commissioner-district-5", 0.5]],
    }
    assert render(seeds, schema, boundaries=boundaries).split("\n") == [
        "-- Generated by `electeds build` from `data/`; do not edit.",
        "DROP TABLE IF EXISTS changes;",
        "DROP TABLE IF EXISTS commits;",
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
        "INSERT INTO areas (id, kind, name, parent_id, path, geoid, boundary_url, boundary_current, notes) VALUES",
        "('34', 'state', 'New Jersey', NULL, 'nj', '34', NULL, NULL, NULL),",
        "('34017', 'county', 'Hudson County', '34', 'nj/hudson', '34017', NULL, NULL, NULL),",
        "('34017-commissioner-district-5', 'commissioner_district', 'Hudson County Commissioner District 5', '34017', 'nj/hudson/commissioner-district-5', NULL, NULL, 1, NULL);",
        "INSERT INTO boundaries (area_id, west, south, east, north, source, edited) VALUES",
        "('34017', -74.2, 40.6, -73.9, 40.9, 'https://example.gov/layer', '2026-02-05');",
        "INSERT INTO overlaps (area_id, district_id, share) VALUES",
        "('34017', '34017-commissioner-district-5', 0.5);",
        "INSERT INTO people (id, name, last_name, bioguide_id, ballotpedia, wikidata, wikipedia, "
        "photo_url, photo_source, photo_credit, photo_license, photo_license_url, notes) VALUES",
        "('anthony-l-romano', 'Anthony L. Romano', 'Romano', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('ron-bautista', 'Ron Bautista', 'Bautista', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('fanny-cedeno', 'Fanny Cedeño', 'Cedeño', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL),",
        "('james-m-davis', 'James M. Davis', 'Davis', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);",
        "INSERT INTO offices (id, type, name, jurisdiction_id) VALUES",
        "('34017-commissioner', 'county_commissioner', 'Hudson County Board of County Commissioners', '34017'),",
        "('34017-sheriff', 'sheriff', 'Hudson County Sheriff', '34017');",
        "INSERT INTO seats (id, office_id, area_id, label, members) VALUES",
        "('34017-commissioner-district-5', '34017-commissioner', '34017-commissioner-district-5', 'District 5', 1),",
        "('34017-commissioner-at-large', '34017-commissioner', '34017', 'At-large', 2),",
        "('34017-sheriff', '34017-sheriff', '34017', 'Hudson County', 1);",
        "INSERT INTO terms (id, person_id, seat_id, party, start_date, end_date, observed_on, basis, notes) VALUES",
        "(1, 'anthony-l-romano', '34017-commissioner-district-5', 'D', NULL, '2027-01-01', '2026-12-16', 'official', NULL),",
        "(2, 'ron-bautista', '34017-commissioner-district-5', 'D', '2027-01-01', NULL, NULL, 'official', NULL),",
        "(3, 'fanny-cedeno', '34017-commissioner-at-large', 'D', NULL, NULL, '2026-12-16', 'secondary', NULL),",
        "(4, 'james-m-davis', '34017-sheriff', 'D', '2026-01-01', NULL, NULL, 'official', NULL);",
        "INSERT INTO roles (person_id, office_id, role, title, start_date, end_date, observed_on) VALUES",
        "('anthony-l-romano', '34017-commissioner', 'director', 'Chair', NULL, '2027-01-01', '2026-12-16');",
        "INSERT INTO sources (id, url) VALUES",
        "(1, 'https://example.gov/board'),",
        "(2, 'https://example.gov/results');",
        "INSERT INTO term_sources (term_id, source_id) VALUES",
        "(1, 1),",
        "(2, 2),",
        "(3, 1),",
        "(4, 1);",
        "",
    ]
