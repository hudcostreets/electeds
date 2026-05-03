#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["click", "pyyaml", "requests", "utz"]
# ///
"""Ingest US federal legislators into the electeds D1 DB.

Pulls https://github.com/unitedstates/congress-legislators (YAML, ~3MB)
and writes officials/terms rows.

Not yet implemented — scaffold only.
"""
from functools import partial
from sys import stderr

from click import command, option

err = partial(print, file=stderr)


@command
@option('-d', '--db-url', default='http://localhost:8787', help='electeds CFW base URL')
@option('-D', '--dry-run', is_flag=True, help='Parse and report counts; don\'t write')
@option('-l', '--limit', type=int, default=0, help='Process at most N legislators (0 = all)')
def main(
    db_url: str,
    dry_run: bool,
    limit: int,
):
    """TODO: implement."""
    err(f'would fetch @unitedstates/congress-legislators YAML')
    err(f'would write to {db_url} (dry_run={dry_run}, limit={limit})')
    err('not implemented yet')


if __name__ == '__main__':
    main()
