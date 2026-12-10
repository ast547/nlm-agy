"""Session MCP tool registration."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from nlm_agy.domain.errors import DomainError
from nlm_agy.services.context import AppContext
from nlm_agy.services.session import SessionService


def register_session_tools(server: MCPServer, ctx: AppContext) -> None:
    """Register the session_status MCP tool."""
    service = SessionService(ctx)

    @server.tool(
        name="session_status",
        description=(
            "Check whether the active NotebookLM Profile has a valid Session "
            "without exposing secrets or launching a browser."
        ),
    )
    async def session_status(profile: str | None = None) -> dict[str, Any]:
        """Return readiness status for the active Profile, or structured SESSION_MISSING/EXPIRED."""
        try:
            report = await service.require_ready(profile)
            return report.model_dump(mode="json", exclude_none=True)
        except DomainError as exc:
            return exc.to_dict()
