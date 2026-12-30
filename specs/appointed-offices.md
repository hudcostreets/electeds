# Appointed offices

Asked for 2026-12-29: the Port Authority's leadership, and other people who run things in Hudson without being elected. Decided the same day: the project keeps its name, and appointees come in under a rule, each with who appointed them and who confirmed them. The tagline says so: "New Jersey's elected officials, and the people they appoint". New York's officials come in only through the bodies the two states share.

## What counts

A seat is in if either:

1. **New Jersey appoints what most states elect**: the Attorney General and the 21 county prosecutors, all named by the Governor with the Senate's consent. All 21 prosecutors, as with the sheriffs, not just Hudson's.
2. **It has power over Hudson's streets, transit or river crossings, and someone already here appoints it**: a public authority's board seats, its chief executive (whom the board hires), and the department head who chairs those boards.

Not in: staff below a chief executive, advisory boards, judges. Town planning and zoning boards and redevelopment agencies are where street designs get approved, but they're hundreds of people with thin sources: a later phase, if at all.

## Model

- **Seats** get `selection`: `elected` (the default) | `appointed` (phase 1) | `ex_officio` (held by whoever holds another office: the Transportation Commissioner chairs NJ Transit's board) | `hired` (a body's chief executive, chosen by its board) (phase 2). An appointed seat names `appointed_by` (an office id: `34-governor`) and `confirmed_by` (an office id: `34-state-senate`, or NULL); an ex officio seat names `ex_officio` (the office whose holder sits), and a hired seat names the board in `appointed_by`. In the seeds these go on the office (for each of its seats) or on a seat. An ex officio seat's terms are listed like any other (they carry roles, like a board's chair), and the check requires that the holder hold the `ex_officio` office for the whole term.
- **Terms** get `expires`: the scheduled end of a fixed term. Appointees often serve past it until a successor is confirmed (Port Authority commissioners for years); the site badges them "Holdover" and says "Term expired …; serving until a successor takes office". `end` stays the day they actually left. Also `nominated` and `confirmed` dates, where known; `acting: true` for a holder without the regular appointment (an acting prosecutor, designated by the Attorney General); and `appointed_by` on the term itself, for an acting holder (`34-attorney-general`) or a vacancy in an elected seat filled by appointment (the Lieutenant Governor).
- **Who appointed someone** is derived at build time into `terms.appointer_id`: whoever held the appointing office (the term's `appointed_by`, else its seat's; an acting holder only by their term's) on the day they were nominated, else confirmed, else took office. Governors back to Christie are in `data/34/state.yml` for that.
- **Office types**: `attorney_general`, `county_prosecutor`, `state_cabinet` (a department head; title from the office's name), `authority_board`, `authority_executive`. Titles and order in `src/terms.ts`; levels in `src/csv.ts`.
- **A bi-state area**: the Port District (the compact's district, roughly 25 miles around the Statue of Liberty), id `nynj-port-district`, `kind: port_district`, no parent, path `port-authority`. It's the first area outside the state-keyed scheme. Its boundary comes from a published layer if one exists, else from the compact's description; until then it has no shape, and `overlaps` lists Hudson and its towns as wholly inside it (they are), so an address lookup in Hudson includes the board.
- **New York**: area `36` (path `ny`) exists as the jurisdiction of `36-governor` and `36-state-senate`. Its page lists only the New York officials who appoint or sit on shared bodies, and says that's all it lists.

Seeds: the Attorney General, the Transportation Commissioner and the Treasurer in `data/34/state.yml`; prosecutors in each county's file; authorities in `data/34/authorities/<slug>.yml`; shared bodies in `data/nynj/<slug>.yml`.

## Site

- Pages list appointees after the elected officials, under their own heading ("Appointed"). On a county's or town's page, and in an address lookup, the state's appointees are folded into a summary line that lists their offices, since some 30 of them would otherwise follow every place's officials. The table and CSV get a `selection` column (`elected` | `appointed` | `ex_officio` | `hired` | `acting`).
- A person page says how they got the seat: "Nominated by Phil Murphy (Governor of New Jersey), Dec 9, 2021. Confirmed by the New Jersey Senate, Feb 24, 2022", "Acting, designated by …"; "Ex officio, as New Jersey Commissioner of Transportation", "Hired by the NJ TRANSIT Board of Directors". A person's title skips their ex officio seats, which go with the office named.
- An appointer's page (each Governor's, the Attorney General's) lists their appointees still in office (`appointees` in `/api/people/:id`).
- Preview cards and area hover cards stay about elected officials, except, later, a body's own page (the Port Authority's card is its board).

## Phases

1. **The model and New Jersey's appointed counterparts** (done 2026-12-29): the fields and types above, the tagline, the Attorney General and the 21 county prosecutors. There's no list of all 21 on njoag.gov; nomination and confirmation dates came from the Senate's nominations list (njleg.state.nj.us/senate-nominations, whose page loads `/api/senateNominations/<session>`, and the `NAGENDA` table in the Legislature's bulk downloads), and swearing-in dates from each office, the Attorney General's releases and local news. No source states when a prosecutor's five-year term ends, so `expires` is set only where it has clearly passed (Hunterdon, Morris, Passaic), with the date it's counted from in `notes`; other terms' ends are given approximately in `notes`.
2. **NJ Transit and the Turnpike Authority** (done 2026-12-29): the Transportation Commissioner and the Treasurer; each board's seats as its statute defines them (N.J.S.A. 27:25-4 as amended by P.L.2018, c.162, and 27:23-3 as enacted by P.L.2003, c.79, both read on pub.njleg.gov); each chief executive. Members come from the authorities' board pages, their posted minutes (NJ TRANSIT's at content.njtransit.com; the Turnpike's are scans, so the State Library's text copies at dspace.njstatelib.org), and the Senate's nominations list. Start dates are first board meetings where oaths aren't published. NJ TRANSIT doesn't say which of its six Senate-confirmed seats (planning-body, rider, professional) each member fills, so they're one seat with `members: 6`. A board's chair and vice chair are `director` and `deputy_director` roles with titles, and head the board's list. The two research passes found that the Senate list's records join on first name, last name and sequence only with the middle name too: without it, two nominations of one person to different boards merge (Michael Beson's 2020 NJ TRANSIT and CRDA nominations).
3. **The Port Authority**: the Port District, New York's Governor and Senate, both states' six commissioners each, the chair and vice chair (`roles`), the executive director. Check against the authority's own pages: each governor's veto over the board's actions, and the custom that New Jersey's Governor names the chair and New York's the executive director.
4. **The Gateway Development Commission** (members named by each state and Amtrak); maybe the MTA board, since congestion pricing charges drivers from Hudson and New Jersey has no seat on it. GDC has no district of its own: its jurisdiction is an open question (the Port District, or a new area for the two states).

## Freshness

Appointments are confirmed by the state Senate. The Legislature publishes its nominations and confirmations: the `NAGENDA` table in the bulk downloads `electeds leg` already mirrors (`DB<year>_TEXT.zip`; the 2022–23 text export lacks it), and the JSON behind the Senate's nominations page. The weekly check could flag new nominations and confirmations for seats here (`Position` reads "to be Hudson County Prosecutor").
