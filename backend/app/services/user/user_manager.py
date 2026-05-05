"""
User Manager
============
Thread-safe, SQLite-backed user store with API key management,
credit tracking, and usage logging.

Tables:
    users       — user accounts with credit balance
    api_keys    — API keys linked to users
    usage_logs  — per-job credit deduction records

Public interface:
    user_manager.create_user(name, email, credits)  -> User
    user_manager.get_user(user_id)                  -> User | None
    user_manager.get_user_by_api_key(key)           -> User | None
    user_manager.generate_api_key(user_id)          -> str
    user_manager.deduct_credits(user_id, amount, job_id) -> bool
    user_manager.get_usage(user_id)                 -> UsageSummary
    user_manager.log_usage(user_id, job_id, credits_used, duration_seconds)
    user_manager.get_stats()                        -> SystemStats
"""

import hashlib
import logging
import secrets
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_DDL = """
CREATE TABLE IF NOT EXISTS users (
    user_id    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    email      TEXT UNIQUE NOT NULL,
    credits    INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    key_id     TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    key_hash   TEXT UNIQUE NOT NULL,
    key_prefix TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_used  TEXT
);

CREATE TABLE IF NOT EXISTS usage_logs (
    log_id          TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    job_id          TEXT NOT NULL,
    credits_used    INTEGER NOT NULL DEFAULT 0,
    duration_seconds REAL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_api_keys_hash   ON api_keys(key_hash);
CREATE INDEX IF NOT EXISTS idx_usage_user      ON usage_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_usage_created   ON usage_logs(created_at);
"""

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@dataclass
class User:
    user_id:    str
    name:       str
    email:      str
    credits:    int
    created_at: datetime
    updated_at: datetime


@dataclass
class UsageSummary:
    user_id:          str
    credits_remaining: int
    credits_used:     int
    jobs_count:       int
    avg_duration_seconds: float | None


@dataclass
class SystemStats:
    total_jobs:    int
    active_jobs:   int
    failed_jobs:   int
    done_jobs:     int
    total_users:   int
    failure_rate:  float   # 0.0–1.0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _short_id() -> str:
    return secrets.token_hex(8)


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def _hash_key(raw_key: str) -> str:
    """SHA-256 hash of the raw API key for secure storage."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def _row_to_user(row: sqlite3.Row) -> User:
    return User(
        user_id=row["user_id"],
        name=row["name"],
        email=row["email"],
        credits=row["credits"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


# ---------------------------------------------------------------------------
# UserManager
# ---------------------------------------------------------------------------

class UserManager:
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            conn = _connect(self._db_path)
            try:
                conn.executescript(_DDL)
                conn.commit()
            finally:
                conn.close()
        logger.info("User database ready: %s", self._db_path)

    # ------------------------------------------------------------------
    # User CRUD
    # ------------------------------------------------------------------

    def create_user(
        self,
        name: str,
        email: str,
        initial_credits: int | None = None,
    ) -> tuple[User, str]:
        """
        Create a new user and generate their first API key.

        Args:
            name:             Display name.
            email:            Unique email address.
            initial_credits:  Starting credit balance (defaults to DEFAULT_CREDITS).

        Returns:
            (User, raw_api_key) — the raw key is shown once and never stored.

        Raises:
            ValueError: If email already exists.
        """
        credits = initial_credits if initial_credits is not None else settings.DEFAULT_CREDITS
        user_id = _short_id()
        now = _now_iso()

        with self._lock:
            conn = _connect(self._db_path)
            try:
                try:
                    conn.execute(
                        "INSERT INTO users (user_id, name, email, credits, created_at, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (user_id, name, email, credits, now, now),
                    )
                except sqlite3.IntegrityError:
                    raise ValueError(f"Email '{email}' is already registered.")
                conn.commit()
            finally:
                conn.close()

        user = User(
            user_id=user_id, name=name, email=email, credits=credits,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        raw_key = self.generate_api_key(user_id)
        logger.info("Created user %s (%s) with %d credits", user_id, email, credits)
        return user, raw_key

    def get_user(self, user_id: str) -> User | None:
        conn = _connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id=?", (user_id,)
            ).fetchone()
        finally:
            conn.close()
        return _row_to_user(row) if row else None

    def get_user_by_email(self, email: str) -> User | None:
        conn = _connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT * FROM users WHERE email=?", (email,)
            ).fetchone()
        finally:
            conn.close()
        return _row_to_user(row) if row else None

    def list_users(self, limit: int = 50, offset: int = 0) -> tuple[list[User], int]:
        conn = _connect(self._db_path)
        try:
            total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            rows = conn.execute(
                "SELECT * FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        finally:
            conn.close()
        return [_row_to_user(r) for r in rows], total

    # ------------------------------------------------------------------
    # API Key management
    # ------------------------------------------------------------------

    def generate_api_key(self, user_id: str) -> str:
        """
        Generate a new API key for *user_id* and store its hash.

        Returns the raw key — shown once, never retrievable again.
        """
        raw_key = f"aivg_{secrets.token_urlsafe(32)}"
        key_hash = _hash_key(raw_key)
        key_prefix = raw_key[:12]  # e.g. "aivg_abc123" for display
        key_id = _short_id()
        now = _now_iso()

        with self._lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    "INSERT INTO api_keys (key_id, user_id, key_hash, key_prefix, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (key_id, user_id, key_hash, key_prefix, now),
                )
                conn.commit()
            finally:
                conn.close()

        logger.info("Generated API key for user %s (prefix=%s)", user_id, key_prefix)
        return raw_key

    def get_user_by_api_key(self, raw_key: str) -> User | None:
        """
        Look up the user associated with *raw_key*.
        Updates last_used timestamp on hit.
        Returns None if key is invalid.
        """
        key_hash = _hash_key(raw_key)
        now = _now_iso()

        conn = _connect(self._db_path)
        try:
            row = conn.execute(
                """
                SELECT u.* FROM users u
                JOIN api_keys k ON k.user_id = u.user_id
                WHERE k.key_hash = ?
                """,
                (key_hash,),
            ).fetchone()
        finally:
            conn.close()

        if row:
            # Update last_used asynchronously (best-effort, no lock needed for this)
            try:
                with self._lock:
                    conn2 = _connect(self._db_path)
                    try:
                        conn2.execute(
                            "UPDATE api_keys SET last_used=? WHERE key_hash=?",
                            (now, key_hash),
                        )
                        conn2.commit()
                    finally:
                        conn2.close()
            except Exception:
                pass
            return _row_to_user(row)
        return None

    def get_api_keys(self, user_id: str) -> list[dict]:
        """Return API key metadata (prefix + dates) for a user. Never returns hashes."""
        conn = _connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT key_id, key_prefix, created_at, last_used FROM api_keys "
                "WHERE user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def revoke_api_key(self, key_id: str, user_id: str) -> bool:
        """Delete an API key. Returns True if deleted, False if not found."""
        with self._lock:
            conn = _connect(self._db_path)
            try:
                result = conn.execute(
                    "DELETE FROM api_keys WHERE key_id=? AND user_id=?",
                    (key_id, user_id),
                )
                conn.commit()
                return result.rowcount > 0
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Credits
    # ------------------------------------------------------------------

    def deduct_credits(self, user_id: str, amount: int) -> bool:
        """
        Deduct *amount* credits from *user_id*.

        Returns True on success, False if insufficient credits.
        Uses a SELECT + UPDATE in a single lock to prevent race conditions.
        """
        if amount <= 0:
            return True

        now = _now_iso()
        with self._lock:
            conn = _connect(self._db_path)
            try:
                row = conn.execute(
                    "SELECT credits FROM users WHERE user_id=?", (user_id,)
                ).fetchone()
                if row is None or row["credits"] < amount:
                    return False
                conn.execute(
                    "UPDATE users SET credits=credits-?, updated_at=? WHERE user_id=?",
                    (amount, now, user_id),
                )
                conn.commit()
                return True
            finally:
                conn.close()

    def add_credits(self, user_id: str, amount: int) -> int:
        """Add *amount* credits to *user_id*. Returns new balance."""
        now = _now_iso()
        with self._lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    "UPDATE users SET credits=credits+?, updated_at=? WHERE user_id=?",
                    (amount, now, user_id),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT credits FROM users WHERE user_id=?", (user_id,)
                ).fetchone()
                return row["credits"] if row else 0
            finally:
                conn.close()

    # ------------------------------------------------------------------
    # Usage logging
    # ------------------------------------------------------------------

    def log_usage(
        self,
        user_id: str,
        job_id: str,
        credits_used: int,
        duration_seconds: float | None = None,
    ) -> None:
        """Record a usage event for billing/analytics."""
        log_id = _short_id()
        now = _now_iso()
        with self._lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    "INSERT INTO usage_logs "
                    "(log_id, user_id, job_id, credits_used, duration_seconds, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (log_id, user_id, job_id, credits_used, duration_seconds, now),
                )
                conn.commit()
            finally:
                conn.close()

    def update_usage_duration(self, job_id: str, duration_seconds: float) -> None:
        """
        Update the duration_seconds for an existing usage log entry.

        Called after a job completes to record the actual video duration.
        Safe to call even if no log entry exists for the job (no-op).
        """
        with self._lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    "UPDATE usage_logs SET duration_seconds=? WHERE job_id=?",
                    (duration_seconds, job_id),
                )
                conn.commit()
            finally:
                conn.close()

    def get_usage(self, user_id: str) -> UsageSummary:
        """Return aggregated usage stats for *user_id*."""
        conn = _connect(self._db_path)
        try:
            user_row = conn.execute(
                "SELECT credits FROM users WHERE user_id=?", (user_id,)
            ).fetchone()
            credits_remaining = user_row["credits"] if user_row else 0

            agg = conn.execute(
                """
                SELECT
                    COALESCE(SUM(credits_used), 0)       AS credits_used,
                    COUNT(*)                              AS jobs_count,
                    AVG(duration_seconds)                 AS avg_duration
                FROM usage_logs
                WHERE user_id=?
                """,
                (user_id,),
            ).fetchone()
        finally:
            conn.close()

        return UsageSummary(
            user_id=user_id,
            credits_remaining=credits_remaining,
            credits_used=int(agg["credits_used"]),
            jobs_count=int(agg["jobs_count"]),
            avg_duration_seconds=agg["avg_duration"],
        )

    # ------------------------------------------------------------------
    # System stats (admin)
    # ------------------------------------------------------------------

    def get_stats(self) -> SystemStats:
        """Return system-wide statistics for the admin view."""
        conn = _connect(self._db_path)
        try:
            # jobs table may not exist if JobManager hasn't initialised yet
            try:
                jobs_row = conn.execute(
                    """
                    SELECT
                        COUNT(*)                                              AS total,
                        SUM(CASE WHEN status='processing' THEN 1 ELSE 0 END) AS active,
                        SUM(CASE WHEN status='failed'     THEN 1 ELSE 0 END) AS failed,
                        SUM(CASE WHEN status='done'       THEN 1 ELSE 0 END) AS done
                    FROM jobs
                    """
                ).fetchone()
            except Exception:
                jobs_row = None

            users_row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
        finally:
            conn.close()

        if jobs_row and jobs_row["total"] is not None:
            total  = int(jobs_row["total"]  or 0)
            done   = int(jobs_row["done"]   or 0)
            failed = int(jobs_row["failed"] or 0)
            active = int(jobs_row["active"] or 0)
        else:
            total = done = failed = active = 0

        failure_rate = (failed / total) if total > 0 else 0.0

        return SystemStats(
            total_jobs=total,
            active_jobs=active,
            failed_jobs=failed,
            done_jobs=done,
            total_users=int(users_row["total"] or 0),
            failure_rate=round(failure_rate, 4),
        )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
user_manager = UserManager(db_path=settings.DB_PATH)
