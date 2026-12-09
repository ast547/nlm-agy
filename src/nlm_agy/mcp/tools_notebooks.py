"""Notebook MCP tool registrations."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from nlm_agy.domain.errors import DomainError
from nlm_agy.services.context import AppContext
from nlm_agy.services.notebooks import NotebookService


def register_notebook_tools(server: MCPServer, ctx: AppContext) -> None:
    """Register notebook_list, notebook_get, notebook_create, and notebook_ask tools."""
    service = NotebookService(ctx)

    @server.tool(
        name="notebook_list",
        description=(
            "List available NotebookLM Notebooks with concise metadata and optional "
            "title filtering."
        ),
    )
    async def notebook_list(
        query: str | None = None,
        limit: int | None = None,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Return available Notebooks matching optional query and limit."""
        try:
            notebooks = await service.list_notebooks(query=query, limit=limit, profile=profile)
            return {
                "notebooks": [nb.model_dump(mode="json", exclude_none=True) for nb in notebooks],
                "count": len(notebooks),
            }
        except DomainError as exc:
            return exc.to_dict()

    @server.tool(
        name="notebook_get",
        description=(
            "Inspect a Notebook by ID, returning its metadata, current Sources, "
            "Studio Artifacts, and Generation Jobs."
        ),
    )
    async def notebook_get(
        notebook_id: str,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Return detailed Notebook view or structured NOT_FOUND/SESSION_* error."""
        try:
            detail = await service.get_notebook(notebook_id, profile=profile)
            return detail.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()

    @server.tool(
        name="notebook_create",
        description="Create a new NotebookLM Notebook with the given title.",
    )
    async def notebook_create(
        title: str,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Create a Notebook and return its identifier and metadata."""
        try:
            notebook = await service.create_notebook(title, profile=profile)
            return notebook.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()

    @server.tool(
        name="notebook_ask",
        description=(
            "Ask a question against a Notebook and receive a Grounded Answer with "
            "structured Citations, optional conversation_id follow-up, and optional "
            "source_ids scoping."
        ),
    )
    async def notebook_ask(
        notebook_id: str,
        question: str,
        conversation_id: str | None = None,
        source_ids: list[str] | None = None,
        profile: str | None = None,
    ) -> dict[str, Any]:
        """Query a Notebook and return a Grounded Answer with Citations."""
        try:
            answer = await service.ask_notebook(
                notebook_id,
                question,
                conversation_id=conversation_id,
                source_ids=source_ids,
                profile=profile,
            )
            return answer.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()
