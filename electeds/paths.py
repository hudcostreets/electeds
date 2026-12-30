"""Area page paths: `nj`, `nj/hudson`, `nj/hudson/jersey-city/ward-e`.

Derived from names (a state's is its postal abbreviation, and two states' together are theirs: `ny-nj`), so they're
stored in D1 but not in the seeds.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from electeds.seeds import Area

STATES = {
    "01": "al", "02": "ak", "04": "az", "05": "ar", "06": "ca", "08": "co", "09": "ct", "10": "de", "11": "dc", "12": "fl",
    "13": "ga", "15": "hi", "16": "id", "17": "il", "18": "in", "19": "ia", "20": "ks", "21": "ky", "22": "la", "23": "me",
    "24": "md", "25": "ma", "26": "mi", "27": "mn", "28": "ms", "29": "mo", "30": "mt", "31": "ne", "32": "nv", "33": "nh",
    "34": "nj", "35": "nm", "36": "ny", "37": "nc", "38": "nd", "39": "oh", "40": "ok", "41": "or", "42": "pa", "44": "ri",
    "45": "sc", "46": "sd", "47": "tn", "48": "tx", "49": "ut", "50": "vt", "51": "va", "53": "wa", "54": "wv", "55": "wi",
    "56": "wy", "72": "pr",
}


def slug(name: str) -> str:
    """Id from a name: drop quoted nicknames and diacritics.

    `'William "Bill" O\\'Dea'` → `'william-odea'`; `'Fanny Cedeño'` → `'fanny-cedeno'`.
    """
    s = re.sub(r'"[^"]*"', " ", name)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"['’]", "", s.lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def last_name(name: str) -> str:
    """Its last word, leaving out a generational suffix: `'Thomas H. Kean, Jr.'` → `'Kean'`."""
    words = [w for w in name.replace(",", " ").split() if w.rstrip(".") not in ("Jr", "Sr", "II", "III", "IV")]
    return words[-1]


def area_path(areas: dict[str, Area], area_id: str) -> str:
    """`'3401736000-ward-e'` → `'nj/hudson/jersey-city/ward-e'`: drops a leading parent name and a county's "County"."""
    area = areas[area_id]
    if area.kind == "state":
        return STATES[area.id]
    if area.kind == "states":  # New York and New Jersey: `ny-nj`, its states' in the order it lists them
        return "-".join(STATES[c] for c in area.covers)
    name = area.name
    if area.kind == "county":
        name = name.removesuffix(" County")
    if area.parent_id is None:
        return slug(name)
    return f"{area_path(areas, area.parent_id)}/{slug(name.removeprefix(areas[area.parent_id].name + ' '))}"
