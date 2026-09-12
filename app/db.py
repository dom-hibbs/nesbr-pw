"""Thin SQLite storage layer. No ORM - the schema is small enough that plain
SQL is easier to read and debug than mapping layers, and it keeps the
dependency list (and thus the setup steps for a non-technical user) short."""

import json
import re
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
    check_interval_seconds INTEGER NOT NULL DEFAULT 30,
    match_tag TEXT,
    match_attributes TEXT NOT NULL DEFAULT '[]',
    match_expect TEXT NOT NULL DEFAULT 'present',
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

# Matches a simple single-attribute CSS selector like `[id="foo"]` or
# `button[data-testid="foo"]`, the only shape the old "CSS selector" field
# ever produced from this app's own UI.
_LEGACY_SELECTOR_RE = re.compile(r'^(?P<tag>[a-zA-Z][\w-]*)?\[(?P<attr>[\w:-]+)=["\'](?P<value>[^"\']*)["\']\]$')


def _migrate_legacy_watches(conn: sqlite3.Connection) -> None:
    """Older versions of this app stored a raw CSS selector per watch. Move
    any such rows over to the new tag + attribute-list matching format
    instead of silently dropping them."""
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(watches)").fetchall()}
    if not cols or "match_attributes" in cols or "selector" not in cols:
        return

    print("[db] migrating existing watches to the new element-matching format...")
    old_rows = [dict(r) for r in conn.execute("SELECT * FROM watches").fetchall()]
    conn.execute("ALTER TABLE watches RENAME TO watches_old")
    conn.executescript(SCHEMA)

    for row in old_rows:
        m = _LEGACY_SELECTOR_RE.match((row.get("selector") or "").strip())
        match_tag = m.group("tag") if m else None
        match_attributes = [{"attribute": m.group("attr"), "value": m.group("value")}] if m else []
        conn.execute(
            """INSERT INTO watches
               (id, name, url, domain, check_interval_seconds, match_tag, match_attributes,
                match_expect, desired_quantity, status, last_checked, last_result, created_at)
               VALUES (:id, :name, :url, :domain, :check_interval_seconds, :match_tag, :match_attributes,
                       :match_expect, :desired_quantity, :status, :last_checked, :last_result, :created_at)""",
            {
                "id": row["id"],
                "name": row["name"],
                "url": row["url"],
                "domain": row["domain"],
                "check_interval_seconds": row["check_interval_seconds"],
                "match_tag": match_tag,
                "match_attributes": json.dumps(match_attributes),
                "match_expect": row.get("selector_expect") or "present",
                "desired_quantity": row["desired_quantity"],
                "status": row["status"],
                "last_checked": row["last_checked"],
                "last_result": row["last_result"],
                "created_at": row["created_at"],
            },
        )
        if not m:
            print(f"[db] watch {row['id']!r} ({row['name']!r}) had a selector too complex to auto-migrate - "
                  "please re-enter what to match for it")

    conn.execute("DROP TABLE watches_old")


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _migrate_legacy_watches(conn)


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
    if row is None:
        return None
    d = dict(row)
    if "match_attributes" in d:
        d["match_attributes"] = json.loads(d["match_attributes"]) if d["match_attributes"] else []
    return d


# ---- watches ----

def list_watches() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM watches ORDER BY created_at DESC").fetchall()
        return [row_to_dict(r) for r in rows]


def get_watch(watch_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM watches WHERE id = ?", (watch_id,)).fetchone()
        return row_to_dict(row)


def create_watch(data: dict) -> dict:
    payload = {**data, "created_at": time.time()}
    payload["match_attributes"] = json.dumps(payload.get("match_attributes") or [])
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO watches
               (name, url, domain, check_interval_seconds, match_tag, match_attributes,
                match_expect, desired_quantity, status, created_at)
               VALUES (:name, :url, :domain, :check_interval_seconds, :match_tag, :match_attributes,
                       :match_expect, :desired_quantity, 'active', :created_at)""",
            payload,
        )
        watch_id = cur.lastrowid
    return get_watch(watch_id)


def update_watch(watch_id: int, fields: dict) -> Optional[dict]:
    if not fields:
        return get_watch(watch_id)
    fields = dict(fields)
    if "match_attributes" in fields:
        fields["match_attributes"] = json.dumps(fields["match_attributes"] or [])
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
