"""SQLite helpers. Every write goes through write_txn, which opens BEGIN IMMEDIATE."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class ConfigMismatch(RuntimeError):
    """The database was created with a different mode or planning configuration."""


def connect(path: str | Path, *, init_schema: bool = True) -> sqlite3.Connection:
    """Open one connection. Each request opens its own; only startup needs init_schema."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    if init_schema:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        migrate(conn)
    return conn


# Columns added after a table first shipped. CREATE TABLE IF NOT EXISTS leaves old tables as they were.
ADDED_COLUMNS = {
    "evidence": [("document_id", "TEXT"), ("locator_json", "TEXT")],
    "claims": [("source_column", "TEXT")],
}


def migrate(conn: sqlite3.Connection) -> None:
    for table, columns in ADDED_COLUMNS.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, decl in columns:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    conn.execute("CREATE INDEX IF NOT EXISTS evidence_document ON evidence(document_id)")
    _decisions_case_optional(conn)


def _decisions_case_optional(conn: sqlite3.Connection) -> None:
    """decisions.case_id became nullable (claim conflicts have no case). Rebuild an older table once."""
    cols = {r["name"]: r for r in conn.execute("PRAGMA table_info(decisions)")}
    if not cols or not cols["case_id"]["notnull"]:
        return
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='decisions'").fetchone()["sql"]
    new_sql = sql.replace("case_id             TEXT NOT NULL REFERENCES cases(id)", "case_id             TEXT REFERENCES cases(id)", 1)
    if new_sql == sql:
        return  # an unknown layout: leave it alone
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("ALTER TABLE decisions RENAME TO decisions_old")
        conn.execute(new_sql)
        conn.execute("INSERT INTO decisions SELECT * FROM decisions_old")
        conn.execute("DROP TABLE decisions_old")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


@contextmanager
def write_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return None if row is None else row["value"]


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_json_meta(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    raw = get_meta(conn, key)
    return default if raw is None else json.loads(raw)


def set_json_meta(conn: sqlite3.Connection, key: str, value: Any) -> None:
    set_meta(conn, key, json.dumps(value, sort_keys=True))


def pin_configuration(conn: sqlite3.Connection, config: dict[str, Any]) -> None:
    """Pin mode, plant and planning settings on first use; refuse any later change.

    Runs before any other write so a live database cannot be opened in replay mode
    (or with a different workweek or plan) and silently mixed.
    """
    with write_txn(conn):
        stored = get_json_meta(conn, "config")
        if stored is None:
            set_json_meta(conn, "config", config)
            return
        if stored != config:
            changed = sorted(k for k in set(stored) | set(config) if stored.get(k) != config.get(k))
            raise ConfigMismatch(
                "database was created with different settings; use a new database for: "
                + ", ".join(changed)
            )
