"""Area outlines for the site's locator maps and preview cards: one TopoJSON, feature ids = area ids.

The polygons come from household-vehicles' built layers, which it makes from Census TIGER (water erased), NJOGIS ward
lines and Hudson County GIS; here they're cut down to the areas in the seeds. An area it doesn't have gets its
full-resolution boundary (`electeds boundaries`), simplified and cut to its parent's shoreline.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from shapely import coverage_simplify
from shapely.geometry import MultiPolygon, mapping, shape

from electeds.boundaries import polygons, to_deg, to_m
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


def _topojson(features: list[dict], tmp: Path, out: Path) -> None:
    merged = tmp / "areas.json"
    merged.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    out.parent.mkdir(parents=True, exist_ok=True)
    _mapshaper(str(merged), "-o", "format=topojson", "id-field=id", f"quantization={QUANTIZATION}", "force", str(out))


def past_path(out: Path) -> Path:
    """Where earlier maps' districts' outlines go, beside today's: in one file, their lines would split today's arcs into
    many pieces, and every page would load them."""
    return out.with_name(f"{out.stem}-past{out.suffix}")


def build(areas: dict[str, Area], src: Path, boundaries: Path, out: Path) -> list[str]:
    """Write `out` (areas in use today) and `past_path(out)` (earlier maps' districts); return the ids of areas with no
    polygon in `src` or `boundaries`."""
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
        _topojson([features[id] for id in sorted(features) if areas[id].end is None], Path(tmp), out)
        _topojson([features[id] for id in sorted(features) if areas[id].end is not None], Path(tmp), past_path(out))
    return [id for id in areas if id not in features]
