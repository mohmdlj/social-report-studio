"""SQLite persistence for accounts, favorites, brand presets, templates, jobs, and cached posts."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from config import DB_PATH

_LOCK = threading.Lock()


def _conn(db_path: Path = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), timeout=20.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    return con


def init_db(db_path: Path = DB_PATH) -> None:
    with _LOCK:
        with _conn(db_path) as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    label TEXT NOT NULL,
                    username TEXT DEFAULT '',
                    status TEXT DEFAULT 'unknown',
                    last_verified TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS favorites (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    handle TEXT NOT NULL,
                    url TEXT NOT NULL,
                    label TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(platform, handle)
                );
                CREATE TABLE IF NOT EXISTS templates (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    pages_json TEXT NOT NULL,
                    date_from TEXT NOT NULL,
                    date_to TEXT NOT NULL,
                    tz_name TEXT NOT NULL,
                    options_json TEXT NOT NULL,
                    profiles_json TEXT DEFAULT '[]',
                    posts_json TEXT DEFAULT '[]',
                    status TEXT NOT NULL,
                    error TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
            """)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---- Accounts ----
def list_accounts() -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute("SELECT * FROM accounts ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def upsert_account(label: str, platform: str = "instagram", username: str = "", status: str = "connected", account_id: Optional[str] = None) -> dict[str, Any]:
    aid = account_id or str(uuid.uuid4())[:8]
    now = _now()
    with _LOCK:
        with _conn() as con:
            con.execute(
                """INSERT INTO accounts (id, platform, label, username, status, last_verified, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     label=excluded.label, username=excluded.username,
                     status=excluded.status, last_verified=excluded.last_verified""",
                (aid, platform, label, username, status, now if status == "connected" else "", now),
            )
    return {"id": aid, "platform": platform, "label": label, "username": username, "status": status, "last_verified": now if status == "connected" else ""}


def update_account_status(account_id: str, status: str, username: str = "") -> None:
    now = _now()
    with _LOCK:
        with _conn() as con:
            if username:
                con.execute("UPDATE accounts SET status=?, username=?, last_verified=? WHERE id=?", (status, username, now, account_id))
            else:
                con.execute("UPDATE accounts SET status=?, last_verified=? WHERE id=?", (status, now, account_id))


def delete_account(account_id: str) -> None:
    with _LOCK:
        with _conn() as con:
            con.execute("DELETE FROM accounts WHERE id=?", (account_id,))


# ---- Favorites ----
def list_favorites() -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute("SELECT * FROM favorites ORDER BY platform, handle").fetchall()
    return [dict(r) for r in rows]


def add_favorite(platform: str, handle: str, url: str, label: str = "") -> dict[str, Any]:
    fid = str(uuid.uuid4())[:8]
    now = _now()
    with _LOCK:
        with _conn() as con:
            con.execute(
                """INSERT INTO favorites (id, platform, handle, url, label, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(platform, handle) DO UPDATE SET url=excluded.url, label=excluded.label""",
                (fid, platform, handle, url, label or f"@{handle}", now),
            )
    return {"id": fid, "platform": platform, "handle": handle, "url": url, "label": label or f"@{handle}"}


def delete_favorite(fav_id: str) -> None:
    with _LOCK:
        with _conn() as con:
            con.execute("DELETE FROM favorites WHERE id=?", (fav_id,))


# ---- Templates ----
def list_templates() -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute("SELECT * FROM templates ORDER BY updated_at DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["config"] = json.loads(d.pop("config_json", "{}"))
        out.append(d)
    return out


def save_template(name: str, config: dict[str, Any], template_id: Optional[str] = None) -> dict[str, Any]:
    tid = template_id or str(uuid.uuid4())[:8]
    now = _now()
    with _LOCK:
        with _conn() as con:
            con.execute(
                """INSERT INTO templates (id, name, config_json, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET name=excluded.name, config_json=excluded.config_json, updated_at=excluded.updated_at""",
                (tid, name, json.dumps(config, ensure_ascii=False), now),
            )
    return {"id": tid, "name": name, "config": config, "updated_at": now}


def delete_template(template_id: str) -> None:
    with _LOCK:
        with _conn() as con:
            con.execute("DELETE FROM templates WHERE id=?", (template_id,))


# ---- Jobs (history + offline re-export cache) ----
def save_job(
    job_id: str,
    title: str,
    pages: list[dict[str, Any]],
    date_from: str,
    date_to: str,
    tz_name: str,
    options: dict[str, Any],
    status: str = "running",
    profiles: Optional[list[dict[str, Any]]] = None,
    posts: Optional[list[dict[str, Any]]] = None,
    error: str = "",
) -> None:
    now = _now()
    with _LOCK:
        with _conn() as con:
            existing = con.execute("SELECT created_at FROM jobs WHERE id=?", (job_id,)).fetchone()
            created = existing["created_at"] if existing else now
            con.execute(
                """INSERT INTO jobs (id, title, pages_json, date_from, date_to, tz_name, options_json, profiles_json, posts_json, status, error, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     title=excluded.title, status=excluded.status,
                     profiles_json=excluded.profiles_json, posts_json=excluded.posts_json,
                     error=excluded.error, updated_at=excluded.updated_at""",
                (
                    job_id,
                    title,
                    json.dumps(pages, ensure_ascii=False),
                    date_from,
                    date_to,
                    tz_name,
                    json.dumps(options, ensure_ascii=False),
                    json.dumps(profiles or [], ensure_ascii=False),
                    json.dumps(posts or [], ensure_ascii=False),
                    status,
                    error,
                    created,
                    now,
                ),
            )


def list_jobs(limit: int = 40) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = con.execute(
            "SELECT id, title, pages_json, date_from, date_to, tz_name, options_json, status, error, created_at, updated_at, json_array_length(posts_json) AS post_count FROM jobs ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["pages"] = json.loads(d.pop("pages_json", "[]"))
        d["options"] = json.loads(d.pop("options_json", "{}"))
        out.append(d)
    return out


def get_job(job_id: str) -> Optional[dict[str, Any]]:
    with _conn() as con:
        row = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["pages"] = json.loads(d.pop("pages_json", "[]"))
    d["options"] = json.loads(d.pop("options_json", "{}"))
    d["profiles"] = json.loads(d.pop("profiles_json", "[]"))
    d["posts"] = json.loads(d.pop("posts_json", "[]"))
    return d


def delete_job(job_id: str) -> None:
    with _LOCK:
        with _conn() as con:
            con.execute("DELETE FROM jobs WHERE id=?", (job_id,))


# ---- Settings ----
def get_setting(key: str, default: Any = None) -> Any:
    with _conn() as con:
        row = con.execute("SELECT value_json FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value_json"]) if row else default


def set_setting(key: str, value: Any) -> None:
    with _LOCK:
        with _conn() as con:
            con.execute(
                """INSERT INTO settings (key, value_json) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json""",
                (key, json.dumps(value, ensure_ascii=False)),
            )


init_db()
