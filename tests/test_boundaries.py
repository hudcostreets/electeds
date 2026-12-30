import pytest
from shapely.geometry import MultiPolygon, box

from electeds.boundaries import J_TO_K, PORT_POINTS, atlantic_district, course, merge, overlaps
from electeds.seeds import Area


@pytest.mark.parametrize("town, voting_district, expected", [
    ("Atlantic City", "04", 1),
    ("Northfield City", "02", 2),
    ("Brigantine City", None, 4),
    ("Hammonton Town", "07", 5),
    ("Egg Harbor Township", "01", 2),
    ("Egg Harbor Township", "13", 1),
    ("Egg Harbor Township", "16", 4),
    ("Egg Harbor Township", "22", 3),
    ("Hamilton Township", "04", 3),
    ("Hamilton Township", "12", 5),
])
def test_atlantic_district(town, voting_district, expected):
    assert atlantic_district(town, voting_district) == expected


def test_merge():
    """Features 1 m apart join up; a sliver goes, an exclave stays."""
    got = merge([box(0, 0, 100, 100), box(101, 0, 200, 100), box(300, 0, 301, 50), box(500, 0, 520, 20)])
    assert [p.bounds for p in got.geoms] == [(0, 0, 200, 100), (500, 0, 520, 20)]
    assert got.equals(MultiPolygon([box(0, 0, 200, 100), box(500, 0, 520, 20)]))


def test_overlaps():
    def area(id: str, kind: str, parent: str | None) -> Area:
        return Area(id=id, kind=kind, name=id, parent_id=parent)
    areas = {a.id: a for a in (
        area("nj", "state", None),
        area("hudson", "county", "nj"),
        area("essex", "county", "nj"),
        area("town", "muni", "hudson"),
        area("ward", "ward", "town"),
        area("d1", "commissioner_district", "hudson"),
        area("d2", "commissioner_district", "hudson"),
        area("d3", "commissioner_district", "hudson"),
        area("essex-d1", "commissioner_district", "essex"),
        area("ld1", "legislative_district", "nj"),
        area("pd", "port_district", None),  # of no state: in every place it meets
    )}
    shapes = {
        "hudson": box(0, 0, 4000, 1000),
        "town": box(0, 0, 2000, 1000),
        "ward": box(0, 0, 1000, 1000),
        "d1": box(0, 0, 1500, 1000),
        "d2": box(1500, 0, 3000, 1000),
        "d3": box(1990, 0, 4000, 1000),        # 10 m into the town: the same line, drawn differently
        "essex-d1": box(-1000, 0, 500, 1000),  # another county's
        "ld1": box(-1000, 0, 1000, 1000),      # the state's: in every county
        "pd": box(1000, 0, 5000, 1000),        # touches the ward, without taking any in
    }
    assert overlaps(areas, shapes) == [  # not a county's own districts: they're within it
        ("hudson", "ld1", 0.25),
        ("hudson", "pd", 0.75),
        ("town", "d1", 0.75),
        ("town", "d2", 0.25),
        ("town", "ld1", 0.5),
        ("town", "pd", 0.5),
        ("ward", "d1", 1.0),
        ("ward", "ld1", 1.0),
    ]


def test_course():
    """The compact's K, 21.16 miles N 11°58′ E of J: where its landmarks put it, five miles east of Jamaica station; and
    the course back from it ends where it began."""
    j = PORT_POINTS[-1]
    k = course(j, *J_TO_K)
    assert [round(c, 5) for c in k] == [-73.69998, 40.7]
    bearing, miles = J_TO_K
    assert [round(c, 7) for c in course(k, bearing + 180, miles)] == [round(c, 7) for c in j]
