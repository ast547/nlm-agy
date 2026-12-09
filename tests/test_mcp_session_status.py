"""Seam 1 tests: Public FastMCP/MCPServer interface for session_status."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mcp.types import TextContent

from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import Session
from nlm_agy.mcp.server import create_mcp_server
from nlm_agy.services.context import AppContext
from nlm_agy.storage.profiles import ProfileStore


def _parse_tool_result(result: Any) -> dict[str, Any]:
    if getattr(result, "structuredContent", None) is not None:
        return dict(result.structuredContent)
    for item in result.content:
        if isinstance(item, TextContent):
            return dict(json.loads(item.text))
    raise AssertionError(f"Unable to parse tool result: {result!r}")


async def test_mcp_registers_session_status_and_no_delete_tools(tmp_path: Path) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter())
    server = create_mcp_server(ctx)

    tools = await server.list_tools()
    tool_names = [t.name for t in tools]

    assert "session_status" in tool_names
    assert not any("delete" in name for name in tool_names)


async def test_session_status_reports_valid_session_without_leaking_secrets(
    tmp_path: Path,
) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    secret_cookie = "SECRET_SID_VALUE_DO_NOT_LEAK_12345"
    store.save_session(
        Session(
            profile="work",
            storage_state={"cookies": [{"name": "SID", "value": secret_cookie}]},
            updated_at=datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
        )
    )
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter(), default_profile="work")
    server = create_mcp_server(ctx)

    result = await server.call_tool("session_status", {})
    payload = _parse_tool_result(result)

    assert payload["profile"] == "work"
    assert payload["state"] == "valid"
    assert payload["ready"] is True
    assert secret_cookie not in json.dumps(payload)


async def test_session_status_returns_structured_session_missing_error(
    tmp_path: Path,
) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter(), default_profile="research")
    server = create_mcp_server(ctx)

    result = await server.call_tool("session_status", {})
    payload = _parse_tool_result(result)

    assert payload["error"] is True
    assert payload["code"] == "SESSION_MISSING"
    assert "nlm-agy login --profile research" in payload["remediation"]


async def test_session_status_returns_structured_session_expired_error(
    tmp_path: Path,
) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    secret_cookie = "EXPIRED_SECRET_COOKIE_999"
    store.save_session(
        Session(
            profile="work",
            storage_state={"cookies": [{"name": "SID", "value": secret_cookie}]},
        )
    )
    adapter = FakeNotebookAdapter(expired_profiles={"work"})
    ctx = AppContext(profile_store=store, adapter=adapter, default_profile="work")
    server = create_mcp_server(ctx)

    result = await server.call_tool("session_status", {})
    payload = _parse_tool_result(result)

    assert payload["error"] is True
    assert payload["code"] == "SESSION_EXPIRED"
    assert "nlm-agy login --profile work" in payload["remediation"]
    assert secret_cookie not in json.dumps(payload)
