"""SQLite storage. first_seen is when jobradar first saw a posting, which is the
number that matters for applying early."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    uid TEXT PRIMARY KEY,
    company TEXT, title TEXT, location TEXT, url TEXT, ats TEXT,
    posted TEXT, description TEXT,
    kind TEXT, category TEXT, terms TEXT, us INTEGER,
    score REAL, matched TEXT, missing TEXT,
    first_seen TEXT, last_seen TEXT, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS runs (
    started TEXT, finished TEXT, boards INTEGER, errors INTEGER, fetched INTEGER, kept INTEGER, new INTEGER
);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str, readonly: bool = False) -> sqlite3.Connection:
    """readonly=True never takes a write lock, so it works while a scan is running."""
    from pathlib import Path
    if readonly:
        con = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
        con.row_factory = sqlite3.Row
        return con
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")  # lets the dashboard read during a scan
    con.executescript(SCHEMA)
    return con


def upsert(con, job: dict, tags: dict, seen_at: str) -> bool:
    """Insert or refresh a job. Returns True if it is new."""
    row = con.execute("SELECT uid FROM jobs WHERE uid=?", (job["uid"],)).fetchone()
    vals = {**job, **tags, "terms": json.dumps(tags["terms"]), "us": int(tags["us"])}
    if row:
        con.execute(
            """UPDATE jobs SET title=:title, location=:location, url=:url, posted=:posted,
               description=:description, kind=:kind, category=:category, terms=:terms, us=:us,
               last_seen=:seen, active=1 WHERE uid=:uid""", dict(vals, seen=seen_at))
        return False
    con.execute(
        """INSERT INTO jobs (uid, company, title, location, url, ats, posted, description,
           kind, category, terms, us, first_seen, last_seen, active)
           VALUES (:uid, :company, :title, :location, :url, :ats, :posted, :description,
           :kind, :category, :terms, :us, :seen, :seen, 1)""", dict(vals, seen=seen_at))
    return True


def mark_closed(con, boards_ok: set[str], seen_at: str):
    """Jobs from boards we fetched successfully but didn't see this run are closed."""
    for ats_company in boards_ok:
        ats, company = ats_company.split("|", 1)
        con.execute("UPDATE jobs SET active=0 WHERE ats=? AND company=? AND last_seen<?", (ats, company, seen_at))


def set_score(con, uid, score, matched, missing):
    con.execute("UPDATE jobs SET score=?, matched=?, missing=? WHERE uid=?",
                (score, json.dumps(matched), json.dumps(missing), uid))
