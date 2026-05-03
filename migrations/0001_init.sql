CREATE TABLE officials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  bioguide_id TEXT UNIQUE,
  party TEXT,
  notes TEXT
);

CREATE TABLE terms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  official_id INTEGER NOT NULL REFERENCES officials(id),
  office TEXT NOT NULL,
  jurisdiction_geoid TEXT,
  jurisdiction_name TEXT,
  party TEXT,
  start_date TEXT NOT NULL,
  end_date TEXT,
  source TEXT
);

CREATE INDEX idx_terms_geoid ON terms(jurisdiction_geoid);
CREATE INDEX idx_terms_dates ON terms(start_date, end_date);
CREATE INDEX idx_terms_office ON terms(office);

CREATE TABLE sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  url TEXT,
  fetched_at TEXT NOT NULL
);
