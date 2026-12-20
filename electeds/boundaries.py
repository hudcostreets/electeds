"""Full-resolution area boundaries: which area a point is in, and which districts each town or ward overlaps.

Built from the State's and Hudson County's GIS layers into `www/public/geo/`: one GeoJSON Feature per area
(`boundaries/<area id>.json`) and an index (`boundaries.json`) of their bounding boxes, sources and overlaps, which
`electeds build` loads into D1. The site's maps use `electeds shapes`' simplified, shore-clipped outlines instead.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from math import cos, radians
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from shapely import make_valid, set_precision, transform
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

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
    """An ArcGIS layer; each area is the union of the features `areas` assigns to it."""
    name: str
    url: str
    fields: tuple[str, ...]
    areas: Callable[[dict], tuple[str, ...]]  # a feature's attributes → the ids of the areas it's part of
    where: str = "1=1"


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
    )


# ── Download ─────────────────────────────────────────────────────────────────

PAGE = 200


def _get(url: str, **params) -> dict:
    req = Request(f"{url}?{urlencode({**params})}", headers={"User-Agent": "electeds (boundary build)"})
    with urlopen(req, timeout=180) as r:
        res = json.load(r)
    if "error" in res:
        raise RuntimeError(f"{url}: {res['error']}")
    return res


def download(layer: Layer, cache: Path, force: bool) -> dict:
    """The layer's features (WGS84) and last edit date, from `cache` if it's there."""
    path = cache / f"{layer.name}.json"
    if path.exists() and not force:
        return json.loads(path.read_text())
    edited_ms = _get(layer.url, f="json")["editingInfo"]["dataLastEditDate"]
    features: list[dict] = []
    while True:
        page = _get(
            f"{layer.url}/query", where=layer.where, outFields=",".join(layer.fields), outSR=4326, f="geojson",
            geometryPrecision=7, resultOffset=len(features), resultRecordCount=PAGE,
        )["features"]
        features += page
        if len(page) < PAGE:
            break
    res = {"edited": datetime.fromtimestamp(edited_ms / 1000, timezone.utc).date().isoformat(), "features": features}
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


DISTRICTS = ("commissioner_district", "congressional_district", "legislative_district")


def _ancestors(areas: dict[str, Area], id: str) -> list[str]:
    out = []
    while (parent := areas[id].parent_id) is not None:
        out.append(parent)
        id = parent
    return out


def overlaps(areas: dict[str, Area], shapes: dict[str, BaseGeometry]) -> list[tuple[str, str, float]]:
    """Places (counties, towns, wards) × the districts they're at least partly in: (place, district, share of the place's
    area, open water included). Only districts of a jurisdiction the place is in: a town and its own county's or state's."""
    out = []
    for id, g in shapes.items():
        if areas[id].kind in DISTRICTS:
            continue
        up = _ancestors(areas, id)
        for d in shapes:
            if areas[d].kind not in DISTRICTS or areas[d].parent_id not in up or not g.intersects(shapes[d]):
                continue
            both = g.intersection(shapes[d])
            if both.buffer(-OVERLAP_INSET).area >= MIN_OVERLAP:
                out.append((id, d, round(both.area / g.area, 4)))
    return out


# ── Build ────────────────────────────────────────────────────────────────────

def build(areas: dict[str, Area], cache: Path, out: Path, force: bool = False) -> tuple[dict, list[str]]:
    """Write `out/boundaries/*.json` and `out/boundaries.json`; return the index and the ids of areas with no boundary."""
    shapes: dict[str, MultiPolygon] = {}
    meta: dict[str, dict] = {}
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
    shapes = {id: shapes[id] for id in sorted(shapes)}

    dir = out / "boundaries"
    dir.mkdir(parents=True, exist_ok=True)
    index: dict = {"areas": {}, "overlaps": overlaps(areas, shapes)}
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
    return index, [a.id for a in areas.values() if a.id not in shapes and a.kind != "state"]


def _index_json(index: dict) -> str:
    """One area or overlap per line."""
    def lines(items: Iterable[str]) -> str:
        return ",\n".join(f"  {x}" for x in items)
    areas = lines(f"{json.dumps(id)}: {json.dumps(v)}" for id, v in index["areas"].items())
    pairs = lines(json.dumps(o) for o in index["overlaps"])
    return f'{{"areas": {{\n{areas}\n}},\n"overlaps": [\n{pairs}\n]}}\n'
