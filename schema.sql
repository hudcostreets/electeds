-- Elected officials, the seats they hold, and the areas those seats represent.
--
-- The seed files under `data/` are the source of truth. `electeds build` renders
-- `build/seed.sql`: it drops these tables, recreates them from this file, and
-- loads the seeds. `electeds load seed` writes only what changed, and rebuilds a
-- table whose definition here changed, so schema changes need no migrations;
-- edit this file and rebuild. Ids derive from each row's natural key, so a row
-- keeps its id when others come and go.
--
-- Dates are ISO `YYYY-MM-DD`. Term and role windows are half-open:
-- [start_date, end_date). A term with an unknown start is in effect from
-- `observed_on`, the date a source last confirmed it.

-- States, counties, munis (Census GEOIDs) and the districts seats are elected
-- from (congressional, legislative and commissioner districts, wards, …).
CREATE TABLE areas (
  id TEXT PRIMARY KEY,           -- Census GEOID ('34', '34017') or '<parent>-<slug>' ('34017-commissioner-district-5', '34-ld-33')
  kind TEXT NOT NULL,            -- state | county | muni | ward | commissioner_district | legislative_district | congressional_district
                                 -- | port_district | states (New York and New Jersey together)
                                 -- | transportation_district (the MTA's)
  name TEXT NOT NULL,
  parent_id TEXT REFERENCES areas(id),
  path TEXT NOT NULL UNIQUE,     -- page path on electeds.hccs.dev: 'nj/hudson/jersey-city/ward-e'
  geoid TEXT,                    -- Census GEOID, unique only within a kind (Salem County and LD 33 are both '34033'); NULL: not a Census area
  boundary_url TEXT,             -- where a district's polygons come from
  boundary_current INTEGER,      -- 1: that source has the lines in effect; 0: it is stale; NULL: unknown
  start_date TEXT,               -- an old map's districts ('34-ld-13@2011'): the day officials elected on it took office
  end_date TEXT,                 -- and the day the next map's did; NULL for areas in use now
  notes TEXT
);
CREATE INDEX idx_areas_parent ON areas(parent_id);

-- Which areas have a full-resolution boundary, served at `/geo/boundaries/<area id>.json`, and its bounding box
-- (`electeds boundaries`). States have none: a point is in a state if it's in one of its counties.
CREATE TABLE boundaries (
  area_id TEXT PRIMARY KEY REFERENCES areas(id),
  west REAL NOT NULL,
  south REAL NOT NULL,
  east REAL NOT NULL,
  north REAL NOT NULL,
  source TEXT NOT NULL,          -- the GIS layer it was built from
  edited TEXT                    -- when that layer's data last changed; NULL: it doesn't say (the Census's archived maps)
);

-- Districts that cross county or town lines: each county, town or ward, and the districts it's at least partly in.
CREATE TABLE overlaps (
  area_id TEXT NOT NULL REFERENCES areas(id),
  district_id TEXT NOT NULL REFERENCES areas(id),
  share REAL NOT NULL,           -- of the area's extent (open water included) that's in the district
  PRIMARY KEY (area_id, district_id)
);
CREATE INDEX idx_overlaps_district ON overlaps(district_id);

CREATE TABLE people (
  id TEXT PRIMARY KEY,           -- slug of the name, unless a seed sets `person`
  name TEXT NOT NULL,
  -- Derived (`electeds/paths.py`'s `person_paths`): their page is `/<handle>`, the slug of their `short_name` unless
  -- someone else's is the same, in which case it's their id and `label` is their full name.
  handle TEXT NOT NULL UNIQUE,   -- 'declan-oscanlon'; 'donald-m-payne-jr'
  label TEXT NOT NULL,           -- what lists call them: 'Declan O''Scanlon'; 'Donald M. Payne Jr.'
  short_name TEXT NOT NULL,      -- what they go by: their `known_as`, else `name` without initials or suffix
  short_key TEXT NOT NULL,       -- its slug; `/<short_key>` lists everyone who shares it
  last_name TEXT NOT NULL,       -- for short labels: 'Watson Coleman'
  bioguide_id TEXT UNIQUE,
  ballotpedia TEXT,              -- page name, e.g. 'Craig_Guy'
  wikidata TEXT,                 -- QID
  wikipedia TEXT,                -- English Wikipedia article title, e.g. 'Mikie Sherrill'
  photo_url TEXT,                -- the original; the site serves a cropped copy at `/photos/<id>.jpg`
  photo_source TEXT,             -- the page the photo and its license are on
  photo_credit TEXT,             -- who took it, or whose it is
  photo_license TEXT,            -- public domain | CC0 | CC BY … | CC BY-SA … | NJ.gov
  photo_license_url TEXT,        -- NULL: public domain
  notes TEXT
);
CREATE INDEX idx_people_short_key ON people(short_key);

-- An elected body or position in a jurisdiction, e.g. Hudson County's Board of
-- County Commissioners.
CREATE TABLE offices (
  id TEXT PRIMARY KEY,           -- e.g. '34017-commissioner'
  type TEXT NOT NULL,            -- governor | lieutenant_governor | attorney_general | state_cabinet | state_senate | state_assembly | us_senate | us_house
                                 -- | county_executive | county_commissioner | sheriff | county_clerk | county_surrogate | county_register | county_prosecutor | mayor | municipal_council | municipal_commission
                                 -- | authority_board | authority_executive
  name TEXT NOT NULL,
  jurisdiction_id TEXT NOT NULL REFERENCES areas(id)  -- for seats in Congress, the state they represent
);
CREATE INDEX idx_offices_jurisdiction ON offices(jurisdiction_id);

-- A seat (or pool of interchangeable at-large seats) on an office.
CREATE TABLE seats (
  id TEXT PRIMARY KEY,           -- the office's id, plus '-<slug>' when it has several seats
  office_id TEXT NOT NULL REFERENCES offices(id),
  area_id TEXT NOT NULL REFERENCES areas(id),  -- the area the seat represents
  label TEXT NOT NULL,           -- 'District 5' | 'At-large' | 'Hudson County'
  members INTEGER NOT NULL DEFAULT 1,
  selection TEXT NOT NULL DEFAULT 'elected',  -- elected | appointed | ex_officio | hired
  appointed_by TEXT REFERENCES offices(id),   -- an appointed seat: the office whose holder fills it ('34-governor'); hired: the body that hires
  confirmed_by TEXT REFERENCES offices(id),   -- and the body that must consent ('34-state-senate'); NULL: none
  ex_officio TEXT REFERENCES offices(id),     -- an ex officio seat: the office whose holder sits in it ('34-transportation-commissioner')
  position INTEGER NOT NULL DEFAULT 0          -- its place in its office's list of seats in the seeds, which orders a board's seats
);
CREATE INDEX idx_seats_office ON seats(office_id);
CREATE INDEX idx_seats_area ON seats(area_id);

CREATE TABLE terms (
  id INTEGER PRIMARY KEY,        -- from the seat, the person and the start (`electeds/sql.py`'s `stable_id`)
  person_id TEXT NOT NULL REFERENCES people(id),
  seat_id TEXT NOT NULL REFERENCES seats(id),
  party TEXT,                    -- 'D' | 'R' | …, at the time of the term
  start_date TEXT,               -- NULL: unknown
  end_date TEXT,                 -- exclusive; NULL: open-ended
  observed_on TEXT,              -- a date a source confirmed the term was in effect
  since TEXT,                    -- derived: the start of the holder's unbroken service in the office, across its seats (old maps' districts, say); NULL: unknown
  basis TEXT NOT NULL,           -- official: checked against the government's own roster / results; secondary: news, Wikipedia, …
  notes TEXT,
  acting INTEGER NOT NULL DEFAULT 0,          -- 1: holds the seat without its regular appointment or election (designated, or by succession)
  appointed_by TEXT REFERENCES offices(id),   -- who put them there, if not the seat's `appointed_by` (a vacancy in an elected seat)
  nominated_on TEXT,
  confirmed_on TEXT,
  expires TEXT,                  -- the scheduled end of a fixed term; appointees often serve past it, until a successor is confirmed
  appointer_id TEXT REFERENCES people(id)     -- derived: who held the appointing office when they were nominated (else confirmed, else took office)
);
CREATE INDEX idx_terms_person ON terms(person_id);
CREATE INDEX idx_terms_seat ON terms(seat_id);

-- Officer roles on a body (Director, Chair, …), usually chosen each January.
CREATE TABLE roles (
  person_id TEXT NOT NULL REFERENCES people(id),
  office_id TEXT NOT NULL REFERENCES offices(id),
  role TEXT,                     -- director (presides over the body) | deputy_director | mayor | deputy_mayor (chosen by the body from its members) | NULL (a local title with no normalized role)
  title TEXT,                    -- the body's own title: 'Chair', 'President', 'Chair Pro Tempore', …
  start_date TEXT,
  end_date TEXT,
  observed_on TEXT
);
CREATE INDEX idx_roles_person ON roles(person_id);

-- Public contact details (`data/34/contacts/`): an office's own (person_id NULL: its page, its clerk), or an
-- officeholder's, while they hold it.
-- Their accounts elsewhere (`people.yml`): each platform's handles, in the order given there.
CREATE TABLE socials (
  person_id TEXT NOT NULL REFERENCES people(id),
  platform TEXT NOT NULL,        -- x | bluesky | instagram | facebook | threads | tiktok | youtube | linkedin
  handle TEXT NOT NULL,          -- as the platform's URLs spell it (`src/socials.ts`); YouTube: a channel id or an @handle
  position INTEGER NOT NULL,
  PRIMARY KEY (person_id, platform, handle)
) WITHOUT ROWID;

CREATE TABLE contacts (
  office_id TEXT NOT NULL REFERENCES offices(id),
  person_id TEXT REFERENCES people(id),
  web TEXT,                      -- their page on the government's site, or the office's
  email TEXT,
  form TEXT,                     -- a web contact form
  locations TEXT NOT NULL,       -- JSON: [{label, address, phone, fax}], each possibly null; phones as '(201) 795-6000'
  sources TEXT NOT NULL,         -- JSON: [url]
  checked TEXT NOT NULL,         -- when last checked against its sources
  notes TEXT
);
CREATE UNIQUE INDEX idx_contacts ON contacts(office_id, COALESCE(person_id, ''));

CREATE TABLE sources (
  id INTEGER PRIMARY KEY,        -- from the URL
  url TEXT NOT NULL UNIQUE
);

CREATE TABLE term_sources (
  term_id INTEGER NOT NULL REFERENCES terms(id),
  source_id INTEGER NOT NULL REFERENCES sources(id),
  position INTEGER NOT NULL,     -- its place in the term's list of sources
  PRIMARY KEY (term_id, source_id)
);

-- The changelog: what each commit that touched `data/` changed, from diffing
-- the seeds before and after it (`electeds build`, `electeds/changes.py`).
CREATE TABLE commits (
  sha TEXT PRIMARY KEY,
  date TEXT NOT NULL,            -- committer date, UTC ('2026-12-17T15:31:19Z')
  subject TEXT NOT NULL
);

CREATE TABLE changes (
  id INTEGER PRIMARY KEY,        -- oldest first
  sha TEXT NOT NULL REFERENCES commits(sha),
  op TEXT NOT NULL,              -- added | removed | changed
  entity TEXT NOT NULL,          -- area | office | seat | person | term | role
  key TEXT NOT NULL,             -- the entity's id; terms: '<seat>/<person>'; roles: '<office>/<person>/<role or title>'
  area_id TEXT,                  -- where it happened, for filtering (no reference: the area may since have been removed)
  person_id TEXT,
  fields TEXT NOT NULL           -- JSON; added / removed: the entity's fields; changed: {"<field>": [old, new]}
);
CREATE INDEX idx_changes_area ON changes(area_id);
CREATE INDEX idx_changes_person ON changes(person_id);
