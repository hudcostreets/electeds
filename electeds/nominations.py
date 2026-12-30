"""The New Jersey Senate's nominations, from the JSON behind its nominations page (sessions since 2000).

`/api/senateNominations/<session>` returns two lists: the nominees (name, residence, position, term) and their
actions (received, interviewed, reported from committee, confirmed, withdrawn), which join on the whole name and
`Nominee_Sequence`. Without the middle name, two nominations of one person to different bodies would merge.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

from electeds.leg import USER_AGENT

URL = "https://www.njleg.state.nj.us/api/senateNominations/{session}"
FIRST_SESSION = 2000


@dataclass(frozen=True)
class Action:
    date: str  # YYYY-MM-DD
    action: str  # as the Senate words it: "Received and Referred to SJU", "Advise and Consent", "Withdrawn", …


@dataclass
class Nomination:
    session: int
    name: str
    resides: str | None
    position: str  # "to be a member of the New Jersey Transit Corporation"
    term: str  # "to replace Barbara Armand, resigned, for the term prescribed by law."
    actions: list[Action] = field(default_factory=list)

    def first(self, *prefixes: str) -> str | None:
        """The earliest date of an action starting with any of `prefixes`."""
        return min((a.date for a in self.actions if a.action.startswith(prefixes)), default=None)

    @property
    def received(self) -> str | None:
        return self.first("Received", "Notice of Intention")

    @property
    def confirmed(self) -> str | None:
        return self.first("Advise and Consent")

    @property
    def withdrawn(self) -> str | None:
        return self.first("Withdrawn")


def _date(s: str) -> str:
    return datetime.strptime(s, "%m/%d/%Y").date().isoformat()


def _blank(s: str | None) -> str | None:
    return s.strip() or None if s else None


def _key(r: dict) -> tuple:
    return tuple(_blank(r.get(k)) for k in ("FirstName", "MiddleName", "LastName")) + (r.get("Nominee_Sequence"),)


def parse(session: int, raw: list) -> list[Nomination]:
    """A session's nominations, each with its actions in date order."""
    nominees, actions = raw[0], raw[1]
    by_key: dict[tuple, Nomination] = {}
    for r in nominees:
        name = " ".join(p for p in (_blank(r.get(k)) for k in ("FirstName", "MiddleName", "LastName")) if p)
        if suffix := _blank(r.get("Suffix")):
            name += f", {suffix}"
        by_key[_key(r)] = Nomination(session, name, _blank(r.get("Resides_At")), r["Position"].strip(), (r.get("Term") or "").strip())
    for a in actions:
        n = by_key.get(_key(a))
        if n is None:
            raise ValueError(f"{session}: an action for no nominee: {a}")
        n.actions.append(Action(_date(a["agendaDate"]), a["NominationAction"].strip()))
    for n in by_key.values():
        n.actions.sort(key=lambda a: a.date)
    return list(by_key.values())


def fetch(session: int, cache: Path, force: bool = False) -> list:
    """A session's raw JSON, from `cache` unless `force` (or not cached yet)."""
    path = cache / f"{session}.json"
    if force or not path.exists():
        with urlopen(Request(URL.format(session=session), headers={"User-Agent": USER_AGENT}), timeout=120) as r:
            body = r.read()
        raw = json.loads(body)
        if isinstance(raw[-1], dict) and "message" in raw[-1]:
            raise ValueError(f"{session}: {raw[-1]['message']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}.part")  # then renamed, so a concurrent reader never sees half a file
        part.write_bytes(body)
        part.replace(path)
    return json.loads(path.read_text())


def matching(nominations: list[Nomination], position: str | None, name: str | None) -> list[Nomination]:
    """Nominations whose position, and name, match the (case-insensitive) regexes given."""
    return [
        n for n in nominations
        if (position is None or re.search(position, n.position, re.I)) and (name is None or re.search(name, n.name, re.I))
    ]
