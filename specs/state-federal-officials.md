# NJ legislators, governor and members of Congress

From household-vehicles, 2026-12-19. It has a page per official and per jurisdiction, and wants to read all its officials from this DB instead of its own snapshot (`www/public/data/electeds_34.json`, built by `hhvs/electeds.py`).

## What's missing here

The DB has all 21 counties and Hudson's 12 towns. household-vehicles also shows these, which it would lose by switching today:

| who | seats | what household-vehicles has now |
|---|---|---|
| NJ Senate | 40 (one per legislative district) | only Hudson's 4 districts (29, 31, 32, 33) |
| NJ General Assembly | 80 (two per district) | only Hudson's 4 districts |
| Governor and Lieutenant Governor | 1 each | governor only |
| US House | 12 | all, from congress-legislators |
| US Senate | 2 | both, from congress-legislators |

Its legislators come from Hudson County's precinct layer, so they're names only: no term dates, and nothing outside Hudson.

## Work

1. **Legislative district areas**, one per district (40), `kind: legislative_district`, parent `34`. Don't use the bare Census GEOID as the id: state legislative district GEOIDs have the same five digits as county GEOIDs (LD 33 and Salem County are both `34033`). household-vehicles hit this bug. Something like `34-ld-33` is safe, with the GEOID as an attribute.
2. **Congressional district areas** (12), `kind: congressional_district`. Their GEOIDs (`3408`) don't collide with county GEOIDs, but using the same id style as legislative districts is simpler.
3. **Legislature seeds:** Senate and Assembly offices, with one seat per district (`members: 2` for Assembly), party, term dates, and each term's `sources`. Include any vacancies and mid-term appointments.
4. **Statewide:** governor and lieutenant governor (`ingest/nj_governors.py` is still a stub).
5. **Congress:** finish `ingest/federal.py`. `hhvs/electeds.py` in household-vehicles already pulls NJ's members, term dates and portraits from [congress-legislators] (CC0); reuse its parsing.
6. **Past terms**, lower priority: household-vehicles wants "what cars cost here during X's time in office", so a `start` for each current term matters more than full history.

## Sources

- **Legislature:** the NJ Legislature publishes its roster and a downloadable database at njleg.state.nj.us. [Open States] also publishes per-state people files; check its license before using them.
- Public sources a person can check, an honest user agent, and no retries or workarounds where a site refuses automated access.

## Outlines

household-vehicles has the polygons: `www/public/data/cd_34_2024.json` and `sldu_34_2024.json`. `electeds shapes` can take them from the sibling clone as it does for counties and towns. NJ Assembly districts are the same as its Senate districts. Ward outlines changed in household-vehicles `fee92d7` (they no longer run out over the piers), so rerun `electeds shapes` for those too.

## What household-vehicles will read

`/areas/34` (default `scope=within`) already returns every current term in the state, so no new endpoint is needed. It should stay one request as the legislature is added.

[congress-legislators]: https://github.com/unitedstates/congress-legislators
[Open States]: https://openstates.org/data/
