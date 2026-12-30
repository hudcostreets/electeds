# Appointed offices

Asked for 2026-12-29: the Port Authority's leadership, and other people who run things in Hudson without being elected. Decided the same day: the project keeps its name, and appointees come in under a rule, each with who appointed them and who confirmed them. The tagline says so: "New Jersey's elected officials, and the people they appoint". New York's officials come in only through the bodies the two states share.

## What counts

A seat is in if either:

1. **New Jersey appoints what most states elect**: the Attorney General and the 21 county prosecutors, all named by the Governor with the Senate's consent. All 21 prosecutors, as with the sheriffs, not just Hudson's.
2. **It has power over Hudson's streets, transit or river crossings, and someone already here appoints it**: a public authority's board seats, its chief executive (whom the board hires), and the department head who chairs those boards.

Not in: staff below a chief executive, advisory boards, judges. Town planning and zoning boards and redevelopment agencies are where street designs get approved, but they're hundreds of people with thin sources: a later phase, if at all.

## Model

- **Seats** get `selection`: `elected` (the default) | `appointed` | `ex_officio` (held by whoever holds another office: the Transportation Commissioner chairs NJ Transit's board) | `hired` (a body's chief executive, chosen by its board). An appointed seat names `appointed_by` (an office id: `34-governor`) and `confirmed_by` (an office id: `34-state-senate`, or NULL); an ex officio seat names `ex_officio` (the office whose holder sits).
- **Terms** get `expires`: the scheduled end of a fixed term. Appointees often serve past it until a successor is confirmed (Port Authority commissioners for years); the site says "term expired 2021; serving until a successor is confirmed". `end` stays the day they actually left.
- **Who appointed someone** is derived, not stored: whoever held `appointed_by` on the term's `nominated` date (a new optional term field), when it's known. That needs the Governors back to whoever made the oldest appointment still serving (Christie, at least), in `history/`.
- **Office types**: `attorney_general`, `county_prosecutor`, `state_cabinet` (a department head; title from the office's name), `authority_board`, `authority_executive`. Titles and order in `src/terms.ts`; levels in `src/csv.ts`.
- **A bi-state area**: the Port District (the compact's district, roughly 25 miles around the Statue of Liberty), id `nynj-port-district`, `kind: port_district`, no parent, path `port-authority`. It's the first area outside the state-keyed scheme. Its boundary comes from a published layer if one exists, else from the compact's description; until then it has no shape, and `overlaps` lists Hudson and its towns as wholly inside it (they are), so an address lookup in Hudson includes the board.
- **New York**: area `36` (path `ny`) exists as the jurisdiction of `36-governor` and `36-state-senate`. Its page lists only the New York officials who appoint or sit on shared bodies, and says that's all it lists.

Seeds: the Attorney General and the Transportation Commissioner in `data/34/state.yml`; prosecutors in each county's file; authorities in `data/34/authorities/<slug>.yml`; shared bodies in `data/nynj/<slug>.yml`.

## Site

- Pages list appointees after the elected officials, under their own heading; the table and CSV get a `selection` column.
- A person page says how they got the seat: "Appointed by Governor X (2022), confirmed by the Senate", "Chairs the board as Commissioner of Transportation", "Hired by the board".
- The Governor's page lists who the office appoints, seat by seat, and who holds each.
- Preview cards stay about elected officials, except a body's own page (the Port Authority's card is its board).

## Phases

1. **The model and New Jersey's appointed counterparts**: the fields and types above, the tagline, the Attorney General and the 21 county prosecutors (from the Attorney General's list of county prosecutors and each prosecutor's office).
2. **NJ Transit and the Turnpike Authority**: the Transportation Commissioner; each board's seats as its statute defines them (N.J.S.A. 27:25-4 and 27:23-3; check what each seat is from the statute and the authority's own board page, not from memory); each chief executive.
3. **The Port Authority**: the Port District, New York's Governor and Senate, both states' six commissioners each, the chair and vice chair (`roles`), the executive director. Check against the authority's own pages: each governor's veto over the board's actions, and the custom that New Jersey's Governor names the chair and New York's the executive director.
4. **The Gateway Development Commission** (members named by each state and Amtrak); maybe the MTA board, since congestion pricing charges drivers from Hudson and New Jersey has no seat on it. GDC has no district of its own: its jurisdiction is an open question (the Port District, or a new area for the two states).

## Freshness

Appointments are confirmed by the state Senate. The Legislature publishes its nominations and confirmations; check whether the exports `electeds leg` already mirrors include them, and if so, the weekly check can flag new confirmations for seats here.
