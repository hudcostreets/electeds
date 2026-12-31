"""Full-resolution area boundaries: which area a point is in, and which districts each town or ward overlaps.

Built from the State's, Hudson County's and the Census Bureau's GIS layers into `www/public/geo/`: one GeoJSON Feature per area
(`boundaries/<area id>.json`) and an index (`boundaries.json`) of their bounding boxes, sources and overlaps, which
`electeds build` loads into D1. The site's maps use `electeds shapes`' simplified, shore-clipped outlines instead.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from math import cos, degrees, radians, sin, sqrt
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import shapefile
from shapely import make_valid, set_precision, transform
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge, substring, unary_union

from electeds.history import PREVGENZ, TIGERWEB, USER_AGENT
from electeds.seeds import Area

NJ = "https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services"
HUDSON = "https://services3.arcgis.com/Stu7jwuXrnM0myT0/arcgis/rest/services"

# Atlantic's commissioner districts (2022 map), by which race each voting district voted in: 2024 (districts 2 and 5),
# 2025 (1 and 4) and 2026 (3). The layer's own COCOM_DIST has the lines they replaced.
ATLANTIC_TOWNS = {
    1: ("Atlantic City", "Longport Borough", "Margate City", "Ventnor City"),
    2: ("Absecon City", "Linwood City", "Northfield City", "Pleasantville City", "Somers Point City"),
    4: ("Brigantine City", "Galloway Township", "Port Republic City"),
    5: (
        "Buena Borough", "Buena Vista Township", "Corbin City", "Egg Harbor City", "Estell Manor City", "Folsom Borough",
        "Hammonton Town", "Mullica Township", "Weymouth Township",
    ),
}
# Towns split between districts: {voting district: commissioner district}; the rest are in district 3.
ATLANTIC_SPLIT = {
    "Egg Harbor Township": {1: 2, 10: 4, 13: 1, 14: 4, 15: 4, 16: 4},
    "Hamilton Township": {1: 5, 2: 5, 3: 5, 5: 5, 6: 5, 12: 5},
}


def atlantic_district(town: str, voting_district: str | None) -> int:
    if town in ATLANTIC_SPLIT:
        return ATLANTIC_SPLIT[town].get(int(voting_district), 3)
    (district,) = (d for d, towns in ATLANTIC_TOWNS.items() if town in towns)
    return district


@dataclass(frozen=True)
class Layer:
    """An ArcGIS layer, or a zipped shapefile; each area is the union of the features `areas` assigns to it."""
    name: str
    url: str
    fields: tuple[str, ...]
    areas: Callable[[dict], tuple[str, ...]]  # a feature's attributes → the ids of the areas it's part of
    where: str = "1=1"
    overlap: tuple[float, float] | None = None  # its districts' (inset, min area) for `overlaps`; None: the State's
    bbox: tuple[float, float, float, float] | None = None  # (west, south, east, north): only the features meeting it


# The Census Bureau's lines and the State's county and town lines are up to a few hundred metres apart in open water
# (Great Bay, the Delaware). After a 200 m inset, the biggest false overlap left is Atlantic County in the 1992 map's
# District 3 (0.27 km², in Great Bay); the smallest real one kept, Bayonne's Ward 3 in the 2002 map's District 10
# (0.37 km²; TIGERweb puts the spot in Bayonne and District 10). Smaller real ones are missed: Kearny's Ward 4 in the 2012
# map's District 9 (0.20 km²) and Jersey City's Ward D in the 2002 map's District 13 (0.05 km²).
CENSUS_OVERLAP = (200, 300_000)


# The Bronx, Brooklyn, Manhattan, Queens and Staten Island; Dutchess, Nassau, Orange, Putnam, Rockland, Suffolk, Westchester.
MCTD_COUNTIES = ("36005", "36047", "36061", "36081", "36085", "36027", "36059", "36071", "36079", "36087", "36103", "36119")


def _hudson_ward(p: dict, munis: dict[str, str]) -> str:
    return f"{munis[p['Muni']]}-ward-{str(p['Ward']).lower()}"


def layers(areas: dict[str, Area]) -> tuple[Layer, ...]:
    hudson = {a.name: a.id for a in areas.values() if a.kind == "muni" and a.parent_id == "34017"}
    eds = f"{NJ}/Election_Districts_for_New_Jersey/FeatureServer/0"
    return (
        Layer(
            "nj-congressional-districts", f"{NJ}/Congressional_Districts_of_NJ_Hosted_3424/FeatureServer/1", ("DISTRICT",),
            lambda p: (f"34-cd-{int(p['DISTRICT'])}",),
        ),
        Layer(
            "nj-legislative-districts", f"{NJ}/Legislative_Districts_of_NJ_Hosted_3424/FeatureServer/0", ("DISTRICT",),
            lambda p: (f"34-ld-{int(p['DISTRICT'])}",),
        ),
        Layer(
            "nj-munis", f"{NJ}/NJ_Municipal_Boundaries_3424/FeatureServer/0", ("CENSUS2020",),
            lambda p: (p["CENSUS2020"], p["CENSUS2020"][:5]),
        ),
        Layer(
            "hudson-voting-districts", f"{HUDSON}/HC_Wards_and_Committee_Person_Districts/FeatureServer/17", ("Muni", "Ward"),
            lambda p: (_hudson_ward(p, hudson),),
        ),
        Layer(
            "hudson-commissioner-districts", f"{HUDSON}/Hudson_County_Commissioner_Districts/FeatureServer/4", ("NAME",),
            lambda p: (f"34017-commissioner-district-{p['NAME']}",),
        ),
        Layer(
            "essex-voting-districts", eds, ("COCOM_DIST",),
            lambda p: (f"34013-commissioner-district-{int(p['COCOM_DIST'])}",), where="COUNTY='Essex'",
        ),
        Layer(
            "atlantic-voting-districts", eds, ("MUN_NAME", "ELECD_CODE"),
            lambda p: (f"34001-commissioner-district-{atlantic_district(p['MUN_NAME'], p['ELECD_CODE'])}",),
            where="COUNTY='Atlantic'",
        ),
        # The MTA's district (Public Authorities Law § 1262): New York City and the seven counties around it.
        Layer(
            "mctd", f"{TIGERWEB}/tigerWMS_Current/MapServer/82", ("GEOID",), lambda p: ("36-mctd",),
            where=f"GEOID IN ({','.join(repr(c) for c in MCTD_COUNTIES)})",
        ),
        # Earlier maps (`data/34/history/`), from the Census Bureau. The 1992 map's file has two unnumbered slivers.
        Layer(
            "nj-congressional-districts-1992", f"{PREVGENZ}/cd/cd106shp/cd34_106_shp.zip", ("CD",),
            lambda p: (f"34-cd-{int(p['CD'])}@1992",) if p["CD"].strip() else (), overlap=CENSUS_OVERLAP,
        ),
        Layer(
            "nj-congressional-districts-2002", f"{TIGERWEB}/tigerWMS_Census2010/MapServer/62", ("BASENAME",),
            lambda p: (f"34-cd-{int(p['BASENAME'])}@2002",), where="STATE='34'", overlap=CENSUS_OVERLAP,
        ),
        Layer(
            "nj-congressional-districts-2012", f"{TIGERWEB}/tigerWMS_ACS2019/MapServer/52", ("BASENAME",),
            lambda p: (f"34-cd-{int(p['BASENAME'])}@2012",), where="STATE='34'", overlap=CENSUS_OVERLAP,
        ),
        # The Legislature's: the Census's upper-house districts as of 2000, 2010 and 2018 (the 1991, 2001 and 2011 maps).
        # The 2010 layer has an undefined one, offshore.
        Layer(
            "nj-legislative-districts-1991", f"{PREVGENZ}/su/su00shp/su34_d00_shp.zip", ("SLDU",),
            lambda p: (f"34-ld-{int(p['SLDU'])}@1991",), overlap=CENSUS_OVERLAP,
        ),
        Layer(
            "nj-legislative-districts-2001", f"{TIGERWEB}/tigerWMS_Census2010/MapServer/68", ("BASENAME",),
            lambda p: (f"34-ld-{int(p['BASENAME'])}@2001",) if p["BASENAME"].isdigit() else (), where="STATE='34'",
            overlap=CENSUS_OVERLAP,
        ),
        Layer(
            "nj-legislative-districts-2011", f"{TIGERWEB}/tigerWMS_ACS2019/MapServer/54", ("BASENAME",),
            lambda p: (f"34-ld-{int(p['BASENAME'])}@2011",), where="STATE='34'", overlap=CENSUS_OVERLAP,
        ),
    )


# ── Download ─────────────────────────────────────────────────────────────────

PAGE = 200


def _get(url: str, **params) -> dict:
    req = Request(f"{url}?{urlencode({**params})}", headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=180) as r:
        res = json.load(r)
    if "error" in res:
        raise RuntimeError(f"{url}: {res['error']}")
    return res


def _shapefile(url: str, fields: tuple[str, ...]) -> tuple[list[dict], str]:
    """A zipped shapefile's features, and the date its files were written. Its coordinates must be degrees (NAD83,
    which is WGS84 to within a metre or so here): it has no projection to convert from."""
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=180) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    (shp,) = (n for n in z.namelist() if n.endswith(".shp"))
    base = shp.removesuffix(".shp")
    reader = shapefile.Reader(**{ext: io.BytesIO(z.read(f"{base}.{ext}")) for ext in ("shp", "shx", "dbf")})
    west, south, east, north = reader.bbox
    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
        raise ValueError(f"{url}: bounding box {reader.bbox} isn't in degrees")
    features = [
        {"type": "Feature", "properties": {k: sr.record.as_dict()[k] for k in fields}, "geometry": sr.shape.__geo_interface__}
        for sr in reader.iterShapeRecords()
    ]
    written = date(*z.getinfo(shp).date_time[:3]).isoformat()
    return features, written


def download(layer: Layer, cache: Path, force: bool) -> dict:
    """The layer's features (WGS84) and last edit date, from `cache` if it's there."""
    path = cache / f"{layer.name}.json"
    if path.exists() and not force:
        return json.loads(path.read_text())
    if layer.url.endswith(".zip"):
        features, edited = _shapefile(layer.url, layer.fields)
    else:
        # The Census's TIGERweb layers say nothing of when they changed: they're of a fixed vintage.
        edited_ms = _get(layer.url, f="json").get("editingInfo", {}).get("dataLastEditDate")
        edited = edited_ms and datetime.fromtimestamp(edited_ms / 1000, timezone.utc).date().isoformat()
        features = []
        within = layer.bbox and {
            "geometry": ",".join(map(str, layer.bbox)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
        }
        while True:
            page = _get(
                f"{layer.url}/query", where=layer.where, outFields=",".join(layer.fields), outSR=4326, f="geojson",
                geometryPrecision=7, resultOffset=len(features), resultRecordCount=PAGE, **(within or {}),
            )["features"]
            features += page
            if len(page) < PAGE:
                break
    res = {"edited": edited, "features": features}
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res))
    return res


# ── Geometry ─────────────────────────────────────────────────────────────────
#
# Everything but the output is in metres, on a local flat projection: all of NJ is within 1.5° of this latitude, where
# distances come out within about 2%, plenty for tolerances and shares.

LAT = 40.2
M_PER_DEG = 111_320
SCALE = (M_PER_DEG * cos(radians(LAT)), M_PER_DEG)

GAP = 1.0            # m: neighbouring features that should touch are up to twice this far apart
MIN_HOLE = 500       # m²: smaller holes are gaps between features
MIN_PART = 100       # m²: smaller pieces are overlaps between features
TOLERANCE = 0.5      # m: how far simplifying may move a line
# A district overlaps a town where they share a patch 30 m wide and at least this big; less is two sources drawing the
# same line differently. (In Hudson, those come to 6,000 m² at most, and the smallest real overlap to 56,000 m².)
OVERLAP_INSET = 15    # m
MIN_OVERLAP = 20_000  # m², after the inset


def to_m(g: BaseGeometry) -> BaseGeometry:
    return transform(g, lambda xy: xy * SCALE)


def to_deg(g: BaseGeometry) -> BaseGeometry:
    return transform(g, lambda xy: xy / SCALE)


def polygons(g: BaseGeometry) -> list[Polygon]:
    if isinstance(g, Polygon):
        return [g] if not g.is_empty else []
    return [p for part in getattr(g, "geoms", ()) for p in polygons(part)]


def merge(parts: Iterable[BaseGeometry]) -> MultiPolygon:
    """The union of an area's features (m), without the slivers between them, lightly simplified."""
    g = unary_union([make_valid(p) for p in parts])
    g = g.buffer(GAP, join_style="mitre").buffer(-GAP, join_style="mitre").simplify(TOLERANCE)
    parts = [
        Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area >= MIN_HOLE])
        for p in polygons(make_valid(g)) if p.area >= MIN_PART
    ]
    return MultiPolygon(sorted(parts, key=lambda p: p.bounds))


DISTRICTS = ("commissioner_district", "congressional_district", "legislative_district", "port_district", "transportation_district")


def _ancestors(areas: dict[str, Area], id: str) -> list[str]:
    out = []
    while (parent := areas[id].parent_id) is not None:
        out.append(parent)
        id = parent
    return out


def overlaps(
    areas: dict[str, Area],
    shapes: dict[str, BaseGeometry],
    tolerances: dict[str, tuple[float, float]] | None = None,
) -> list[tuple[str, str, float]]:
    """Places (counties, towns, wards) × the districts they're at least partly in: (place, district, share of the place's
    area, open water included). Only districts of a jurisdiction the place is in: a town and its own county's or state's,
    or one of no state's (the Port District). `tolerances`: districts' own (inset, min area), in place of `OVERLAP_INSET`
    and `MIN_OVERLAP`."""
    tolerances = tolerances or {}
    out = []
    for id, g in shapes.items():
        if areas[id].kind in DISTRICTS:
            continue
        up = _ancestors(areas, id)
        for d in shapes:
            parent = areas[d].parent_id
            if areas[d].kind not in DISTRICTS or (parent is not None and parent not in up) or not g.intersects(shapes[d]):
                continue
            both = g.intersection(shapes[d])
            inset, min_area = tolerances.get(d, (OVERLAP_INSET, MIN_OVERLAP))
            if both.buffer(-inset).area >= min_area:
                out.append((id, d, round(both.area / g.area, 4)))
    return out


# ── The Port District ────────────────────────────────────────────────────────
#
# No map of it is published; the compact of 1921 draws it (art. II, N.J.S.A. 32:1-3), and "the district is determined by
# drawing lines through the points of known latitude and longitude": A to J, then K, which it gives only by course and
# distance from J; then L, where the meridian of 73°39′30″ W meets the New York–Connecticut line, along that line to M,
# where the parallel of 41°04′ N meets it, and along the parallel back to A. Its coordinates are on the datum of their day;
# NADCON 5 moves them to today's (NAD83) by 1.45–1.54″ east and 0.35–0.39″ north (about 35 m and 11 m), and one shift is
# within a metre and a half of each.

PORT_DISTRICT = "nynj-port-district"
NAD83_SHIFT = (1.49 / 3600, 0.37 / 3600)


def _dm(d: int, m: int, s: int = 0) -> float:
    return d + m / 60 + s / 3600


PORT_POINTS = tuple((-_dm(*lon), _dm(*lat)) for lon, lat in (
    ((73, 56), (41, 4)),   # A, west of the Hudson above Piermont
    ((73, 56), (41, 3)),   # B
    ((74, 2), (41, 0)),    # C, north of Westwood
    ((74, 12), (40, 57)),  # D, northwest of Paterson
    ((74, 22), (40, 50)),  # E, west of Caldwell
    ((74, 22), (40, 42)),  # F, southwest of Summit
    ((74, 28), (40, 37)),  # G, west of Plainfield
    ((74, 28), (40, 26)),  # H, southwest of New Brunswick
    ((74, 16), (40, 24)),  # I, southwest of Matawan
    ((73, 47), (40, 24)),  # J, in the ocean
))
J_TO_K = (_dm(11, 58), 21.16)  # N 11°58′ E, 21.16 miles: K is "about five miles east of" Jamaica station, in Nassau
L_MERIDIAN = -_dm(73, 39, 30)
M_PARALLEL = _dm(41, 4)
NY_CT = Layer(
    "ny-ct-line", f"{TIGERWEB}/tigerWMS_Current/MapServer/82", ("GEOID",), lambda p: (p["GEOID"],),
    where="GEOID IN ('36119','09190')",  # Westchester County, and the Western Connecticut Planning Region (Greenwich)
)

GRS80 = (6_378_137.0, 0.006_694_380_022_90)  # semi-major axis (m), eccentricity squared
MILE = 1609.344


def course(start: tuple[float, float], bearing: float, miles: float) -> tuple[float, float]:
    """Where `miles` on a course of `bearing` degrees east of north from `start` (lon, lat) ends: on the ellipsoid's
    curvature at the middle latitude, within metres over the compact's 21 miles."""
    a, e2 = GRS80
    d, theta = miles * MILE, radians(bearing)
    lon, lat = start
    mid = lat
    for _ in range(3):
        s2 = sin(radians(mid)) ** 2
        north = a * (1 - e2) / (1 - e2 * s2) ** 1.5  # metres per radian of latitude
        east = a / sqrt(1 - e2 * s2) * cos(radians(mid))  # and of longitude
        end = (lon + degrees(d * sin(theta) / east), lat + degrees(d * cos(theta) / north))
        mid = (lat + end[1]) / 2
    return end


def port_district(cache: Path, force: bool = False) -> BaseGeometry:
    """The compact's district (degrees), open water included."""
    dx, dy = NAD83_SHIFT
    points = [(x + dx, y + dy) for x, y in PORT_POINTS]
    k = course(points[-1], *J_TO_K)
    counties = {f["properties"]["GEOID"]: make_valid(shape(f["geometry"])) for f in download(NY_CT, cache, force)["features"]}
    ny, ct = counties["36119"], counties["09190"]
    line = linemerge(ny.boundary.intersection(ct.boundary))
    if not isinstance(line, LineString):
        raise ValueError(f"the New York–Connecticut line isn't one line: {line.geom_type}")
    w, s, e, n = line.bounds
    (m,) = _points(line.intersection(LineString([(w, M_PARALLEL + dy), (e, M_PARALLEL + dy)])))
    # The meridian crosses the line several times as it follows the Byram River; L is the last before M, "about a mile
    # northeast of the village of Port Chester".
    crossings = _points(line.intersection(LineString([(L_MERIDIAN + dx, s), (L_MERIDIAN + dx, n)])))
    l = min((p for p in crossings if p.y < m.y), key=lambda p: abs(line.project(p) - line.project(m)))
    along = substring(line, line.project(l), line.project(m))
    district = make_valid(Polygon([*points, k, *along.coords, points[0]]))
    # K to L is a straight line in the compact, which mustn't take in any of Connecticut.
    return district.difference(ct)


def _points(g: BaseGeometry) -> list[Point]:
    return [g] if isinstance(g, Point) else [p for p in getattr(g, "geoms", ()) if isinstance(p, Point)]


# ── Build ────────────────────────────────────────────────────────────────────

def build(areas: dict[str, Area], cache: Path, out: Path, force: bool = False) -> tuple[dict, list[str]]:
    """Write `out/boundaries/*.json` and `out/boundaries.json`; return the index and the ids of areas with no boundary."""
    shapes: dict[str, MultiPolygon] = {}
    meta: dict[str, dict] = {}
    tolerances: dict[str, tuple[float, float]] = {}
    for layer in layers(areas):
        src = download(layer, cache, force)
        parts: dict[str, list[BaseGeometry]] = {}
        for f in src["features"]:
            for id in layer.areas(f["properties"]):
                if id in areas:
                    parts.setdefault(id, []).append(to_m(shape(f["geometry"])))
        for id, gs in parts.items():
            shapes[id] = merge(gs)
            meta[id] = {"source": layer.url, "edited": src["edited"]}
            if layer.overlap:
                tolerances[id] = layer.overlap
    if PORT_DISTRICT in areas:
        shapes[PORT_DISTRICT] = merge([to_m(port_district(cache, force))])
        meta[PORT_DISTRICT] = {"source": NY_CT.url, "edited": None}
    shapes = {id: shapes[id] for id in sorted(shapes)}

    dir = out / "boundaries"
    dir.mkdir(parents=True, exist_ok=True)
    index: dict = {"areas": {}, "overlaps": overlaps(areas, shapes, tolerances)}
    for id, g in shapes.items():
        deg = set_precision(to_deg(g), 1e-6)  # ~0.1 m
        coords = [[[[round(x, 6), round(y, 6)] for x, y in ring.coords] for ring in (p.exterior, *p.interiors)] for p in polygons(deg)]
        bbox = [round(v, 6) for v in deg.bounds]
        feature = {
            "type": "Feature", "id": id, "bbox": bbox, "properties": {"name": areas[id].name, **meta[id]},
            "geometry": {"type": "MultiPolygon", "coordinates": coords},
        }
        (dir / f"{id}.json").write_text(json.dumps(feature, separators=(",", ":")) + "\n")
        index["areas"][id] = {"bbox": bbox, **meta[id]}
    for stale in {p.stem for p in dir.glob("*.json")} - set(shapes):
        (dir / f"{stale}.json").unlink()
    (out / "boundaries.json").write_text(_index_json(index))
    return index, [a.id for a in areas.values() if a.id not in shapes and a.kind != "state" and not a.covers]


def _index_json(index: dict) -> str:
    """One area or overlap per line."""
    def lines(items: Iterable[str]) -> str:
        return ",\n".join(f"  {x}" for x in items)
    areas = lines(f"{json.dumps(id)}: {json.dumps(v)}" for id, v in index["areas"].items())
    pairs = lines(json.dumps(o) for o in index["overlaps"])
    return f'{{"areas": {{\n{areas}\n}},\n"overlaps": [\n{pairs}\n]}}\n'
