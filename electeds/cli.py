"""`electeds` CLI: check the seed files, and render them as D1 seed SQL."""

from __future__ import annotations

import sys
from functools import partial
from pathlib import Path

from click import Path as ClickPath, group, option

from electeds.seeds import Seeds, SeedError, load
from electeds.sql import render

err = partial(print, file=sys.stderr)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCHEMA = ROOT / "schema.sql"
SEED_SQL = ROOT / "build" / "seed.sql"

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


@cli.command("build")
@data_dir_opt
@option("-o", "--out", type=ClickPath(dir_okay=False, path_type=Path), default=SEED_SQL, help="SQL output path; '-' for stdout")
def build_cmd(data_dir: Path, out: Path):
    """Write SQL that rebuilds the DB (tables and rows) from `schema.sql` and the seed files."""
    sql = render(_load(data_dir), SCHEMA.read_text())
    if str(out) == "-":
        sys.stdout.write(sql)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sql)
    err(f"wrote {out}: {len(sql):,} bytes")
