"""Published rosters of New Jersey's legislators and members of Congress, and how the seeds differ from them."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.request import Request, urlopen

from electeds.paths import slug
from electeds.seeds import Seeds

NJLEG = "https://www.njleg.state.nj.us"
ROSTER = f"{NJLEG}/legislative-roster"
LEADERSHIP = f"{NJLEG}/leadership"
CONGRESS = "https://unitedstates.github.io/congress-legislators/legislators-current.json"  # CC0
USER_AGENT = "electeds (NJ elected officials database; https://github.com/hudcostreets/electeds)"

CHAMBERS = {"Senate": "34-state-senate", "Assembly": "34-state-assembly", "General Assembly": "34-state-assembly"}
OFFICES = ("34-state-senate", "34-state-assembly", "34-us-senate", "34-us-house")
CREDENTIALS = re.compile(r",? (Esq\.|M\.D\.|Ph\.D\.)")


@dataclass(frozen=True)
class Member:
    seat_id: str
    name: str
    party: str
    titles: tuple[str, ...] = ()  # leadership, as the roster words them
    bioguide_id: str | None = None

    @property
    def person_id(self) -> str:
        return slug(self.name)


@dataclass(frozen=True)
class Difference:
    seat_id: str
    person_id: str
    text: str

    def __str__(self) -> str:
        return f"{self.seat_id}: {self.text}"


def fetch_page(url: str) -> str:
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as r:
        return r.read().decode()


def _page_props(html: str) -> dict:
    """The data a Next.js page was rendered from."""
    return json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)[1])["props"]["pageProps"]


def full_name(*parts: str | None) -> str:
    return CREDENTIALS.sub("", " ".join(" ".join(p for p in parts if p).split()))


def parse_legislature(roster: str, leadership: str) -> list[Member]:
    """From the Legislature's roster and leadership pages (HTML)."""
    titles: dict[tuple[str, int, str], list[str]] = {}
    senate, assembly, _staff = _page_props(leadership)["leadershipData"]
    for m in (*senate, *assembly):
        key = CHAMBERS[m["Description"]], m["Roster_District"], slug(full_name(m["Full_Name"]))
        titles.setdefault(key, []).append(m["Legislative_Position"])
    members = []
    for m in _page_props(roster)["legrosterData"][0]:
        office, district = CHAMBERS[m["Roster_House"]], m["Roster_District"]
        name = full_name(m["First_Name"], m["Middle_Name"], m["Last_Name"], m["Suffix"])
        members.append(Member(f"{office}-district-{district}", name, m["Party"], tuple(titles.pop((office, district, slug(name)), ()))))
    if titles:
        raise ValueError(f"leaders not on the roster: {sorted(titles)}")
    return members


def parse_congress(legislators: str) -> list[Member]:
    """New Jersey's members, from congress-legislators' current legislators (JSON)."""
    members = []
    for m in json.loads(legislators):
        term = m["terms"][-1]
        if term["state"] != "NJ":
            continue
        seat_id = "34-us-senate" if term["type"] == "sen" else f"34-us-house-district-{term['district']}"
        members.append(Member(seat_id, m["name"]["official_full"], term["party"][0], bioguide_id=m["id"]["bioguide"]))
    return members


def fetch() -> list[Member]:
    return parse_legislature(fetch_page(ROSTER), fetch_page(LEADERSHIP)) + parse_congress(fetch_page(CONGRESS))


def compare(seeds: Seeds, members: list[Member], at: str) -> list[Difference]:
    """Differences between the seeds' legislators on `at` and the published `members`."""
    by_bioguide = {p.bioguide_id: p.id for p in seeds.people.values() if p.bioguide_id}
    theirs = {(m.seat_id, by_bioguide.get(m.bioguide_id, m.person_id)): m for m in members}
    ours = {(t.seat_id, t.person_id): t for t in seeds.terms if seeds.seats[t.seat_id].office_id in OFFICES and t.active(at)}
    titles: dict[tuple[str, str], set[str]] = {}
    for r in seeds.roles:
        if r.title and (r.start or r.observed or "") <= at and (r.end is None or at < r.end):
            titles.setdefault((r.office_id, r.person_id), set()).add(r.title)

    out: list[Difference] = []
    for key in sorted(ours.keys() | theirs.keys()):
        seat_id, person_id = key
        differ = lambda text: out.append(Difference(seat_id, person_id, text))
        o, t = ours.get(key), theirs.get(key)
        if t is None:
            differ(f"{seeds.people[person_id].name} is in the seeds, not on the roster")
        elif o is None:
            differ(f"{t.name} ({t.party}) is on the roster, not in the seeds")
        else:
            if o.party != t.party:
                differ(f"{t.name}'s party is {o.party} in the seeds, {t.party} on the roster")
            if t.bioguide_id is None:  # congress-legislators lists no leadership titles
                had = titles.get((seeds.seats[seat_id].office_id, person_id), set())
                for title in sorted(had ^ set(t.titles)):
                    where = "in the seeds, not on the roster" if title in had else "on the roster, not in the seeds"
                    differ(f"{t.name} as {title} is {where}")
    return out
