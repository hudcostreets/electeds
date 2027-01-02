# Seed files

These YAML files are the source of truth for the electeds DB. `electeds build` checks them and renders `build/seed.sql`, which rebuilds D1 (tables and rows); `pnpm seed:local` / `pnpm seed:remote` build and load it (remotely, writing only what changed). Edit here, run `electeds check`, rebuild; never edit D1 directly. A new area also needs a boundary and an outline: see [Local development].

Layout: one file per jurisdiction (three for the state), under its state FIPS: `34/state.yml`, `34/legislature.yml`, `34/congress.yml`, `34/counties/017-hudson.yml`, `34/munis/3401736000-jersey-city.yml`, … Past holders of offices are in `34/history/`, generated (see [History](#history)).

## Format

```yaml
area:                     # the jurisdiction this file covers; or just its id (`area: '34'`), if another file defines it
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
  geoid: '…'              # Census GEOID, for a district that has one (a state, county or town's is its id)
  boundary_url: https://…/FeatureServer/4
  boundary_current: true  # true: the source has the lines in effect; false: stale; omit if unknown
  covers: ['34']          # for an area with no boundary: the places wholly inside it, so an address there finds
                          # the area's officials
  start: 2023-01-03       # for districts that get redrawn: the day officials elected on this map took office; an
                          # earlier map's districts also have `end`, the day the next map's took office
offices:
- id: 34017-commissioner
  type: county_commissioner
  name: Hudson County Board of County Commissioners
  seats:                  # omit for one seat representing the whole jurisdiction (sheriff, executive); `members: 2` on the office if two hold it (U.S. Senate)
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
- `observed`: a date the term was confirmed in effect; without a `start`, the earliest such date known (the term counts from it). Defaults to `as_of` when there's no `start` and the term hadn't ended by then.
- `basis`, `sources`, `notes`: override the file's.

A term needs at least one of `start`, `end` or `observed`. Dates are `YYYY-MM-DD`, and windows are half-open: `[start, end)`. Where a source gives only the month or year (older appointees, often), write `YYYY-MM` or `YYYY`: it counts as the first day of that month or year, and the site shows only what's known ("Jun 1934", "1934"). A term on a district with dates must fall within them.

An office entry with no `type` adds seats and terms to an office another file defines, by its `id`.

The DB derives each term's `since`, the start of unbroken service in the office: terms in the same office up to 31 days apart join up, across seats and parties.

### Appointed offices

Seats are elected unless their office (or the seat itself) says otherwise:

```yaml
- id: 34-attorney-general
  type: attorney_general
  name: Attorney General of New Jersey
  selection: appointed          # elected (default) | appointed | ex_officio | hired
  appointed_by: 34-governor     # the office whose holder fills the seat (for `hired`, the board that hires); on a
                                # seat, `null`: someone outside the database, whom the seat's label names (Amtrak)
  confirmed_by: 34-state-senate # the body that must consent; omit if none
  terms:
  - name: Jennifer Davenport
    start: 2026-01-20
    confirmed: 2026-02-24
    expires: 2030-01-15         # when the fixed term ends; appointees often serve past it, until a successor takes office
```

Two more kinds of seat, for authorities' boards (`data/34/authorities/<slug>.yml`):
- `selection: ex_officio`, `ex_officio: 34-transportation-commissioner`: held by whoever holds that office. Its terms are listed like any other (so they can carry roles, like a board's chair), and the check requires that the holder hold that office for the whole term.
- `selection: hired`, `appointed_by: 34-nj-transit-board`: a chief executive the board chooses.

Bodies New Jersey shares with New York are in `data/nynj/<slug>.yml`. One with no district, the Gateway Development Commission, is listed for both states together: area `nynj` (`kind: states`, path `ny-nj`), which `covers` both. The Port Authority's area is the Port District (`kind: port_district`, no parent), whose outline `electeds boundaries` computes from the compact's points; and its seats are `new-jersey` and `new-york`, six each, appointed by each state's governor with its senate's consent. The MTA's board is in `36/authorities/mta.yml`, for its Metropolitan Commuter Transportation District (`36-mctd`, `kind: transportation_district`, under New York), whose outline is its twelve counties' (`MCTD_COUNTIES` in `electeds/boundaries.py`). Its governor appoints every member with the Senate's consent; whoever recommends a seat (the Mayor, a county executive, a rider council, a union) is in its label. New York (`36/state.yml`) has only the offices that appoint or confirm members of the shared bodies and the MTA's: its governor, with the governors back to 1823; its Commissioner of Transportation, who appoints the Gateway Development Commission's New York members, back to the department's start in 1967; and the State Senate, which has no terms here.

A board's seats are listed on the site in the order the file gives them, after its chair and vice chair.

A role belongs to a person and an office, not to one of their terms: one held across a reappointment (a chairman renominated "to succeed himself") is written once, on either term, and the check rejects the same role twice at once.

Term keys for appointees:
- `nominated`, `confirmed`: dates, where known.
- `expires`: the scheduled end of the term. A holder still in office after it is a holdover.
- `acting: true`: holds the seat without the regular appointment: an acting county prosecutor, designated by the attorney general.
- `appointed_by`: who put this holder there, if not the seat's `appointed_by`: `34-attorney-general` for an acting prosecutor, or `34-governor` for a vacancy in an elected seat filled by appointment (a lieutenant governor).

The DB derives each appointee's appointer: whoever held the appointing office on the day they were nominated, else confirmed, else took office (for an acting holder, only if their term names `appointed_by`). For a date known only to its month or year, the appointer is credited only if one person held the office for all of it. That's why past governors are in `34/state.yml`. Which appointed offices are in the database, and why, is in [the spec][appointed spec].

### Office types

| `type` | title |
|---|---|
| `governor`, `lieutenant_governor`, `attorney_general` | Governor of New Jersey, … |
| `state_senate`, `state_assembly` | New Jersey State Senator, New Jersey Assembly Member |
| `us_senate`, `us_house` | U.S. Senator from New Jersey, U.S. Representative from New Jersey |
| `county_executive`, `county_commissioner`, `sheriff` | Hudson County Executive, … |
| `county_clerk`, `county_surrogate`, `county_register` | the office's `name`: Hudson County Clerk, Essex County Register of Deeds and Mortgages |
| `county_prosecutor` | Hudson County Prosecutor ("Acting …" while `acting`) |
| `state_cabinet` | the office's `name`: Commissioner of Transportation, State Treasurer |
| `authority_board`, `authority_executive` | the office's `name` (and the seat's `label`): NJ TRANSIT Board of Directors, Public member |
| `mayor`, `municipal_council`, `municipal_commission` | Mayor of Hoboken, … |

A new type needs a title and a place in the order, in [`src/terms.ts`].

### State and Congress

- Districts are `34-ld-<n>` (`kind: legislative_district`) and `34-cd-<n>` (`kind: congressional_district`), with the Census's number for them as `geoid`. It can't be the id: Legislative District 33 and Salem County are both `34033`.
- Each legislative district elects one senator and two Assembly members (one seat, `members: 2`).
- Leadership titles are `roles`, worded as on the Legislature's roster; the Senate President and Assembly Speaker are `role: director`, and their Pro Tempores `role: deputy_director`.
- A member of Congress's `name` is the one they run under.
- Districts are redrawn after each census. An earlier map's district is its own area, its id and seat ending in the year of that map's first election (`34-cd-4@1992`, seat `district-4@1992`), with `start` and `end`. Today's districts have `start`, and today's members' terms start no earlier than it: their service on earlier maps is in `history/`.

### Towns

- `area.id` is the 10-digit county subdivision GEOID, `kind: muni`. Wards are `<geoid>-ward-<x>` (lowercase), `kind: ward`.
- A directly elected mayor is their own office (`<geoid>-mayor`, `type: mayor`), beside `<geoid>-council` (`type: municipal_council`).
- A mayor chosen by the body from its own members is a role on it: `{role: mayor, title: Mayor}`. That's every commission town (`<geoid>-commission`, `type: municipal_commission`) and council-manager towns like Weehawken.
- A council president is `{role: director, title: Council President}`.
- `party` is set only where the election is partisan. The file's `notes` give the form of government and when each seat is next up.
- `start` is the first day of continuous service in the seat, across re-elections.

## People

`people.yml`, at the top of `data/`, holds per-person attributes, keyed by person id: `known_as`, `last_name`, `bioguide_id`, `ballotpedia` (the page name, e.g. `Craig_Guy`), `wikidata`, `wikipedia` (the English article's title), their accounts elsewhere, `notes`, and a photo.

- `electeds links` fills in `wikipedia` and `ballotpedia` from each person's Wikidata item, keeping (and listing) any value already there that differs.
- `electeds wikidata-search` searches Wikidata for the items of people who have none, and prints the people it finds with the positions they held. Match them by office and place, not by name: namesakes abound. It records who was searched for, and when, in `sources/wikidata-search.yml`, so they aren't searched again (`-a` searches everyone).

`known_as` is the name someone goes by, where it isn't their name without middle initials, "Jr." and the like, with a quoted nickname for the first name (`Declan J. O'Scanlon, Jr.` → Declan O'Scanlon; `William "Bill" O'Dea` → Bill O'Dea). Lists call them by it and their page is at its slug (`/declan-oscanlon`), unless someone else goes by the same name: then both pages are at their ids and lists give full names (`electeds/paths.py`). A person's id is also a path to their page, so it can't be a top-level area's path or one of the site's (`changes`, `find`, …).

### Accounts elsewhere

`x`, `bluesky`, `instagram`, `facebook`, `threads`, `tiktok`, `youtube` and `linkedin` each hold a handle, or a list of them (official account first): the part of the account's URL after the platform's domain, without a leading `@` (`x: [SenBooker, CoryBooker]`, `bluesky: corybooker.com`, `linkedin: corybooker` for `linkedin.com/in/corybooker`). YouTube's is the channel's id (`UC…`) or its `@handle`. [`electeds/socials.py`] checks each one's form.

Only accounts someone uses in public life belong here: as an official, a candidate or a public figure, not a private profile. `electeds socials fetch` adds those on each person's Wikidata item, and, for members of Congress, their official accounts from [congress-legislators]; it only adds, keeping what's there first. An account found some other way needs a page that links to it as theirs, in `socials_sources`: their page on a government site, their office's, their campaign's, or their party's or caucus's page for them. Accounts of a whole ticket or district office, of their office or department, or of their business aren't theirs; `electeds socials add <file>` adds such findings (person id → platform → handles, with `sources`), checking each handle's form.

`last_name` is for short labels. Set it only where it isn't the last word of the name, leaving out "Jr." and the like (`Watson Coleman`, `Van Drew`).

### Photos

A photo needs the first four of these:

- `photo_url`: the photo. For one on Wikimedia Commons that's wider than 960 pixels, its 960-pixel preview.
- `photo_source`: the page the photo and its license are on.
- `photo_credit`: who took it, or whose it is.
- `photo_license`: `public domain`, `CC0`, `CC BY` or `CC BY-SA` with its version, or `NJ.gov` (the State [lets anyone copy][NJ.gov terms] what's on its site).
- `photo_crop`: the part to show, `[left, top, width, height]` in pixels of `photo_url`, 4 wide to 5 high. Leave room above the hair, and put the face in the top square: some sites crop that to a circle. Without it, the middle is used, from the top.

Then run `electeds photos`, which writes everyone's crop to `www/public/photos/<person id>.jpg` (320×400, or smaller if the original is), and commit those too. `electeds build` fails if any are missing or left over.

Before adding one:

- **Check that it's them.** The caption, or the agency that posted it, has to say so. A matching name isn't enough: North Bergen's commissioner Nick Sacco Jr. isn't the Nick Sacco in the photos on Commons.
- **Check the license at its source.** Commons pages are sometimes wrong: some call the Legislature's own portraits public domain, and its site says all rights reserved.
- **Use one that's fair to them**: their face is visible, eyes open, and recent if there's a choice. Prefer an official portrait. No photo is better than a bad one.

## Contacts

`34/contacts/` holds public contact details: one file per county, for its officials and its towns' (`017-hudson.yml`), `state.yml` for the Governor and Lieutenant Governor, and two generated files, `legislature.yml` (`electeds contacts legislature`: district offices from the Legislature's bulk export, bio pages and contact forms from its roster page) and `congress.yml` (`electeds contacts congress`, from [congress-legislators]). Don't edit the generated ones by hand.

```yaml
checked: 2026-12-29        # when these were last checked against their sources
sources:                   # for entries that list none
- https://www.hcnj.us/directory/
contacts:
- office: 34017-commissioner      # the body's own: its page, its clerk
  web: https://www.hcnj.us/countycommissioners/
  locations:
  - label: Clerk of the Board
    address: 567 Pavonia Avenue, First Floor, Jersey City, NJ 07306
    phone: (201) 795-6001
- office: 34017-commissioner
  person: kenneth-kopacz           # someone's, while they hold the office
  web: https://www.hcnj.us/countycommissioners/bio-kenneth-kopacz/
  email: kkopacz@hcnj.us
  form: …                          # a web contact form
  locations:                       # label, address, phone, fax: any of them, but an address or a phone
  - phone: (201) 795-6001 ext. 6008
  sources:
  - https://www.hcnj.us/countycommissioners/bio-kenneth-kopacz/
```

- **Only what the government publishes** (or Congress's data) for reaching the official or office: their page on its site, an official email, a contact form, office addresses and phones. If a town's site lists a council member's mobile or personal email for reaching them, that counts, with a comment saying so. Nothing from campaign sites, social media or directories, and no guessed addresses (`first.last@town.gov` because a colleague's looks like that).
- **Each value has a source**: the entry's `sources`, else the file's.
- A number shared by everyone (the town hall's main line) goes on the body's entry, not on each person's.
- Phones are written `(201) 795-6001`, with any extension as ` ext. 6008`.
- Contacts are keyed by office and person, so they follow someone across seats and drop out of the site when they leave. The loader checks that the office exists and that the person has held it.

## History

`34/history/` holds past holders of offices, on the districts as drawn when they served. Don't edit it by hand: change the generator and rerun it.

- `congress-<year>.yml`, one per map of New Jersey's congressional districts since 1972: the map's districts (with boundary sources, for 1992 on) and everyone elected on it; `congress-2022.yml` has only those on today's map who have left. `us-senate.yml`: the state's senators since 1973, but for those in office.
- `electeds history congress` writes them from [congress-legislators] (CC0), with corrections in [`electeds/history.py`] where it's wrong (each cited in the file's notes). It also adds Bioguide and Wikidata ids to `people.yml`, and moves today's House members' `start` in `congress.yml` to their first day on today's map.
- `legislature-<year>.yml`, one per map of the Legislature's districts since 1991 (the 1991, 2001 and 2011 maps): the map's 40 districts, with boundary sources, and everyone who sat on it since 1992, a term for each unbroken stretch in one seat with one party; `legislature-2023.yml` has only those on today's map who have left.
- `electeds history legislature` writes them from the Legislature's rosters and [`sources/legislature-history.yml`]. The rosters are the bulk downloads' `ROSTER` tables for each session since 1996–97 (`electeds history rosters` fetches them; `sources/njleg-rosters.yml` and `sources/njleg.yml` list them with checksums), and the curated file has the rest, each entry with its sources: the 1992–93 and 1994–95 rosters; the days members joined or left mid-session, from the Legislature's daily digests (online since 2001), news and Wikipedia; members who changed party mid-session; and which roster spellings are the same person, and which legislators are people already here in another office. The generator refuses to write while a seat holds more members than it has on some day, or someone a roster says left has no end. It also moves today's members' `start` in `legislature.yml` to their first day on today's map.
- `electeds history wikidata` adds legislators' Wikidata items to `people.yml`, matching Wikidata's statements that someone held a seat (same name, house and district, overlapping dates), and lists those it can't settle; `electeds links` then adds their Wikipedia and Ballotpedia pages.
- Hudson County's commissioners before the 2022 map are next.

## Checks

`electeds check` (also run by `build`) fails on: unknown keys, bad dates, duplicate ids, contacts without a source or with a malformed phone, email or link, or for someone who never held the office, a photo without its source, credit and license, two areas of a kind with the same GEOID, dangling area / seat references, a person id used with two different names, and any seat holding more people than its `members` on a date when one of its terms takes effect.

`electeds compare` checks the Legislature and Congress against their published rosters. It runs [every week], and agents settle any differences it finds.

## Contents

- `34/state.yml`: the governor and lieutenant governor, as of 2026-12-20.
- `34/legislature.yml`: the 40 legislative districts, and all 120 senators and Assembly members with their leadership titles, as of 2026-12-20. Their start dates are from the Legislature's records, or from Wikipedia for three who took office mid-term before those go online (Rumpf, Sarlo, Singer).
- `34/congress.yml`: the 12 congressional districts, and New Jersey's senators and representatives, as of 2026-12-20, including the three taking office 2027-01-03.
- `people.yml`: Wikidata ids for all of those but one and for 13 of Hudson's county and town officials, Bioguide ids for Congress, and photos of 96 people (everyone in Congress, the governor and lieutenant governor, 69 of the 120 legislators, and eight other county and town officials); [`specs/done/headshots.md`] lists who's missing, and why. Also accounts elsewhere for 250 people (711 in all, 2027-01-02), from Wikidata, Congress's data, and the pages of theirs listed in `socials_sources`: 100 of the 119 legislators, 55 of the 203 elected county officials, 20 of the 84 Hudson town officials.
- `34/munis/*.yml`: the mayors and councils (or commissions) of Hudson County's 12 towns, with ward districts where they have them, as of 2026-12-19 (Weehawken 2026-12-29), including people taking office 2027-01-01. The four people newly elected in Kearny and Harrison are `basis: secondary`: the county's certified results refuse automated access.
- `34/contacts/`: contact details for the Legislature and Congress (generated, 2026-12-29), the Governor and Lieutenant Governor (`state.yml`), Hudson County's officials and its towns' (2026-12-29; Hoboken's re-read 2027-01-02 on the city's new site, and the county's six new officials added then), and every other county's (2027-01-02): each board of commissioners (its clerk), and 140 of the 203 elected county officials in office, as their counties publish them. Weehawken's site and the Governor's pages refuse some automated requests, so they were read in a browser. Still missing:
  - counties whose sites refuse automated requests, to read in a browser: all of Camden's and Mercer's officials, Atlantic's commissioners, Middlesex's and Passaic's commissioners (their files have only page addresses and the clerks' offices), Somerset's (page addresses only) and Warren's commissioners;
  - officials the county's or town's site doesn't list yet: new commissioners in Burlington (Chebra), Cape May (Bashaw), Cumberland (four), Essex (five), Monmouth (Tanner, Ugarte), Morris (Russo) and Salem (Hassler), and the four new council members in Harrison and Kearny.
- `34/authorities/*.yml`: NJ TRANSIT's and the Turnpike Authority's boards and chief executives, as of 2026-12-29.
- `36/state.yml`, `nynj/port-authority.yml`: the Port Authority's twelve commissioners, its chairman and vice chairman, and its executive directors since 2017, with New York's governors and Senate, as of 2026-12-29. Members and dates come from the Authority's board pages and minutes, the New Jersey Senate's nominations list, and the New York Governor's releases; New York's Senate site refuses automated requests, so New York's confirmation dates are bounded by its committee agendas and the Governor's releases, and only the terms' starts are given. The Port District has no published map; by the compact's coordinates (N.J.S.A. 32:1-3) Hudson is the one New Jersey county wholly inside it, so it `covers` Hudson only.
- `34/counties/*.yml`: all 21 NJ counties' commissioners, county executives (5 counties) and sheriffs, as of 2026-12-16, including people taking office 2027-01-01. Bootstrapped from household-vehicles@`f75b2fd` (`data/officials/nj_county_officials.json` and its README, which lists the research gaps), then hand-edited. Counties whose rosters couldn't be checked against the county's own site are `basis: secondary`: Atlantic, Mercer, Middlesex, Passaic, Somerset, Warren. Each county's clerk and surrogate, and the registers of deeds in Essex and Hudson (every other county has merged that office into the clerk's, N.J.S.A. 40A:9-80), were added 2026-12-29, with each term's own sources and `basis`. A `start` with no reported oath is the statutory one, January 1 after the election (N.J.S.A. 40A:9-63.1, 2B:14-1, 40A:9-83; for a clerk, January 2 when January 1 is a Sunday).

[every week]: ../README.md#weekly-updates
[congress-legislators]: https://github.com/unitedstates/congress-legislators
[`electeds/history.py`]: ../electeds/history.py
[`sources/legislature-history.yml`]: ../sources/legislature-history.yml
[NJ.gov terms]: https://www.nj.gov/nj/legal.shtml
[`specs/done/headshots.md`]: ../specs/done/headshots.md
[Local development]: ../README.md#local-development
[`src/terms.ts`]: ../src/terms.ts
[appointed spec]: ../specs/done/appointed-offices.md
[`electeds/socials.py`]: ../electeds/socials.py
