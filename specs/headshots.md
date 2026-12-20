# Headshots for officials, with license and credit

From the Cars Don't Fit site, 2026-12-20. It reads officials from here, and shows them as small round portraits (initials where there's no photo). Nearly all of them are initials.

## Coverage now

Current and incoming officials, as of 2026-12-20. "Wikidata" = the person's QID in `people.yml` has an image (property P18), all hosted on Wikimedia Commons; counted by one batch request.

| office | people | `photo_url` now | Wikidata has one | either |
|---|---|---|---|---|
| U.S. Senate | 2 | 2 | 2 | 2 |
| U.S. House (12 current, 3 incoming) | 15 | 11 | 15 | 15 |
| Governor | 1 | 1 | 1 | 1 |
| Lieutenant governor | 1 | 0 | 1 | 1 |
| State Senate | 40 | 0 | 27 | 27 |
| General Assembly | 80 | 0 | 50 | 50 |
| County commissioners | 157 | 0 | 0 | 0 |
| Municipal commissioners | 15 | 0 | 1 | 1 |
| Municipal councils | 65 | 0 | 0 | 0 |
| **All, incl. sheriffs, executives, mayors** | **411** | **14** | | **96** |

Local officials mostly have no QID here, so "0" for them means "not looked up", not "none exists".

## What to build

1. **Fields** on `people`: `photo_license` (e.g. `CC BY-SA 4.0`, `public domain`) and `photo_source` (the page the photo and its license are on), beside `photo_url` and `photo_credit`. A check that a person with `photo_url` has all four. CC BY and BY-SA require the author's name and a link to the license, so a URL alone isn't enough to use.
2. **First pass: Wikidata / Commons.** For people with a QID and no photo, take P18 and read author, license and file page from the Commons API (`prop=imageinfo`, `iiprop=extmetadata|url`). This covers the 3 incoming House members, Analilia Mejia, the lieutenant governor, and 77 of 120 legislators.
3. **Look at every picture before accepting it.** P18 is sometimes a group shot, very old, or not obviously a portrait: one of Rebecca Bennett's two is titled "Littoral combat ship USS Independence". Where there are several, prefer an official portrait, then the most recent. Consumers crop to a circle from the top, so the face should be near the top of the frame.
4. **The other 43 legislators**: Commons may have pictures that Wikidata doesn't link. Match by office or district, not by name alone (Bob Smith, Chris Tully and James Kennedy are common names).
5. **County and municipal officials**: look for QIDs or Commons pictures first, then each body's own site, only where its terms allow reuse. Federal portraits are public domain; New Jersey, county and town ones aren't automatically. Where terms don't say, list the body under "ask permission" rather than using the photo. Hudson's commissioners, mayors and councils are the most useful to have first.

Rules: a descriptive User-Agent with no personal details, batch requests, and a person reads a source that refuses automated requests (no working around it).

## Serving them

Copies served from this site (about 240×300, with CORS like the API) would be steadier than hotlinking Commons and `unitedstates.github.io`. They need to be fetchable by a server too, not just a browser. Resizing or cropping a CC BY-SA photo is allowed if the license stays with it and the change is noted.

## Also useful

`last_name` on `people`, for short labels: "Van Drew", "Watson Coleman" and "Pintor Marin" can't be derived from the full name.
