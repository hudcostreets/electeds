"""`electeds` CLI: check the seed files, render them (and their git history) as D1 seed SQL, show the changelog."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from functools import partial
from pathlib import Path

from click import Choice, Path as ClickPath, argument, group, option

from electeds import photos
from electeds.boundaries import build as build_boundaries
from electeds import leg
from electeds.changes import Change, Commit, HistoryError, history
from electeds.rosters import compare, fetch
from electeds.seeds import Area, Seeds, SeedError, load
from electeds.shapes import build as build_shapes
from electeds.sql import render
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
    """The committed boundary index, which must cover exactly the seeds' areas."""
    index = json.loads((GEO / "boundaries.json").read_text())
    stale, missing = set(index["areas"]) - set(areas), {a.id for a in areas.values() if a.kind != "state"} - set(index["areas"])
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
    sql = render(seeds, SCHEMA.read_text(), commits, changes, _boundaries(seeds.areas))
    if str(out) == "-":
        sys.stdout.write(sql)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sql)
    err(f"wrote {out}: {len(sql):,} bytes")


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
@data_dir_opt
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=SHAPES, help="TopoJSON output path")
@option("-s", "--src", type=ClickPath(exists=True, file_okay=False, path_type=Path), required=True, help="household-vehicles' built layers (`www/public/data` in its clone)")
def shapes_cmd(data_dir: Path, out: Path, src: Path):
    """Write the areas' outlines (for the site's maps and preview cards). Needs `mapshaper`; re-run after adding areas, following `electeds boundaries`."""
    missing = build_shapes(_load(data_dir).areas, src, GEO / "boundaries", out)
    err(f"wrote {out}: {out.stat().st_size:,} bytes")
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


archive_opt = option("-a", "--archive", type=ClickPath(file_okay=False, path_type=Path), default=LEG_ARCHIVE, help="Local copy of the mirrored files")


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
    sql = leg.render(LEG_SCHEMA.read_text(), _leg_sessions(archive, data_dir))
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
