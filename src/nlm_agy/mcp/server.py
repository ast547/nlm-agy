"""MCPServer factory and modular tool registration."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from nlm_agy.mcp.tools_artifacts import register_artifact_tools
from nlm_agy.mcp.tools_notebooks import register_notebook_tools
from nlm_agy.mcp.tools_session import register_session_tools
from nlm_agy.mcp.tools_sources import register_source_tools
from nlm_agy.services.context import AppContext


def create_mcp_server(ctx: AppContext) -> MCPServer:
    """Create and configure the non-destructive nlm-agy MCPServer."""
    server = MCPServer(
        name="nlm-agy",
        instructions=(
            "Non-destructive Google NotebookLM MCP server. "
            "If any tool returns SESSION_MISSING or SESSION_EXPIRED, instruct the user "
            "to run the exact `nlm-agy login --profile <name>` command in their terminal."
        ),
    )
    register_session_tools(server, ctx)
    register_notebook_tools(server, ctx)
    register_source_tools(server, ctx)
    register_artifact_tools(server, ctx)
    return server
