"""
Job Manager
===========
Thread-safe, SQLite-backed job store.

Jobs are persisted to a local SQLite database so they survive server
restarts.  The database path is configured via DB_PATH in .env.

Thread safety strategy:
  - SQLite is opened in WAL mode, which allows concurrent readers.
  - A threading.Lock serialises all write operations (INSERT / UPDATE).
  - Read operations (SELECT) acquire no Python lock — SQLite's own
    read isolation is sufficient for our access pattern.
  - Every operation uses its own connection (connection-per-operation).
    This is the safest pattern for multi-threaded use without a pool,
    and avoids "database is locked" errors under concurrent load.

Public interface (identical to the previous in-memory implementation):
    job_manager.create(job_id, topic)          -> Job
    job_manager.set_processing(job_id, step, progress)
    job_manager.set_done(job_id, video_path)
    job_manager.set_failed(job_id, error)
    job_manager.get(job_id)                    -> Job | None
    job_manager.all()                          -> list[Job]

Job lifecycle:
    pending → processing → done
                        ↘ failed
"""

import logging
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_DDL = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id       TEXT PRIMARY KEY,
    topic        TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    progress     INTEGER NOT NULL DEFAULT 0,
    step         TEXT NOT NULL DEFAULT 'queued',
    video_path   TEXT,
    error        TEXT,
    user_id      TEXT,
    credits_used INTEGER NOT NULL DEFAULT 0,
    script_style TEXT,
    voice        TEXT,
    visual_style TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
"""

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

class JobStatus(str, Enum):
    PENDING    = "pending"
    PROCESSING = "processing"
    DONE       = "done"
    FAILED     = "failed"


@dataclass
class Job:
    """Represents a single video generation job."""
    job_id:       str
    topic:        str
    status:       JobStatus     = JobStatus.PENDING
    progress:     int           = 0
    step:         str           = "queued"
    video_path:   Path | None   = None
    error:        str | None    = None
    user_id:      str | None    = None
    credits_used: int           = 0
    script_style: str | None    = None
    voice:        str | None    = None
    visual_style: str | None    = None
    created_at:   datetime      = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at:   datetime      = field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: Path) -> sqlite3.Connection:
    """
    Open a new SQLite connection to *db_path*.

    - WAL mode: allows concurrent readers alongside a single writer.
    - check_same_thread=False: safe because we serialise writes with a Lock.
    - Row factory: rows are accessible by column name.
    """
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def _row_to_job(row: sqlite3.Row) -> Job:
    """Convert a database row into a Job dataclass."""
    keys = row.keys()
    return Job(
        job_id=row["job_id"],
        topic=row["topic"],
        status=JobStatus(row["status"]),
        progress=row["progress"],
        step=row["step"],
        video_path=Path(row["video_path"]) if row["video_path"] else None,
        error=row["error"],
        user_id=row["user_id"] if "user_id" in keys else None,
        credits_used=row["credits_used"] if "credits_used" in keys else 0,
        script_style=row["script_style"] if "script_style" in keys else None,
        voice=row["voice"] if "voice" in keys else None,
        visual_style=row["visual_style"] if "visual_style" in keys else None,
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


# ---------------------------------------------------------------------------
# JobManager
# ---------------------------------------------------------------------------

class JobManager:
    """
    SQLite-backed job store.

    Usage:
        from app.services.job.job_manager import job_manager

        job = job_manager.create(job_id="abc", topic="motivation")
        job_manager.set_processing(job_id, step="Generating script", progress=10)
        job_manager.set_done(job_id, video_path=Path("outputs/abc_video.mp4"))
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._write_lock = threading.Lock()
        self._init_db()

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def _init_db(self) -> None:
        """
        Create the jobs table if it does not already exist, run any pending
        column migrations, then recover any jobs that were left in 'processing'
        state by a previous server instance that crashed or was restarted mid-job.
        """
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                conn.executescript(_DDL)
                conn.commit()

                # ── Schema migrations ──────────────────────────────────────
                # Add columns introduced after the initial schema.
                # ALTER TABLE ADD COLUMN is idempotent-safe: we catch the
                # "duplicate column" error and continue.
                _migrations = [
                    "ALTER TABLE jobs ADD COLUMN script_style TEXT",
                    "ALTER TABLE jobs ADD COLUMN voice TEXT",
                    "ALTER TABLE jobs ADD COLUMN visual_style TEXT",
                ]
                for stmt in _migrations:
                    try:
                        conn.execute(stmt)
                        conn.commit()
                    except Exception:
                        pass  # column already exists — safe to ignore

                # Recover stuck jobs: any job still 'processing' at startup
                # will never complete because its worker thread is gone.
                now = _now_iso()
                result = conn.execute(
                    """
                    UPDATE jobs
                    SET status='failed',
                        step='failed',
                        error='Server restarted during processing',
                        updated_at=?
                    WHERE status='processing'
                    """,
                    (now,),
                )
                conn.commit()
                if result.rowcount:
                    logger.warning(
                        "Recovered %d stuck job(s) from previous server instance.",
                        result.rowcount,
                    )
            finally:
                conn.close()
        logger.info("Job database ready: %s", self._db_path)

    # ------------------------------------------------------------------
    # Write operations  (all serialised through _write_lock)
    # ------------------------------------------------------------------

    def create(self, job_id: str, topic: str, user_id: str | None = None, credits_used: int = 0,
               script_style: str | None = None, voice: str | None = None, visual_style: str | None = None) -> Job:
        """
        Insert a new job in PENDING state and return it.

        Raises:
            sqlite3.IntegrityError: If job_id already exists.
        """
        now = _now_iso()
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    """
                    INSERT INTO jobs
                        (job_id, topic, status, progress, step, user_id, credits_used,
                         script_style, voice, visual_style, created_at, updated_at)
                    VALUES
                        (?, ?, 'pending', 0, 'queued', ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (job_id, topic, user_id, credits_used, script_style, voice, visual_style, now, now),
                )
                conn.commit()
            finally:
                conn.close()

        logger.info("[job:%s] Created (topic=%r, user=%s)", job_id, topic, user_id)
        return Job(
            job_id=job_id,
            topic=topic,
            user_id=user_id,
            credits_used=credits_used,
            script_style=script_style,
            voice=voice,
            visual_style=visual_style,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )

    def set_processing(self, job_id: str, step: str, progress: int) -> None:
        """Mark job as PROCESSING and update step + progress."""
        progress = max(0, min(100, progress))
        now = _now_iso()
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status='processing', step=?, progress=?, updated_at=?
                    WHERE job_id=?
                    """,
                    (step, progress, now, job_id),
                )
                conn.commit()
            finally:
                conn.close()
        logger.info("[job:%s] Processing — %s (%d%%)", job_id, step, progress)

    def set_done(self, job_id: str, video_path: Path) -> None:
        """Mark job as DONE and store the output video path."""
        now = _now_iso()
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status='done', progress=100, step='complete',
                        video_path=?, updated_at=?
                    WHERE job_id=?
                    """,
                    (str(video_path), now, job_id),
                )
                conn.commit()
            finally:
                conn.close()
        logger.info("[job:%s] Done → %s", job_id, video_path.name)

    def set_failed(self, job_id: str, error: str) -> None:
        """Mark job as FAILED and store the error message."""
        now = _now_iso()
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                conn.execute(
                    """
                    UPDATE jobs
                    SET status='failed', step='failed', error=?, updated_at=?
                    WHERE job_id=?
                    """,
                    (error, now, job_id),
                )
                conn.commit()
            finally:
                conn.close()
        logger.error("[job:%s] Failed — %s", job_id, error)

    # ------------------------------------------------------------------
    # Read operations  (no Python lock — SQLite WAL handles isolation)
    # ------------------------------------------------------------------

    def get(self, job_id: str) -> Job | None:
        """Return the Job for *job_id*, or None if not found."""
        conn = _connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT * FROM jobs WHERE job_id=?", (job_id,)
            ).fetchone()
        finally:
            conn.close()

        return _row_to_job(row) if row else None

    def all(self) -> list[Job]:
        """Return all jobs ordered newest first."""
        conn = _connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC"
            ).fetchall()
        finally:
            conn.close()

        return [_row_to_job(r) for r in rows]

    def list_jobs(self, limit: int = 20, offset: int = 0, status: str | None = None) -> tuple[list[Job], int]:
        """
        Return a paginated list of jobs (newest first) and the total count.

        Args:
            limit:  Maximum number of jobs to return (1–100).
            offset: Number of jobs to skip.
            status: Optional status filter (pending, processing, done, failed).

        Returns:
            (jobs, total) — list of Job objects and the total row count.
        """
        limit  = max(1, min(100, limit))
        offset = max(0, offset)

        conn = _connect(self._db_path)
        try:
            if status:
                total = conn.execute(
                    "SELECT COUNT(*) FROM jobs WHERE status=?", (status,)
                ).fetchone()[0]
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE status=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (status, limit, offset),
                ).fetchall()
            else:
                total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
                rows  = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
        finally:
            conn.close()

        return [_row_to_job(r) for r in rows], total

    def count_active_jobs(self) -> int:
        """Return the number of jobs currently in 'processing' state."""
        conn = _connect(self._db_path)
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status='processing'"
            ).fetchone()[0]
        finally:
            conn.close()

    def purge_old_jobs(self, days: int = 7) -> int:
        """
        Delete completed or failed jobs older than *days* days.

        Only jobs with status 'done' or 'failed' are deleted — pending and
        processing jobs are never touched.

        Args:
            days: Age threshold in days (default: 7).

        Returns:
            Number of rows deleted.
        """
        with self._write_lock:
            conn = _connect(self._db_path)
            try:
                result = conn.execute(
                    """
                    DELETE FROM jobs
                    WHERE status IN ('done', 'failed')
                      AND updated_at < datetime('now', ? || ' days')
                    """,
                    (f"-{days}",),
                )
                conn.commit()
                deleted = result.rowcount
            finally:
                conn.close()

        if deleted:
            logger.info("Purged %d job(s) older than %d days.", deleted, days)
        return deleted

    def purge_old_videos(self, output_dir: Path, days: int = 7) -> int:
        """
        Delete MP4 files in *output_dir* whose corresponding job has been
        purged or whose job is older than *days* days.

        Strategy:
          1. Collect all video_path values from jobs still in the DB.
          2. Delete any .mp4 in output_dir that is NOT in that set AND
             whose mtime is older than *days* days.

        This ensures:
          - Videos for active/recent jobs are never deleted.
          - Orphaned files (job purged but file remained) are cleaned up.

        Args:
            output_dir: Directory containing generated MP4 files.
            days:       Age threshold in days.

        Returns:
            Number of files deleted.
        """
        import time as _time

        # Collect all video paths still referenced in the DB
        conn = _connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT video_path FROM jobs WHERE video_path IS NOT NULL"
            ).fetchall()
        finally:
            conn.close()

        referenced = {Path(r["video_path"]).resolve() for r in rows}
        cutoff = _time.time() - days * 86400
        deleted = 0

        for mp4 in output_dir.glob("*.mp4"):
            if mp4.resolve() in referenced:
                continue  # still referenced by a job — keep it
            try:
                if mp4.stat().st_mtime < cutoff:
                    mp4.unlink()
                    deleted += 1
                    logger.info("Deleted orphaned video: %s", mp4.name)
            except OSError as exc:
                logger.warning("Could not delete %s: %s", mp4.name, exc)

        if deleted:
            logger.info("Purged %d orphaned video file(s).", deleted)
        return deleted


# ---------------------------------------------------------------------------
# Module-level singleton — import this everywhere
# ---------------------------------------------------------------------------
job_manager = JobManager(db_path=settings.DB_PATH)
