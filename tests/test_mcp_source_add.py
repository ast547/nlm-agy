"""Seam 1 tests: Public FastMCP/MCPServer interface for source_add."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.types import TextContent

from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import Session, SourceKind, SourceStatus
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


async def _setup_ready_notebook(
    tmp_path: Path,
    *,
    adapter: FakeNotebookAdapter | None = None,
    profile: str = "work",
) -> tuple[Any, FakeNotebookAdapter, str]:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    store.save_session(Session(profile=profile, storage_state={"cookies": []}))
    fake = adapter or FakeNotebookAdapter()
    session = store.load_session(profile)
    nb = await fake.create_notebook(session, "Research Notebook")
    ctx = AppContext(profile_store=store, adapter=fake, default_profile=profile)
    server = create_mcp_server(ctx)
    return server, fake, nb.id


async def test_source_add_registered_and_uploads_heterogeneous_batch(tmp_path: Path) -> None:
    server, fake, nb_id = await _setup_ready_notebook(tmp_path)

    tools = await server.list_tools()
    tool_names = [t.name for t in tools]
    assert "source_add" in tool_names
    assert not any("delete" in name for name in tool_names)

    local_file = tmp_path / "architecture.md"
    local_file.write_text("# Architecture\n\nAdapter seam details.\n", encoding="utf-8")

    result = await server.call_tool(
        "source_add",
        {
            "notebook_id": nb_id,
            "sources": [
                {"kind": "file", "file_path": str(local_file)},
                {"kind": "web_url", "url": "https://example.com/spec"},
                {"kind": "youtube_url", "url": "https://www.youtube.com/watch?v=abc123"},
                {"kind": "text", "title": "Meeting Notes", "content": "Decided on 9 MCP tools."},
            ],
        },
    )
    payload = _parse_tool_result(result)

    assert payload["notebook_id"] == nb_id
    assert payload["wait"] is True
    assert len(payload["succeeded"]) == 4
    assert payload["failed"] == []

    kinds = [item["source"]["kind"] for item in payload["succeeded"]]
    assert kinds == [
        SourceKind.FILE.value,
        SourceKind.WEB_URL.value,
        SourceKind.YOUTUBE_URL.value,
        SourceKind.TEXT.value,
    ]
    assert all(
        item["source"]["status"] == SourceStatus.READY.value for item in payload["succeeded"]
    )
    assert len(fake.sources[nb_id]) == 4


async def test_source_add_rejects_empty_batch_and_malformed_descriptors(tmp_path: Path) -> None:
    server, fake, nb_id = await _setup_ready_notebook(tmp_path)

    empty_res = _parse_tool_result(
        await server.call_tool("source_add", {"notebook_id": nb_id, "sources": []})
    )
    assert empty_res["error"] is True
    assert empty_res["code"] == "VALIDATION_ERROR"

    bad_kind = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {"notebook_id": nb_id, "sources": [{"kind": "ftp", "url": "ftp://example.com"}]},
        )
    )
    assert bad_kind["error"] is True
    assert bad_kind["code"] == "VALIDATION_ERROR"

    bad_text = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {"notebook_id": nb_id, "sources": [{"kind": "text", "title": "No Content"}]},
        )
    )
    assert bad_text["error"] is True
    assert bad_text["code"] == "VALIDATION_ERROR"

    bad_url = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {"notebook_id": nb_id, "sources": [{"kind": "web_url", "url": "not-a-url"}]},
        )
    )
    assert bad_url["error"] is True
    assert bad_url["code"] == "VALIDATION_ERROR"

    bad_timeout = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [{"kind": "text", "title": "T", "content": "C"}],
                "timeout_seconds": 0,
            },
        )
    )
    assert bad_timeout["error"] is True
    assert bad_timeout["code"] == "VALIDATION_ERROR"
    assert fake.sources[nb_id] == {}


async def test_source_add_fails_fast_on_missing_or_unreadable_local_files(tmp_path: Path) -> None:
    server, fake, nb_id = await _setup_ready_notebook(tmp_path)
    missing_file = tmp_path / "does-not-exist.pdf"

    missing_res = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [
                    {"kind": "web_url", "url": "https://example.com/valid"},
                    {"kind": "file", "file_path": str(missing_file)},
                ],
            },
        )
    )
    assert missing_res["error"] is True
    assert missing_res["code"] == "FILE_NOT_FOUND"
    # Upfront validation must fail before dispatching any adapter calls.
    assert fake.sources[nb_id] == {}

    subdir = tmp_path / "a_directory"
    subdir.mkdir()
    dir_res = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [{"kind": "file", "file_path": str(subdir)}],
            },
        )
    )
    assert dir_res["error"] is True
    assert dir_res["code"] == "FILE_NOT_READABLE"
    assert fake.sources[nb_id] == {}


async def test_source_add_waits_for_indexing_and_supports_wait_false(tmp_path: Path) -> None:
    fake = FakeNotebookAdapter(
        indexing_polls_by_target={"https://example.com/slow": 2},
    )
    server, fake, nb_id = await _setup_ready_notebook(tmp_path, adapter=fake)

    wait_true_res = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [{"kind": "web_url", "url": "https://example.com/slow"}],
                "wait": True,
                "timeout_seconds": 2.0,
            },
        )
    )
    assert len(wait_true_res["succeeded"]) == 1
    assert wait_true_res["succeeded"][0]["source"]["status"] == SourceStatus.READY.value
    assert wait_true_res["failed"] == []

    fake_no_wait = FakeNotebookAdapter(
        indexing_polls_by_target={"https://example.com/async": 5},
    )
    server2, fake2, nb_id2 = await _setup_ready_notebook(tmp_path, adapter=fake_no_wait)
    wait_false_res = _parse_tool_result(
        await server2.call_tool(
            "source_add",
            {
                "notebook_id": nb_id2,
                "sources": [{"kind": "web_url", "url": "https://example.com/async"}],
                "wait": False,
            },
        )
    )
    assert wait_false_res["wait"] is False
    assert len(wait_false_res["succeeded"]) == 1
    assert wait_false_res["succeeded"][0]["source"]["status"] == SourceStatus.INDEXING.value
    assert wait_false_res["failed"] == []


async def test_source_add_reports_indexing_timeout_without_losing_ready_items(
    tmp_path: Path,
) -> None:
    fake = FakeNotebookAdapter(
        indexing_polls_by_target={"https://example.com/stuck": -1},
    )
    server, fake, nb_id = await _setup_ready_notebook(tmp_path, adapter=fake)

    res = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [
                    {"kind": "text", "title": "Fast Note", "content": "Ready immediately."},
                    {"kind": "web_url", "url": "https://example.com/stuck"},
                ],
                "wait": True,
                "timeout_seconds": 0.08,
            },
        )
    )
    assert len(res["succeeded"]) == 1
    assert res["succeeded"][0]["source"]["title"] == "Fast Note"
    assert len(res["failed"]) == 1
    assert res["failed"][0]["index"] == 1
    assert res["failed"][0]["code"] == "INDEXING_TIMEOUT"


async def test_source_add_isolates_partial_batch_failures(tmp_path: Path) -> None:
    fake = FakeNotebookAdapter(
        failing_targets={"https://example.com/broken": "404 Not Found from upstream"},
        indexing_failed_targets={"https://example.com/unparseable"},
    )
    server, fake, nb_id = await _setup_ready_notebook(tmp_path, adapter=fake)

    local_file = tmp_path / "valid.txt"
    local_file.write_text("Valid content", encoding="utf-8")

    res = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": nb_id,
                "sources": [
                    {"kind": "file", "file_path": str(local_file)},
                    {"kind": "web_url", "url": "https://example.com/broken"},
                    {"kind": "web_url", "url": "https://example.com/unparseable"},
                    {"kind": "text", "title": "Good Note", "content": "Kept intact."},
                ],
            },
        )
    )

    assert [item["index"] for item in res["succeeded"]] == [0, 3]
    assert [item["index"] for item in res["failed"]] == [1, 2]
    assert "404 Not Found" in res["failed"][0]["reason"]
    assert res["failed"][1]["code"] == "SOURCE_INDEXING_FAILED"
    # Valid sources remain uploaded in the Notebook
    assert len(fake.sources[nb_id]) == 3  # 2 succeeded + 1 that failed indexing after upload


async def test_source_add_returns_structured_session_and_not_found_errors(
    tmp_path: Path,
) -> None:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter(), default_profile="work")
    server = create_mcp_server(ctx)

    missing_session = _parse_tool_result(
        await server.call_tool(
            "source_add",
            {
                "notebook_id": "nb-123",
                "sources": [{"kind": "text", "title": "T", "content": "C"}],
            },
        )
    )
    assert missing_session["error"] is True
    assert missing_session["code"] == "SESSION_MISSING"
    assert "nlm-agy login --profile work" in missing_session["remediation"]

    store.save_session(Session(profile="work", storage_state={"cookies": []}))
    expired_ctx = AppContext(
        profile_store=store,
        adapter=FakeNotebookAdapter(expired_profiles={"work"}),
        default_profile="work",
    )
    expired_server = create_mcp_server(expired_ctx)
    expired_res = _parse_tool_result(
        await expired_server.call_tool(
            "source_add",
            {
                "notebook_id": "nb-123",
                "sources": [{"kind": "text", "title": "T", "content": "C"}],
            },
        )
    )
    assert expired_res["error"] is True
    assert expired_res["code"] == "SESSION_EXPIRED"
    assert "nlm-agy login --profile work" in expired_res["remediation"]

    valid_server, _, _ = await _setup_ready_notebook(tmp_path / "valid")
    not_found_res = _parse_tool_result(
        await valid_server.call_tool(
            "source_add",
            {
                "notebook_id": "nb-nonexistent",
                "sources": [{"kind": "text", "title": "T", "content": "C"}],
            },
        )
    )
    assert not_found_res["error"] is True
    assert not_found_res["code"] == "NOT_FOUND"
