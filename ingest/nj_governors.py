#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["click", "requests", "utz"]
# ///
"""Ingest New Jersey governors into the electeds D1 DB.

Smallish, hand-curated set; fits in this repo as inline data rather
than scraping a source. NJ statewide office, jurisdiction_geoid='34'.

Not yet implemented — scaffold only.
"""
from functools import partial
from sys import stderr

from click import command, option

err = partial(print, file=stderr)


@command
@option('-d', '--db-url', default='http://localhost:8787', help='electeds CFW base URL')
@option('-D', '--dry-run', is_flag=True, help='Parse and report counts; don\'t write')
def main(
    db_url: str,
    dry_run: bool,
):
    """TODO: implement."""
    err(f'would write NJ governors to {db_url} (dry_run={dry_run})')
    err('not implemented yet')


if __name__ == '__main__':
    main()
