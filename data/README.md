# Seed files

These YAML files are the source of truth for the electeds DB. `electeds build` checks them and renders `build/seed.sql`, which rebuilds D1 (tables and rows); `pnpm seed:local` / `pnpm seed:remote` build and load it. Edit here, run `electeds check`, rebuild; never edit D1 directly. A new area also needs a boundary and an outline: see [Local development].

Layout: one file per jurisdiction, under its state FIPS: `34/state.yml`, `34/counties/017-hudson.yml`, `34/munis/3401736000-jersey-city.yml`, …

## Format

```yaml
area:                     # the jurisdiction this file covers
  id: '34017'             # Census GEOID (quote it: YAML would read it as a number)
  kind: county
  name: Hudson County
  parent: '34'
as_of: 2026-12-16         # terms with no `start` were confirmed in effect on this date
basis: official           # default for this file's terms: official | secondary
sources:                  # consulted for the file as a whole; terms that list none inherit these
- https://…
notes: |-                 # research notes, kept here only (not loaded into D1)
  …
areas:                    # non-Census areas that seats are elected from; `parent` defaults to `area.id`
- id: 34017-commissioner-district-5
  kind: commissioner_district
  name: Hudson County Commissioner District 5
  boundary_url: https://…/FeatureServer/4
  boundary_current: true  # true: the source has the lines in effect; false: stale; omit if unknown
offices:
- id: 34017-commissioner
  type: county_commissioner
  name: Hudson County Board of County Commissioners
  seats:                  # omit for one seat representing the whole jurisdiction (sheriff, executive)
  - id: district-5        # local; the seat's DB id is '<office id>-<id>'
    label: District 5
    area: 34017-commissioner-district-5   # default: `area.id`
  - id: at-large
    label: At-large
    members: 4            # interchangeable seats elected countywide
  terms:
  - name: Anthony L. Romano
    seat: district-5      # required when the office lists seats
    party: D
    end: 2027-01-01       # exclusive: the successor's first day
    roles:                # officer roles on the body, usually chosen each January
    - role: director      # director | deputy_director | mayor | deputy_mayor; omit for a title with no normalized role
      title: Chair
      end: 2027-01-01
  - name: Ron Bautista
    seat: district-5
    party: D
    start: 2027-01-01
```

Other term keys:
- `person`: explicit person id, when the name's slug would collide with someone else's or a name is spelled differently across files. By default the id is the name's slug (quoted nicknames and diacritics dropped: `William "Bill" O'Dea` → `william-odea`). A person's `name` must match everywhere it appears.
- `observed`: a date the term was confirmed in effect. Defaults to `as_of` when there's no `start` and the term hadn't ended by then.
- `basis`, `sources`, `notes`: override the file's.

A term needs at least one of `start`, `end` or `observed`. Dates are `YYYY-MM-DD`, and windows are half-open: `[start, end)`.

### Towns

- `area.id` is the 10-digit county subdivision GEOID, `kind: muni`. Wards are `<geoid>-ward-<x>` (lowercase), `kind: ward`.
- A directly elected mayor is their own office (`<geoid>-mayor`, `type: mayor`), beside `<geoid>-council` (`type: municipal_council`).
- A mayor chosen by the body from its own members is a role on it: `{role: mayor, title: Mayor}`. That's every commission town (`<geoid>-commission`, `type: municipal_commission`) and council-manager towns like Weehawken.
- A council president is `{role: director, title: Council President}`.
- `party` is set only where the election is partisan. The file's `notes` give the form of government and when each seat is next up.
- `start` is the first day of continuous service in the seat, across re-elections.

`people.yml` (optional, at the top of `data/`) holds per-person attributes, keyed by person id: `bioguide_id`, `ballotpedia`, `wikidata`, `photo_url`, `photo_credit`, `notes`.

## Checks

`electeds check` (also run by `build`) fails on: unknown keys, bad dates, duplicate ids, dangling area / seat references, a person id used with two different names, and any seat holding more people than its `members` on a date when one of its terms takes effect.

## Contents

- `34/munis/*.yml`: the mayors and councils (or commissions) of Hudson County's 12 towns, with ward districts where they have them, as of 2026-12-19, including people taking office 2027-01-01. Weehawken, and the four people newly elected in Kearny and Harrison, are `basis: secondary`: the township's site and the county's certified results refuse automated access.
- `34/counties/*.yml`: all 21 NJ counties' commissioners, county executives (5 counties) and sheriffs, as of 2026-12-16, including people taking office 2027-01-01. Bootstrapped from household-vehicles@`b58a7e8` (`data/officials/nj_county_officials.json` and its README, which lists the research gaps), then hand-edited. Counties whose rosters couldn't be checked against the county's own site are `basis: secondary`: Atlantic, Mercer, Middlesex, Passaic, Somerset, Warren.

[Local development]: ../README.md#local-development
