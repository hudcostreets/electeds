# Wikipedia and Ballotpedia links, and past positions, for every person

From the Cars Don't Fit site, 2026-12-23. Each official there has a page ("What Joel A. Brooks's constituents have spent on cars since Brooks took office") built from this project's people and terms. Two things would make those pages much more useful, and both belong here rather than in each consuming site.

## 1. Links to Wikipedia and Ballotpedia

`people` already has `ballotpedia` (filled for the 15 members of Congress) and `wikidata` (139 people). Add `wikipedia` (the English Wikipedia article title), and fill both for everyone who has a page.

- **From Wikidata first.** For the 139 QIDs, one batched `wbgetentities` call (`props=sitelinks|claims`) gives the `enwiki` sitelink and the Ballotpedia ID (property P2390). Ballotpedia then needs no fetching at all: a link to a page isn't the licensed data its terms restrict.
- **Then people without a QID** (most county and town officials): search Wikidata for them, matching by office and place (position held, P39, or the jurisdiction), not by name alone; the headshot pass found plenty of namesakes. Coverage will be thin: Wikipedia has articles for legislators, members of Congress, statewide officials and some mayors, few council members or commissioners. Ballotpedia covers every state legislator and member of Congress, and local officials only in the cities it covers (check whether that includes Jersey City and Newark). "No page" is a fine answer; record that it was looked up, so it isn't redone.
- **API**: `wikipedia_url` and `ballotpedia_url` on people wherever they appear, like `headshot_url`.

**Done 2026-12-28.** Of 413 people, 167 have a Wikidata item, 148 a `wikipedia` and 105 a `ballotpedia`; the API and person pages have both links.

- `electeds links` fills both from each item's `enwiki` sitelink and P2390, keeping (and listing) any value already in `people.yml` that differs. It found none.
- `electeds wikidata-search` searched for all 261 people without an item (name variants: middle initials and suffixes dropped, nicknames swapped in) and printed the humans found, with their positions held; `sources/wikidata-search.yml` records who and when. 90 had candidates, and 15 matched:
  - By office and place in the item: Amato (Senate, District 9), DiVincenzo (Essex executive), Levinson (Atlantic executive), O'Dea and Romano (Hudson commissioner districts 2 and 5), Solomon (Jersey City mayor), Tedesco (Bergen executive), Voss (Bergen freeholder), Zitt (Guttenberg mayor).
  - By place, with another office, confirmed elsewhere: Benson (Assembly District 14; Wikipedia's lead says he's Mercer County Executive) and Sires (Congress and Assembly; mayor of West New York since 2023, per Wikipedia). Gattinelli, Signorello and Arace were mayors of Washington Township, Roselle Park and Manchester, as their county commissioner pages say.
  - Martinetti's item has only a Commons category, filed under "People of Union City, New Jersey" and linking her Union City page.
  - The rest were namesakes (Lucio Fernandez's item is a Cuban-born singer), or items with nothing to match on.
- **Ballotpedia** covers Hudson's county commissioners (it has a category for the current board) and Hudson's municipal elections. Page names for people whose item lacks P2390, or who have no item, have to be read from Ballotpedia by a person: it answers automated requests with an empty 202.
- A lead for headshots: Martinetti's Commons category has Luigi Novi's photos of Union City events, 2010–2014, including a cropped portrait.

## 2. Past positions

Terms are current and incoming only, so a page can't say that Declan O'Scanlon was in the General Assembly for about ten years before he joined the Senate on 2018-01-09. Add earlier elected terms, in New Jersey, for the people who hold office now:

- **Legislators, Congress, governor and lieutenant governor first.** Wikidata's "position held" (P39) statements often have start and end dates and the district (qualifier P768); the Legislature's member pages and past-session rosters, and Wikipedia's infoboxes, can confirm them. Check the dates against an official source where one exists, as the current terms do.
  - The Legislature's bio record has the service history as text: `https://www.njleg.state.nj.us/api/legislatorData/legislatorBio/<rosterId>` (the roster id is in each term's `/legislative-roster/<id>/` source link; it's what the roster page itself loads, and robots.txt allows it), field `LegService`, e.g. `[{"id": 1, "item": "General Assembly 1996-present, Majority Leader 2012-present, Assembly Budget Chair 2002-11, …"}]`. Leadership posts and committee chairs are in there too. cars.dont.fit has these cached for 52 legislators (the ones without an openly licensed photo) at `~/c/cdf/www/data/raw/portraits/njleg/<rosterId>.json`, if that saves fetches.
- **Then Hudson's county and town officials**: earlier council, freeholder/commissioner and mayoral terms, from town and county sites and election results.

**Areas change.** Legislative districts were redrawn after each census (the current map was first used in the 2023 elections, the one before in 2011), congressional districts for 2012 and 2022, and Hudson's commissioner districts in 2022. O'Scanlon's Assembly years may span two different maps. A past term should point at the district as it was drawn then. Some options: area ids per map (`34-ld-13@2011`), or areas with validity dates and a boundary per version. The Census publishes each map's districts in TIGER (by year); Cars Don't Fit, which already makes these shapes for `electeds shapes`, can add the 2011-map legislative and congressional shapes if you pick a scheme that uses them.

### Decisions (2026-12-28)

Ryan chose an area per map, and history as far back as public sources go: "that's almost more reason to put together the best harmonized union of public sources we can". Nobody publishes New Jersey's officials joined to the districts as drawn when they served; that's the niche.

- **An area per map.** A redrawn district is a different place, so each map's districts are their own areas, with their own boundary and town overlaps. The current map keeps today's ids (`34-ld-13`); older ones are `<id>@<year of the map's first election>` (`34-ld-13@2011`, `34-cd-8@2012`), named "…, 2011 map". Areas get optional `start` and `end`: the day officials elected on that map took office, and the day the next map's did. `/point` and `/areas` take `at` as terms do, defaulting to today, so today's answers don't change.
- **Seats** on old areas get the same suffix (`34-state-senate-district-13@2011`); past terms point at them.
- **Terms** stay one per term of office, with `start`, `end` and sources.

### Sources

| What | From | Coverage |
|---|---|---|
| Members of Congress | [unitedstates/congress-legislators] (CC0; Bioguide and Wikidata ids, party, district) | every New Jersey term since 1789 |
| Congressional districts | Census: [cd103–cd110 shapefiles][prevgenz] (1992 and 2002 maps); TIGERweb's 111th and 113th/116th layers (2002 and 2012 maps) | 1992 on |
| Legislative districts | Census: [`su34_d00`][prevgenz] (1991 map); TIGERweb's 2010 (2001 map) and 2012/2018 (2011 map) upper-house layers | 1991 on |
| Legislators | The Legislature's `DB<year>_TEXT.zip` `ROSTER` and `LEGBIO` (district, house, party, status; district offices and phones) | sessions since 1996–97 |
| Earlier legislators | Wikipedia's per-Legislature pages, Wikidata P39 | further back |
| Earlier maps | Congress: UCLA's district shapefiles (check the license). Legislature: districts are unions of whole towns (Newark and Jersey City aside), so the 1973 and 1981 maps can be rebuilt from the apportionment lists and town boundaries | before 1991 |

### Phases

1. **Done.** The model: dated areas, `@` ids, `at` on `/point` and `/areas`, past terms on area and person pages.
2. **Done, back to 1973.** Congress since the 1972 map: every House term on the 1972, 1982, 1984, 1992, 2002 and 2012 maps, and the Senate since 1973. Shapes for the 1992, 2002 and 2012 maps; the three before have districts but no boundary yet (phase 5).
3. **Done.** The Legislature since the 1991 map (see below).
4. Hudson's county commissioners (freeholders) before the 2022 map: the county precinct layer's `FH_Dist` has the old districts.
5. Earlier maps and members, town by town and Congress by Congress.

### What landed (phases 1–2)

- **`since`** on every term: the start of unbroken service in the office, joining terms up to 31 days apart across redrawn districts, re-elections and party switches (Chris Smith: since 1981-01-05; Van Drew: 2019-01-03, across his switch). Use it for "in office since"; a term's own `start_date` is now the start of that term on that map.
- **Today's House members' `start_date`** moved to their first day on today's map (2023-01-03) or later; their service on earlier maps is in past terms.
- **`34/history/`**, generated by `electeds history congress` from congress-legislators, with two corrections it needs, each cited from Wikidata in the file's notes: James J. Howard died in office on 1988-03-25, and Frank Pallone Jr. took the 1984 map's District 3 seat on 1988-11-08 (congress-legislators has him in District 6). 58 former members got Bioguide and Wikidata ids in `people.yml`.
- **Overlaps with earlier maps** need a district to take in more than 0.3 km² of a town or ward 200 m inside its lines, as the Census's archived lines don't quite meet today's town lines. Checked by hand against TIGERweb's own point queries in Hudson.
- **The site**: earlier maps' district pages ("…, 1992 map", with the dates the map was in use), the date picker reaching back to them, person pages listing past terms latest first. Hovering an official, a town or a past term draws its district on the page's map.

### What landed (phase 3)

- **Every member since 1992**, 454 people, on the 1991, 2001 and 2011 maps' districts (`34-ld-13@2011`, seat `district-13@2011`), each term an unbroken stretch in one seat with one party. `since` joins them as before: O'Scanlon's Senate service is since 2018-01-09, his Assembly service from 2008 to 2018 is its own run.
- **Today's legislators' `start_date`** moved to 2024-01-09, the first day on today's map, or the day they were sworn in since.
- **Sources**: the Legislature's bulk-download rosters for each session since 1996–97 (DBF, text and, for 2022–23, an Access database); for 1992–93 and 1994–95, rosters checked against Wikipedia's district tables, the Assembly Minutes and Senate Journals, and the official election returns. Mid-session changes (about 250) are dated from the daily Legislative Digest (online from 1996), the journals, news and Wikipedia, each entry with its sources and, where sources disagree, the alternatives in its notes; [`sources/legislature-history.yml`] holds them. Roster ids are reused for different people, so identity rests on names, with each match to someone already in the seeds confirmed by hand.
- **Corrections to the rosters**, each cited: a status of "Resigned" for interim appointees whose terms ended when the winner of a special election was sworn in (Karrow, Goodwin, Andrzejczak); Alex DeCroce, re-elected but dead the day before his term; Sheila Oliver, left off the 2018–19 roster; members who changed party mid-session (Ahearn, Fraguela, Friscia, Bodine, George E. Williams, Zane), whom the rosters show only in their party at export.
- **Wikidata**: `electeds history wikidata` matched 307 more legislators to their items (by name, house, district and dates; it agreed with every item already set), and `electeds links` added their Wikipedia and Ballotpedia pages.
- **Boundaries and outlines** for all 120 districts of the three maps, from the Census.

[`sources/legislature-history.yml`]: ../../sources/legislature-history.yml
[unitedstates/congress-legislators]: https://github.com/unitedstates/congress-legislators
[prevgenz]: https://www2.census.gov/geo/tiger/PREVGENZ/

## What Cars Don't Fit will do with them

- Links to the person's Wikipedia, Ballotpedia and electeds.hccs.dev pages.
- A list of their positions, with dates.
- The page's range picker gets one entry per position, e.g. "Since joining the Senate (Jan 9, 2018)" and "Since first taking office (Assembly)", each counted over that term's own area.

## Rules

The same as the headshot pass: a descriptive User-Agent with no personal details, batched requests, and a source that refuses automated requests is read by a person, never worked around.

## Also coming

Cars Don't Fit is running a second headshot search (other public-domain and openly licensed sources, Jersey City's council first). Its candidates will come as a separate spec, following [`data/README.md`'s photo rules][photo rules] and the lists in [`specs/done/headshots.md`].

[photo rules]: ../data/README.md#photos
[`specs/done/headshots.md`]: done/headshots.md
