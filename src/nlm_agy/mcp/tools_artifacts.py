"""Studio Artifacts MCP tool registration (artifact_start, artifact_status, artifact_download)."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from nlm_agy.domain.errors import DomainError
from nlm_agy.services.artifacts import ArtifactService
from nlm_agy.services.context import AppContext


def register_artifact_tools(server: MCPServer, ctx: AppContext) -> None:
    """Register the 3 non-blocking Studio Artifact MCP tools."""
    service = ArtifactService(ctx)

    @server.tool(
        name="artifact_start",
        description=(
            "Start creating any of the 9 Studio Artifact kinds (video, audio, report, mind_map, "
            "slide_deck, infographic, quiz, flashcards, data_table) without blocking on "
            "completion. Returns a Generation Job handle immediately."
        ),
    )
    async def artifact_start(
        notebook_id: str,
        kind: str,
        instructions: str | None = None,
        language: str | None = None,
        source_ids: list[str] | None = None,
        options: dict[str, Any] | None = None,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Start an asynchronous Studio Artifact Generation Job."""
        try:
            job = await service.start(
                notebook_id,
                kind,
                instructions=instructions,
                language=language,
                source_ids=source_ids,
                options=options,
                profile=profile,
            )
            return job.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()

    @server.tool(
        name="artifact_status",
        description=(
            "Poll the current status (in_progress, completed, failed) of a Studio Artifact "
            "Generation Job, including artifact metadata and any failure details."
        ),
    )
    async def artifact_status(
        notebook_id: str,
        job_id: str,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Return current Generation Job state and artifact metadata."""
        try:
            job = await service.status(notebook_id, job_id, profile=profile)
            return job.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()

    @server.tool(
        name="artifact_download",
        description=(
            "Download a completed Studio Artifact to an explicit output_path or the default "
            "workspace path (artifacts/notebooklm/<notebook_slug>/<kind>-<artifact_id>.<ext>). "
            "Refuses to overwrite an existing file unless overwrite=True."
        ),
    )
    async def artifact_download(
        notebook_id: str,
        artifact_id: str,
        output_path: str | None = None,
        overwrite: bool = False,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Download a completed Studio Artifact to the local workspace."""
        try:
            result = await service.download(
                notebook_id,
                artifact_id,
                output_path=output_path,
                overwrite=overwrite,
                profile=profile,
            )
            return result.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()
