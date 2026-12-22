"""SQLite database initialization, schema, and connection helpers."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_CATEGORIES = [
    ("cat_wonen", "Wonen & Hypotheek", "expense", "home", "#3b82f6", None, 1, 10),
    ("cat_energie", "Energie & Water", "expense", "zap", "#f59e0b", None, 1, 20),
    ("cat_boodschappen", "Boodschappen", "expense", "shopping-cart", "#10b981", 600.0, 0, 30),
    ("cat_verzekeringen", "Verzekeringen", "expense", "shield", "#6366f1", None, 1, 40),
    ("cat_abonnementen", "Abonnementen & Internet", "expense", "tv", "#8b5cf6", None, 1, 50),
    ("cat_vervoer", "Vervoer & Brandstof", "expense", "car", "#06b6d4", 250.0, 0, 60),
    ("cat_zorg", "Zorg & Gezondheid", "expense", "heart-pulse", "#ef4444", None, 1, 70),
    ("cat_vrije_tijd", "Uit eten & Vrije tijd", "expense", "utensils", "#ec4899", 250.0, 0, 80),
    ("cat_winkelen", "Kleding & Winkelen", "expense", "shopping-bag", "#f97316", 150.0, 0, 90),
    ("cat_sparen", "Sparen & Beleggen", "expense", "piggy-bank", "#14b8a6", None, 1, 100),
    ("cat_overig_uit", "Overige uitgaven", "expense", "tag", "#64748b", None, 0, 110),
    ("cat_salaris", "Salaris", "income", "briefcase", "#22c55e", None, 1, 210),
    ("cat_toeslagen", "Toeslagen & Teruggave", "income", "landmark", "#84cc16", None, 1, 220),
    ("cat_bijverdienste", "Freelance & Verkoop", "income", "coins", "#0ea5e9", None, 0, 230),
    ("cat_overig_in", "Overige inkomsten", "income", "plus-circle", "#10b981", None, 0, 240),
]

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS persons (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    entity_id TEXT UNIQUE,
    avatar_url TEXT,
    is_ha_person INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    account_type TEXT NOT NULL DEFAULT 'checking',
    iban_last4 TEXT,
    color TEXT NOT NULL DEFAULT '#03a9f4',
    icon TEXT NOT NULL DEFAULT 'landmark',
    initial_balance REAL NOT NULL DEFAULT 0.0,
    balance_entity_id TEXT,
    is_archived INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_persons (
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    person_id TEXT NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    share_percentage REAL NOT NULL DEFAULT 100.0,
    PRIMARY KEY (account_id, person_id)
);

CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'expense',
    icon TEXT NOT NULL DEFAULT 'tag',
    color TEXT NOT NULL DEFAULT '#64748b',
    monthly_budget REAL,
    is_fixed_default INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS recurring_rules (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    to_account_id TEXT REFERENCES accounts(id) ON DELETE SET NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    source_type TEXT NOT NULL DEFAULT 'manual',
    amount REAL NOT NULL DEFAULT 0.0,
    entity_id TEXT,
    entity_mode TEXT NOT NULL DEFAULT 'scheduled_value',
    entity_multiplier REAL NOT NULL DEFAULT 1.0,
    entity_offset REAL NOT NULL DEFAULT 0.0,
    last_entity_value REAL,
    last_entity_synced_at TEXT,
    frequency TEXT NOT NULL,
    interval INTEGER NOT NULL DEFAULT 1,
    weekdays TEXT NOT NULL DEFAULT '[]',
    monthly_mode TEXT NOT NULL DEFAULT 'day_of_month',
    day_of_month INTEGER,
    nth_week INTEGER,
    nth_weekday INTEGER,
    month_of_year INTEGER,
    start_date TEXT NOT NULL,
    end_date TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount REAL NOT NULL,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    to_account_id TEXT REFERENCES accounts(id) ON DELETE SET NULL,
    category_id TEXT REFERENCES categories(id) ON DELETE SET NULL,
    person_id TEXT REFERENCES persons(id) ON DELETE SET NULL,
    recurring_rule_id TEXT REFERENCES recurring_rules(id) ON DELETE SET NULL,
    occurrence_date TEXT,
    source TEXT NOT NULL DEFAULT 'manual',
    entity_id TEXT,
    status TEXT NOT NULL DEFAULT 'booked',
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_tx_account ON transactions(account_id);
CREATE INDEX IF NOT EXISTS idx_tx_rule_occ ON transactions(recurring_rule_id, occurrence_date);

CREATE TABLE IF NOT EXISTS entity_monthly_snapshots (
    id TEXT PRIMARY KEY,
    recurring_rule_id TEXT NOT NULL REFERENCES recurring_rules(id) ON DELETE CASCADE,
    month_key TEXT NOT NULL,
    value REAL NOT NULL,
    raw_state TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE(recurring_rule_id, month_key)
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Database:
    """Thin SQLite wrapper with WAL mode and seeded defaults."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self.session() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.executescript(SCHEMA_SQL)

            existing = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
            if existing == 0:
                conn.executemany(
                    """
                    INSERT INTO categories (id, name, kind, icon, color, monthly_budget, is_fixed_default, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    DEFAULT_CATEGORIES,
                )

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.session() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.session() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
