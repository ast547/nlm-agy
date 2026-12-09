"""Source ingestion MCP tool registration."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from nlm_agy.domain.errors import DomainError
from nlm_agy.services.context import AppContext
from nlm_agy.services.sources import DEFAULT_WAIT_TIMEOUT_SECONDS, SourceService


def register_source_tools(server: MCPServer, ctx: AppContext) -> None:
    """Register the polymorphic source_add MCP tool."""
    service = SourceService(ctx)

    @server.tool(
        name="source_add",
        description=(
            "Upload a non-empty heterogeneous batch of Sources (file, web_url, youtube_url, "
            "or text with title) into a Notebook. Validates local files upfront, waits for "
            "indexing by default (wait=True), and reports isolated per-item succeeded/failed lists."
        ),
    )
    async def source_add(
        notebook_id: str,
        sources: list[dict[str, Any]],
        wait: bool = True,
        timeout_seconds: float = DEFAULT_WAIT_TIMEOUT_SECONDS,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Add a batch of typed Source descriptors to a Notebook."""
        try:
            result = await service.add_sources(
                notebook_id=notebook_id,
                raw_sources=sources,
                wait=wait,
                timeout_seconds=timeout_seconds,
                profile=profile,
            )
            return result.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()
