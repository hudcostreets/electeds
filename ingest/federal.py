#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["click", "pyyaml", "requests", "utz"]
# ///
"""Ingest US federal legislators as seed files under `data/`.

Pulls https://github.com/unitedstates/congress-legislators (YAML, ~3MB)
and writes seed files.

Not yet implemented — scaffold only.
"""
from functools import partial
from sys import stderr

from click import command, option

err = partial(print, file=stderr)


@command
@option('-n', '--dry-run', is_flag=True, help='Parse and report counts; don\'t write')
@option('-l', '--limit', type=int, default=0, help='Process at most N legislators (0 = all)')
def main(
    dry_run: bool,
    limit: int,
):
    """TODO: implement."""
    err(f'would fetch @unitedstates/congress-legislators YAML')
    err(f'would write seed files under data/ (dry_run={dry_run}, limit={limit})')
    err('not implemented yet')


if __name__ == '__main__':
    main()
