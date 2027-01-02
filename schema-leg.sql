-- The New Jersey Legislature's records: bills, their histories and sponsors, committee seats, and every floor and
-- committee roll call with each member's vote.
--
-- Loaded from the Legislature's bulk downloads (https://pub.njleg.gov/), not from `data/`: `electeds leg build`
-- renders `build/leg.sql`, which drops these tables, recreates them from this file, and loads every mirrored session;
-- `electeds load leg` writes only what changed.
-- The seed build (`schema.sql`) leaves them alone. No foreign keys to the seed tables, so either can be rebuilt alone.
--
-- A session is the Legislature that starts in an even year: 2024 is 2024–25. Bills are `<type><number>` ('S4834',
-- 'AJR12') and unique within a session. Dates are ISO `YYYY-MM-DD`.

-- Everyone who served in a mirrored session. `id` is their `people` id when the seeds have them (matched by the
-- Roster Key their terms cite), else a slug of their name in the same form.
CREATE TABLE legislators (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,           -- 'Nicholas P. Scutari'
  sort_name TEXT NOT NULL       -- 'Scutari, Nicholas P.': as the Legislature's files write it
);

-- Each Roster Key in a session's roster: one person's service in one house (someone who moves from the Assembly to
-- the Senate has two). As of the file's date, so members who left mid-session are here with their status.
CREATE TABLE leg_members (
  session INTEGER NOT NULL,
  roster_key INTEGER NOT NULL,
  legislator_id TEXT NOT NULL,
  house TEXT NOT NULL,          -- A | S
  district INTEGER NOT NULL,
  party TEXT,
  status TEXT,                  -- 'Active', 'Resigned', …
  position TEXT,                -- leadership title, e.g. 'Republican Whip'
  PRIMARY KEY (session, roster_key)
);
CREATE INDEX idx_leg_members_legislator ON leg_members(legislator_id);

CREATE TABLE leg_committees (
  session INTEGER NOT NULL,
  code TEXT NOT NULL,           -- 'STR': Senate Transportation
  name TEXT NOT NULL,
  house TEXT,                   -- A | S; NULL: joint
  type TEXT,                    -- 'Standing Reference', 'Special', …
  PRIMARY KEY (session, code)
);

-- Committee membership as of the file's date. `active` is 0 where the file marks a seat as no longer held (its
-- `updated` is when that changed); seats that changed earlier in the session may be missing.
CREATE TABLE leg_committee_seats (
  session INTEGER NOT NULL,
  committee TEXT NOT NULL,
  legislator_id TEXT NOT NULL,
  position TEXT,                -- chair | vice-chair | NULL (member); other codes as the file gives them
  active INTEGER NOT NULL,
  updated TEXT
);
CREATE INDEX idx_leg_committee_seats ON leg_committee_seats(session, committee);
CREATE INDEX idx_leg_committee_seats_legislator ON leg_committee_seats(legislator_id);

CREATE TABLE leg_bills (
  session INTEGER NOT NULL,
  bill TEXT NOT NULL,
  version TEXT,                 -- the current version's full number: 'S4834 ScaSsAa (SS/1R)'
  synopsis TEXT,
  abstract TEXT,                -- the Legislature's short description: 'Motorized bicycles-regulate'
  status TEXT,                  -- current status code (a committee code while in committee; 'APP': approved)
  introduced TEXT,
  last_action TEXT,
  governor_action TEXT,         -- APP (approved) | AV (absolute veto) | CV (conditional veto) | PV (pocket veto) | LIV (line-item veto)
  governor_date TEXT,
  chapter TEXT,                 -- 'P.L.2025, c.285'
  effective TEXT,
  codification TEXT,            -- statutes it adds or amends: '39:6A-4.8, 39:4-14.3i.1 to 39:4-14.3i.3 et al'
  identical TEXT,               -- the identical bill in the other house
  previous TEXT,                -- its number in the previous session, as the file gives it
  PRIMARY KEY (session, bill)
);

-- Each step in a bill's history, with the Legislature's action codes ('INT 1RS REF STR', 'REP/SCA 2RS', 'PS', …) and
-- comments (passage tallies: '(28-9)', yes-no or yes-no-abstain).
CREATE TABLE leg_bill_actions (
  session INTEGER NOT NULL,
  bill TEXT NOT NULL,
  seq INTEGER NOT NULL,         -- the file's order; not always unique
  date TEXT,
  house TEXT,                   -- A | S | G (governor)
  action TEXT NOT NULL,
  comment TEXT
);
CREATE INDEX idx_leg_bill_actions ON leg_bill_actions(session, bill);

CREATE TABLE leg_sponsors (
  session INTEGER NOT NULL,
  bill TEXT NOT NULL,
  seq INTEGER NOT NULL,         -- the file's order; not always unique
  legislator_id TEXT NOT NULL,
  type TEXT NOT NULL,           -- prime | co
  added TEXT,
  withdrawn TEXT
);
CREATE INDEX idx_leg_sponsors ON leg_sponsors(session, bill);
CREATE INDEX idx_leg_sponsors_legislator ON leg_sponsors(legislator_id);

-- The Legislature's subject headings, and the bills under each.
CREATE TABLE leg_subjects (
  key TEXT PRIMARY KEY,         -- 'TRANSPORT'
  name TEXT NOT NULL,
  parent TEXT
);
CREATE TABLE leg_bill_subjects (
  session INTEGER NOT NULL,
  bill TEXT NOT NULL,
  subject TEXT NOT NULL
);
CREATE INDEX idx_leg_bill_subjects_bill ON leg_bill_subjects(session, bill);
CREATE INDEX idx_leg_bill_subjects_subject ON leg_bill_subjects(subject);

-- One vote. On the floor: one house, bill, date and action ('3RDG FINAL PASSAGE', 'CONCUR ASMB AMEND', 'MOTION TAB
-- MOTION', …). In committee: one committee's agenda (date and time), bill and action ('r/favorably', 'r/Sca' (reported
-- with Senate committee amendments), 'Not rep./Aca', …). `history_seq` is the `leg_bill_actions` entry whose tally
-- this roll call matches, which says what the vote decided ('PS': passed the Senate; 'PA PBH': passed the Assembly,
-- and so both houses).
CREATE TABLE leg_roll_calls (
  id INTEGER PRIMARY KEY,       -- from `key` (`electeds/sql.py`'s `stable_id`)
  key TEXT NOT NULL UNIQUE,     -- 'S-20260112-S4834-3rdg-final-passage', 'STR-202512041100-S4834-r-sca'
  session INTEGER NOT NULL,
  bill TEXT NOT NULL,
  date TEXT NOT NULL,
  time TEXT,                    -- committee agendas only: 'HH:MM'
  house TEXT NOT NULL,          -- A | S
  committee TEXT,               -- NULL: the floor
  action TEXT NOT NULL,
  yes INTEGER NOT NULL,
  no INTEGER NOT NULL,
  abstain INTEGER NOT NULL,
  not_voting INTEGER NOT NULL,
  history_seq INTEGER
);
CREATE INDEX idx_leg_roll_calls_bill ON leg_roll_calls(session, bill);
CREATE INDEX idx_leg_roll_calls_date ON leg_roll_calls(date);

CREATE TABLE leg_votes (
  roll_call INTEGER NOT NULL,   -- leg_roll_calls.id
  legislator_id TEXT NOT NULL,
  vote TEXT NOT NULL,           -- yes | no | abstain | not voting
  PRIMARY KEY (roll_call, legislator_id)
) WITHOUT ROWID;
CREATE INDEX idx_leg_votes_legislator ON leg_votes(legislator_id);
