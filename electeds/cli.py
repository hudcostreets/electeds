"""`electeds` CLI: check the seed files, render them (and their git history) as D1 seed SQL, show the changelog."""

from __future__ import annotations

import json
import sys
from functools import partial
from pathlib import Path

from click import Path as ClickPath, group, option

from electeds.changes import Change, Commit, HistoryError, history
from electeds.seeds import Seeds, SeedError, load
from electeds.shapes import build as build_shapes
from electeds.sql import render

err = partial(print, file=sys.stderr)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCHEMA = ROOT / "schema.sql"
SEED_SQL = ROOT / "build" / "seed.sql"
SHAPES = ROOT / "www" / "public" / "geo" / "areas.json"
SHAPES_SRC = ROOT.parent / "household-vehicles" / "www" / "public" / "data"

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
    commits, changes = ([], []) if no_history else _history(data_dir)
    sql = render(seeds, SCHEMA.read_text(), commits, changes)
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


@cli.command("shapes")
@data_dir_opt
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=SHAPES, help="TopoJSON output path")
@option("-s", "--src", type=ClickPath(exists=True, file_okay=False, path_type=Path), default=SHAPES_SRC, help="household-vehicles' built layers")
def shapes_cmd(data_dir: Path, out: Path, src: Path):
    """Write the areas' outlines (for the site's maps and preview cards). Needs `mapshaper`; re-run after adding areas."""
    missing = build_shapes(_load(data_dir).areas, src, out)
    err(f"wrote {out}: {out.stat().st_size:,} bytes")
    if missing:
        err(f"no outline for {len(missing)} areas: {', '.join(missing)}")
