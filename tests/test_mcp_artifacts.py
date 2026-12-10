"""Seam 1 tests: Public FastMCP/MCPServer interface for Studio Artifacts lifecycle."""

from __future__ import annotations

import json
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


def _make_ready_context(
    tmp_path: Path,
    *,
    adapter: FakeNotebookAdapter | None = None,
    profile: str = "default",
) -> tuple[AppContext, FakeNotebookAdapter]:
    store = ProfileStore(config_dir=tmp_path / "config")
    store.save_session(
        Session(profile=profile, storage_state={"cookies": [{"name": "SID", "value": "ok"}]})
    )
    fake = adapter or FakeNotebookAdapter()
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    ctx = AppContext(
        profile_store=store,
        adapter=fake,
        default_profile=profile,
        workspace_dir=workspace,
    )
    return ctx, fake


async def test_mcp_registers_artifact_tools_and_no_delete_tools(tmp_path: Path) -> None:
    ctx, _ = _make_ready_context(tmp_path)
    server = create_mcp_server(ctx)

    tools = await server.list_tools()
    tool_names = {t.name for t in tools}

    assert {"artifact_start", "artifact_status", "artifact_download"}.issubset(tool_names)
    assert not any("delete" in name for name in tool_names)


async def test_artifact_tools_return_session_missing_without_session(tmp_path: Path) -> None:
    store = ProfileStore(config_dir=tmp_path / "config")
    ctx = AppContext(profile_store=store, adapter=FakeNotebookAdapter(), default_profile="work")
    server = create_mcp_server(ctx)

    result = await server.call_tool(
        "artifact_start",
        {"notebook_id": "nb-1", "kind": "video"},
    )
    payload = _parse_tool_result(result)

    assert payload["error"] is True
    assert payload["code"] == "SESSION_MISSING"
    assert "nlm-agy login --profile work" in payload["remediation"]


async def test_artifact_start_video_custom_style_and_no_hardcoded_language(tmp_path: Path) -> None:
    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "Architecture Notes")
    server = create_mcp_server(ctx)

    result = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "instructions": "Explain the core architecture",
            "options": {
                "format": "cinematic",
                "style": "custom",
                "custom_style_prompt": "Minimalist blueprint aesthetic with warm lighting",
            },
        },
    )
    payload = _parse_tool_result(result)

    assert payload["notebook_id"] == nb.id
    assert payload["kind"] == "video"
    assert payload["status"] == "in_progress"
    assert payload["job_id"]
    assert payload["artifact"]["kind"] == "video"
    assert payload["artifact"]["extension"] == "mp4"
    assert fake.start_calls[-1]["language"] is None


async def test_artifact_start_video_rejects_invalid_options_and_custom_prompt_rules(
    tmp_path: Path,
) -> None:
    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "Video Rules")
    server = create_mcp_server(ctx)

    # style="custom" without custom_style_prompt
    res_missing = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "options": {"format": "explainer", "style": "custom"},
        },
    )
    assert _parse_tool_result(res_missing)["code"] == "VALIDATION_ERROR"

    # style="custom" with whitespace-only custom_style_prompt
    res_blank = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "options": {"format": "brief", "style": "custom", "custom_style_prompt": "   "},
        },
    )
    assert _parse_tool_result(res_blank)["code"] == "VALIDATION_ERROR"

    # style!="custom" with custom_style_prompt
    res_extra = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "options": {
                "format": "short",
                "style": "anime",
                "custom_style_prompt": "Should not be allowed",
            },
        },
    )
    assert _parse_tool_result(res_extra)["code"] == "VALIDATION_ERROR"

    # invalid format
    res_bad_fmt = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "options": {"format": "feature_film", "style": "classic"},
        },
    )
    assert _parse_tool_result(res_bad_fmt)["code"] == "VALIDATION_ERROR"

    # invalid style
    res_bad_style = await server.call_tool(
        "artifact_start",
        {
            "notebook_id": nb.id,
            "kind": "video",
            "options": {"format": "explainer", "style": "noir"},
        },
    )
    assert _parse_tool_result(res_bad_style)["code"] == "VALIDATION_ERROR"


async def test_artifact_start_supports_all_nine_kinds_and_validates_typed_options(
    tmp_path: Path,
) -> None:
    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "All Kinds")
    server = create_mcp_server(ctx)

    cases: list[tuple[str, dict[str, Any] | None, str | None, str]] = [
        ("video", {"format": "short", "style": "whiteboard"}, "ru", "mp4"),
        ("audio", {"format": "deep_dive", "length": "long"}, "ru", "m4a"),
        ("report", {"format": "study_guide"}, None, "md"),
        ("mind_map", None, None, "json"),
        ("slide_deck", {"format": "presenter_slides", "length": "short"}, "en", "pdf"),
        (
            "infographic",
            {"orientation": "landscape", "detail_level": "detailed", "style": "bento_grid"},
            None,
            "png",
        ),
        ("quiz", {"quantity": "more", "difficulty": "hard"}, None, "json"),
        ("flashcards", {"quantity": "fewer", "difficulty": "easy"}, None, "json"),
        ("data_table", {}, None, "csv"),
    ]

    for kind, options, language, expected_ext in cases:
        args: dict[str, Any] = {"notebook_id": nb.id, "kind": kind}
        if options is not None:
            args["options"] = options
        if language is not None:
            args["language"] = language

        result = await server.call_tool("artifact_start", args)
        payload = _parse_tool_result(result)

        assert payload["kind"] == kind
        assert payload["status"] == "in_progress"
        assert payload["artifact"]["extension"] == expected_ext
        assert fake.start_calls[-1]["language"] == language

    # Invalid kind
    bad_kind = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "podcast"},
    )
    assert _parse_tool_result(bad_kind)["code"] == "VALIDATION_ERROR"

    # Invalid option for audio
    bad_audio = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "audio", "options": {"format": "cinematic"}},
    )
    assert _parse_tool_result(bad_audio)["code"] == "VALIDATION_ERROR"

    # Unknown option key for mind_map
    bad_mindmap = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "mind_map", "options": {"unexpected": True}},
    )
    assert _parse_tool_result(bad_mindmap)["code"] == "VALIDATION_ERROR"


async def test_artifact_status_reports_progress_completion_and_failure(tmp_path: Path) -> None:
    from nlm_agy.domain.models import JobStatus

    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "Status Lifecycle")
    server = create_mcp_server(ctx)

    start_res = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "video", "options": {"format": "explainer"}},
    )
    job_id = _parse_tool_result(start_res)["job_id"]

    # 1. in_progress
    res_progress = await server.call_tool(
        "artifact_status",
        {"notebook_id": nb.id, "job_id": job_id},
    )
    p1 = _parse_tool_result(res_progress)
    assert p1["status"] == "in_progress"
    assert p1["artifact"]["kind"] == "video"

    # 2. completed
    fake.jobs[nb.id][job_id].status = JobStatus.COMPLETED
    res_done = await server.call_tool(
        "artifact_status",
        {"notebook_id": nb.id, "job_id": job_id},
    )
    p2 = _parse_tool_result(res_done)
    assert p2["status"] == "completed"
    assert p2["artifact"]["id"]

    # 3. failed with error detail
    fake.jobs[nb.id][job_id].status = JobStatus.FAILED
    fake.jobs[nb.id][job_id].error = "Source content insufficient for video overview"
    res_fail = await server.call_tool(
        "artifact_status",
        {"notebook_id": nb.id, "job_id": job_id},
    )
    p3 = _parse_tool_result(res_fail)
    assert p3["status"] == "failed"
    assert p3["error"] == "Source content insufficient for video overview"

    # 4. unknown job returns NOT_FOUND
    res_missing = await server.call_tool(
        "artifact_status",
        {"notebook_id": nb.id, "job_id": "job-does-not-exist"},
    )
    assert _parse_tool_result(res_missing)["code"] == "NOT_FOUND"


async def test_artifact_download_default_path_and_overwrite_guard(tmp_path: Path) -> None:
    from nlm_agy.domain.models import JobStatus

    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "System Design 2026!")
    server = create_mcp_server(ctx)

    start_res = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "video", "options": {"format": "brief"}},
    )
    started = _parse_tool_result(start_res)
    job_id = started["job_id"]
    artifact_id = started["artifact"]["id"]

    # Attempting download while still in_progress fails cleanly
    not_ready_res = await server.call_tool(
        "artifact_download",
        {"notebook_id": nb.id, "artifact_id": artifact_id},
    )
    assert _parse_tool_result(not_ready_res)["code"] == "ARTIFACT_NOT_READY"

    # Complete job and set known bytes
    video_bytes = b"MP4-BINARY-PAYLOAD-123456"
    fake.artifact_bytes[artifact_id] = video_bytes
    fake.jobs[nb.id][job_id].status = JobStatus.COMPLETED

    # Download to default workspace path
    dl_res = await server.call_tool(
        "artifact_download",
        {"notebook_id": nb.id, "artifact_id": artifact_id},
    )
    dl_payload = _parse_tool_result(dl_res)

    expected_path = (
        (tmp_path / "workspace")
        / "artifacts"
        / "notebooklm"
        / "system-design-2026"
        / f"video-{artifact_id}.mp4"
    ).resolve()

    assert dl_payload["artifact_id"] == artifact_id
    assert dl_payload["notebook_id"] == nb.id
    assert dl_payload["kind"] == "video"
    assert dl_payload["path"] == str(expected_path)
    assert dl_payload["size_bytes"] == len(video_bytes)
    assert expected_path.exists()
    assert expected_path.read_bytes() == video_bytes

    # Overwrite guard refuses when overwrite=False (default)
    expected_path.write_bytes(b"ORIGINAL-SENTINEL")
    refused_res = await server.call_tool(
        "artifact_download",
        {"notebook_id": nb.id, "artifact_id": artifact_id},
    )
    refused_payload = _parse_tool_result(refused_res)
    assert refused_payload["error"] is True
    assert refused_payload["code"] == "FILE_EXISTS"
    assert expected_path.read_bytes() == b"ORIGINAL-SENTINEL"

    # Overwrite=True replaces existing file
    overwrite_res = await server.call_tool(
        "artifact_download",
        {"notebook_id": nb.id, "artifact_id": artifact_id, "overwrite": True},
    )
    overwrite_payload = _parse_tool_result(overwrite_res)
    assert overwrite_payload["size_bytes"] == len(video_bytes)
    assert expected_path.read_bytes() == video_bytes


async def test_artifact_download_explicit_output_path_creates_parents(tmp_path: Path) -> None:
    from nlm_agy.domain.models import JobStatus

    ctx, fake = _make_ready_context(tmp_path)
    nb = await fake.create_notebook(ctx.load_active_session(), "Explicit Output")
    server = create_mcp_server(ctx)

    start_res = await server.call_tool(
        "artifact_start",
        {"notebook_id": nb.id, "kind": "report", "options": {"format": "briefing_doc"}},
    )
    started = _parse_tool_result(start_res)
    job_id = started["job_id"]
    artifact_id = started["artifact"]["id"]

    report_bytes = b"# Executive Briefing\n\nAll systems nominal."
    fake.artifact_bytes[artifact_id] = report_bytes
    fake.jobs[nb.id][job_id].status = JobStatus.COMPLETED

    custom_rel_path = "docs/exports/briefing.md"
    dl_res = await server.call_tool(
        "artifact_download",
        {
            "notebook_id": nb.id,
            "artifact_id": artifact_id,
            "output_path": custom_rel_path,
        },
    )
    dl_payload = _parse_tool_result(dl_res)

    expected = ((tmp_path / "workspace") / custom_rel_path).resolve()
    assert dl_payload["path"] == str(expected)
    assert dl_payload["kind"] == "report"
    assert dl_payload["size_bytes"] == len(report_bytes)
    assert expected.read_bytes() == report_bytes
