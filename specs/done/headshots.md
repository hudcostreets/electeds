# Headshots for officials, with license and credit

**Done 2026-12-20**, except for the people listed under "Ask permission". How it ended up is at the end; the first part is the original request.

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

## What was built

1. **Fields** on people: `last_name`, `photo_url`, `photo_source`, `photo_credit`, `photo_license`, and `photo_crop` (the part to show). `electeds check` fails on a photo without its source, credit and license, or with a license that isn't on the list in [`electeds/photos.py`].
2. **`electeds photos`** downloads each original once, crops it and writes `www/public/photos/<person id>.jpg` (320×400 at most; smaller originals aren't enlarged). The copies are committed, so deploys don't depend on Commons. They're served with CORS.
3. **API**: `headshot_url` on every person, wherever they appear; the original, credit and license on `/people/:id`. The person page shows the photo with its credit, a link to the license, and "cropped".
4. **Photos** of 93 of the 411 current and incoming officials. Every one was looked at, its license read from its source page, and for those Commons got from Flickr, checked against Flickr too.

| office | people | with a photo |
|---|---|---|
| U.S. Senate and House | 17 | 17 |
| Governor and lieutenant governor | 2 | 2 |
| State Senate | 40 | 25 |
| General Assembly | 80 | 43 |
| County officials outside Hudson | 171 | 2 |
| Hudson County officials | 14 | 0 |
| Hudson mayors, commissions and councils | 88 | 5 |

(Brian Stack is counted twice: he's a senator and Union City's mayor.)

## Found and not used

- **The Legislature's portraits**, which its site reserves all rights to, uploaded to Commons as public domain or CC0: Christopher DePhillips, John DiMaio, Sterley Stanley.
- **Doubtful licenses**: Britnee Timberlake (from Facebook), James Kern (from a newspaper).
- **Bad pictures of them**: Al Barlas, Linda Carter and Eliana Pintor Marin (eyes down or closed), Teresa Ruiz (turned away), Verlina Reynolds-Jackson (sunglasses), Robert Singer (blurry), Shirley Turner (tiny).
- **Namesakes**: Commons has plenty of photos of other people called Bob Smith, Katie Brennan, Ed Rodriguez, James Kennedy and Kevin Egan. Its Nick Sacco is North Bergen's former mayor, not Commissioner Nick Sacco Jr.

## Ask permission

One yes from any of these would cover everyone it has portraits of. Corrected 2026-12-28 from the [second pass][second pass], which read each site's terms:

- **New Jersey Legislature** (Office of Legislative Services; all rights reserved): the legislators without a photo.
- **Hudson County**: its commissioners, executive and sheriff. Its site has only a privacy policy, silent on reuse. It links an official Flickr account, `hudsoncountyexec`, whose licenses someone should check by hand.
- **Hudson's towns**:
  - Jersey City and Hoboken: no terms at all. Jersey City's only legal page is a privacy policy; its footer's terms links go nowhere.
  - Kearny: only a copyright line, so all rights reserved by default.
  - Harrison: all rights reserved, per its copyright page.
  - Secaucus and North Bergen: personal use only. Secaucus also links an official Flickr account, `secaucusnj`, to check by hand.
  - Bayonne, East Newark, Guttenberg, Union City and West New York reserve all rights in their footers.
  - Weehawken's site refuses automated requests, so it wasn't checked.
- **New Jersey Department of Veterans Affairs**: its Flickr license varies by album. Most of its 2026 albums are public domain, but the Kearny Soldier's Circle album, with Mayor Doyle, reserves all rights.

The New Jersey National Guard puts its photos in the public domain, and often meets with legislators and county officials: 58 of the 96 photos here are the Guard's or the State's military and veterans departments'. More turn up on Commons over time; searching for a name together with its town finds some that `"Name" "New Jersey"` misses. Flickr's robots.txt forbids automated access, so find Commons copies of an account's photos (the Commons API's `list=exturlusage`, given the account's URL) or look at the account by hand.

[`electeds/photos.py`]: ../../electeds/photos.py
[second pass]: headshots-second-pass.md
