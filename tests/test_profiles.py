"""Tests for ProfileStore precedence, external storage, and file permissions."""

from __future__ import annotations

import os
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from nlm_agy.domain.errors import SessionMissingError
from nlm_agy.domain.models import Session
from nlm_agy.storage.profiles import ProfileStore


def test_profile_resolution_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")

    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    assert store.resolve_profile_name(None) == "default"

    monkeypatch.setenv("NLM_AGY_PROFILE", "work")
    assert store.resolve_profile_name(None) == "work"

    assert store.resolve_profile_name("research") == "research"


def test_save_and_load_session_enforces_strict_permissions(tmp_path: Path) -> None:
    config_dir = tmp_path / "nlm-agy"
    store = ProfileStore(config_dir=config_dir)
    session = Session(
        profile="work",
        storage_state={"cookies": [{"name": "SID", "value": "super-secret-cookie-value"}]},
        updated_at=datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
    )

    session_file = store.save_session(session)

    assert session_file.exists()
    profile_dir = session_file.parent
    assert stat.S_IMODE(os.stat(config_dir).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(profile_dir).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(session_file).st_mode) == 0o600

    loaded = store.load_session("work")
    assert loaded.profile == "work"
    assert loaded.storage_state == session.storage_state


def test_load_missing_session_raises_structured_error(tmp_path: Path) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")

    with pytest.raises(SessionMissingError) as exc_info:
        store.load_session("research")

    err = exc_info.value
    assert err.code == "SESSION_MISSING"
    assert err.remediation is not None
    assert "nlm-agy login --profile research" in err.remediation


def test_rejects_unsafe_profile_names(tmp_path: Path) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")

    with pytest.raises(ValueError):
        store.resolve_profile_name("../escape")
