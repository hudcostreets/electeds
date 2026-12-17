# Ingest scripts

Each script pulls an upstream source and writes seed files under [`data/`](../data) (format: [`data/README.md`](../data/README.md)); `electeds build` then loads them into D1. Scripts never write to D1 directly.

```
uv run federal.py             # US legislators (federal)
uv run nj_governors.py        # NJ governors (statewide)
```

Both are scaffolds: running them prints what they would do.

## Adding one

Name it `<jurisdiction>_<office>.py`. Normalize the source into seed YAML (areas, offices, seats, terms with `sources`), run `electeds check`, and review the diff before committing. Hand-curated rosters (like `data/34/counties/`) can skip a script and be edited directly.
