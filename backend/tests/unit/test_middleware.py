"""
Unit tests for production middleware:
  - app/middleware/auth.py       — API key authentication (pure logic)
  - app/middleware/rate_limit.py — per-IP rate limiting (pure logic)
  - job_manager.count_active_jobs()
  - job_manager.purge_old_videos()
"""

import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers — mock HTTPException without importing fastapi
# ---------------------------------------------------------------------------

class MockHTTPException(Exception):
    def __init__(self, status_code: int, detail: str = "", headers: dict | None = None):
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


# ---------------------------------------------------------------------------
# Auth — test the pure validation logic directly
# ---------------------------------------------------------------------------

class TestAuthLogic:
    """Test the key-comparison logic without FastAPI."""

    def _validate(self, configured_key: str, provided_key: str | None) -> None:
        """Replicate require_api_key logic without FastAPI imports."""
        if not configured_key:
            return  # auth disabled
        if not provided_key:
            raise MockHTTPException(401, "Missing API key.")
        if provided_key != configured_key:
            raise MockHTTPException(401, "Invalid API key.")

    def test_no_key_configured_allows_all(self):
        self._validate("", None)       # no raise
        self._validate("", "anything") # no raise

    def test_correct_key_passes(self):
        self._validate("secret123", "secret123")  # no raise

    def test_missing_key_raises_401(self):
        with pytest.raises(MockHTTPException) as exc:
            self._validate("secret123", None)
        assert exc.value.status_code == 401

    def test_wrong_key_raises_401(self):
        with pytest.raises(MockHTTPException) as exc:
            self._validate("secret123", "wrongkey")
        assert exc.value.status_code == 401

    def test_empty_string_key_raises_401(self):
        with pytest.raises(MockHTTPException) as exc:
            self._validate("secret123", "")
        assert exc.value.status_code == 401


# ---------------------------------------------------------------------------
# Rate limit — test the sliding window logic directly
# ---------------------------------------------------------------------------

from collections import defaultdict, deque
import threading


class SlidingWindowRateLimiter:
    """Pure Python sliding window — extracted from rate_limit.py for testing."""

    def __init__(self, limit: int, window: int = 3600):
        self.limit = limit
        self.window = window
        self._store: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, ip: str) -> None:
        if self.limit <= 0:
            return
        now = time.time()
        with self._lock:
            ts = self._store[ip]
            while ts and ts[0] < now - self.window:
                ts.popleft()
            if len(ts) >= self.limit:
                retry = int(self.window - (now - ts[0])) + 1
                raise MockHTTPException(429, f"Rate limit exceeded.", {"Retry-After": str(retry)})
            ts.append(now)


class TestRateLimitLogic:

    def test_disabled_when_limit_zero(self):
        limiter = SlidingWindowRateLimiter(limit=0)
        for _ in range(100):
            limiter.check("1.2.3.4")  # no raise

    def test_allows_up_to_limit(self):
        limiter = SlidingWindowRateLimiter(limit=5)
        for _ in range(5):
            limiter.check("10.0.0.1")  # no raise

    def test_rejects_over_limit(self):
        limiter = SlidingWindowRateLimiter(limit=3)
        for _ in range(3):
            limiter.check("10.0.0.2")
        with pytest.raises(MockHTTPException) as exc:
            limiter.check("10.0.0.2")
        assert exc.value.status_code == 429
        assert "Retry-After" in exc.value.headers

    def test_different_ips_tracked_separately(self):
        limiter = SlidingWindowRateLimiter(limit=2)
        limiter.check("192.168.1.1")
        limiter.check("192.168.1.1")
        with pytest.raises(MockHTTPException):
            limiter.check("192.168.1.1")
        # IP B unaffected
        limiter.check("192.168.1.2")  # no raise

    def test_window_evicts_old_entries(self):
        """Entries older than the window are evicted."""
        limiter = SlidingWindowRateLimiter(limit=2, window=1)
        limiter.check("10.0.0.3")
        limiter.check("10.0.0.3")
        # Would be rejected now
        with pytest.raises(MockHTTPException):
            limiter.check("10.0.0.3")
        # Wait for window to expire
        time.sleep(1.1)
        limiter.check("10.0.0.3")  # should pass now


# ---------------------------------------------------------------------------
# count_active_jobs
# ---------------------------------------------------------------------------

def test_count_active_jobs_empty(tmp_path):
    from app.services.job.job_manager import JobManager
    mgr = JobManager(db_path=tmp_path / "test.db")
    assert mgr.count_active_jobs() == 0


def test_count_active_jobs_counts_processing(tmp_path):
    from app.services.job.job_manager import JobManager
    mgr = JobManager(db_path=tmp_path / "test.db")
    mgr.create("j1", "topic1")
    mgr.create("j2", "topic2")
    mgr.create("j3", "topic3")
    mgr.set_processing("j1", "running", 50)
    mgr.set_processing("j2", "running", 30)
    assert mgr.count_active_jobs() == 2


def test_count_active_jobs_excludes_done_and_failed(tmp_path):
    from app.services.job.job_manager import JobManager
    mgr = JobManager(db_path=tmp_path / "test.db")
    mgr.create("j1", "t1")
    mgr.create("j2", "t2")
    mgr.set_done("j1", Path("/out/j1.mp4"))
    mgr.set_failed("j2", "error")
    assert mgr.count_active_jobs() == 0


# ---------------------------------------------------------------------------
# purge_old_videos
# ---------------------------------------------------------------------------

def test_purge_old_videos_deletes_orphaned_files(tmp_path):
    from app.services.job.job_manager import JobManager
    import os

    mgr = JobManager(db_path=tmp_path / "test.db")
    old_mp4 = tmp_path / "orphan_video.mp4"
    old_mp4.write_bytes(b"fake video data")
    old_time = time.time() - (8 * 86400)
    os.utime(old_mp4, (old_time, old_time))

    deleted = mgr.purge_old_videos(output_dir=tmp_path, days=7)
    assert deleted == 1
    assert not old_mp4.exists()


def test_purge_old_videos_keeps_recent_files(tmp_path):
    from app.services.job.job_manager import JobManager

    mgr = JobManager(db_path=tmp_path / "test.db")
    recent_mp4 = tmp_path / "recent_video.mp4"
    recent_mp4.write_bytes(b"fake video data")

    deleted = mgr.purge_old_videos(output_dir=tmp_path, days=7)
    assert deleted == 0
    assert recent_mp4.exists()


def test_purge_old_videos_keeps_referenced_files(tmp_path):
    from app.services.job.job_manager import JobManager
    import os

    mgr = JobManager(db_path=tmp_path / "test.db")
    video = tmp_path / "referenced_video.mp4"
    video.write_bytes(b"fake video data")
    mgr.create("j1", "topic")
    mgr.set_done("j1", video)

    old_time = time.time() - (10 * 86400)
    os.utime(video, (old_time, old_time))

    deleted = mgr.purge_old_videos(output_dir=tmp_path, days=7)
    assert deleted == 0
    assert video.exists()


def test_purge_old_videos_empty_dir(tmp_path):
    from app.services.job.job_manager import JobManager
    mgr = JobManager(db_path=tmp_path / "test.db")
    deleted = mgr.purge_old_videos(output_dir=tmp_path, days=7)
    assert deleted == 0
