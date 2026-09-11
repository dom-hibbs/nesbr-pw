"""Thin SQLite storage layer. No ORM - the schema is small enough that plain
SQL is easier to read and debug than mapping layers, and it keeps the
dependency list (and thus the setup steps for a non-technical user) short."""

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA_DIR / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    monitor_mode TEXT NOT NULL DEFAULT 'http',
    check_interval_seconds INTEGER NOT NULL DEFAULT 30,
    detection_mode TEXT NOT NULL DEFAULT 'auto',
    selector TEXT,
    selector_expect TEXT,
    desired_quantity INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    last_checked REAL,
    last_result TEXT,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS vendor_logins (
    domain TEXT PRIMARY KEY,
    logged_in INTEGER NOT NULL DEFAULT 0,
    last_login_at REAL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    watch_id INTEGER,
    timestamp REAL NOT NULL,
    event_type TEXT NOT NULL,
    message TEXT
);
"""


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict]:
    return dict(row) if row is not None else None


# ---- watches ----

def list_watches() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM watches ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def get_watch(watch_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM watches WHERE id = ?", (watch_id,)).fetchone()
        return row_to_dict(row)


def create_watch(data: dict) -> dict:
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO watches
               (name, url, domain, monitor_mode, check_interval_seconds,
                detection_mode, selector, selector_expect, desired_quantity,
                status, created_at)
               VALUES (:name, :url, :domain, :monitor_mode, :check_interval_seconds,
                       :detection_mode, :selector, :selector_expect, :desired_quantity,
                       'active', :created_at)""",
            {**data, "created_at": time.time()},
        )
        watch_id = cur.lastrowid
    return get_watch(watch_id)


def update_watch(watch_id: int, fields: dict) -> Optional[dict]:
    if not fields:
        return get_watch(watch_id)
    columns = ", ".join(f"{k} = :{k}" for k in fields)
    with get_conn() as conn:
        conn.execute(f"UPDATE watches SET {columns} WHERE id = :id", {**fields, "id": watch_id})
    return get_watch(watch_id)


def delete_watch(watch_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM watches WHERE id = ?", (watch_id,))
        conn.execute("DELETE FROM events WHERE watch_id = ?", (watch_id,))


def record_check_result(watch_id: int, status: str, message: str) -> None:
    now = time.time()
    with get_conn() as conn:
        conn.execute(
            "UPDATE watches SET status = ?, last_checked = ?, last_result = ? WHERE id = ?",
            (status, now, message, watch_id),
        )
        conn.execute(
            "INSERT INTO events (watch_id, timestamp, event_type, message) VALUES (?, ?, ?, ?)",
            (watch_id, now, status, message),
        )


# ---- settings ----

def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def all_settings() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}


# ---- vendor logins ----

def get_vendor_login(domain: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM vendor_logins WHERE domain = ?", (domain,)).fetchone()
        if row:
            return dict(row)
        return {"domain": domain, "logged_in": 0, "last_login_at": None}


def set_vendor_login(domain: str, logged_in: bool) -> None:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO vendor_logins (domain, logged_in, last_login_at)
               VALUES (:domain, :logged_in, :ts)
               ON CONFLICT(domain) DO UPDATE SET logged_in = :logged_in, last_login_at = :ts""",
            {"domain": domain, "logged_in": int(logged_in), "ts": time.time()},
        )


def known_domains() -> list[str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT domain FROM watches").fetchall()
        return [r["domain"] for r in rows]
