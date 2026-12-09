"""Seam 1 tests: Public FastMCP/MCPServer interface for Notebook tools and Grounded Q&A."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.types import TextContent

from nlm_agy.domain.fakes import FakeNotebookAdapter
from nlm_agy.domain.models import (
    ArtifactKind,
    GenerationJob,
    JobStatus,
    Notebook,
    Session,
    Source,
    SourceKind,
    SourceStatus,
    StudioArtifact,
)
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


def _seed_valid_session(tmp_path: Path, profile: str = "default") -> ProfileStore:
    store = ProfileStore(config_dir=tmp_path / "nlm-agy")
    store.save_session(
        Session(profile=profile, storage_state={"cookies": [{"name": "SID", "value": "ok"}]})
    )
    return store


async def test_notebook_list_returns_concise_metadata_and_supports_filtering(
    tmp_path: Path,
) -> None:
    store = _seed_valid_session(tmp_path)
    adapter = FakeNotebookAdapter()
    adapter.notebooks["nb-1"] = Notebook(id="nb-1", title="MCP Architecture Notes", source_count=3)
    adapter.notebooks["nb-2"] = Notebook(id="nb-2", title="Cooking Recipes", source_count=1)
    adapter.notebooks["nb-3"] = Notebook(id="nb-3", title="MCP Security Review", source_count=5)
    ctx = AppContext(profile_store=store, adapter=adapter)
    server = create_mcp_server(ctx)

    all_result = _parse_tool_result(await server.call_tool("notebook_list", {}))
    assert all_result["count"] == 3
    assert [n["id"] for n in all_result["notebooks"]] == ["nb-1", "nb-2", "nb-3"]
    assert all_result["notebooks"][0]["title"] == "MCP Architecture Notes"
    assert all_result["notebooks"][0]["source_count"] == 3

    filtered = _parse_tool_result(await server.call_tool("notebook_list", {"query": "mcp"}))
    assert filtered["count"] == 2
    assert [n["id"] for n in filtered["notebooks"]] == ["nb-1", "nb-3"]

    limited = _parse_tool_result(
        await server.call_tool("notebook_list", {"query": "mcp", "limit": 1})
    )
    assert limited["count"] == 1
    assert [n["id"] for n in limited["notebooks"]] == ["nb-1"]


async def test_notebook_get_returns_detail_with_sources_artifacts_and_jobs(
    tmp_path: Path,
) -> None:
    store = _seed_valid_session(tmp_path)
    adapter = FakeNotebookAdapter()
    adapter.notebooks["nb-1"] = Notebook(id="nb-1", title="Design Docs", source_count=1)
    adapter.sources["nb-1"] = {
        "src-1": Source(
            id="src-1",
            notebook_id="nb-1",
            title="ADR 0001",
            kind=SourceKind.FILE,
            status=SourceStatus.READY,
        )
    }
    artifact = StudioArtifact(
        id="art-1",
        notebook_id="nb-1",
        kind=ArtifactKind.VIDEO,
        title="Video Overview",
        extension="mp4",
    )
    adapter.artifacts["nb-1"] = {"art-1": artifact}
    adapter.jobs["nb-1"] = {
        "job-1": GenerationJob(
            job_id="job-1",
            notebook_id="nb-1",
            kind=ArtifactKind.VIDEO,
            status=JobStatus.COMPLETED,
            artifact=artifact,
        )
    }
    ctx = AppContext(profile_store=store, adapter=adapter)
    server = create_mcp_server(ctx)

    detail = _parse_tool_result(await server.call_tool("notebook_get", {"notebook_id": "nb-1"}))
    assert detail["notebook"]["id"] == "nb-1"
    assert detail["notebook"]["title"] == "Design Docs"
    assert [s["id"] for s in detail["sources"]] == ["src-1"]
    assert [a["id"] for a in detail["artifacts"]] == ["art-1"]
    assert [j["job_id"] for j in detail["jobs"]] == ["job-1"]

    missing = _parse_tool_result(
        await server.call_tool("notebook_get", {"notebook_id": "nb-unknown"})
    )
    assert missing["error"] is True
    assert missing["code"] == "NOT_FOUND"
    assert missing["details"]["entity"] == "Notebook"
    assert missing["details"]["id"] == "nb-unknown"


async def test_notebook_create_persists_notebook_and_validates_title(tmp_path: Path) -> None:
    store = _seed_valid_session(tmp_path)
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter())
    server = create_mcp_server(ctx)

    created = _parse_tool_result(
        await server.call_tool("notebook_create", {"title": "  Research Sprint  "})
    )
    assert created["id"].startswith("nb-")
    assert created["title"] == "Research Sprint"
    assert created["source_count"] == 0

    fetched = _parse_tool_result(
        await server.call_tool("notebook_get", {"notebook_id": created["id"]})
    )
    assert fetched["notebook"]["title"] == "Research Sprint"

    blank = _parse_tool_result(await server.call_tool("notebook_create", {"title": "   "}))
    assert blank["error"] is True
    assert blank["code"] == "VALIDATION_ERROR"


async def test_notebook_ask_returns_grounded_answer_citations_and_supports_followup_and_scoping(
    tmp_path: Path,
) -> None:
    store = _seed_valid_session(tmp_path)
    adapter = FakeNotebookAdapter()
    adapter.notebooks["nb-1"] = Notebook(id="nb-1", title="Systems Spec", source_count=2)
    adapter.sources["nb-1"] = {
        "src-1": Source(
            id="src-1",
            notebook_id="nb-1",
            title="Primary Spec",
            kind=SourceKind.FILE,
            status=SourceStatus.READY,
        ),
        "src-2": Source(
            id="src-2",
            notebook_id="nb-1",
            title="Secondary Notes",
            kind=SourceKind.TEXT,
            status=SourceStatus.READY,
        ),
    }
    ctx = AppContext(profile_store=store, adapter=adapter)
    server = create_mcp_server(ctx)

    turn1 = _parse_tool_result(
        await server.call_tool(
            "notebook_ask",
            {"notebook_id": "nb-1", "question": "What are the core constraints?"},
        )
    )
    assert turn1["notebook_id"] == "nb-1"
    assert turn1["question"] == "What are the core constraints?"
    assert "Grounded answer" in turn1["answer"]
    assert turn1["conversation_id"].startswith("conv-")
    assert {c["source_id"] for c in turn1["citations"]} == {"src-1", "src-2"}

    turn2 = _parse_tool_result(
        await server.call_tool(
            "notebook_ask",
            {
                "notebook_id": "nb-1",
                "question": "Expand on constraint 1",
                "conversation_id": turn1["conversation_id"],
                "source_ids": ["src-2"],
            },
        )
    )
    assert turn2["conversation_id"] == turn1["conversation_id"]
    assert [c["source_id"] for c in turn2["citations"]] == ["src-2"]
    assert turn2["citations"][0]["source_title"] == "Secondary Notes"

    missing_nb = _parse_tool_result(
        await server.call_tool(
            "notebook_ask",
            {"notebook_id": "nb-missing", "question": "Hello?"},
        )
    )
    assert missing_nb["error"] is True
    assert missing_nb["code"] == "NOT_FOUND"


async def test_all_notebook_tools_return_session_missing_and_expired_errors(
    tmp_path: Path,
) -> None:
    calls: list[tuple[str, dict[str, Any]]] = [
        ("notebook_list", {}),
        ("notebook_get", {"notebook_id": "nb-1"}),
        ("notebook_create", {"title": "New Notebook"}),
        ("notebook_ask", {"notebook_id": "nb-1", "question": "Why?"}),
    ]

    # Missing session
    missing_store = ProfileStore(config_dir=tmp_path / "missing")
    missing_server = create_mcp_server(
        AppContext(
            profile_store=missing_store,
            adapter=FakeNotebookAdapter(),
            default_profile="research",
        )
    )
    for tool_name, args in calls:
        payload = _parse_tool_result(await missing_server.call_tool(tool_name, args))
        assert payload["error"] is True
        assert payload["code"] == "SESSION_MISSING"
        assert "nlm-agy login --profile research" in payload["remediation"]

    # Expired session
    expired_store = _seed_valid_session(tmp_path / "expired-cfg", profile="work")
    expired_server = create_mcp_server(
        AppContext(
            profile_store=expired_store,
            adapter=FakeNotebookAdapter(expired_profiles={"work"}),
            default_profile="work",
        )
    )
    for tool_name, args in calls:
        payload = _parse_tool_result(await expired_server.call_tool(tool_name, args))
        assert payload["error"] is True
        assert payload["code"] == "SESSION_EXPIRED"
        assert "nlm-agy login --profile work" in payload["remediation"]
