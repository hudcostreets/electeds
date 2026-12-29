# To do

What's next, roughly in order. Agents keep this current: whoever finishes an item removes it in the same commit, and anything that comes up gets a line here.

## Data

- **Contact details**: office addresses, phones, emails and contact forms. Congress from [congress-legislators], legislators' district offices from the Legislature's `LEGBIO` export, county and town officials from their own sites. A flyer's "contact your officials" section needs these more than anything else here.
- **Past positions** ([spec][history spec]), phases 3–5:
  - 3: the Legislature since the 1991 map (the 1991, 2001 and 2011 maps' districts and shapes, rosters since 1996, Wikipedia and Wikidata before that). Today's legislators' `start` moves to 2024-01-09, as the House's did.
  - 4: Hudson's county commissioners (freeholders) before the 2022 map.
  - 5: earlier maps: congressional boundaries for the 1972, 1982 and 1984 maps (UCLA's shapefiles, if their license allows), and legislative maps before 1991, rebuilt from the apportionment lists.
- **Term starts** for county and town officials, most of whom have only the date a source confirmed them: from election results and swearing-in records.
- **Legislative records** ([spec][leg spec]): phase 2 (back to 1988), then phase 3 (endpoints and pages).
- **Photos** of the 52 legislators and the county and town officials without one: they need permission from the Legislature, the county and the towns ([who to ask][photo gaps]).

## Dated rechecks

- **After the January 2027 reorganization meetings**: the commissioners' chair and vice chair, council presidents, and the town winners taken from news reports.
- **After 2027-01-03**: Bioguide ids and official portraits for Mullock, Bennett and Hamawy.
- **January 2027**: Yvonne Lopez's successor (Assembly, District 19).
- **Monday 2027-01-04**: the first weekly roster check likely to find differences ([workflow]).

## Site and API

- **Hover cards** over people's and places' links (photo, office, time in office; a small map), on `tk-tooltip`'s `HoverCard` once tk has it ([tk spec][hover-card]).
- **Which part a district covers**: on a county or town page, the towns each overlapping district takes in ("District 29: East Newark, Harrison"), so a senator who represents a sliver of the county isn't a mystery.
- **A county filter on the statewide table** (`/nj?view=table`, 413 rows): pick a county to get its page's table, everyone who represents any of it.
- A missing `/photos/<id>.jpg` returns the site's HTML with a 200, not a 404.

[congress-legislators]: https://github.com/unitedstates/congress-legislators
[history spec]: specs/person-links-and-history.md
[leg spec]: specs/legislative-votes.md
[photo gaps]: specs/done/headshots-second-pass.md
[workflow]: .github/workflows/rosters.yml
[hover-card]: https://github.com/hudcostreets/tk/blob/main/specs/hover-card.md
