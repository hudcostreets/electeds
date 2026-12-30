"""Area outlines for the site's locator maps and preview cards: one TopoJSON, feature ids = area ids.

The polygons come from household-vehicles' built layers, which it makes from Census TIGER (water erased), NJOGIS ward
lines and Hudson County GIS; here they're cut down to the areas in the seeds. An area it doesn't have gets its
full-resolution boundary (`electeds boundaries`), simplified and cut to its parent's shoreline; one of no state (the Port
District), to New Jersey's and New York's.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely import coverage_simplify, make_valid
from shapely.geometry import MultiPolygon, mapping, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from electeds.boundaries import Layer, download, polygons, to_deg, to_m
from electeds.history import TIGERWEB
from electeds.seeds import Area

# (file, layer, its feature id → our area id, metres to simplify it to); '*' = the file's only layer.
LAYERS = (
    ("outlines_34.json", "state", lambda id: id, None),
    ("outlines_34.json", "county", lambda id: id, None),
    # Their own copies of the state's edges, much finer than the maps show.
    ("cd_34_2024.json", "*", lambda id: f"34-cd-{int(id[2:])}", 100),
    ("sldu_34_2024.json", "*", lambda id: f"34-ld-{int(id[2:])}", 100),
    ("cousub_34_2024.json", "*", lambda id: id, None),
    ("wards_34.json", "*", lambda id: re.sub(r"-(\w+)$", lambda m: f"-ward-{m[1].lower()}", id), None),
    ("cocom_34.json", "*", lambda id: id.replace("-", "-commissioner-district-"), None),
)
QUANTIZATION = 20_000
TOLERANCE = 60       # m, for outlines made from full-resolution boundaries; about what household-vehicles' have
OLD_TOLERANCE = 200  # m, for earlier maps' districts: every page loads the outlines, and only past dates draw these
NY_TOLERANCE = 200   # m, for New York's areas (the MTA's district), which only their own pages draw,
NY_MIN_PART = 500_000  # m², without their smaller islands (Governors and Roosevelt Islands stay)
MIN_PART = 20_000    # m²: smaller pieces are the two shorelines disagreeing


def _mapshaper(*args: str) -> None:
    subprocess.run(["mapshaper", *args], check=True, capture_output=True, text=True)


def _feature(id: str, geometry: dict) -> dict:
    return {"type": "Feature", "properties": {"id": id}, "geometry": geometry}


def _from_boundaries(ids: list[str], parent: dict, boundaries: Path, tolerance: float, coast: float = 0) -> dict[str, dict]:
    """Outlines for siblings (simplified together, so they still meet), within their parent's outline (simplified by
    `coast` metres, if given)."""
    full = [to_m(shape(json.loads((boundaries / f"{id}.json").read_text())["geometry"])) for id in ids]
    land = to_m(shape(parent["geometry"])).simplify(coast).buffer(0)
    return {
        id: mapping(to_deg(MultiPolygon([p for p in polygons(g.buffer(0).intersection(land)) if p.area >= MIN_PART])))
        for id, g in zip(ids, coverage_simplify(full, tolerance))
    }


def _new_york(id: str, bbox: tuple[float, float, float, float], cache: Path) -> BaseGeometry:
    """New York's land in `bbox` (m). household-vehicles' layers have no water-erased outlines of it, so these are its
    counties from TIGERweb, less the bays, rivers and ocean of its areal hydrography (not its lakes and reservoirs).
    Downloaded for each area `id`'s box, and cached under its id."""
    def union(layer: Layer) -> BaseGeometry:
        return unary_union([to_m(make_valid(shape(f["geometry"]))) for f in download(layer, cache, False)["features"]])
    counties = Layer(f"ny-counties-{id}", f"{TIGERWEB}/tigerWMS_Current/MapServer/82", ("GEOID",), lambda p: (), where="STATE='36'", bbox=bbox)
    water = Layer(
        f"ny-water-{id}", f"{TIGERWEB}/Hydro/MapServer/1", ("MTFCC",), lambda p: (),
        where="MTFCC IN ('H2051','H2053','H3010') AND AREAWATER > 100000", bbox=bbox,
    )
    return union(counties).difference(union(water))


def _on_land(id: str, nj: dict, boundaries: Path, cache: Path, tolerance: float = TOLERANCE, min_part: float = MIN_PART) -> dict:
    """An area outside New Jersey's outline (the Port District, the MTA's district): its boundary on New Jersey's land
    and New York's, simplified."""
    feature = json.loads((boundaries / f"{id}.json").read_text())
    land = to_m(shape(nj["geometry"])).buffer(0).union(_new_york(id, tuple(feature["bbox"]), cache))
    g = to_m(shape(feature["geometry"])).intersection(land).simplify(tolerance)
    return mapping(to_deg(MultiPolygon([p for p in polygons(make_valid(g)) if p.area >= min_part])))


def _topojson(features: list[dict], tmp: Path, out: Path) -> None:
    merged = tmp / "areas.json"
    merged.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    out.parent.mkdir(parents=True, exist_ok=True)
    _mapshaper(str(merged), "-o", "format=topojson", "id-field=id", f"quantization={QUANTIZATION}", "force", str(out))


def past_path(out: Path) -> Path:
    """Where earlier maps' districts' outlines go, beside today's: in one file, their lines would split today's arcs into
    many pieces, and every page would load them."""
    return out.with_name(f"{out.stem}-past{out.suffix}")


def build(areas: dict[str, Area], src: Path, boundaries: Path, out: Path, cache: Path) -> list[str]:
    """Write `out` (areas in use today) and `past_path(out)` (earlier maps' districts); return the ids of areas with no
    polygon in `src` or `boundaries`. `cache`: where `electeds boundaries` keeps the layers it downloads."""
    features: dict[str, dict] = {}
    with TemporaryDirectory() as tmp:
        for name, layer, area_id, interval in LAYERS:
            geojson = Path(tmp) / "layer.json"
            simplify = ("-simplify", f"interval={interval}", "keep-shapes", f"target={layer}") if interval else ()
            _mapshaper(str(src / name), *simplify, "-o", "format=geojson", f"target={layer}", "force", str(geojson))
            for f in json.loads(geojson.read_text())["features"]:
                id = area_id(str(f.get("id") or f["properties"]["GEOID"]))
                if id in areas:
                    features[id] = _feature(id, f["geometry"])
        siblings: dict[tuple[str, str | None], list[str]] = {}  # (parent, map): an earlier map's districts overlap today's
        for a in areas.values():
            if a.id not in features and a.parent_id in features and (boundaries / f"{a.id}.json").exists():
                siblings.setdefault((a.parent_id, a.start), []).append(a.id)
        for (parent_id, _), ids in siblings.items():
            old = areas[ids[0]].end is not None
            tolerance = OLD_TOLERANCE if old else TOLERANCE
            for id, geometry in _from_boundaries(ids, features[parent_id], boundaries, tolerance, OLD_TOLERANCE if old else 0).items():
                features[id] = _feature(id, geometry)
        for a in areas.values():
            if a.kind != "state" and a.parent_id not in features and (boundaries / f"{a.id}.json").exists():
                far = (NY_TOLERANCE, NY_MIN_PART) if a.parent_id == "36" else (TOLERANCE, MIN_PART)
                features[a.id] = _feature(a.id, _on_land(a.id, features["34"], boundaries, cache, *far))
        _topojson([features[id] for id in sorted(features) if areas[id].end is None], Path(tmp), out)
        _topojson([features[id] for id in sorted(features) if areas[id].end is not None], Path(tmp), past_path(out))
    return [id for id in areas if id not in features]
