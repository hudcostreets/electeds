"""People's Wikidata items: their English Wikipedia articles and Ballotpedia pages, and a search for the items of
people who have none yet."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://www.wikidata.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
USER_AGENT = "electeds (NJ elected officials database; https://github.com/hudcostreets/electeds)"
BATCH = 50  # `wbgetentities` takes at most 50 ids
PAUSE = 1.0  # seconds between requests
HUMAN = "Q5"
INSTANCE_OF, POSITION_HELD, BALLOTPEDIA_ID = "P31", "P39", "P2390"
START, END = "P580", "P582"
PLACE_QUALIFIERS = ("P642", "P768", "P1001", "P2389")  # of, electoral district, applies to jurisdiction, organization directed


BUSY = {"cirrussearch-too-busy-error", "maxlag"}  # wait and ask again
TRIES = 7  # waits of 30 s, doubling to 16 min


def _get(params: dict) -> dict:
    url = f"{API}?{urlencode({'format': 'json', 'maxlag': 5, **params})}"
    for attempt in range(TRIES):
        with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            out = json.load(r)
        if out.get("error", {}).get("code") not in BUSY:
            break
        time.sleep(30 * 2 ** attempt)
    if "error" in out:
        raise RuntimeError(f"Wikidata: {out['error']}")
    time.sleep(PAUSE)
    return out


def sparql(query: str) -> list[dict[str, str]]:
    """The query service's rows, each as {variable: value}; unbound variables are left out."""
    url = f"{SPARQL}?{urlencode({'query': query, 'format': 'json'})}"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json"}
    with urlopen(Request(url, headers=headers), timeout=300) as r:
        out = json.load(r)
    time.sleep(PAUSE)
    return [{k: v["value"] for k, v in b.items()} for b in out["results"]["bindings"]]


def entities(qids: Iterable[str], props: str = "labels|descriptions|claims|sitelinks") -> dict[str, dict]:
    """Items by QID, in batches. A merged item comes back under the id it was merged into, so key by what was asked."""
    qids = sorted(set(qids))
    out: dict[str, dict] = {}
    for i in range(0, len(qids), BATCH):
        batch = qids[i:i + BATCH]
        got = _get({"action": "wbgetentities", "ids": "|".join(batch), "props": props, "languages": "en|mul"})["entities"]
        for q in batch:
            e = got.get(q) or next((e for e in got.values() if e.get("redirects", {}).get("from") == q), None)
            if e is None or "missing" in e:
                raise RuntimeError(f"Wikidata has no item {q}")
            out[q] = e
    return out


def label(e: dict) -> str | None:
    """The English label, else the language-neutral (`mul`) one many people's items now have instead."""
    labels = e.get("labels", {})
    return (labels.get("en") or labels.get("mul") or {}).get("value")


def description(e: dict) -> str | None:
    return e.get("descriptions", {}).get("en", {}).get("value")


def _values(e: dict, prop: str) -> list:
    return [c["mainsnak"]["datavalue"]["value"] for c in e.get("claims", {}).get(prop, []) if "datavalue" in c["mainsnak"]]


@dataclass
class Links:
    wikipedia: str | None  # English Wikipedia article title
    ballotpedia: str | None  # page name, e.g. `Craig_Guy`


def links(e: dict) -> Links:
    ballotpedia = _values(e, BALLOTPEDIA_ID)
    return Links(e.get("sitelinks", {}).get("enwiki", {}).get("title"), ballotpedia[0] if ballotpedia else None)


@dataclass
class Position:
    position: str
    places: list[str]
    start: str | None
    end: str | None

    def __str__(self) -> str:
        where = f" ({', '.join(self.places)})" if self.places else ""
        return f"{self.position}{where} {self.start or ''}–{self.end or ''}"


@dataclass
class Candidate:
    qid: str
    label: str | None
    description: str | None
    positions: list[Position] = field(default_factory=list)


def _time(c: dict, prop: str) -> str | None:
    q = c.get("qualifiers", {}).get(prop)
    return q[0]["datavalue"]["value"]["time"][1:11] if q and "datavalue" in q[0] else None


def search(name: str) -> list[str]:
    """QIDs of items whose label or alias matches `name`."""
    got = _get({"action": "wbsearchentities", "search": name, "language": "en", "type": "item", "limit": 20})
    return [s["id"] for s in got["search"]]


def candidates(qids: Iterable[str]) -> list[Candidate]:
    """The humans among `qids`, with the positions they held, for a person to judge."""
    items = entities(qids)
    humans = {q: e for q, e in items.items() if any(v.get("id") == HUMAN for v in _values(e, INSTANCE_OF))}
    claims = [c for e in humans.values() for c in e.get("claims", {}).get(POSITION_HELD, []) if "datavalue" in c["mainsnak"]]
    refs = {c["mainsnak"]["datavalue"]["value"]["id"] for c in claims}
    refs |= {q["datavalue"]["value"]["id"] for c in claims for p in PLACE_QUALIFIERS for q in c.get("qualifiers", {}).get(p, []) if "datavalue" in q}
    names = {q: label(e) or q for q, e in entities(refs, "labels").items()} if refs else {}
    out = []
    for q, e in sorted(humans.items()):
        positions = [
            Position(
                names[c["mainsnak"]["datavalue"]["value"]["id"]],
                [names[x["datavalue"]["value"]["id"]] for p in PLACE_QUALIFIERS for x in c.get("qualifiers", {}).get(p, []) if "datavalue" in x],
                _time(c, START), _time(c, END),
            )
            for c in e.get("claims", {}).get(POSITION_HELD, []) if "datavalue" in c["mainsnak"]
        ]
        out.append(Candidate(q, label(e), description(e), positions))
    return out
