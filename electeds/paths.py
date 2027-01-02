"""Page paths: areas' (`nj`, `nj/hudson`, `nj/hudson/jersey-city/ward-e`) and people's (`declan-oscanlon`).

Derived from names (a state's is its postal abbreviation, and two states' together are theirs: `ny-nj`), so they're
stored in D1 but not in the seeds. A one-part path is an area's if one has it (`nj`, `port-district`), else a person's.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from electeds.seeds import Area, Person

SUFFIXES = ("Jr", "Sr", "II", "III", "IV")
# The site's top-level paths other than areas' and people's (`www/src/App.tsx`, `src/index.ts`, `wrangler.toml`).
RESERVED = frozenset({"_fonts", "api", "assets", "cards", "changes", "find", "geo", "og", "people", "photos"})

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
    words = [w for w in name.replace(",", " ").split() if w.rstrip(".") not in SUFFIXES]
    return words[-1]


def short_name(name: str) -> str:
    """What someone's usually called: a quoted nickname for the first name, and no initials or generational suffix.

    `"Declan J. O'Scanlon, Jr."` → `"Declan O'Scanlon"`; `'William "Bill" O\'Dea'` → `"Bill O'Dea"`;
    `'E. Junior Maldonado'` → `'Junior Maldonado'`. Other middle names stay (`'Bonnie Watson Coleman'`), and a name
    that would be left with one word is kept whole.
    """
    nick = re.search(r'"([^"]+)"', name)
    words = re.sub(r'"[^"]*"', " ", name).replace(",", " ").split()
    if nick:
        words = [nick.group(1), *words] if name.lstrip().startswith('"') else [nick.group(1), *words[1:]]
    short = [w for w in words if w.rstrip(".") not in SUFFIXES and not re.fullmatch(r"[A-Z]\.?", w)]
    return " ".join(short) if len(short) > 1 else name


def person_paths(people: Iterable[Person], taken: Iterable[str] = ()) -> dict[str, tuple[str, str, str, str]]:
    """Each person's page path, label, short name and its slug, by id.

    The short name is their `known_as`, else `short_name`'s. Someone whose short name's slug is theirs alone gets it as
    their path (`declan-oscanlon`) and the short name as their label. Where people share one (Donald M. Payne and
    Donald M. Payne Jr.), or it's another person's id, a `RESERVED` path or one in `taken` (top-level areas'), they keep
    their id as their path and their full name as their label; `/donald-payne` lists them.
    """
    taken = RESERVED | set(taken)
    people = list(people)
    shorts = {p.id: p.known_as or short_name(p.name) for p in people}
    keys = {id: slug(s) for id, s in shorts.items()}
    counts = Counter(keys.values())
    ids = {p.id for p in people}

    def own(p: Person) -> bool:
        k = keys[p.id]
        return counts[k] == 1 and (k == p.id or k not in ids) and k not in taken

    paths = {}
    for p in people:
        short, key = shorts[p.id], keys[p.id]
        paths[p.id] = (key, short, short, key) if own(p) else (p.id, p.name, short, key)
    return paths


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
