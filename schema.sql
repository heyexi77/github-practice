PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  name         TEXT,
  github       TEXT,
  interests    TEXT,
  tech_prefs   TEXT,
  skill_self   TEXT,
  contrib_type TEXT,
  weekly_hours REAL,
  updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  repo_full_name  TEXT NOT NULL UNIQUE,
  topics          TEXT,
  language        TEXT,
  activity        TEXT,
  entry_condition TEXT,
  synced_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS issues (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id  INTEGER NOT NULL REFERENCES projects(id),
  number      INTEGER NOT NULL,
  title       TEXT NOT NULL,
  labels      TEXT,
  body        TEXT,
  claim_state TEXT NOT NULL DEFAULT 'open',
  difficulty  TEXT,
  est_hours   REAL,
  UNIQUE(project_id, number)
);

CREATE TABLE IF NOT EXISTS recommendations (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES students(id),
  issue_id   INTEGER NOT NULL REFERENCES issues(id),
  score      REAL NOT NULL,
  reason     TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  issue_id   INTEGER NOT NULL REFERENCES issues(id),
  student_id INTEGER NOT NULL REFERENCES students(id),
  status     TEXT NOT NULL DEFAULT 'todo',
  progress   REAL NOT NULL DEFAULT 0,
  started_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS progress (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id      INTEGER NOT NULL REFERENCES tasks(id),
  step         TEXT,
  help_records TEXT,
  created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pr_records (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id       INTEGER NOT NULL REFERENCES tasks(id),
  pr_url        TEXT,
  changed_files TEXT,
  ci_status     TEXT NOT NULL DEFAULT 'pending',
  review_state  TEXT NOT NULL DEFAULT 'pending',
  checked_at    TEXT
);

CREATE TABLE IF NOT EXISTS growth_reports (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id   INTEGER NOT NULL REFERENCES students(id),
  period       TEXT NOT NULL,
  content      TEXT NOT NULL,
  generated_at TEXT NOT NULL
);
