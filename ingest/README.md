# Ingest scripts

Each script writes officials/terms rows into the electeds CFW (which
proxies to D1). Defaults assume the worker runs locally on
`http://localhost:8787`.

```
uv run federal.py             # US legislators (federal)
uv run nj_governors.py        # NJ governors (statewide)
```

All scripts support `--dry-run` to validate sourcing without writing.

## Status

Both scripts are scaffolds. The actual fetch + insert paths are
unimplemented; running them prints what they would do.

## Adding a new ingest

Pattern: `<jurisdiction>_<office>.py`. Pull from the source, normalize
to `(officials, terms)` tuples, POST to a (yet-to-be-built) write
endpoint on the worker.

The write endpoint is intentionally absent for now — bootstrap the DB
by running migrations with raw SQL inserts until ingest volume justifies
a write API.
