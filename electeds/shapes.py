"""Area outlines for the site's locator maps and preview cards: one TopoJSON, feature ids = area ids.

The polygons come from household-vehicles' built layers, which it makes from Census TIGER (water erased), NJOGIS ward
lines and Hudson County GIS; here they're cut down to the areas in the seeds.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from electeds.seeds import Area

# (file, layer, its feature id → our area id); '*' = the file's only layer.
LAYERS = (
    ("outlines_34.json", "state", lambda id: id),
    ("outlines_34.json", "county", lambda id: id),
    ("cousub_34_2024.json", "*", lambda id: id),
    ("wards_34.json", "*", lambda id: re.sub(r"-(\w+)$", lambda m: f"-ward-{m[1].lower()}", id)),
    ("cocom_34.json", "*", lambda id: id.replace("-", "-commissioner-district-")),
)
QUANTIZATION = 20_000


def _mapshaper(*args: str) -> None:
    subprocess.run(["mapshaper", *args], check=True, capture_output=True, text=True)


def build(areas: dict[str, Area], src: Path, out: Path) -> list[str]:
    """Write `out`; return the ids of areas with no polygon in `src`."""
    features: dict[str, dict] = {}
    with TemporaryDirectory() as tmp:
        for name, layer, area_id in LAYERS:
            geojson = Path(tmp) / "layer.json"
            _mapshaper(str(src / name), "-o", "format=geojson", f"target={layer}", "force", str(geojson))
            for f in json.loads(geojson.read_text())["features"]:
                id = area_id(str(f.get("id") or f["properties"]["GEOID"]))
                if id in areas:
                    features[id] = {"type": "Feature", "properties": {"id": id}, "geometry": f["geometry"]}
        merged = Path(tmp) / "areas.json"
        merged.write_text(json.dumps({"type": "FeatureCollection", "features": [features[id] for id in sorted(features)]}))
        out.parent.mkdir(parents=True, exist_ok=True)
        _mapshaper(str(merged), "-o", "format=topojson", "id-field=id", f"quantization={QUANTIZATION}", "force", str(out))
    return [id for id in areas if id not in features]
