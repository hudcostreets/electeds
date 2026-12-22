# Legislative records: bills, roll calls, committee seats

## Why

Publish the New Jersey Legislature's record of every member: how each voted, in committee and on the floor, which committees they sat on and chaired, and what they sponsored, as far back as the Legislature's data goes. The more of it archived and published, the better. Transportation bills are the first test cases, but the archive covers every bill.

HCCS is a 501(c)(3), so the archive is factual and complete, which keeps it clear of campaign intervention (IRS Rev. Rul. 78-248, 80-282; Rev. Rul. 2007-41's voter-guide factors):

- every roll call for every member, every committee seat, every bill's history, on every subject;
- neutral topic tags (the Legislature's own subject index first);
- no scores, ratings, "key votes", or editorial comment;
- not timed to elections: it updates on a schedule, all year.

## Sources

1. **The Legislature's bulk downloads** (Office of Legislative Services; N.J.S.A. 52:11-78 requires it to publish voting records, committee votes included). The download page renders with JavaScript; its file lists come from `https://www.njleg.state.nj.us/api/downloads/bills/<type>` (the folder) and `/api/downloads/<folder, "/" as "|">/pub.njleg.gov/<type>`, and the files are under `https://pub.njleg.gov/`:
   - **Floor votes**, `votes/A<year>.zip` and `votes/S<year>.zip`, 1988 on ([`_Readme.txt`]). One CSV per year since 2001, per half-year before. The January days at the end of a Legislature are a separate `…End.txt` in the odd year's zip. Columns: bill, legislator's name, date, the bill's current status and abstract, action, vote (`Y`, `N`, `A` for abstain, blank for not voting).
   - **Committee votes**, `votes/CA<years>.zip` and `votes/CS<years>.zip`, one CSV per session, 1998–99 on ([`_CommRdme.txt`]). Columns: bill, abstract, the agenda's date and time, committee code, agenda type and sequence, action (`r/favorably`, `r/Sca`, `Not rep./Aca`, …), name, party, vote (`Yes`, `No`, `Abstain`, blank).
   - **Bill tracking**, `leg-databases/<year>data/DB<year>_TEXT.zip` per session (Access and CSV; folders back to `9697data`, older ones named differently): `MAINBILL`, `BILLHIST`, `BILLSPON`, `BILLSUBJ`, `SUBJHEADINGS`, `COMMITTEE`, `COMEMBER`, `ROSTER`, `LEGBIO`, `AGENDAS`, `BAGENDA`, `NAGENDA`, `BILLWP`, `ACRONYMS` ([2024 README]).
2. **Bill pages** (`https://www.njleg.state.nj.us/bill-search/<session>/<bill>`) and texts (`pub.njleg.gov/Bills/…`), for spot checks and links.
3. **Cross-checks**: Open States / Plural (public domain, monthly dumps); LegiScan (CC BY 4.0, API key; about 2010 on).

Source rules as elsewhere: an honest User-Agent, no retries around refusals, nothing fetched beyond what the listings name. The files are mirrored, dated, in a private R2 bucket (bill pages change, and old files can move), with each file's size, date and SHA-256 in a committed manifest, so git shows when the data changed.

### What the files say about themselves

- Votes name legislators only as `Last, First M.`, the form `LEGBIO.Legislator`, `BILLSPON.Sponsor` and `COMEMBER.Member` use. Every name in the 2024–25 and 2026–27 files is in that session's `LEGBIO`.
- A Roster Key is one person's service in one house: Benjie Wimberly is 347 in the Assembly and 499 in the Senate. The seeds cite each legislator's roster page, `/legislative-roster/<key>/…`, which links all 120 current members to their key.
- A floor roll call has no id or time: it's a block of rows for one bill, date and action. A few bills have two roll calls with the same action on one day; they're separate blocks, in file order.
- `ROSTER` and `COMEMBER` are as of the file's date: members who resigned are there (`LegStatus`), but committee seats that changed mid-session aren't.
- `BILLHIST` gives the official tally of passage votes in its comment, e.g. S4834 (2024): `PS (28-9)`, `PA (52-10-1)`, `PS PBH (27-11)`.

## Model

D1 tables, rebuilt from the mirrored files (not from `data/`), separate from the seed tables:

| table | one row per |
|---|---|
| `leg_bills` | session × bill (`2024`, `S4834`): synopsis, abstract, status, introduced and last-action dates, governor's action, chapter law (`P.L.2025, c.285`), effective date, identical bill |
| `leg_bill_actions` | dated action in `BILLHIST`, with house, code and comment |
| `leg_sponsors` | bill × legislator: prime or co-sponsor, with dates added and withdrawn |
| `leg_subjects`, `leg_bill_subjects` | the Legislature's subject headings, and bill × subject |
| `leg_committees`, `leg_committee_seats` | session × committee; session × committee × legislator, with position (chair, vice-chair) |
| `leg_members` | session × Roster Key: legislator, house, district, party, status |
| `legislators` | person: the `people` id for anyone in the seeds (by Roster Key), else a slug of their name |
| `leg_roll_calls` | one vote: date (and time, in committee), house, committee or floor, bill, action, tallies, and `result` where the record gives one |
| `leg_votes` | roll call × legislator: yes, no, abstain, not voting |

Former legislators who aren't in the seeds get a `legislators` row, not a `people` entry. Hand-added topic tags (with a source) can come later.

## Endpoints (sketch)

- `/people/:id/votes?topic=&session=&committee=`: their roll-call votes, each with the bill, action and result.
- `/people/:id/committees`: their committee seats over time.
- `/people/:id/sponsored?topic=`
- `/bills/:session/:bill`: the bill, its actions, roll calls (with every member's vote), sponsors, subjects, and links to the Legislature's pages.
- `/roll-calls/:id`
- `/committees/:session/:committee`: members and roll calls.
- Bulk downloads (SQLite or parquet).

Pages on electeds.hccs.dev for bills, and a record tab on each legislator's page.

## Test cases

They exercise substitutions, identical bills across houses, committee votes, chapter laws that span a session boundary, and tallies that third-party sources report differently:

- **E-bikes**: S4834 / A6235 (2024–25), now P.L.2025, c.285. Senate Transportation Dec 4, 2025; Senate Budget Dec 8; Assembly Public Safety Dec 11; Assembly Appropriations Jan 8, 2026; Senate substitute Dec 22, 2025 (voice); final passage Jan 12, 2026; signed Jan 19. Published tallies differ (Senate 28–10 or 27–11, Assembly 53–10–1 or 52–10); the official roll calls are Senate 28–9 (third reading) and 27–11 (concurring in the Assembly's amendments), Assembly 52–10–1. Earlier versions: S4132 (2022–23), S2292 (2024–25). Follow-ups: S4830, S4524, S3156 / A2093.
- **Automated enforcement**: A4314 → P.L.2007, c.348 (red-light camera pilot); A1132 (2014); P.L.1992, c.91 (N.J.S.A. 39:4-103.1, photo radar); S3218 / A5856 (school-zone speed cameras); S3067 and S2549 (out-of-state camera tickets); work-zone camera bills of 2017, 2019 and 2020.
- **Transportation Trust Fund**: A10 / S2412 → P.L.2016, c.56 and A12 / S2411 (2016); A4011 → P.L.2024, c.7.
- **Corporate transit fee**: A4704 / S3513 (2024–25) → P.L.2024, c.20. Both Budget committees reported them Jun 26, 2024 (Senate 9–4; Assembly 8–5, 2 not voting). On Jun 28 A4704 replaced S3513 in the Senate, which never voted on S3513 itself, and passed both houses: Assembly 43–34, Senate 22–15, 3 not voting in each. The governor signed it the same day. Published tallies of 43–34–3 and 22–15–3 put the members not voting where the Legislature's history puts abstentions (none). Also a floor motion: the Assembly tabled a floor amendment, 45–25. Bills to eliminate the fee: A6007 / S4887 (2024–25, died in committee), A2703 / S2467 and A5901 / S4909 (2026–27; A5901 / S4909 also phase down the CBT rate). SCR34 (2024–25): a constitutional amendment to dedicate part of motor-vehicle fee revenue to transit (died in committee).
- **NJ Transit**: P.L.2018, c.162.
- **Resolutions**: AR60 / SR103 (2022).
- **Others**: P.L.2024, c.109; P.L.2023, c.3; P.L.2021, c.194; S2974 / A3043, S3605, A1522 / S3718.

## Later: other bodies

Municipal councils and county boards vote too, starting with Jersey City's council: where a body publishes agendas, minutes and roll calls, archive them the same way. The Turnpike Authority's board votes (with its members as people) could follow.

## Phases

1. Mirror the bulk files; load the 2024–25 and 2026–27 sessions; map legislators to `people`; check the test cases.
   - Done 2026-12-22: `electeds leg fetch | build | bill | check | mirror`; the `leg_*` tables loaded in D1; every file version kept in the private R2 bucket `electeds-archive`; `.github/workflows/leg.yml` refreshes all of it every Tuesday.
2. Back to 1988 for floor votes, 1998 for committee votes, and as far as the bill-tracking files go for the rest.
3. Endpoints and pages.
4. Other bodies.

[`_Readme.txt`]: https://pub.njleg.gov/votes/_Readme.txt
[`_CommRdme.txt`]: https://pub.njleg.gov/votes/_CommRdme.txt
[2024 README]: https://pub.njleg.gov/leg-databases/2024data/Readme.txt
