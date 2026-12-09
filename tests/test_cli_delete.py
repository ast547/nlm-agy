"""Seam 2 tests: Public CLI interface for human-only nlm-agy delete commands."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nlm_agy.cli.app import create_cli_app
from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import Session, SourceDescriptor, SourceKind
from nlm_agy.mcp.server import create_mcp_server
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore

runner = CliRunner()


def _seed_session(store: ProfileStore, profile: str = "default") -> Session:
    session = Session(
        profile=profile,
        storage_state={"cookies": [{"name": "SID", "value": f"cookie-{profile}"}]},
    )
    store.save_session(session)
    return session


def _build_delete_test_app(
    tmp_path: Path,
    *,
    adapter: FakeNotebookAdapter | None = None,
) -> tuple[object, ProfileStore, FakeNotebookAdapter]:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    fake_adapter = adapter or FakeNotebookAdapter()

    def context_factory(profile: str | None) -> AppContext:
        return AppContext(
            profile_store=store,
            adapter=fake_adapter,
            default_profile=profile,
        )

    return create_cli_app(context_factory=context_factory), store, fake_adapter


def test_cli_delete_notebook_requires_confirmation_and_deletes_with_yes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    app, store, adapter = _build_delete_test_app(tmp_path)
    session = _seed_session(store, "default")
    nb = asyncio.run(adapter.create_notebook(session, "Research Notebook"))

    # Declining interactive confirmation aborts without deleting
    aborted = runner.invoke(app, ["delete", "notebook", nb.id], input="n\n")  # type: ignore[arg-type]
    assert aborted.exit_code != 0
    assert nb.id in adapter.notebooks

    # Passing --yes deletes the notebook
    confirmed = runner.invoke(app, ["delete", "notebook", nb.id, "--yes"])  # type: ignore[arg-type]
    assert confirmed.exit_code == 0
    assert nb.id in confirmed.stdout
    assert nb.id not in adapter.notebooks


def test_cli_delete_source_with_confirmation_and_profile_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NLM_AGY_PROFILE", "research")
    app, store, adapter = _build_delete_test_app(tmp_path)
    work_session = _seed_session(store, "work")
    nb = asyncio.run(adapter.create_notebook(work_session, "Work Notebook"))
    src = asyncio.run(
        adapter.add_source(
            work_session,
            nb.id,
            SourceDescriptor(kind=SourceKind.TEXT, title="Notes", content="hello"),
        )
    )

    # Interactive 'y' confirmation with --profile work (overrides NLM_AGY_PROFILE)
    res = runner.invoke(
        app,  # type: ignore[arg-type]
        ["delete", "source", nb.id, src.id, "--profile", "work"],
        input="y\n",
    )
    assert res.exit_code == 0
    assert src.id in res.stdout
    assert src.id not in adapter.sources[nb.id]


def test_cli_delete_surfaces_structured_errors_for_missing_expired_and_not_found(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("NLM_AGY_PROFILE", raising=False)
    adapter = FakeNotebookAdapter(expired_profiles={"stale"})
    app, store, _ = _build_delete_test_app(tmp_path, adapter=adapter)

    # 1. Missing session
    missing_res = runner.invoke(app, ["delete", "notebook", "nb-123", "--yes"])  # type: ignore[arg-type]
    assert missing_res.exit_code != 0
    missing_out = missing_res.stdout + missing_res.stderr
    assert "SESSION_MISSING" in missing_out
    assert "nlm-agy login --profile default" in missing_out

    # 2. Expired session
    _seed_session(store, "stale")
    expired_res = runner.invoke(
        app,  # type: ignore[arg-type]
        ["delete", "notebook", "nb-123", "--profile", "stale", "--yes"],
    )
    assert expired_res.exit_code != 0
    expired_out = expired_res.stdout + expired_res.stderr
    assert "SESSION_EXPIRED" in expired_out
    assert "nlm-agy login --profile stale" in expired_out

    # 3. Target notebook / source not found
    valid_session = _seed_session(store, "work")
    nb = asyncio.run(adapter.create_notebook(valid_session, "Existing"))
    not_found_nb = runner.invoke(
        app,  # type: ignore[arg-type]
        ["delete", "notebook", "nb-missing", "--profile", "work", "--yes"],
    )
    assert not_found_nb.exit_code != 0
    assert "NOT_FOUND" in (not_found_nb.stdout + not_found_nb.stderr)

    not_found_src = runner.invoke(
        app,  # type: ignore[arg-type]
        ["delete", "source", nb.id, "src-missing", "--profile", "work", "--yes"],
    )
    assert not_found_src.exit_code != 0
    assert "NOT_FOUND" in (not_found_src.stdout + not_found_src.stderr)


async def test_mcp_server_exposes_zero_delete_tools(tmp_path: Path) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter())
    server = create_mcp_server(ctx)

    tools = await server.list_tools()
    tool_names = [t.name for t in tools]
    assert not any("delete" in name.lower() for name in tool_names)

