# Headshots, second pass: 3 photos, 13 Wikidata ids, and who to ask

**Done 2026-12-28.** How it ended up:
- **Photos**: all three added. I read each license and caption on Commons first. The Guard photos' Flickr licenses are confirmed by Commons' Flickr review ("Public Domain Mark"); for Zur's, that review is on the uncropped original, `211111-Z-AL508-1175`. Brennan's crop differs from the one proposed: `[120, 0, 552, 690]` stops above the "Katie for Assembly" button on her jacket and leaves room above her hair.
- **Wikidata**: 13 added. `michael-o-griffin`'s item is an Indiana state senator, a namesake, so it's left out. The others match on office and place, as follows:
  - Davis's item is the former Bayonne mayor, who left to become sheriff (`bayonne.yml`).
  - Ramos's is the former Assemblyman, whose article says he's Hoboken's 4th-ward councilman.
  - Ephros's has only a Ballotpedia id. It's the only Ephros person on Wikidata, created a month after he took his seat; Ballotpedia's page answered automated requests with a challenge, so it wasn't read.
- **Ask permission**: [`headshots.md`][first]'s list is corrected.

From the Cars Don't Fit site, 2026-12-23. A second search covered the 149 Hudson officials and legislators still without a photo (the [first pass][first] left 320 people with none). It found one usable photo among them, plus two county commissioners elsewhere, a few doubtful ones, Wikidata ids for 13 Hudson officials, and what each town's site says about reuse. Nothing for Jersey City's council or anyone else in Hudson County.

## 1. Add three photos

Each was downloaded, viewed and cropped, and its license was read on its file page. The keys are the ones `PERSON_ATTRS` allows; `photo_crop` is in pixels of the 960-pixel preview, which is what `photo_url` points to.

```yaml
katie-brennan:
  photo_url: https://upload.wikimedia.org/wikipedia/commons/thumb/0/01/Katie_Brennan_at_No_Kings_Rally%2C_2025_%28cropped%29.jpg/960px-Katie_Brennan_at_No_Kings_Rally%2C_2025_%28cropped%29.jpg
  photo_source: https://commons.wikimedia.org/wiki/File:Katie_Brennan_at_No_Kings_Rally,_2025_(cropped).jpg
  photo_credit: MustardPizza
  photo_license: CC0
  photo_crop: [150, 40, 640, 800]
tom-pullion:
  photo_url: https://upload.wikimedia.org/wikipedia/commons/thumb/6/6c/211111-Z-AL508-1179_%2851673491588%29.jpg/960px-211111-Z-AL508-1179_%2851673491588%29.jpg
  photo_source: https://commons.wikimedia.org/wiki/File:211111-Z-AL508-1179_(51673491588).jpg
  photo_credit: Mark C. Olsen, New Jersey Department of Military and Veterans Affairs
  photo_license: public domain
  photo_crop: [321, 80, 248, 310]
tracy-silna-zur:
  photo_url: https://upload.wikimedia.org/wikipedia/commons/thumb/c/c6/Tracy_Silna_Zur_%2851672445692%29_%281%29.jpg/960px-Tracy_Silna_Zur_%2851672445692%29_%281%29.jpg
  photo_source: https://commons.wikimedia.org/wiki/File:Tracy_Silna_Zur_(51672445692)_(1).jpg
  photo_credit: Mark C. Olsen, New Jersey Department of Military and Veterans Affairs
  photo_license: public domain
  photo_crop: [120, 40, 720, 900]
```

How each was checked:
- **Katie Brennan** (Assembly, LD 32): Commons own work, `{{self|cc-zero}}`, with camera data dated 2025-10-18. The description reads "Assemblywoman Katie Brennan Speaks at No Kings Rally in Jersey City, 2025", and she wears a "Katie for Assembly" button. The first pass missed it because it was uploaded on 2026-11-14 and the description says "Jersey City" rather than "New Jersey". Her Wikipedia lead photo, by the same uploader, has her in sunglasses.
- **Tom Pullion** (Burlington County commissioner): an NJ National Guard photo from the 2021-11-11 State Veterans Day ceremony, `{{PD-USGov-National Guard}}` on Commons. The caption names Governor Murphy on the left, General Hou on the right and Commissioner Pullion receiving the award, and he holds a certificate reading "Burlington County". The crop is small (248 pixels wide) but sharp.
- **Tracy Silna Zur** (Bergen County commissioner): a Commons crop of Guard photo 51672445692 from the same ceremony, public domain. The caption names "Bergen County Commissioner Tracy S. Zur, right", and she is the rightmost of the four in the full frame.

Then run `electeds photos` to write the three crops.

## 2. Add Wikidata ids, after checking each

The search turned up these items for Hudson officials who have no `wikidata` in `people.yml`. They come from a Wikidata search, matched by name and description. Read each item before adding it: a namesake is easy to pick up.

| person | QID | check |
|---|---|---|
| `albert-j-cifelli` | Q102496863 | |
| `kenneth-kopacz` | Q102490655 | |
| `craig-guy` | Q136746418 | |
| `jake-ephros` | Q138079444 | |
| `dina-m-grilo` | Q131673266 | |
| `james-a-fife` | Q131674942 | |
| `michael-gonnelli` | Q131604289 | |
| `richard-f-turner` | Q131681375 | |
| `james-m-davis` | Q131426028 | The item is labeled for Jimmy Davis, Bayonne's former mayor. Confirm he's the sheriff. |
| `carol-jean-doyle` | Q131459777 | |
| `caridad-rodriguez` | Q5039538 | |
| `ruben-ramos-jr` | Q7375976 | Labeled Ruben J. Ramos, the former assemblyman. |
| `emily-b-jabbour` | Q137192517 | |
| `michael-o-griffin` | Q113480403 | Labeled only "American politician"; probably leave it out. |

None of these items has an image (P18). They are still worth adding for [person-links-and-history.md][links], since that spec takes Wikipedia and Ballotpedia links from Wikidata.

## 3. Correct the ask-permission list

These corrections apply to the [first pass][first]'s "Ask permission" section. One yes from a body would cover everyone listed against it.

| Body | Would cover | What its site says |
|---|---|---|
| Jersey City | 9 council members | **No terms.** The only legal page is a [privacy policy][jc-privacy], silent on reuse. The footer's "Terms of Service" and "Link Usage" links are commented out and point to `#`, and the copyright line belongs to the site's vendor (PowerSchool). |
| Hudson County | 12 commissioners, the executive, the sheriff | **No terms**, only a [privacy policy][hc-privacy]. The site links an official Flickr account, [hudsoncountyexec][hc-flickr]. Check its licenses by hand in a browser (see the Flickr note below). |
| Hoboken | The mayor and 9 council members | **No terms.** Confirming a license for the mayor's official headshot would also settle the doubtful Wikipedia copy (section 4). |
| Harrison | The mayor and 9 council members | **All rights reserved**, per its [copyright page][harrison]. The first pass recorded Harrison as stating no terms. |
| Secaucus | The mayor and 6 council members | **Personal use only**, per its [web policy][secaucus]. The first pass recorded Secaucus as stating no terms. It also links an official Flickr account, [secaucusnj][secaucus-flickr]: check it by hand. |
| North Bergen | 5 commissioners | **Personal use only**, per its [terms of use][nb-terms]. |
| Kearny | The mayor and 11 council members | Only a copyright line, so all rights reserved by default. |
| NJ Department of Veterans Affairs | Carol Jean Doyle, Margie Donlon | Its Flickr license varies by album. The Kearny Soldier's Circle album, with Mayor Doyle, is All Rights Reserved, while most 2026 albums are public domain. The Memorial Day album includes Donlon, but its captions don't say which frames show her. |

Bayonne, East Newark, Guttenberg, Union City and West New York reserve all rights in their footers, as the first pass found. The Senate Republicans' site (senatenj.com) and the Assembly Democrats' site (assemblydems.com) refused automated requests with a 403. The Senate Democrats' and Assembly Republicans' domains didn't resolve.

## 4. Doubtful, not proposed

- **Jon Bramnick**: a Flickr photo titled with his name and marked public domain, but posted by an aggregator account ("J.M Executive") that didn't take it.
- **Emily Jabbour**: Wikipedia's local copy is tagged CC BY-SA 4.0 by an uploader whose own description calls it Hoboken's official headshot, so the uploader isn't the author.
- **Robert Singer**: a 2012 Commons upload marked CC0 "own work". It is the uploader's only file, and its Hebrew filename reads as a photo studio's credit.
- **Margie Donlon**: in the NJ Department of Veterans Affairs Memorial Day album, which is public domain, but no frame's caption identifies her (section 3).

## 5. Notes for the next pass

- **Don't automate Flickr.** Its [robots.txt][flickr-robots] disallows every agent it doesn't name (`User-agent: *`, `Disallow: /`) and disallows `/search` even for the ones it does. This pass fetched about 540 Flickr pages before Flickr stopped answering searches; it shouldn't have fetched any. Two alternatives work:
  - Find Commons copies of an account's photos: the Commons API's `list=exturlusage`, given the Flickr account URL as the link prefix, lists the files that cite it, which finds files copied from the Guard and DVA accounts.
  - Check Flickr accounts by hand in a browser.
- **DVIDS**, where most military photos of legislators start, answers automated searches with an AWS bot challenge. Search it by hand.
- **Commons search**: searching for the name together with the town found photos that the first pass's `"Name" "New Jersey"` searches missed. If the action API answers `cirrussearch-too-busy-error`, wait and try again later rather than switching to another search endpoint.
- New uploads keep arriving: Brennan's photo appeared after the first pass. Re-running the Commons search now and then is cheap.

[first]: headshots.md
[links]: ../person-links-and-history.md
[jc-privacy]: https://www.jerseycitynj.gov/jobs/privacypolicy
[hc-privacy]: https://www.hcnj.us/privacy-policy/
[hc-flickr]: https://www.flickr.com/photos/hudsoncountyexec/albums/
[harrison]: https://www.townofharrison.com/site/copyright
[secaucus]: https://secaucusnj.gov/web-policies/243-web-social-media-policy
[secaucus-flickr]: https://www.flickr.com/photos/secaucusnj/albums
[nb-terms]: https://www.northbergen.org/Page/terms-of-use
[flickr-robots]: https://www.flickr.com/robots.txt
