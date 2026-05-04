"""
Unit tests for app/services/user/user_manager.py

Tests:
  - create_user: returns User + raw API key
  - duplicate email raises ValueError
  - get_user: returns None for unknown id
  - get_user_by_api_key: valid key returns user
  - get_user_by_api_key: invalid key returns None
  - deduct_credits: success when sufficient
  - deduct_credits: returns False when insufficient
  - deduct_credits: thread-safe (no double-spend)
  - add_credits: increases balance
  - log_usage + get_usage: aggregates correctly
  - get_stats: counts jobs and users
  - generate_api_key: new key works for lookup
  - revoke_api_key: revoked key no longer works
"""

import threading
from pathlib import Path

import pytest

from app.services.user.user_manager import UserManager


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def mgr(tmp_path):
    """Fresh UserManager backed by a temp SQLite file."""
    return UserManager(db_path=tmp_path / "test_users.db")


# ---------------------------------------------------------------------------
# create_user
# ---------------------------------------------------------------------------

def test_create_user_returns_user_and_key(mgr):
    user, raw_key = mgr.create_user("Alice", "alice@example.com")
    assert user.name == "Alice"
    assert user.email == "alice@example.com"
    assert user.credits == 100  # default
    assert raw_key.startswith("aivg_")
    assert len(raw_key) > 20


def test_create_user_custom_credits(mgr):
    user, _ = mgr.create_user("Bob", "bob@example.com", initial_credits=250)
    assert user.credits == 250


def test_create_user_duplicate_email_raises(mgr):
    mgr.create_user("Alice", "alice@example.com")
    with pytest.raises(ValueError, match="already registered"):
        mgr.create_user("Alice2", "alice@example.com")


def test_get_user_unknown_returns_none(mgr):
    assert mgr.get_user("nonexistent") is None


def test_get_user_after_create(mgr):
    user, _ = mgr.create_user("Carol", "carol@example.com")
    fetched = mgr.get_user(user.user_id)
    assert fetched is not None
    assert fetched.email == "carol@example.com"


# ---------------------------------------------------------------------------
# API key lookup
# ---------------------------------------------------------------------------

def test_get_user_by_api_key_valid(mgr):
    user, raw_key = mgr.create_user("Dave", "dave@example.com")
    found = mgr.get_user_by_api_key(raw_key)
    assert found is not None
    assert found.user_id == user.user_id


def test_get_user_by_api_key_invalid(mgr):
    assert mgr.get_user_by_api_key("aivg_totally_wrong_key") is None


def test_generate_new_api_key(mgr):
    user, _ = mgr.create_user("Eve", "eve@example.com")
    new_key = mgr.generate_api_key(user.user_id)
    assert new_key.startswith("aivg_")
    found = mgr.get_user_by_api_key(new_key)
    assert found is not None
    assert found.user_id == user.user_id


def test_revoke_api_key(mgr):
    user, raw_key = mgr.create_user("Frank", "frank@example.com")
    keys = mgr.get_api_keys(user.user_id)
    assert len(keys) == 1
    key_id = keys[0]["key_id"]

    revoked = mgr.revoke_api_key(key_id=key_id, user_id=user.user_id)
    assert revoked is True

    # Key no longer works
    assert mgr.get_user_by_api_key(raw_key) is None


def test_revoke_nonexistent_key_returns_false(mgr):
    user, _ = mgr.create_user("Grace", "grace@example.com")
    assert mgr.revoke_api_key("bad_key_id", user.user_id) is False


# ---------------------------------------------------------------------------
# Credits
# ---------------------------------------------------------------------------

def test_deduct_credits_success(mgr):
    user, _ = mgr.create_user("Hank", "hank@example.com", initial_credits=50)
    result = mgr.deduct_credits(user.user_id, 30)
    assert result is True
    updated = mgr.get_user(user.user_id)
    assert updated.credits == 20


def test_deduct_credits_insufficient(mgr):
    user, _ = mgr.create_user("Iris", "iris@example.com", initial_credits=10)
    result = mgr.deduct_credits(user.user_id, 50)
    assert result is False
    # Balance unchanged
    assert mgr.get_user(user.user_id).credits == 10


def test_deduct_zero_credits_always_succeeds(mgr):
    user, _ = mgr.create_user("Jack", "jack@example.com", initial_credits=0)
    assert mgr.deduct_credits(user.user_id, 0) is True


def test_add_credits(mgr):
    user, _ = mgr.create_user("Kate", "kate@example.com", initial_credits=50)
    new_balance = mgr.add_credits(user.user_id, 100)
    assert new_balance == 150
    assert mgr.get_user(user.user_id).credits == 150


def test_deduct_credits_thread_safe_no_double_spend(mgr):
    """50 threads each try to deduct 10 credits from a 100-credit account.
    Only 10 should succeed."""
    user, _ = mgr.create_user("Leo", "leo@example.com", initial_credits=100)
    successes = []
    lock = threading.Lock()

    def try_deduct():
        result = mgr.deduct_credits(user.user_id, 10)
        if result:
            with lock:
                successes.append(1)

    threads = [threading.Thread(target=try_deduct) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(successes) == 10
    assert mgr.get_user(user.user_id).credits == 0


# ---------------------------------------------------------------------------
# Usage logging
# ---------------------------------------------------------------------------

def test_log_and_get_usage(mgr):
    user, _ = mgr.create_user("Mia", "mia@example.com", initial_credits=200)
    mgr.deduct_credits(user.user_id, 30)
    mgr.log_usage(user.user_id, "job1", credits_used=30, duration_seconds=45.0)
    mgr.log_usage(user.user_id, "job2", credits_used=20, duration_seconds=35.0)

    summary = mgr.get_usage(user.user_id)
    assert summary.credits_remaining == 170
    assert summary.credits_used == 50
    assert summary.jobs_count == 2
    assert summary.avg_duration_seconds == pytest.approx(40.0)


def test_get_usage_empty(mgr):
    user, _ = mgr.create_user("Ned", "ned@example.com")
    summary = mgr.get_usage(user.user_id)
    assert summary.credits_used == 0
    assert summary.jobs_count == 0
    assert summary.avg_duration_seconds is None


# ---------------------------------------------------------------------------
# System stats
# ---------------------------------------------------------------------------

def test_get_stats_counts_users(mgr):
    mgr.create_user("Oscar", "oscar@example.com")
    mgr.create_user("Pam", "pam@example.com")
    stats = mgr.get_stats()
    assert stats.total_users == 2


def test_get_stats_empty(mgr):
    stats = mgr.get_stats()
    assert stats.total_jobs == 0
    assert stats.total_users == 0
    assert stats.failure_rate == 0.0
