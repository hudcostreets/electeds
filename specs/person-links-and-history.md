# Wikipedia and Ballotpedia links, and past positions, for every person

From the Cars Don't Fit site, 2026-12-23. Each official there has a page ("What Joel A. Brooks's constituents have spent on cars since Brooks took office") built from this project's people and terms. Two things would make those pages much more useful, and both belong here rather than in each consuming site.

## 1. Links to Wikipedia and Ballotpedia

`people` already has `ballotpedia` (filled for the 15 members of Congress) and `wikidata` (139 people). Add `wikipedia` (the English Wikipedia article title), and fill both for everyone who has a page.

- **From Wikidata first.** For the 139 QIDs, one batched `wbgetentities` call (`props=sitelinks|claims`) gives the `enwiki` sitelink and the Ballotpedia ID (property P2390). Ballotpedia then needs no fetching at all: a link to a page isn't the licensed data its terms restrict.
- **Then people without a QID** (most county and town officials): search Wikidata for them, matching by office and place (position held, P39, or the jurisdiction), not by name alone; the headshot pass found plenty of namesakes. Coverage will be thin: Wikipedia has articles for legislators, members of Congress, statewide officials and some mayors, few council members or commissioners. Ballotpedia covers every state legislator and member of Congress, and local officials only in the cities it covers (check whether that includes Jersey City and Newark). "No page" is a fine answer; record that it was looked up, so it isn't redone.
- **API**: `wikipedia_url` and `ballotpedia_url` on people wherever they appear, like `headshot_url`.

## 2. Past positions

Terms are current and incoming only, so a page can't say that Declan O'Scanlon was in the General Assembly for about ten years before he joined the Senate on 2018-01-09. Add earlier elected terms, in New Jersey, for the people who hold office now:

- **Legislators, Congress, governor and lieutenant governor first.** Wikidata's "position held" (P39) statements often have start and end dates and the district (qualifier P768); the Legislature's member pages and past-session rosters, and Wikipedia's infoboxes, can confirm them. Check the dates against an official source where one exists, as the current terms do.
  - The Legislature's bio record has the service history as text: `https://www.njleg.state.nj.us/api/legislatorData/legislatorBio/<rosterId>` (the roster id is in each term's `/legislative-roster/<id>/` source link; it's what the roster page itself loads, and robots.txt allows it), field `LegService`, e.g. `[{"id": 1, "item": "General Assembly 1996-present, Majority Leader 2012-present, Assembly Budget Chair 2002-11, …"}]`. Leadership posts and committee chairs are in there too. cars.dont.fit has these cached for 52 legislators (the ones without an openly licensed photo) at `~/c/cdf/www/data/raw/portraits/njleg/<rosterId>.json`, if that saves fetches.
- **Then Hudson's county and town officials**: earlier council, freeholder/commissioner and mayoral terms, from town and county sites and election results.

**Areas change.** Legislative districts were redrawn after each census (the current map was first used in the 2023 elections, the one before in 2011), congressional districts for 2012 and 2022, and Hudson's commissioner districts in 2022. O'Scanlon's Assembly years may span two different maps. A past term should point at the district as it was drawn then. Some options: area ids per map (`34-ld-13@2011`), or areas with validity dates and a boundary per version. The Census publishes each map's districts in TIGER (by year); Cars Don't Fit, which already makes these shapes for `electeds shapes`, can add the 2011-map legislative and congressional shapes if you pick a scheme that uses them.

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
