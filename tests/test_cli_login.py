"""Seam 2 tests: Public CLI interface for nlm-agy login."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.errors import BrowserLoginError
from nlm_agy.domain.fakes import FakeBrowserLoginAdapter, FakeNotebookAdapter
from nlm_agy.domain.models import Session
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore

runner = CliRunner()


def _build_login_test_app(
    tmp_path: Path,
    *,
    browser_login: FakeBrowserLoginAdapter | None = None,
    adapter: FakeNotebookAdapter | None = None,
) -> tuple[object, ProfileStore, FakeBrowserLoginAdapter]:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    fake_adapter = adapter or FakeNotebookAdapter()
    fake_login = browser_login or FakeBrowserLoginAdapter()

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=fake_adapter,
            browser_login=fake_login,
            default_profile=profile,
        )

    return create_cli_app(context_factory=context_factory), store, fake_login


def test_cli_login_default_profile_persists_isolated_session_with_strict_permissions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    secret_cookie = "SECRET_LOGIN_COOKIE_VALUE"
    fake_login = FakeBrowserLoginAdapter(
        storage_state={"cookies": [{"name": "SID", "value": secret_cookie}]}
    )
    app, store, _ = _build_login_test_app(tmp_path, browser_login=fake_login)

    result = runner.invoke(app, ["login"])  # type: ignore[arg-type]

    assert result.exit_code == 0
    assert "default" in result.stdout
    assert secret_cookie not in result.stdout

    session = store.load_session("default")
    assert session.storage_state == {"cookies": [{"name": "SID", "value": secret_cookie}]}

    profile_dir = store.profile_dir("default")
    browser_dir = store.browser_profile_dir("default")
    session_file = store.session_file_path("default")

    assert browser_dir.is_dir()
    assert stat.S_IMODE(profile_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(browser_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(session_file.stat().st_mode) == 0o600


def test_cli_login_profile_precedence_and_relogin_isolates_other_profiles(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NLM_AGY_PROFILE", "research")
    initial_login = FakeBrowserLoginAdapter(
        storage_state={"cookies": [{"name": "SID", "value": "old-work-cookie"}]}
    )
    app_initial, store, _ = _build_login_test_app(tmp_path, browser_login=initial_login)

    # First login to 'work' via --profile (overrides NLM_AGY_PROFILE='research')
    res_work_1 = runner.invoke(app_initial, ["login", "--profile", "work"])  # type: ignore[arg-type]
    assert res_work_1.exit_code == 0

    # Login to 'research' via NLM_AGY_PROFILE env var
    research_login = FakeBrowserLoginAdapter(
        storage_state={"cookies": [{"name": "SID", "value": "research-cookie"}]}
    )
    app_research, _, _ = _build_login_test_app(tmp_path, browser_login=research_login)
    res_research = runner.invoke(app_research, ["login"])  # type: ignore[arg-type]
    assert res_research.exit_code == 0

    # Re-login to 'work' with new session state
    relogin = FakeBrowserLoginAdapter(
        storage_state={"cookies": [{"name": "SID", "value": "new-work-cookie"}]}
    )
    app_relogin, _, _ = _build_login_test_app(tmp_path, browser_login=relogin)
    res_work_2 = runner.invoke(app_relogin, ["--profile", "work", "login"])  # type: ignore[arg-type]
    assert res_work_2.exit_code == 0

    assert store.load_session("work").storage_state == {
        "cookies": [{"name": "SID", "value": "new-work-cookie"}]
    }
    assert store.load_session("research").storage_state == {
        "cookies": [{"name": "SID", "value": "research-cookie"}]
    }
    assert stat.S_IMODE(store.session_file_path("work").stat().st_mode) == 0o600
    assert store.browser_profile_dir("work") != store.browser_profile_dir("research")
    assert relogin.calls == [("work", store.browser_profile_dir("work"))]


def test_cli_login_failure_surfaces_structured_error_without_overwriting_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    store.save_session(
        Session(
            profile="work",
            storage_state={"cookies": [{"name": "SID", "value": "keep-existing"}]},
        )
    )
    failing_login = FakeBrowserLoginAdapter(
        error=BrowserLoginError(
            "Browser window was closed before sign-in completed.",
            remediation="Run `nlm-agy login --profile work` and complete Google sign-in.",
        )
    )
    app, _, _ = _build_login_test_app(tmp_path, browser_login=failing_login)

    result = runner.invoke(app, ["login", "--profile", "work"])  # type: ignore[arg-type]

    assert result.exit_code != 0
    combined = result.stdout + result.stderr
    assert "BROWSER_LOGIN_FAILED" in combined
    assert "nlm-agy login --profile work" in combined
    assert store.load_session("work").storage_state == {
        "cookies": [{"name": "SID", "value": "keep-existing"}]
    }

