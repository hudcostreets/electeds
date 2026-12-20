"""Whether an update written by an agent (`.github/workflows/rosters.yml`) may be merged with nobody looking at it."""

from __future__ import annotations

from urllib.parse import urlparse

from electeds.changes import Change, diff
from electeds.rosters import Member, compare
from electeds.seeds import Seeds

OURS = "hccs.dev"  # the site and API: citing them would be citing the seeds
PERSON_FIELDS = {"name", "last_name", "bioguide_id", "ballotpedia", "wikidata"}


def _cites_us(url: str) -> bool:
    host = urlparse(url).hostname or ""
    return host == OURS or host.endswith(f".{OURS}")


def _problem(c: Change, people: set[str], seats: set[str]) -> str | None:
    if c.entity not in ("person", "term", "role"):
        return f"{c.entity}s don't change when members do"
    if c.person_id not in people:
        return "the rosters don't differ on them"
    if c.op == "removed" and c.entity != "role":
        return "past terms and people stay; a term that's over gets an `end`"
    if c.entity == "person":
        values = {k: v[1] if c.op == "changed" else v for k, v in c.fields.items()}
        extra = sorted(k for k, v in values.items() if v and k not in PERSON_FIELDS)
        return f"sets {', '.join(extra)}" if extra else None
    if c.entity == "term":
        if c.op == "added" and c.key.split("/")[0] not in seats:
            return "the rosters don't differ on that seat"
        if c.op == "changed" and "start_date" in c.fields:
            return "changes when a known term started"
        sources = c.fields.get("sources", [])
        bad = [u for u in (sources[1] if c.op == "changed" and sources else sources) if urlparse(u).scheme != "https" or _cites_us(u)]
        return f"can't cite {', '.join(bad)}" if bad else None
    return None


def vet(old: Seeds, new: Seeds, members: list[Member], at: str) -> list[str]:
    """Reasons not to merge an update from `old` to `new` unseen: it has to settle differences with the rosters, and do nothing else."""
    before, after = compare(old, members, at), compare(new, members, at)
    problems = [f"new difference: {d}" for d in after if d not in before]
    if not set(before) - set(after):
        problems.append("settles no difference")
    seats = {d.seat_id for d in before}
    people = {d.person_id for d in before} | (new.people.keys() - old.people.keys())
    for c in diff(old, new, ""):
        problem = _problem(c, people, seats)
        if problem:
            problems.append(f"{c.op} {c.entity} {c.key}: {problem}")
    return problems
