# NJ Electeds DB

**https://electeds.hccs.dev**

![NJ Electeds DB preview card: New Jersey's counties, its statewide officials and its House delegation](https://electeds.hccs.dev/og/home.png)

A shared database of **elected officials**, and the officials they appoint (the [rule][appointed]): who held which seat, when, and what area each seat represents, with a site to browse it and [look up who represents an address]. Other projects can join their data against it for "stats during X's time in office" (crashes, vehicle ownership, auto debt) and "who represents this place" (see [Users](#users)).

## Architecture

- **Seed files** (YAML, [`data/`]) are the source of truth, with sources and a `basis` on each term. Format: [`data/README.md`].
- **`electeds` CLI** (Python, [`electeds/`]) checks the seeds and renders `build/seed.sql`, which drops every table, recreates it from [`schema.sql`], and loads the rows, plus a changelog diffed from git history; `electeds load` brings D1 up to it, writing only what changed.
- **D1** (SQLite on Cloudflare) serves the data, through a **Worker** ([`src/index.ts`]) with two hosts:
  - https://electeds-api.hccs.dev: read-only JSON ([Hono], [`src/api.ts`]).
  - https://electeds.hccs.dev: the site ([`www/`]; React, built to `dist/`), and the same API under `/api/`. The Worker sets each page's title, description and preview image, and draws those images on request (`/og/<page path>.png`, [`src/og/`]).

Pages: an area's is at its path (`/nj/hudson/jersey-city`). A person's is at the name they go by, without middle initials or "Jr." (`/declan-oscanlon`, `/bill-odea`), which lists call them too; where others go by the same name, their page is at their id (`/donald-m-payne-jr`), lists give their full name, and the short name lists them all (`/donald-payne`). A person's id leads to their page, as do the old `/people/<id>` links. One-part paths are areas' first (`/nj`, `/port-district`); the build keeps people's off those and the site's own (`RESERVED` in [`electeds/paths.py`]). A page path can change, when someone new shares a name; the id never does.

D1 is a derived artifact, rebuilt from the seeds on every deploy rather than edited in place, so schema changes need no migrations. Git history is the change record (D1's own [Time Travel] is point-in-time restore for 30 days, not a log), and the build turns it into one: `electeds build` loads the seeds at every commit that touched `data/`, diffs each against the one before, and loads the result into `commits` and `changes`, served at `/changes`.

## Schema

[`schema.sql`]:

| table | one row per |
|---|---|
| `areas` | state, county or muni (the id is its Census GEOID), or district or ward (`34-ld-33`, `34-cd-8`, `34017-commissioner-district-5`), with `parent_id`, and `geoid` if the Census has it. A GEOID is unique only within a `kind`: Salem County and Legislative District 33 are both `34033`. Districts that have been redrawn have `start_date` (the day officials elected on that map took office) and, for earlier maps, `end_date`; an earlier map's district is its own area, its id ending in the year of the map's first election (`34-cd-4@1992`) |
| `people` | person, with their page's path (`handle`), what lists call them (`label`) and the name they go by (`short_name`), their last name for short labels; external ids (Bioguide, Ballotpedia, Wikidata) and photo (with its source, credit and license) when known |
| `socials` | person × platform × handle: their accounts elsewhere (X, Bluesky, Instagram, Facebook, Threads, TikTok, YouTube, LinkedIn), official ones first |
| `offices` | elected or appointed body or position in a jurisdiction (e.g. Hudson County's Board of County Commissioners); seats in Congress are under their state. `type` is one of the [office types] |
| `seats` | seat on an office, and the area it represents; interchangeable ones (a board's at-large members, a district's two Assembly members) are one seat with `members` > 1. `selection` is `elected`, `appointed`, `ex_officio` or `hired`; an appointed seat has `appointed_by` (the office whose holder fills it) and, if someone must consent, `confirmed_by`; an ex officio seat has `ex_officio` (the office whose holder sits in it); a hired seat (a chief executive) has the board that hires in `appointed_by`. `position` is its place in its office's list in the seeds, which orders a board's seats |
| `terms` | person × seat × dates, with party, `basis` (`official` \| `secondary`) and notes, and `since`: the start of their unbroken service in the office, across redrawn districts, re-elections and changes of party (terms up to 31 days apart count as unbroken). An appointee's term may have `acting`, `nominated_on`, `confirmed_on`, `expires` (the end of a fixed term, which they may serve past) and `appointer_id`: who held the appointing office when they were nominated |
| `roles` | officer role on a body (Director, Chair, Senate President, …) for a period |
| `sources`, `term_sources` | URLs backing each term |
| `boundaries` | bounding box of each area's full-resolution boundary (the polygons are static files, below), its source layer, and when that was last edited |
| `overlaps` | county, town or ward × commissioner, legislative or congressional district it's at least partly in, with the share of its extent inside |
| `commits`, `changes` | changelog: each commit to `data/`, and each entity it added, removed or changed (`fields`: JSON, `{field: [old, new]}` for changes) |

Dates are `YYYY-MM-DD`; windows are half-open, `[start_date, end_date)`. A term with an unknown start counts as in effect from `observed_on`, the date a source confirmed it.

## Endpoints

| path | returns |
|---|---|
| `/health` | liveness |
| `/areas` | every area in use on `at` (default: today; `all` for every area, earlier maps' included): id, kind, name, parent, page path, and the dates of its map |
| `/areas/:id` | the area, its ancestors, its children and overlaps (those in use on `at`), and the terms of seats in scope, with their officer roles |
| `/areas/:id/officials.csv` | everyone the area's page lists, as a spreadsheet: those in office on `at` (default: today) and, looking ahead, those about to take office, by office and seat, with a `level` column (federal, state, county, municipal). The site links it from each area's page |
| `/point?lat=…&lon=…` | who represents a point: the areas it's in (broadest first), the terms of their seats, and `near`, areas just across a line from it |
| `/people` | everyone, each with the seat that best identifies them (current, else next, else last); `name` (a short name's slug, `donald-payne`) limits it to those who go by it |
| `/people/:id` | a person, by id or page path, with their accounts elsewhere (`socials`: platform, handle and URL), all their terms (and each term's sources) and roles, and `namesakes`: others who go by the same name, each as `/people` lists them |
| `/turnover` | terms that start or end between `from` (default: today) and `to` (default: 90 days later); `area` limits it to that area and everything under it |
| `/commits` | commits in the changelog, newest first, with how many changes each made; same `area`, `person`, `entity` filters as `/changes` |
| `/changes` | changelog, newest first: each added / removed / changed area, office, seat, person, term or role, with its commit |

`/areas/:id` params:
- `at=YYYY-MM-DD` (default: today, in New Jersey), or `at=all` for every term, past and future.
- `scope=within` (default): seats representing the area or anything inside it (a county's district seats too). `scope=covering`: seats representing the area or anything containing it (who represents a district). `scope=overlapping`: that, plus the districts a county, town or ward is at least partly in (who represents a town).

`/point` params: `lat` and `lon` (WGS84 degrees), `at` (as above), and `margin`, how many metres away a line can be and still put the area across it in `near` (default 30, max 1000).

`/changes` params: `area` (that area and everything under it), `person`, `entity` (`area` \| `office` \| `seat` \| `person` \| `term` \| `role`), `sha` (one commit), `limit` (default 100, max 1000), `before` (the previous page's `next`).

```bash
curl 'https://electeds-api.hccs.dev/areas/34017'                                     # Hudson County officials, today
curl 'https://electeds-api.hccs.dev/areas/34017?at=2027-01-02'                       # after the Jan 1 changeover
curl 'https://electeds-api.hccs.dev/areas/34017-commissioner-district-5?scope=covering'
curl 'https://electeds-api.hccs.dev/point?lat=40.71775&lon=-74.04312'                 # who represents Jersey City's City Hall
curl 'https://electeds-api.hccs.dev/areas/34?at=all'                                  # everyone in the DB, past and future
curl 'https://electeds-api.hccs.dev/areas/34-ld-33?scope=covering'                   # who represents Legislative District 33
curl 'https://electeds-api.hccs.dev/point?lat=40.744&lon=-74.0324&at=2005-06-01'      # who represented a spot in Hoboken in 2005
curl 'https://electeds-api.hccs.dev/areas/34-cd-13@2002?at=all'                      # everyone elected from District 13 as drawn in 2002
curl -OJ 'https://electeds-api.hccs.dev/areas/34017/officials.csv'                  # everyone representing Hudson County, as CSV
curl 'https://electeds-api.hccs.dev/people/nick-veliky'
curl 'https://electeds-api.hccs.dev/changes?area=34017&entity=term'                  # Hudson term edits, newest first
```

## Photos

People with a photo have a `headshot_url`, e.g. `https://electeds.hccs.dev/photos/andy-kim.jpg`: a cropped copy, 320×400 or smaller, that other sites can use directly. `/people/:id` also has the original (`photo_url`), and what you need to credit it: `photo_credit`, `photo_source`, `photo_license` and `photo_license_url`. Where the license is CC BY or CC BY-SA, show the credit with a link to the license, and say that it's cropped.

People also have a `wikipedia_url` and a `ballotpedia_url` where their Wikidata item names one: most legislators and members of Congress, few county and town officials.

[`data/README.md`][photo rules] says which photos can be used. Most are from [Wikimedia Commons]. The Legislature's own portraits aren't here because its site reserves all rights.

## Boundaries

Each area but the state (and the congressional districts of the 1972–1984 maps, below) has a full-resolution boundary at `https://electeds.hccs.dev/geo/boundaries/<area id>.json` (a GeoJSON Feature, WGS84), listed with bounding boxes in [`/geo/boundaries.json`][boundary index]. To join many points (e.g. crashes), download the ones you need and do it locally rather than calling `/point` for each.

[`electeds/boundaries.py`] builds them from the State's municipal boundaries, voting districts, and legislative and congressional districts, and Hudson County's ward and commissioner-district layers. `/point` finds candidates by bounding box in D1, then tests the polygons in the Worker ([`src/locate.ts`]). The commissioner districts were checked against the Nov 2026 ballots, which list the race each voting district voted in:

- **Hudson**: every voting district matches, except small pieces of four in Jersey City (A-1, C-14, C-15, D-1) that the county's two layers put on different sides of a line.
- **Essex**: every voting district matches but Newark Central Ward 41.
- **Atlantic**: the State's layer has the lines from before 2022, so the districts are assembled from voting districts, by the race each one voted in (2024–2026).

And the state's districts against the official lists of towns in each:

- **Legislative**: every town and county matches the Legislature's own list. Only Newark and Jersey City are split.
- **Congressional**: every town matches the official Nov 2026 results but Seaside Heights. They list 343 of its votes under District 2; the State's map, the Census's, and the 2024 results have all of it in District 4, as here.

Earlier maps' congressional districts come from the Census: its archived 106th-Congress shapefile for the 1992 map, and TIGERweb's 111th- and 116th-Congress layers for the 2002 and 2012 maps. Their lines don't quite meet today's town lines, so an overlap with one counts only if it's more than 0.3 km² 200 m inside the district (Kearny Ward 4 and part of Jersey City Ward D fall under that). There are no public boundaries here yet for the 1972, 1982 and 1984 maps. The site's outlines of earlier maps are in [`/geo/areas-past.json`][past outlines], loaded only on pages that show them.

Towns and wards outside Hudson aren't in the DB, so a point there gets county, state and federal officials only. The site's [address lookup][look up who represents an address] geocodes with the State's [address finder], called from the visitor's browser: addresses don't pass through our server, and the page's URL has only the coordinates.

## Data

For New Jersey, including changes already known for January 2027:

- **State**: the governor, lieutenant governor, and all 120 legislators, with their leadership titles (as of 2026-12-20), and all 454 people who have sat in the Legislature since 1992, on the districts as drawn at the time, from its rosters, daily digests and journals; the attorney general, the commissioner of transportation and the treasurer, with every holder back to 1877, 1966 and 1949; and the governors back to 1845, who appointed most of the officials here.
- **Authorities**: NJ TRANSIT's and the Turnpike Authority's boards, seat by seat as their statutes define them, and their chief executives; the Port Authority of New York and New Jersey's twelve commissioners and executive director, with New York's governors (back to 1823), who appoint its six (as of 2026-12-29). All three boards' past members, officers and chief executives too: NJ TRANSIT's since its first meeting in December 1979, the Turnpike's since 1949, the Port Authority's since 1921, with the gaps in each file's notes. The Port District's outline is computed from the compact's points: an address in it (all of Hudson, most of Essex and Union, parts of six more counties) gets the Port Authority. The Gateway Development Commission's seven commissioners and chief executive (as of 2026-12-30), listed for both states, since it has no district, and New York's transportation commissioners back to 1967, who appoint its New York members. The MTA's board (as of 2026-12-30), whose bridges and tunnels authority collects Manhattan's congestion toll: every chair since 1968, members since 2000, and executive directors since 1996, listed for its Metropolitan Commuter Transportation District (New York City and the seven counties north and east), which no New Jersey address is in.
- **Congress**: both senators and all 12 representatives (as of 2026-12-20), and everyone who has held those seats since 1973, on the districts as drawn at the time, from [congress-legislators] (CC0).
- **Counties**: all 21 counties' commissioners, executives and sheriffs (as of 2026-12-16), and their clerks and surrogates, and Essex's and Hudson's registers of deeds (as of 2026-12-29). Their prosecutors, appointed by the governor with the Senate's consent (as of 2026-12-29), and every past prosecutor and acting prosecutor found, back to the 1820s–1870s; most counties have none for about 1930–55, years the Senate Journals online skip and the Legislative Manuals (on HathiTrust) haven't been read for.
- **Towns**: the mayors and councils of Hudson County's 12 towns (as of 2026-12-19).
- **[Photos](#photos)** of 93 of them: everyone in Congress, the governor and lieutenant governor, 68 of the 120 legislators, and six other county and town officials.

See [`data/README.md`].

### Weekly updates

Every Monday, the [Rosters workflow] runs `electeds compare`, which lists where the seeds differ from the Legislature's roster and [congress-legislators] (and exits 3 if they do). If anything differs:

1. An agent ([its brief](.github/prompts/update.md)) finds out what happened, edits `data/`, and cites a source for each date. It leaves alone anything it can't confirm, or where the roster is the one that's behind.
2. A second agent ([its brief](.github/prompts/review.md)) checks every fact in that against the sources.
3. `electeds vet` checks that the update settles differences with the rosters and does nothing else: no past terms removed, nobody else's records touched.

The update becomes a [pull request][roster PRs] that explains each change. It's merged and deployed if both checks pass; otherwise it stays open, and the next run tries again. Nobody reviews these by hand, so if you spot a mistake, please open an issue or a pull request.

County and town officials have no roster to compare with, so they're updated as news of them comes up.

The agents run on the Claude Agent SDK (`electeds agent`, which needs `uv sync --extra agent`). They sign in to Claude with the run's GitHub identity rather than an API key: the repo variables `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID` and `ANTHROPIC_SERVICE_ACCOUNT_ID` name a Claude Console [federation rule][Claude WIF] that accepts only scheduled or manual runs of the workflow on `main`. Its subject pattern has to use GitHub's ID-qualified form, `repo:hudcostreets@134862678/electeds@1500862376:ref:refs/heads/main`. To check the sign-in alone, run the workflow by hand with "Only check that the agents can sign in to Claude" ticked.

## Legislative records

The Legislature's bills, roll calls and committee seats, from its [bulk downloads][njleg downloads]: for now the 2024–25 and 2026–27 sessions, and next back to 1988. They're in the `legislators` and `leg_*` tables ([`schema-leg.sql`]), with:
- every member's vote on every roll call, on the floor and in committee;
- every committee seat;
- every bill's history and sponsors, with the Legislature's own subject headings.

There are no scores, ratings or picks of "key votes", just the record. Endpoints and pages come next ([the spec][leg spec]).

- `electeds leg fetch -s 2024` mirrors a session's files into `build/njleg/`, and records each file's size, date and content hash in [`sources/njleg.yml`]. Without `-s`, it refreshes the sessions already there.
- `electeds leg mirror` copies each version of each file into the private R2 bucket `electeds-archive`, as `njleg/<path>/<sha256>`, so a file the Legislature changes or removes is still there.
- `electeds leg build` writes `build/leg.sql`, which rebuilds those tables; `pnpm leg:local` and `pnpm leg:remote` build and load it (remotely, writing only what changed: see [Deploying](#deploying)). The seed build leaves these tables alone.
- [`leg.yml`] fetches and mirrors every Tuesday, then rebuilds the tables and commits the manifest. A push that changes `electeds/leg.py` or `schema-leg.sql` rebuilds them too.
- `electeds leg bill 2024 S4834` prints a bill's history and its roll calls, with every member's vote.
- `electeds leg check` lists floor roll calls whose counts match no tally in the bill's history. So far that's 22 of 2,543; most are off by a vote or two in the Legislature's own records.

The Senate's nominations and confirmations since 2000 (every appointment it consents to: prosecutors, cabinet officers, authority boards) come from the JSON behind its [nominations page][senate nominations]: `electeds nominations 'Port Authority'` prints each matching nomination, oldest first, with the dates it was received and confirmed (or withdrawn), the nominee's name and residence, and the term ("to replace …, currently set to expire July 1, 2025"). `-n` filters by name, `-s 2024` takes one session, `-j` prints every action as JSON. It keeps each session's JSON in `build/nominations/`, and downloads the current session's again each time.

Each legislator is matched to `people` by the Roster Key in the roster page their term cites. The rest get a slug of their name, and the build lists any whose slug matches someone in `people`, so the match can be checked. So far that's only Nellie Pou, now in Congress.

## Local development

```bash
pnpm install
spd                    # Python venv (or: uv sync)
pnpm seed:local        # electeds build → build/seed.sql → local D1 (tables + rows)
pnpm worker            # API (`/api/`) and preview images, on http://localhost:7450; also the last `pnpm build` of the site
pnpm dev               # the site, live-reloading, on http://localhost:7451 (proxies to the Worker)
```

`electeds check` validates the seeds; `electeds changes` prints the changelog (`-n 3`: the last 3 commits); `pytest` and `pnpm test` run the tests. Re-run `pnpm seed:local` after editing `data/` or `schema.sql`; the changelog covers committed edits only.

The changelog loads every past commit's seeds with the current code, so a seed-format change must keep older commits loading (the build fails if they don't). It also needs full history: CI checks out with `fetch-depth: 0`, and `electeds build -H` skips the changelog where there's no clone.

After adding areas, run these two, in order:

1. `electeds boundaries` rewrites [`www/public/geo/boundaries/`] and its index from the State's and county's GIS layers. Downloads are cached in `build/boundaries/`; `-f` fetches them again, e.g. after a ward map changes. `electeds build` fails if an area has no boundary.
2. `electeds shapes -s <household-vehicles clone>/www/public/data` (needs [mapshaper]) rewrites [`www/public/geo/areas.json`], the simplified outlines behind the site's maps and preview images, from the layers [household-vehicles] builds from Census TIGER, NJOGIS ward lines and Hudson County GIS. An area it doesn't have (Atlantic's and Essex's commissioner districts) gets its boundary from step 1, simplified and cut to the shoreline; the Port District, which isn't New Jersey's alone, is cut to New Jersey's outline and New York's counties less open water (both from TIGERweb, downloaded to step 1's cache).

## Deploying

[`wrangler.toml`] declares everything deployed: the Worker, the site's files, the D1 binding, the two custom domains (wrangler creates their DNS records), and logs. CI ([`.github/workflows/ci.yml`]) tests every push; on `main` it runs `pnpm seed:remote` to load D1, then `pnpm run deploy` (build the site, `wrangler deploy`), then a smoke test. D1 goes first so that a new table is there before the Worker that reads it.

`electeds load seed --remote` (and `leg`) writes only what changed, since D1 bills every row written. A table whose content matches what it last loaded (recorded in D1's `load_meta`) is skipped; the rest are read back and diffed; a table whose definition changed is rebuilt, with the tables that reference it. `-n` prints what it would write; `-f` rebuilds every table. Row ids derive from natural keys (a term's seat, person and start), so one new row doesn't renumber the rest.

CI deploys once the repo has a Cloudflare API token (secret `CLOUDFLARE_API_TOKEN`) and the HCCS account id (variable `CLOUDFLARE_ACCOUNT_ID`). The token (account-owned, "electeds deploy") has, on the HCCS account: Workers Scripts Edit, D1 Edit, Account Settings Read; on the `hccs.dev` zone: Workers Routes Edit, DNS Edit, Zone Read.

To recreate from scratch (e.g. in another account): remove `database_id` from `wrangler.toml`, then `wrangler deploy` creates the D1 database and binds it; put its id back in `wrangler.toml` (`wrangler d1 list`), then `pnpm seed:remote`.

## Users

Projects that use this data. Being listed isn't an endorsement, and what they publish is their own.

- [household-vehicles]: pages for New Jersey's officials and the places they represent, from a snapshot of `data/` (in development).

Using it for something? Open a pull request to add it here.

## To do

See [`TODO.md`].

[household-vehicles]: https://github.com/hudcostreets/household-vehicles
[Rosters workflow]: .github/workflows/rosters.yml
[roster PRs]: https://github.com/hudcostreets/electeds/pulls?q=is%3Apr+head%3Aroster-update
[Claude WIF]: https://platform.claude.com/docs/en/manage-claude/wif-providers/github-actions
[Hono]: https://hono.dev
[look up who represents an address]: https://electeds.hccs.dev/find
[boundary index]: https://electeds.hccs.dev/geo/boundaries.json
[address finder]: https://geo.nj.gov/arcgis/rest/services/Tasks/NJ_Geocode/GeocodeServer
[mapshaper]: https://github.com/mbloch/mapshaper
[congress-legislators]: https://github.com/unitedstates/congress-legislators
[office types]: data/README.md#office-types
[appointed]: specs/done/appointed-offices.md
[photo rules]: data/README.md#photos
[Wikimedia Commons]: https://commons.wikimedia.org
[`data/`]: data
[`data/README.md`]: data/README.md
[`TODO.md`]: TODO.md
[`electeds/`]: electeds
[`electeds/paths.py`]: electeds/paths.py
[`electeds/boundaries.py`]: electeds/boundaries.py
[`src/index.ts`]: src/index.ts
[`src/api.ts`]: src/api.ts
[`src/locate.ts`]: src/locate.ts
[`src/og/`]: src/og
[`www/`]: www
[`www/public/geo/areas.json`]: www/public/geo/areas.json
[past outlines]: www/public/geo/areas-past.json
[`www/public/geo/boundaries/`]: www/public/geo/boundaries
[`schema.sql`]: schema.sql
[`wrangler.toml`]: wrangler.toml
[`.github/workflows/ci.yml`]: .github/workflows/ci.yml
[Time Travel]: https://developers.cloudflare.com/d1/reference/time-travel/
[njleg downloads]: https://www.njleg.state.nj.us/downloads
[senate nominations]: https://www.njleg.state.nj.us/senate-nominations
[leg spec]: specs/legislative-votes.md
[`schema-leg.sql`]: schema-leg.sql
[`sources/njleg.yml`]: sources/njleg.yml
[`leg.yml`]: .github/workflows/leg.yml
