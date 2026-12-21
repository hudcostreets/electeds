"""`electeds` CLI: check the seed files, render them (and their git history) as D1 seed SQL, show the changelog."""

from __future__ import annotations

import json
import sys
from datetime import date
from functools import partial
from pathlib import Path

from click import Choice, Path as ClickPath, argument, group, option

from electeds import photos
from electeds.boundaries import build as build_boundaries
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
