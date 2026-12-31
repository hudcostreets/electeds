# To do

What's next, roughly in order. Agents keep this current: whoever finishes an item removes it in the same commit, and anything that comes up gets a line here.

## Data

- **Contact details** ([spec][contacts spec]): Hudson's seven new officials after they take office on 2027-01-01; then phase 3, the other 20 counties' executives, commissioners and sheriffs. The weekly roster check could regenerate the Legislature's and Congress's.
- **Past positions** ([spec][history spec]), phases 4–5 (3, the Legislature since 1992, is done):
  - 4: Hudson's county commissioners (freeholders) before the 2022 map.
  - 5: earlier maps: congressional boundaries for the 1972, 1982 and 1984 maps (UCLA's shapefiles, if their license allows), and legislative maps before 1991, rebuilt from the apportionment lists.
- **The Legislature's history** (`sources/legislature-history.yml`): about 50 mid-session dates rest on Wikipedia alone or on sources a day or two apart (each entry's notes say so); the Senate and Assembly journals could settle them. Ten former legislators have no Wikidata item found (Coutinho, Zisa, Warsh, Eulner, Merkt, Lampitt, Talmadge, Tom Smith, Robert L. Brown, John Casey).
- **Term starts** for county and town officials, most of whom have only the date a source confirmed them: from election results and swearing-in records.
- **Appointed offices** ([spec][appointed spec]): phases 1 (the Attorney General and the 21 county prosecutors), 2 (NJ Transit's and the Turnpike Authority's boards), 3 (the Port Authority's board, with New York's side) and 4 (the Gateway Development Commission) are done; the Port District's outline is computed from the compact's points (2026-12-30). Phase 5, the MTA board, and 6, every past holder of these offices as far back as sources go, are done too (2026-12-30). The two-state area's preview card (`/og/ny-nj.png`) has no map, so its left half is empty: a map of both states, or the list across the whole card.
- **Gaps in the appointed offices' history** (phase 6 of [the spec][appointed spec]): most counties' prosecutors for about 1930–55, from the Legislative Manuals of 1923–63 (HathiTrust, which a person would have to read); the Turnpike's board for 1988–96; NJ TRANSIT's Governor's representatives before 1994, and Edward J. Borrone's and Eva Lerner-Lam's terms, from the Senate Journals of 1988, 1989, 1992 and 1995–99 if they turn up; New York's confirmation dates, from nysenate.gov's transcripts (the Port Authority's, the GDC's and the MTA's members); the MTA's members who left before 2000 and executive directors before 1996.
- **Legislative records** ([spec][leg spec]): phase 2 (back to 1988), then phase 3 (endpoints and pages).
- **Photos** of the 52 legislators and the county and town officials without one: they need permission from the Legislature, the county and the towns ([who to ask][photo gaps]).

## Dated rechecks

- **After the January 2027 reorganization meetings**: the commissioners' chair and vice chair, council presidents, and the town winners taken from news reports.
- **After 2027-01-03**: Bioguide ids and official portraits for Mullock, Bennett and Hamawy.
- **January 2027**: Yvonne Lopez's successor (Assembly, District 19).
- **Gloucester County Clerk**: Frank J. DiMarco, confirmed by the Senate 2026-12-18, once his swearing-in is reported; it also ends his seat on the county board.
- **After 2027-01-01**: the clerks and surrogates taking office (Atlantic, Bergen, Monmouth, Sussex, Union), whose `start` is the statutory date; Sussex's replacement for Commissioner Carney.
- **Flag nominations weekly**: the weekly roster check could list new Senate nominations and confirmations for the appointed seats here (the `Position` field reads "to be Hudson County Prosecutor"), from what `electeds nominations` and `electeds leg` already read ([the spec's Freshness section][appointed spec]).
- **Prosecutor renominations awaiting the Senate**: Robeson (Hunterdon; out of committee 2026-12-10), Carroll (Morris), MacAulay (Camden) and Telsey (Salem). On confirmation, set `nominated`, `confirmed` and `expires`. MacAulay's and Telsey's terms end around the turn of 2027 (from their 2021 confirmation or oath); when that's settled, set `expires`, which makes them holdovers if it has passed. The Senate's nominations list (njleg.state.nj.us/senate-nominations) has every date.
- **Authority boards** (`data/34/authorities/`): Senate nominations to NJ TRANSIT (Kiabi Carson's term ended 2026-12-06; two Senate-confirmed seats are vacant) and to the Turnpike (Gravino's and Maldonado-Ramírez's terms have ended; the Senate President's seat is vacant). Reappointments of NJ TRANSIT's labor members (four-year terms from April 2022) and Shanti Narra (announced to June 2024). The date Priya Jain became acting commissioner (between 2026-01-28 and 2026-02-11; `observed` until then).
- **The Port Authority** (`data/nynj/port-authority.yml`): the December 17, 2026 officer elections (O'Toole, Lynford, Garcia) take effect after the governors' review, expected to end January 5, 2027. Nominations for the holdovers' seats: McCabe (New Jersey; term ended 2026-07-01), Lynford, Eve and LaBarbera (New York; ended 2019, 2020, 2022). New York's confirmation dates, when nysenate.gov can be read (a person, or the Open Legislation API with a key). Garcia's start (2026-02-09) is from news reports.
- **The Gateway Development Commission** (`data/nynj/gateway.yml`): a permanent CEO (Catherine Rinaldi is acting since 2026-12-29, during a national search). A nomination for Herlinsky's seat, whose term ended 2026-12-17. New York's members' confirmation dates and term ends (each ends May 1, by ch.108 § 5(d)), and when Grewal-Virk's 2025 and Braz's terms end, when a source gives them.
- **The MTA** (`data/36/authorities/mta.yml`): nominations for Nassau's seat (vacant since David S. Mack withdrew 2026-06-04) and the Transit Workers' non-voting seat (John Samuelsen resigned 2026-11-25); the exact days of the June 2026 confirmations (Hartzog, Sadik-Khan, Rand, O'Donnell), from mta.info's releases or nysenate.gov, which a person would have to read.
- **Monday 2027-01-04**: the first weekly roster check likely to find differences ([workflow]).

## Site and API

- **Which part a district covers**, on the page itself: a county or town page's list of overlapping districts could say which of its towns each takes in ("District 29: East Newark, Harrison"), as each district's hover card does, so a senator who represents a sliver of the county isn't a mystery.
- **A county filter on the statewide table** (`/nj?view=table`, 413 rows): pick a county to get its page's table, everyone who represents any of it.
- A missing `/photos/<id>.jpg` returns the site's HTML with a 200, not a 404.

[contacts spec]: specs/contacts.md
[history spec]: specs/person-links-and-history.md
[appointed spec]: specs/done/appointed-offices.md
[leg spec]: specs/legislative-votes.md
[photo gaps]: specs/done/headshots-second-pass.md
[workflow]: .github/workflows/rosters.yml
