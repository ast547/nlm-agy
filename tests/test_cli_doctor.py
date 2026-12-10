"""Seam 2 tests: Public CLI interface for nlm-agy doctor diagnostics."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import Notebook, Session
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore

runner = CliRunner()


def _build_test_app(
    tmp_path: Path,
    *,
    adapter: FakeNotebookAdapter | None = None,
    browser_available: bool = True,
) -> object:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    if adapter is not None:
        fake_adapter = adapter
    else:
        fake_adapter = FakeNotebookAdapter()
        fake_adapter.notebooks["nb-1"] = Notebook(id="nb-1", title="Research", source_count=2)

    def browser_checker() -> tuple[bool, str, str | None]:
        if browser_available:
            return True, "Playwright Chromium is available.", None
        return (
            False,
            "Playwright Chromium browser is not installed.",
            "Run `uv run playwright install chromium`.",
        )

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=fake_adapter,
            default_profile=profile,
            browser_checker=browser_checker,
        )

    return create_cli_app(context_factory=context_factory)


def test_cli_doctor_all_checks_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    secret_cookie = "SECRET_DOCTOR_COOKIE"
    store.save_session(
        Session(
            profile="work",
            storage_state={"cookies": [{"name": "SID", "value": secret_cookie}]},
            updated_at=datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
        )
    )

    app = _build_test_app(tmp_path)
    install_res = runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]
    assert install_res.exit_code == 0

    result = runner.invoke(app, ["doctor", "--profile", "work"])  # type: ignore[arg-type]

    assert result.exit_code == 0, result.stdout + result.stderr
    assert "work" in result.stdout
    assert "PASS" in result.stdout
    assert "FAIL" not in result.stdout
    assert secret_cookie not in result.stdout


def test_cli_doctor_fails_when_session_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)

    app = _build_test_app(tmp_path)
    runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]

    result = runner.invoke(app, ["doctor"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert "[FAIL] Session file & permissions" in result.stdout
    assert "[FAIL] NotebookLM connectivity" in result.stdout
    assert "nlm-agy login --profile default" in result.stdout


def test_cli_doctor_fails_on_overly_permissive_session_permissions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    sfile = store.save_session(
        Session(
            profile="default",
            storage_state={"cookies": [{"name": "SID", "value": "secret"}]},
        )
    )
    os.chmod(sfile, 0o644)

    app = _build_test_app(tmp_path)
    runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]

    result = runner.invoke(app, ["doctor"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert "[FAIL] Session file & permissions" in result.stdout
    assert "0o644" in result.stdout
    assert "chmod 600" in result.stdout


def test_cli_doctor_fails_when_session_expired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    store.save_session(
        Session(
            profile="research",
            storage_state={"cookies": [{"name": "SID", "value": "expired-secret"}]},
        )
    )
    adapter = FakeNotebookAdapter(expired_profiles={"research"})
    app = _build_test_app(tmp_path, adapter=adapter)
    runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]

    result = runner.invoke(app, ["doctor", "--profile", "research"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert "[PASS] Session file & permissions" in result.stdout
    assert "[FAIL] NotebookLM connectivity" in result.stdout
    assert "nlm-agy login --profile research" in result.stdout
    assert "expired-secret" not in result.stdout


def test_cli_doctor_fails_when_playwright_browser_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    store.save_session(
        Session(
            profile="default",
            storage_state={"cookies": [{"name": "SID", "value": "ok"}]},
        )
    )
    app = _build_test_app(tmp_path, browser_available=False)
    runner.invoke(app, ["plugin", "install"])  # type: ignore[arg-type]

    result = runner.invoke(app, ["doctor"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert "[FAIL] Playwright browser" in result.stdout
    assert "playwright install chromium" in result.stdout


def test_cli_doctor_fails_when_plugin_not_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    store.save_session(
        Session(
            profile="default",
            storage_state={"cookies": [{"name": "SID", "value": "ok"}]},
        )
    )
    app = _build_test_app(tmp_path)

    result = runner.invoke(app, ["doctor"])  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert "[FAIL] Antigravity plugin" in result.stdout
    assert "nlm-agy plugin install" in result.stdout


async def test_doctor_default_playwright_check_runs_safely_inside_asyncio_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nlm_agy.services.doctor import DoctorService
    from nlm_agy.services.plugin import install_plugin

    plugins_dir = tmp_path / "antigravity-plugins"
    monkeypatch.setenv("NLM_AGY_PLUGINS_DIR", str(plugins_dir))
    install_plugin()

    store = ProfileStore(config_dir=tmp_path / "nlm-agy-config")
    store.save_session(
        Session(
            profile="default",
            storage_state={"cookies": [{"name": "SID", "value": "ok"}]},
        )
    )
    fake_adapter = FakeNotebookAdapter()
    ctx = AppContext(profile_store=store, adapter=fake_adapter, default_profile="default")

    report = await DoctorService(ctx).run()
    browser_check = next(c for c in report.checks if c.name == "Playwright browser")
    assert "Sync API inside the asyncio loop" not in browser_check.message
