"""
Unit tests for app/services/job/job_manager.py

Tests:
  - create: inserts job, returns Job with correct fields
  - get: returns None for unknown job_id
  - get: returns correct job after create
  - set_processing: updates status, step, progress
  - set_done: updates status to done, stores video_path
  - set_failed: updates status to failed, stores error
  - list_jobs: pagination (limit/offset)
  - list_jobs: total count is correct
  - restart recovery: processing jobs marked failed on init
  - concurrent writes: no data corruption under threading
"""

import threading
import tempfile
from pathlib import Path

import pytest

from app.services.job.job_manager import Job, JobManager, JobStatus


# ---------------------------------------------------------------------------
# Fixture: fresh in-memory-like DB for each test
# ---------------------------------------------------------------------------

@pytest.fixture
def mgr(tmp_path):
    """Return a JobManager backed by a temp SQLite file."""
    db = tmp_path / "test_jobs.db"
    return JobManager(db_path=db)


# ---------------------------------------------------------------------------
# create / get
# ---------------------------------------------------------------------------

def test_create_returns_job(mgr):
    job = mgr.create(job_id="abc123", topic="motivation")
    assert job.job_id == "abc123"
    assert job.topic == "motivation"
    assert job.status == JobStatus.PENDING
    assert job.progress == 0
    assert job.step == "queued"


def test_get_unknown_returns_none(mgr):
    assert mgr.get("nonexistent") is None


def test_get_after_create(mgr):
    mgr.create(job_id="xyz", topic="health")
    job = mgr.get("xyz")
    assert job is not None
    assert job.job_id == "xyz"
    assert job.topic == "health"


def test_create_persists_to_db(mgr):
    """Job survives a second manager instance pointing at the same DB."""
    mgr.create(job_id="persist1", topic="tech")
    mgr2 = JobManager(db_path=mgr._db_path)
    job = mgr2.get("persist1")
    assert job is not None
    assert job.topic == "tech"


# ---------------------------------------------------------------------------
# set_processing
# ---------------------------------------------------------------------------

def test_set_processing_updates_fields(mgr):
    mgr.create(job_id="j1", topic="test")
    mgr.set_processing(job_id="j1", step="Generating script", progress=15)
    job = mgr.get("j1")
    assert job.status == JobStatus.PROCESSING
    assert job.step == "Generating script"
    assert job.progress == 15


def test_set_processing_clamps_progress(mgr):
    mgr.create(job_id="j2", topic="test")
    mgr.set_processing(job_id="j2", step="x", progress=150)
    assert mgr.get("j2").progress == 100

    mgr.set_processing(job_id="j2", step="x", progress=-5)
    assert mgr.get("j2").progress == 0


def test_set_processing_unknown_job_is_noop(mgr):
    """set_processing on a non-existent job_id should not raise."""
    mgr.set_processing(job_id="ghost", step="x", progress=50)


# ---------------------------------------------------------------------------
# set_done
# ---------------------------------------------------------------------------

def test_set_done_updates_fields(mgr):
    mgr.create(job_id="d1", topic="test")
    video = Path("/outputs/d1_video.mp4")
    mgr.set_done(job_id="d1", video_path=video)
    job = mgr.get("d1")
    assert job.status == JobStatus.DONE
    assert job.progress == 100
    assert job.step == "complete"
    assert job.video_path == video


# ---------------------------------------------------------------------------
# set_failed
# ---------------------------------------------------------------------------

def test_set_failed_updates_fields(mgr):
    mgr.create(job_id="f1", topic="test")
    mgr.set_failed(job_id="f1", error="Script generation failed: timeout")
    job = mgr.get("f1")
    assert job.status == JobStatus.FAILED
    assert job.step == "failed"
    assert job.error == "Script generation failed: timeout"


# ---------------------------------------------------------------------------
# list_jobs
# ---------------------------------------------------------------------------

def test_list_jobs_empty(mgr):
    jobs, total = mgr.list_jobs()
    assert jobs == []
    assert total == 0


def test_list_jobs_returns_all(mgr):
    for i in range(5):
        mgr.create(job_id=f"job{i}", topic=f"topic{i}")
    jobs, total = mgr.list_jobs(limit=100)
    assert total == 5
    assert len(jobs) == 5


def test_list_jobs_pagination(mgr):
    for i in range(10):
        mgr.create(job_id=f"p{i:02d}", topic="t")
    page1, total = mgr.list_jobs(limit=4, offset=0)
    page2, _ = mgr.list_jobs(limit=4, offset=4)
    page3, _ = mgr.list_jobs(limit=4, offset=8)
    assert total == 10
    assert len(page1) == 4
    assert len(page2) == 4
    assert len(page3) == 2


def test_list_jobs_newest_first(mgr):
    """Jobs are returned newest first (by created_at)."""
    import time
    mgr.create(job_id="old", topic="first")
    time.sleep(0.01)
    mgr.create(job_id="new", topic="second")
    jobs, _ = mgr.list_jobs()
    assert jobs[0].job_id == "new"
    assert jobs[1].job_id == "old"


def test_list_jobs_limit_clamped(mgr):
    for i in range(5):
        mgr.create(job_id=f"c{i}", topic="t")
    jobs, _ = mgr.list_jobs(limit=200)   # clamped to 100
    assert len(jobs) == 5                 # only 5 exist


# ---------------------------------------------------------------------------
# Restart recovery
# ---------------------------------------------------------------------------

def test_restart_recovery_marks_processing_as_failed(tmp_path):
    """Jobs stuck in 'processing' are marked 'failed' when a new manager starts."""
    db = tmp_path / "recovery.db"

    # First manager: create a job and mark it processing
    mgr1 = JobManager(db_path=db)
    mgr1.create(job_id="stuck", topic="test")
    mgr1.set_processing(job_id="stuck", step="Running", progress=50)

    # Simulate restart: new manager instance on same DB
    mgr2 = JobManager(db_path=db)
    job = mgr2.get("stuck")

    assert job.status == JobStatus.FAILED
    assert job.error == "Server restarted during processing"


def test_restart_recovery_leaves_done_jobs_intact(tmp_path):
    db = tmp_path / "recovery2.db"
    mgr1 = JobManager(db_path=db)
    mgr1.create(job_id="done_job", topic="test")
    mgr1.set_done(job_id="done_job", video_path=Path("/out/done_job_video.mp4"))

    mgr2 = JobManager(db_path=db)
    job = mgr2.get("done_job")
    assert job.status == JobStatus.DONE


def test_restart_recovery_leaves_pending_jobs_intact(tmp_path):
    db = tmp_path / "recovery3.db"
    mgr1 = JobManager(db_path=db)
    mgr1.create(job_id="pending_job", topic="test")

    mgr2 = JobManager(db_path=db)
    job = mgr2.get("pending_job")
    assert job.status == JobStatus.PENDING


# ---------------------------------------------------------------------------
# Concurrent writes
# ---------------------------------------------------------------------------

def test_concurrent_creates_no_corruption(mgr):
    """50 threads each create a unique job — all should be stored correctly."""
    errors = []

    def create_job(i):
        try:
            mgr.create(job_id=f"thread{i:03d}", topic=f"topic{i}")
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=create_job, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Errors during concurrent creates: {errors}"
    _, total = mgr.list_jobs(limit=100)
    assert total == 50


def test_concurrent_updates_no_corruption(mgr):
    """Multiple threads updating the same job — final state should be valid."""
    mgr.create(job_id="shared", topic="test")

    def update(i):
        mgr.set_processing(job_id="shared", step=f"step{i}", progress=i % 101)

    threads = [threading.Thread(target=update, args=(i,)) for i in range(30)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    job = mgr.get("shared")
    assert job is not None
    assert job.status == JobStatus.PROCESSING
    assert 0 <= job.progress <= 100
