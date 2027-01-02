"""`electeds` CLI: check the seed files, render them (and their git history) as D1 seed SQL, show the changelog."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import date
from functools import partial
from pathlib import Path

from click import Choice, Path as ClickPath, argument, group, option
import yaml

from electeds import people, photos, socials, wikidata
from electeds.boundaries import build as build_boundaries
from electeds import contacts, leg, leg_history, nominations
from electeds.changes import Change, Commit, HistoryError, history
from electeds.history import congress as congress_history, fetch_legislators
from electeds.rosters import ROSTER, compare, fetch, fetch_page
from electeds.seeds import Area, Seeds, SeedError, load, load_texts
from electeds.shapes import build as build_shapes, past_path as past_shapes_path
from electeds import d1
from electeds.sql import TABLES as SEED_TABLES, IdCollision, render
from electeds.updates import vet

err = partial(print, file=sys.stderr)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCHEMA = ROOT / "schema.sql"
SEED_SQL = ROOT / "build" / "seed.sql"
GEO = ROOT / "www" / "public" / "geo"
SHAPES = GEO / "areas.json"
BOUNDARY_CACHE = ROOT / "build" / "boundaries"
PHOTOS = ROOT / "www" / "public" / "photos"
PHOTO_CACHE = ROOT / "build" / "photos"
LEG_SCHEMA = ROOT / "schema-leg.sql"
LEG_SQL = ROOT / "build" / "leg.sql"
LEG_ARCHIVE = ROOT / "build" / "njleg"
LEG_MANIFEST = ROOT / "sources" / "njleg.yml"
NOMINATIONS_CACHE = ROOT / "build" / "nominations"
DIFFER = 3  # exit status, apart from 1 (an error, e.g. a roster that wouldn't load) and 2 (bad arguments)

data_dir_opt = option("-d", "--data-dir", type=ClickPath(exists=True, file_okay=False, path_type=Path), default=DATA, help="Seed-file root")


def _load(data_dir: Path) -> Seeds:
    try:
        seeds = load(data_dir)
    except SeedError as e:
        for msg in e.errors:
            err(msg)
        sys.exit(f"{len(e.errors)} error(s) in {data_dir}")
    err(
        f"{len(seeds.areas)} areas, {len(seeds.offices)} offices, {len(seeds.seats)} seats, "
        f"{len(seeds.people)} people, {len(seeds.terms)} terms, {len(seeds.roles)} roles"
    )
    return seeds


@group()
def cli():
    """Elected officials: seed files (`data/`) → D1."""


@cli.command("check")
@data_dir_opt
def check_cmd(data_dir: Path):
    """Load and check the seed files."""
    _load(data_dir)


@cli.command("compare")
@option("-a", "--at", default=lambda: date.today().isoformat(), help="Compare the seeds as of this date (default: today)")
@data_dir_opt
def compare_cmd(at: str, data_dir: Path):
    """Compare legislators and members of Congress with their published rosters; exit 3 if any differ."""
    seeds = _load(data_dir)
    members = fetch()
    diffs = compare(seeds, members, at)
    for d in diffs:
        print(d)
    err(f"{len(members)} members on the rosters, {len(diffs)} differences")
    sys.exit(DIFFER if diffs else 0)


@cli.command("vet")
@option("-a", "--at", default=lambda: date.today().isoformat(), help="Compare the seeds as of this date (default: today)")
@option("-b", "--base", type=ClickPath(exists=True, file_okay=False, path_type=Path), required=True, help="Seed-file root from before the update")
@data_dir_opt
def vet_cmd(at: str, base: Path, data_dir: Path):
    """Check that an update settles differences with the rosters and does nothing else; exit 3 if not."""
    problems = vet(_load(base), _load(data_dir), fetch(), at)
    for p in problems:
        print(p)
    err(f"{len(problems)} problems")
    sys.exit(DIFFER if problems else 0)


@cli.command("agent")
@option("-a", "--allow", multiple=True, help="Permission rule for what the agent may do, e.g. 'Edit(data/**)' (repeatable); anything else is refused")
@option("-b", "--budget", type=float, default=10, help="Stop once the run has cost this many US dollars")
@option("-e", "--effort", type=Choice(["low", "medium", "high", "xhigh", "max"]), default="high", help="Effort level")
@option("-m", "--model", default="claude-opus-5-5", help="Claude model")
@option("-s", "--schema", help="JSON schema for the answer, printed as one line of JSON (default: print the answer's text)")
@option("-t", "--tool", "tools", multiple=True, help="A tool the agent has (repeatable; default: none)")
@argument("prompt")
def agent_cmd(allow: tuple[str, ...], budget: float, effort: str, model: str, schema: str | None, tools: tuple[str, ...], prompt: str):
    """Run a Claude agent here (Claude Agent SDK; needs the `agent` extra). In GitHub Actions it signs in by
    workload identity federation (`ANTHROPIC_FEDERATION_RULE_ID` etc.); elsewhere, as Claude Code would."""
    from electeds.agent import AgentError, run

    try:
        result = run(
            prompt,
            allow=list(allow),
            budget_usd=budget,
            effort=effort,
            model=model,
            schema=json.loads(schema) if schema else None,
            tools=list(tools),
        )
    except AgentError as e:
        sys.exit(str(e))
    print(json.dumps(result.structured) if schema else result.text)


def _boundaries(areas: dict[str, Area]) -> dict:
    """The committed boundary index, which must cover exactly the seeds' areas: every one but the states, those of
    earlier maps with no public boundary, and those defined by the places they cover (New York and New Jersey)."""
    index = json.loads((GEO / "boundaries.json").read_text())
    needed = {a.id for a in areas.values() if a.kind != "state" and not a.covers and (a.end is None or a.boundary_url)}
    stale, missing = set(index["areas"]) - set(areas), needed - set(index["areas"])
    if stale or missing:
        sys.exit(f"boundaries are out of date (re-run `electeds boundaries`): gone {sorted(stale)}, missing {sorted(missing)}")
    return index


def _check_photos(seeds: Seeds) -> None:
    """The committed headshots must be exactly those the seeds have photos for."""
    missing, stale = photos.out_of_date(seeds.people, PHOTOS)
    if missing or stale:
        sys.exit(f"headshots are out of date (re-run `electeds photos`): missing {missing}, gone {stale}")


def _history(data_dir: Path) -> tuple[list[Commit], list[Change]]:
    try:
        commits, changes = history(data_dir)
    except HistoryError as e:
        sys.exit(str(e))
    err(f"changelog: {len(commits)} commits, {len(changes)} changes")
    return commits, changes


@cli.command("build")
@data_dir_opt
@option("-H", "--no-history", is_flag=True, help="Leave the changelog (`commits`, `changes`) empty, e.g. outside a git clone")
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=SEED_SQL, help="SQL output path; '-' for stdout")
def build_cmd(data_dir: Path, no_history: bool, out: Path):
    """Write SQL that rebuilds the DB (tables and rows) from `schema.sql`, the seed files, and their git history."""
    seeds = _load(data_dir)
    _check_photos(seeds)
    commits, changes = ([], []) if no_history else _history(data_dir)
    try:
        sql = render(seeds, SCHEMA.read_text(), commits, changes, _boundaries(seeds.areas))
    except IdCollision as e:
        sys.exit(str(e))
    if str(out) == "-":
        sys.stdout.write(sql)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sql)
    err(f"wrote {out}: {len(sql):,} bytes")


@cli.command("load")
@option("-d", "--db", type=ClickPath(dir_okay=False, path_type=Path), help="Load this SQLite file instead (a copy of the database, say)")
@option("-f", "--full", is_flag=True, help="Rebuild every table, changed or not")
@option("-n", "--dry-run", is_flag=True, help="Print what would change; write nothing")
@option("-r", "--remote", is_flag=True, help="Load the D1 database in `wrangler.toml` (needs CLOUDFLARE_API_TOKEN)")
@option("-s", "--sql", type=ClickPath(dir_okay=False, path_type=Path), help="The build to load; default: `build/<name>.sql`")
@argument("name", type=Choice(["seed", "leg"]))
def load_cmd(db: Path | None, full: bool, dry_run: bool, remote: bool, sql: Path | None, name: str):
    """Bring D1 up to a build, writing only what changed: `seed` (`electeds build`) or `leg` (`electeds leg build`).

    Tables whose content matches what `load_meta` says was last loaded are skipped; the rest are read back from D1 and
    diffed; a table whose definition changed is rebuilt, with the tables that reference it. See `electeds/d1.py`."""
    if remote == (db is not None):
        sys.exit("give one of --remote or --db")
    path, tables = {"seed": (SEED_SQL, SEED_TABLES), "leg": (LEG_SQL, leg.TABLES)}[name]
    path = sql or path
    try:
        target = d1.RemoteD1.from_env(ROOT / "wrangler.toml") if remote else d1.LocalD1(db)
        p = d1.plan(name, path.read_text(), tables, target, full=full)
        if p.skipped:
            err(f"{name}: unchanged since the last load; nothing to write")
            return
        for t in p.tables:
            err(f"  {t}")
        size = sum(len(s) for s in p.stmts)
        if dry_run:
            err(f"{name}: would run {len(p.stmts)} statements ({size:,} bytes)")
            return
        written = d1.apply(p, target)
    except d1.LoadError as e:
        sys.exit(str(e))
    err(f"{name}: ran {len(p.stmts)} statements ({size:,} bytes); D1 wrote {written:,} rows")


@cli.command("changes")
@data_dir_opt
@option("-n", "--max-commits", type=int, help="Show only the N most recent commits")
def changes_cmd(data_dir: Path, max_commits: int | None):
    """Print the changelog, newest commit first: what each commit to the seed files changed."""
    commits, changes = _history(data_dir)
    by_sha: dict[str, list[Change]] = {}
    for c in changes:
        by_sha.setdefault(c.sha, []).append(c)
    shown = commits[::-1][:max_commits]
    for commit in shown:
        print(f"{commit.sha[:8]} {commit.date} {commit.subject}")
        for c in by_sha.get(commit.sha, []):
            sign = {"added": "+", "removed": "-", "changed": "~"}[c.op]
            print(f"  {sign} {c.entity} {c.key} {json.dumps(c.fields, ensure_ascii=False)}")


@cli.command("boundaries")
@option("-c", "--cache", type=ClickPath(file_okay=False, path_type=Path), default=BOUNDARY_CACHE, help="Where downloaded layers are kept")
@data_dir_opt
@option("-f", "--force", is_flag=True, help="Download the layers again")
@option("-o", "--out", type=ClickPath(file_okay=False, path_type=Path), default=GEO, help="Output directory")
def boundaries_cmd(cache: Path, data_dir: Path, force: bool, out: Path):
    """Write the areas' full-resolution boundaries, for `/point`. Re-run after adding areas or when district lines change."""
    index, missing = build_boundaries(_load(data_dir).areas, cache, out, force)
    size = sum(p.stat().st_size for p in (out / "boundaries").glob("*.json"))
    err(f"wrote {len(index['areas'])} boundaries ({size:,} bytes) and {len(index['overlaps'])} overlaps to {out}")
    if missing:
        err(f"no boundary for {len(missing)} areas: {', '.join(missing)}")


@cli.command("shapes")
@option("-c", "--cache", type=ClickPath(file_okay=False, path_type=Path), default=BOUNDARY_CACHE, help="Where downloaded layers are kept (shared with `electeds boundaries`)")
@data_dir_opt
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=SHAPES, help="TopoJSON output path")
@option("-s", "--src", type=ClickPath(exists=True, file_okay=False, path_type=Path), required=True, help="household-vehicles' built layers (`www/public/data` in its clone)")
def shapes_cmd(cache: Path, data_dir: Path, out: Path, src: Path):
    """Write the areas' outlines (for the site's maps and preview cards). Needs `mapshaper`; re-run after adding areas, following `electeds boundaries`."""
    missing = build_shapes(_load(data_dir).areas, src, GEO / "boundaries", out, cache)
    past = past_shapes_path(out)
    err(f"wrote {out}: {out.stat().st_size:,} bytes, and {past}: {past.stat().st_size:,} bytes")
    if missing:
        err(f"no outline for {len(missing)} areas: {', '.join(missing)}")


@cli.command("photos")
@option("-c", "--cache", type=ClickPath(file_okay=False, path_type=Path), default=PHOTO_CACHE, help="Where the originals are kept")
@data_dir_opt
@option("-o", "--out", type=ClickPath(file_okay=False, path_type=Path), default=PHOTOS, help="Output directory")
def photos_cmd(cache: Path, data_dir: Path, out: Path):
    """Write the cropped headshots the site serves. Re-run after changing anyone's `photo_url` or `photo_crop`."""
    n, removed = photos.build(_load(data_dir).people, cache, out, err)
    size = sum(p.stat().st_size for p in out.glob("*.jpg"))
    err(f"wrote {n} headshots to {out}: {size:,} bytes")
    if removed:
        err(f"removed {len(removed)}: {', '.join(removed)}")


WIKIDATA_SEARCHED = ROOT / "sources" / "wikidata-search.yml"
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}


@cli.command("links")
@data_dir_opt
def links_cmd(data_dir: Path):
    """Fill `wikipedia` and `ballotpedia` in `people.yml` from each person's Wikidata item. Where `people.yml` already
    has a different value, it's kept, and listed."""
    seeds = _load(data_dir)
    qids = {p.id: p.wikidata for p in seeds.people.values() if p.wikidata}
    items = wikidata.entities(qids.values(), "sitelinks|claims")
    updates: dict[str, dict[str, str | None]] = {}
    for pid, q in sorted(qids.items()):
        got, person = wikidata.links(items[q]), seeds.people[pid]
        for key in ("wikipedia", "ballotpedia"):
            new, old = getattr(got, key), getattr(person, key)
            if new and not old:
                updates.setdefault(pid, {})[key] = new
            elif new and new != old:
                err(f"{pid}: {key} {old!r} kept; Wikidata has {new!r}")
    people.update(data_dir / "people.yml", updates)
    n = {k: sum(k in u for u in updates.values()) for k in ("wikipedia", "ballotpedia")}
    err(f"{len(qids)} people with a Wikidata item: added {n['wikipedia']} Wikipedia articles, {n['ballotpedia']} Ballotpedia pages")


CONGRESS_SOCIAL = "https://unitedstates.github.io/congress-legislators/legislators-social-media.json"


@cli.group("socials")
def socials_cmd():
    """People's accounts elsewhere (`x`, `bluesky`, … in `people.yml`)."""


@socials_cmd.command("fetch")
@data_dir_opt
def socials_fetch_cmd(data_dir: Path):
    """Add accounts from people's Wikidata items and, for members of Congress, congress-legislators (their official
    accounts, listed first). Only adds: handles already there stay first."""
    seeds = _load(data_dir)
    qids = {p.id: p.wikidata for p in seeds.people.values() if p.wikidata}
    items = wikidata.entities(qids.values(), "claims")
    congress = {e["id"]["bioguide"]: e.get("social", {}) for e in json.loads(fetch_page(CONGRESS_SOCIAL))}
    updates: dict[str, dict[str, str | list[str] | None]] = {}
    for pid, person in sorted(seeds.people.items()):
        official = socials.from_congress(congress[person.bioguide_id]) if person.bioguide_id in congress else {}
        found = socials.merge(official, socials.from_wikidata(items[qids[pid]]) if pid in qids else {})
        for platform, handles in found.items():
            if bad := [h for h in handles if not socials.valid(platform, h)]:
                err(f"{pid}: skipped {platform} {bad}: not handles")
                found[platform] = [h for h in handles if socials.valid(platform, h)]
        merged = socials.merge(person.socials, found)
        if changed := {k: v[0] if len(v) == 1 else v for k, v in merged.items() if v != person.socials.get(k)}:
            updates[pid] = changed
    people.update(data_dir / "people.yml", updates)
    n = sum(len(v) if isinstance(v, list) else 1 for u in updates.values() for v in u.values())
    err(f"{len(qids)} people with a Wikidata item, {len(congress)} members of Congress: {len(updates)} people gained {n} accounts")
    _load(data_dir)


@socials_cmd.command("add")
@data_dir_opt
@argument("found", type=ClickPath(dir_okay=False, exists=True, path_type=Path))
def socials_add_cmd(data_dir: Path, found: Path):
    """Add accounts found on people's own pages: FOUND maps person id → platform → handle (or handles), and `sources`,
    the pages linking them, which go in `socials_sources`. Only adds; checks every handle's form first."""
    seeds = _load(data_dir)
    updates, errors = socials.additions(seeds.people, yaml.safe_load(found.read_text()) or {})
    if errors:
        sys.exit("\n".join(errors))
    people.update(data_dir / "people.yml", updates)
    n = sum(len(v) if isinstance(v, list) else 1 for u in updates.values() for k, v in u.items() if k != "socials_sources")
    err(f"{len(updates)} people gained accounts ({n} handles in all)")
    _load(data_dir)


def name_variants(name: str) -> list[str]:
    """`William "Bill" O'Dea` → `William O'Dea`, `Bill O'Dea`; `Albert J. Cifelli` → itself and `Albert Cifelli`."""
    nick = re.search(r'"([^"]+)"', name)
    words = re.sub(r'"[^"]+"', "", name).split()
    out = [" ".join(words)]
    plain = [w for i, w in enumerate(words) if not (0 < i < len(words) - 1 and re.fullmatch(r"[A-Z]\.?", w)) and w.lower().rstrip(",") not in SUFFIXES]
    out.append(" ".join(plain))
    if nick:
        out.append(" ".join([nick[1], *plain[1:]]))
    return list(dict.fromkeys(out))


@cli.command("wikidata-search")
@option("-a", "--all", "everyone", is_flag=True, help="Also search for people searched for before")
@data_dir_opt
@option("-l", "--log", type=ClickPath(dir_okay=False, path_type=Path), default=WIKIDATA_SEARCHED, help="Who was searched for, and when")
@option("-p", "--person", "only", multiple=True, help="Search for only these people (ids; repeatable)")
def wikidata_search_cmd(everyone: bool, data_dir: Path, log: Path, only: tuple[str, ...]):
    """Search Wikidata for the items of people who have none, and print the humans it finds, with the positions they
    held, for a person to judge: a name alone isn't enough. Records who was searched for, so they aren't again."""
    seeds = _load(data_dir)
    searched = yaml.safe_load(log.read_text()) or {} if log.exists() else {}
    if unknown := [pid for pid in only if pid not in seeds.people]:
        sys.exit(f"no such people: {', '.join(unknown)}")
    todo = sorted(p.id for p in seeds.people.values() if not p.wikidata and (everyone or p.id not in searched) and (not only or p.id in only))
    where: dict[str, set[str]] = {}
    for t in seeds.terms:
        seat = seeds.seats[t.seat_id]
        office = seeds.offices[seat.office_id]
        where.setdefault(t.person_id, set()).add(f"{office.name}, {seeds.areas[office.jurisdiction_id].name}")
    found: dict[str, list[str]] = {}
    for i, pid in enumerate(todo, 1):
        found[pid] = list(dict.fromkeys(q for n in name_variants(seeds.people[pid].name) for q in wikidata.search(n)))
        if i % 25 == 0:
            err(f"searched for {i} of {len(todo)}")
    cands = {c.qid: c for c in wikidata.candidates({q for qs in found.values() for q in qs})}
    for pid in todo:
        print(f"{pid} ({seeds.people[pid].name}): {'; '.join(sorted(where.get(pid, ())))}")
        for c in (cands[q] for q in found[pid] if q in cands):
            print(f"  {c.qid} {c.label}: {c.description}")
            for pos in c.positions:
                print(f"    {pos}")
    today = date.today()
    searched.update({pid: today for pid in todo})
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "# People searched for on Wikidata (`electeds wikidata-search`) and when; those found have a `wikidata` in `data/people.yml`.\n"
        + yaml.safe_dump(dict(sorted(searched.items())), sort_keys=False)
    )
    err(f"searched for {len(todo)} people; {sum(1 for pid in todo if any(q in cands for q in found[pid]))} have candidates")


archive_opt = option("-a", "--archive", type=ClickPath(file_okay=False, path_type=Path), default=LEG_ARCHIVE, help="Local copy of the mirrored files")


@cli.group("history")
def history_cmd():
    """Past terms, on the districts as drawn when they were served (`data/34/history/`)."""


def set_starts(path: Path, office: str, starts: dict[str, str]) -> list[str]:
    """Set the `start` of the terms of `office` in a seed file by holder's name; returns the names changed."""
    lines = path.read_text().splitlines(keepends=True)
    in_office, name, changed = False, None, []
    for i, line in enumerate(lines):
        if line.startswith("- id: "):
            in_office = line.strip() == f"- id: {office}"
        elif in_office and (m := re.match(r"  - name: (.+)$", line)):
            name = yaml.safe_load(m[1])
        elif in_office and name in starts and (m := re.match(r"    start: (\S+)$", line)):
            if m[1] != starts[name]:
                lines[i] = f"    start: {starts[name]}\n"
                changed.append(name)
    path.write_text("".join(lines))
    return changed


@history_cmd.command("congress")
@data_dir_opt
@option("-s", "--source", type=ClickPath(exists=True, file_okay=False, path_type=Path), help="A congress-legislators clone, instead of its published JSON")
def history_congress_cmd(data_dir: Path, source: Path | None):
    """New Jersey's members of Congress since the 1972 map, from congress-legislators: one file per map, and the
    Senate's. Also starts today's House members' terms on today's map, and adds new people's ids to `people.yml`."""
    if source:
        def dates(o):
            if isinstance(o, dict):
                return {k: dates(v) for k, v in o.items()}
            if isinstance(o, list):
                return [dates(v) for v in o]
            return o.isoformat() if isinstance(o, date) else o
        legislators = [dates(p) for f in ("legislators-historical.yaml", "legislators-current.yaml") for p in yaml.safe_load((source / f).read_text())]
    else:
        legislators = fetch_legislators()
    # The seeds without the files this writes, and the ids `people.yml` has for those people.
    texts = {str(f): f.read_text() for f in sorted(data_dir.rglob("*.yml")) if (data_dir / "34" / "history") not in f.parents and f.name != "people.yml"}
    seeds = load_texts(texts)
    for pid, attrs in (yaml.safe_load((data_dir / "people.yml").read_text()) or {}).items():
        if pid in seeds.people:
            seeds.people[pid].bioguide_id = attrs.get("bioguide_id")
            seeds.people[pid].wikidata = attrs.get("wikidata")
    out = congress_history(legislators, seeds, date.today().isoformat())
    for rel, text in out.files.items():
        path = data_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    people.update(data_dir / "people.yml", out.people)
    names = {seeds.people[pid].name: start for pid, start in out.current.items()}
    changed = set_starts(data_dir / "34" / "congress.yml", "34-us-house", names)
    err(f"wrote {len(out.files)} files; {len(out.people)} people's ids; moved {len(changed)} House terms' starts to today's map: {', '.join(changed)}")
    _load(data_dir)


ROSTER_SESSIONS = tuple(range(1996, 2024, 2))  # in the bulk downloads, before those `sources/njleg.yml` mirrors


@history_cmd.command("rosters")
@archive_opt
def history_rosters_cmd(archive: Path):
    """Download the Legislature's rosters for 1996-97 to 2022-23 where they changed (`sources/njleg-rosters.yml`)."""
    path = ROOT / leg_history.ROSTER_MANIFEST
    manifest = leg.read_manifest(path)
    changed = leg.fetch([leg_history.roster_path(s) for s in ROSTER_SESSIONS], archive, manifest, date.today().isoformat())
    leg.write_manifest(path, manifest, "electeds history rosters")
    for p in changed:
        print(p)
    err(f"{len(ROSTER_SESSIONS)} files, {len(changed)} changed")


@history_cmd.command("legislature")
@archive_opt
@data_dir_opt
def history_legislature_cmd(archive: Path, data_dir: Path):
    """The Legislature's members since the 1991 map, from its rosters (`electeds history rosters`, `electeds leg fetch`)
    and `sources/legislature-history.yml`: one file per map. Also starts today's members' terms on today's map."""
    texts = {
        str(f): f.read_text() for f in sorted(data_dir.rglob("*.yml"))
        if f.name != "people.yml" and not (f.parent == data_dir / "34" / "history" and f.name.startswith("legislature-"))
    }
    seeds = load_texts(texts)
    last = leg_history.CURRENT.sessions[-1]
    sessions = list(range(1996, last + 2, 2))
    try:
        rosters = leg_history.read_rosters(archive, [ROOT / leg_history.ROSTER_MANIFEST, LEG_MANIFEST], sessions)
        out = leg_history.legislature(rosters, leg_history.Changes.read(ROOT / leg_history.CHANGES), seeds, last, date.today().isoformat())
    except (leg.LegError, leg_history.HistoryError) as e:
        sys.exit(str(e))
    for rel, text in out.files.items():
        (data_dir / rel).write_text(text)
    changed = set_starts(data_dir / "34" / "legislature.yml", "34-state-senate", out.current)
    changed += set_starts(data_dir / "34" / "legislature.yml", "34-state-assembly", out.current)
    for m in out.mismatches:
        err(f"start differs: {m}")
    err(f"wrote {len(out.files)} files; moved {len(changed)} terms' starts to today's map")
    _load(data_dir)


@history_cmd.command("wikidata")
@data_dir_opt
def history_wikidata_cmd(data_dir: Path):
    """Add Wikidata items to `people.yml` for the Legislature's members who have none, matched to Wikidata's statements
    that someone held a seat in its houses (see `leg_history.match_wikidata`). Lists those it can't settle, for
    `electeds wikidata-search` and a person to judge, and items that differ from ones already set. Follow with `electeds
    links`."""
    seeds = _load(data_dir)
    house_of = {office: house for house, office in leg_history.OFFICES.items()}
    legislators: dict[str, tuple[str, list[tuple[str, int, str, str | None]]]] = {}
    for t in seeds.terms:
        seat = seeds.seats[t.seat_id]
        if seat.office_id not in house_of:
            continue
        district = int(seat.area_id.split("-")[2].split("@")[0])
        served = legislators.setdefault(t.person_id, (seeds.people[t.person_id].name, []))[1]
        served.append((house_of[seat.office_id], district, t.start, t.end))
    statements = leg_history.held(wikidata.sparql(leg_history.WIKIDATA_QUERY))
    one, several, none = leg_history.match_wikidata(legislators, statements)
    have = {pid: seeds.people[pid].wikidata for pid in legislators}
    for pid, q in sorted(one.items()):
        if have[pid] and have[pid] != q:
            err(f"{pid}: has {have[pid]}; Wikidata's statements match {q}")
    added = {pid: {"wikidata": q} for pid, q in one.items() if not have[pid]}
    people.update(data_dir / "people.yml", added)
    for pid, qs in sorted(several.items()):
        if not have[pid]:
            err(f"{pid}: several items fit: {', '.join(qs)}")
    unmatched = [pid for pid in none if not have[pid]]
    if unmatched:
        err(f"no item fits {len(unmatched)}: {', '.join(unmatched)}")
    err(f"{len(legislators)} legislators: added {len(added)} Wikidata items")


@cli.group("contacts")
def contacts_cmd():
    """Generate the contact files that come from published rosters (`data/34/contacts/`)."""


@contacts_cmd.command("legislature")
@archive_opt
@data_dir_opt
def contacts_legislature_cmd(archive: Path, data_dir: Path):
    """Legislators' district offices (the latest session's bulk export, as mirrored by `electeds leg fetch`), and
    their bio pages and contact forms (the roster page)."""
    seeds = _load(data_dir)
    manifest = leg.read_manifest(LEG_MANIFEST)
    year = max(leg.sessions_of(manifest))
    path = f"leg-databases/{year}data/DB{year}_TEXT.zip"
    try:
        export = leg.verified(archive, {path: manifest[path]})[path]
        text = contacts.legislature(year, export, fetch_page(ROSTER), leg.roster_keys(seeds), seeds, date.today().isoformat())
    except (leg.LegError, contacts.ContactsError) as e:
        sys.exit(str(e))
    out = data_dir / "34" / "contacts" / "legislature.yml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    err(f"wrote {out}")
    _load(data_dir)


@contacts_cmd.command("congress")
@data_dir_opt
def contacts_congress_cmd(data_dir: Path):
    """Members of Congress's web sites, contact forms and offices, from congress-legislators."""
    seeds = _load(data_dir)
    current, offices = (json.loads(fetch_page(url)) for url in (contacts.CONGRESS_CURRENT, contacts.CONGRESS_OFFICES))
    try:
        text = contacts.congress(current, offices, seeds, date.today().isoformat())
    except contacts.ContactsError as e:
        sys.exit(str(e))
    out = data_dir / "34" / "contacts" / "congress.yml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    err(f"wrote {out}")
    _load(data_dir)


@cli.command("nominations")
@option("-c", "--cache", type=ClickPath(file_okay=False, path_type=Path), default=NOMINATIONS_CACHE, help="Where each session's JSON is kept")
@option("-f", "--force", is_flag=True, help="Download again, even sessions already cached")
@option("-j", "--json", "as_json", is_flag=True, help="One JSON object per line, with every action, in place of the table")
@option("-n", "--name", help="Only nominees whose name matches this regex (case-insensitive)")
@option("-s", "--session", "sessions", type=int, multiple=True, help="Session: the even year it starts (repeatable; default: all since 2000)")
@argument("position", required=False)
def nominations_cmd(cache: Path, force: bool, as_json: bool, name: str | None, sessions: tuple[int, ...], position: str | None):
    """The New Jersey Senate's nominations since 2000 whose position matches POSITION (a case-insensitive regex:
    'Port Authority', 'Hudson County Prosecutor'), oldest first: received, confirmed (or withdrawn), name, residence,
    position, term."""
    if odd := [s for s in sessions if s % 2]:
        sys.exit(f"a session starts in an even year: {odd}")
    latest = date.today().year - date.today().year % 2
    sessions = sessions or tuple(range(nominations.FIRST_SESSION, latest + 1, 2))
    found = [
        n
        for s in sessions
        for n in nominations.matching(nominations.parse(s, nominations.fetch(s, cache, force or s == latest)), position, name)
    ]
    found.sort(key=lambda n: (n.received or n.confirmed or "", n.name))
    for n in found:
        if as_json:
            print(json.dumps({
                "session": n.session, "name": n.name, "resides": n.resides, "position": n.position, "term": n.term,
                "actions": [[a.date, a.action] for a in n.actions],
            }))
        else:
            outcome = n.confirmed or (f"withdrawn {n.withdrawn}" if n.withdrawn else "-")
            print("\t".join([n.received or "-", outcome, n.name, n.resides or "-", n.position, n.term]))
    err(f"{len(found)} nominations")


@cli.group("leg")
def leg_cmd():
    """The Legislature's bills, roll calls and committee seats, from its bulk downloads."""


@leg_cmd.command("fetch")
@archive_opt
@option("-s", "--session", "sessions", type=int, multiple=True, help="Session: the even year it starts (repeatable; default: the manifest's)")
def leg_fetch_cmd(archive: Path, sessions: tuple[int, ...]):
    """Download a session's files where they changed, and update the manifest (`sources/njleg.yml`)."""
    manifest = leg.read_manifest(LEG_MANIFEST)
    sessions = sessions or tuple(leg.sessions_of(manifest))
    if not sessions:
        sys.exit("no sessions in the manifest yet: pass -s")
    if odd := [s for s in sessions if s % 2]:
        sys.exit(f"a session starts in an even year: {odd}")
    votes = leg.listing("Votes", "/votes")
    paths = [p for s in sessions for p in leg.session_paths(s, votes, leg.listing("Bill_Tracking", f"/leg-databases/{s}data"))]
    changed = leg.fetch(paths, archive, manifest, date.today().isoformat())
    LEG_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    leg.write_manifest(LEG_MANIFEST, manifest)
    for path in changed:
        print(path)
    err(f"{len(paths)} files, {len(changed)} changed")


def _leg_sessions(archive: Path, data_dir: Path) -> list[leg.Session]:
    seeds = _load(data_dir)
    keys = leg.roster_keys(seeds)
    try:
        files = leg.verified(archive, leg.read_manifest(LEG_MANIFEST))
        sessions = [leg.load(year, {p: b for p, b in files.items() if leg.sessions_of([p]) == [year]}, keys) for year in leg.sessions_of(files)]
    except leg.LegError as e:
        sys.exit(str(e))
    by_name = sorted({id for s in sessions for id in s.legislators if id in seeds.people} - set(keys.values()))
    if by_name:  # same name as someone in the seeds, but no Roster Key cited for them: check they're the same person
        err(f"matched to `people` by name only: {', '.join(by_name)}")
    for s in sessions:
        floor = [rc for rc in s.roll_calls if rc.committee is None]
        err(
            f"{s.year}: {len(s.legislators)} legislators, {len(s.bills)} bills, {len(s.roll_calls)} roll calls "
            f"({len(floor)} floor, {sum(rc.history_seq is not None for rc in floor)} matched to a bill-history tally), "
            f"{sum(len(rc.votes) for rc in s.roll_calls)} votes"
        )
    return sessions


@leg_cmd.command("build")
@archive_opt
@data_dir_opt
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=LEG_SQL, help="SQL output path")
def leg_build_cmd(archive: Path, data_dir: Path, out: Path):
    """Write SQL that rebuilds the `leg_*` tables from the mirrored files (`schema-leg.sql`)."""
    try:
        sql = leg.render(LEG_SCHEMA.read_text(), _leg_sessions(archive, data_dir))
    except IdCollision as e:
        sys.exit(str(e))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sql)
    err(f"wrote {out}: {len(sql):,} bytes")


@leg_cmd.command("bill")
@archive_opt
@data_dir_opt
@argument("session", type=int)
@argument("bill")
def leg_bill_cmd(archive: Path, data_dir: Path, session: int, bill: str):
    """Print a bill's history and roll calls, with each member's vote."""
    s = next((s for s in _leg_sessions(archive, data_dir) if s.year == session), None)
    if s is None:
        sys.exit(f"session {session} isn't mirrored")
    bill = bill.upper()
    row = next((b for b in s.bills if b[1] == bill), None)
    if row is None:
        sys.exit(f"{session} {bill}: no such bill")
    _, _, version, synopsis, abstract, status, *_, chapter, _, _, identical, _ = row
    print(f"{session} {version or bill}: {abstract} ({status}{', ' + chapter if chapter else ''}{', identical: ' + identical if identical else ''})")
    print(f"  {synopsis}")
    for sp in (sp for sp in s.sponsors if sp[1] == bill):
        print(f"  sponsor ({sp[4]}): {s.legislators[sp[3]][0]}, {sp[5]}{', withdrawn ' + sp[6] if sp[6] else ''}")
    for a in (a for a in s.actions if a[1] == bill):
        print(f"  {a[3]} {a[4] or '-'} #{a[2]} {a[5]}{' ' + a[6] if a[6] else ''}")
    for rc in (rc for rc in s.roll_calls if rc.bill == bill):
        tallies = "-".join(str(rc.tally(v)) for v in ("yes", "no", "abstain")) + f", {rc.tally('not voting')} not voting"
        print(f"  {rc.id}: {tallies}{f' (history #{rc.history_seq})' if rc.history_seq else ''}")
        for vote in ("no", "abstain", "not voting"):
            names = sorted(s.legislators[id][1] for id, v in rc.votes.items() if v == vote)
            if names:
                print(f"    {vote}: {'; '.join(names)}")


@leg_cmd.command("check")
@archive_opt
@data_dir_opt
def leg_check_cmd(archive: Path, data_dir: Path):
    """List floor roll calls whose counts match no tally in the bill's history that day, with that day's history."""
    n = 0
    for s in _leg_sessions(archive, data_dir):
        history: dict[tuple[str, str], list[tuple]] = {}
        for a in s.actions:
            history.setdefault((a[1], a[3]), []).append(a)
        for rc in s.roll_calls:
            if rc.committee is None and rc.history_seq is None:
                n += 1
                tallies = "-".join(str(rc.tally(v)) for v in ("yes", "no", "abstain"))
                same_day = "; ".join(f"#{a[2]} {a[5]}{' ' + a[6] if a[6] else ''}" for a in history.get((rc.bill, rc.date), []))
                print(f"{s.year} {rc.id}: {tallies} | {same_day}")
    err(f"{n} floor roll calls without a matching tally")


@leg_cmd.command("mirror")
@archive_opt
@option("-b", "--bucket", default=leg.BUCKET, help="R2 bucket")
@argument("paths", nargs=-1)
def leg_mirror_cmd(archive: Path, bucket: str, paths: tuple[str, ...]):
    """Copy mirrored files (default: every file in the manifest) into R2, as `njleg/<path>/<sha256>`. Needs wrangler."""
    manifest = leg.read_manifest(LEG_MANIFEST)
    if unknown := sorted(set(paths) - set(manifest)):
        sys.exit(f"not in the manifest: {unknown}")
    try:
        files = leg.verified(archive, {p: m for p, m in manifest.items() if not paths or p in paths})
    except leg.LegError as e:
        sys.exit(str(e))
    for path in files:
        key = leg.r2_key(path, manifest[path])
        cmd = ["pnpm", "exec", "wrangler", "r2", "object", "put", f"{bucket}/{key}", "--remote", "--file", str(archive / path)]
        if subprocess.run(cmd, cwd=ROOT, stdout=subprocess.DEVNULL).returncode:
            sys.exit(f"couldn't copy {path} to {bucket}/{key}")
        err(f"{path} → {bucket}/{key}")
