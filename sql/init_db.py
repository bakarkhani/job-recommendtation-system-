"""
Week 1 – SQL Schema Design & Initialization
Creates all tables needed for the Job Recommendation System.
Run directly:  python sql/init_db.py
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'jobs.db')

SCHEMA = """
-- ─────────────────────────────────────────────
-- CORE TABLES
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS jobs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT    NOT NULL,
    company          TEXT    NOT NULL,
    location         TEXT    NOT NULL,
    skills           TEXT    NOT NULL,   -- comma-separated skill tags
    salary_min       REAL,
    salary_max       REAL,
    source           TEXT    DEFAULT 'kaggle',
    posted_date      TEXT    DEFAULT (DATE('now')),
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    -- Extended columns (Week 2+ additions)
    work_mode        TEXT    DEFAULT '',  -- remote | on-site | hybrid
    job_type         TEXT    DEFAULT '',  -- full-time | part-time | contract
    experience_level TEXT    DEFAULT '',  -- junior | mid | senior | lead
    description      TEXT    DEFAULT '',  -- full job description
    apply_url        TEXT    DEFAULT '',  -- direct apply link
    country          TEXT    DEFAULT ''   -- country code / name
);

CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL,
    email        TEXT    UNIQUE NOT NULL,
    resume_path  TEXT,                       -- path to uploaded PDF
    skills       TEXT,                       -- extracted skills (comma-separated)
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS applications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id),
    job_id       INTEGER NOT NULL REFERENCES jobs(id),
    status       TEXT    NOT NULL DEFAULT 'pending',  -- pending | sent | failed
    email_draft  TEXT,                                -- AI-generated email body
    sent_at      DATETIME,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS kafka_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    topic        TEXT    NOT NULL,
    partition    INTEGER DEFAULT 0,
    offset_val   INTEGER,
    key_val      TEXT,
    value        TEXT    NOT NULL,          -- raw JSON message
    received_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- ─────────────────────────────────────────────
-- WEEK 3: EMAIL & APPLICATIONS
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS applications_sent (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         TEXT    DEFAULT 'anonymous',
    job_id          INTEGER,
    recipient_email TEXT    NOT NULL,
    subject         TEXT    NOT NULL,
    body            TEXT,
    attachments     TEXT,               -- JSON array of attachment paths
    status          TEXT    DEFAULT 'sent',  -- sent | failed | bounced
    sent_at         DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS trending_skills (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    skill       TEXT    NOT NULL,
    count       INTEGER NOT NULL DEFAULT 0,
    window_end  TEXT    NOT NULL,  -- ISO timestamp for the window
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(skill, window_end)
);

-- ─────────────────────────────────────────────
-- ANALYTICS SUPPORT TABLE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS skill_trends (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    skill        TEXT    NOT NULL,
    count        INTEGER NOT NULL DEFAULT 0,
    week_start   TEXT    NOT NULL,           -- ISO date of week start
    UNIQUE(skill, week_start)
);

-- ─────────────────────────────────────────────
-- INDEXES
-- ─────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_jobs_location   ON jobs(location);
CREATE INDEX IF NOT EXISTS idx_jobs_posted     ON jobs(posted_date);
CREATE INDEX IF NOT EXISTS idx_apps_user       ON applications(user_id);
CREATE INDEX IF NOT EXISTS idx_apps_job        ON applications(job_id);
CREATE INDEX IF NOT EXISTS idx_kafka_topic     ON kafka_events(topic);
CREATE INDEX IF NOT EXISTS idx_skill_trend     ON skill_trends(skill, week_start);
CREATE INDEX IF NOT EXISTS idx_apps_sent_user  ON applications_sent(user_id);
CREATE INDEX IF NOT EXISTS idx_apps_sent_job   ON applications_sent(job_id);
CREATE INDEX IF NOT EXISTS idx_trending_skill  ON trending_skills(skill, window_end);
"""


def migrate_db():
    """
    Safely add new columns to an existing database.
    Uses ALTER TABLE ADD COLUMN (ignores errors if column already exists).
    """
    NEW_COLUMNS = [
        ("jobs", "source",            "TEXT DEFAULT 'kaggle'"),
        ("jobs", "posted_date",       "TEXT DEFAULT (DATE('now'))"),
        ("jobs", "created_at",        "DATETIME DEFAULT CURRENT_TIMESTAMP"),
        ("jobs", "work_mode",         "TEXT DEFAULT ''"),
        ("jobs", "job_type",          "TEXT DEFAULT ''"),
        ("jobs", "experience_level",  "TEXT DEFAULT ''"),
        ("jobs", "description",       "TEXT DEFAULT ''"),
        ("jobs", "apply_url",         "TEXT DEFAULT ''"),
        ("jobs", "country",           "TEXT DEFAULT ''"),
    ]
    conn = sqlite3.connect(DB_PATH)
    for table, column, col_def in NEW_COLUMNS:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
            print(f"[migrate_db] Added column: {table}.{column}")
        except sqlite3.OperationalError:
            pass  # Column already exists
    conn.commit()
    conn.close()
    print("[migrate_db] Schema migration complete.")


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()
    print(f"[init_db] Database initialized at: {DB_PATH}")
    migrate_db()  # ensure new columns exist on every run


if __name__ == '__main__':
    init_db()
    print("[init_db] All tables created successfully.")
