"""Seam 2 tests: Public CLI interface for nlm-agy status and serve."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import Session
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore

runner = CliRunner()


def _build_test_app(tmp_path: Path, adapter: FakeNotebookAdapter | None = None) -> object:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    fake_adapter = adapter or FakeNotebookAdapter()

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=fake_adapter,
            default_profile=profile,
        )

    return create_cli_app(context_factory=context_factory)


def test_cli_status_reports_missing_default_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    app = _build_test_app(tmp_path)

    result = runner.invoke(app, ["status"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "default" in result.stdout
    assert "missing" in result.stdout.lower()
    assert "nlm-agy login --profile default" in result.stdout


def test_cli_status_reports_valid_named_profile_without_leaking_secrets(
    tmp_path: Path,
) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    secret_cookie = "SECRET_CLI_COOKIE_DO_NOT_PRINT"
    store.save_session(
        Session(
            profile="work",
            storage_state={"cookies": [{"name": "SID", "value": secret_cookie}]},
            updated_at=datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
        )
    )
    app = _build_test_app(tmp_path)

    result = runner.invoke(app, ["--profile", "work", "status"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "work" in result.stdout
    assert "valid" in result.stdout.lower()
    assert secret_cookie not in result.stdout


def test_cli_status_respects_env_var_and_reports_expired_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NLM_AGY_PROFILE", "research")
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    store.save_session(
        Session(
            profile="research",
            storage_state={"cookies": [{"name": "SID", "value": "expired-secret"}]},
        )
    )
    adapter = FakeNotebookAdapter(expired_profiles={"research"})
    app = _build_test_app(tmp_path, adapter=adapter)

    result = runner.invoke(app, ["status"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "research" in result.stdout
    assert "expired" in result.stdout.lower()
    assert "nlm-agy login --profile research" in result.stdout
    assert "expired-secret" not in result.stdout


def test_cli_help_lists_status_and_serve_commands(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)
    result = runner.invoke(app, ["--help"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "status" in result.stdout
    assert "serve" in result.stdout
