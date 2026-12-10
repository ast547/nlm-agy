"""CLI `serve` command registration for launching the Stdio MCP server."""

from __future__ import annotations

import typer

from nlm_agy.cli.state import get_app_context
from nlm_agy.mcp.server import create_mcp_server


def register_serve_command(app: typer.Typer) -> None:
    """Register the `nlm-agy serve` command."""

    @app.command("serve")
    def serve_cmd(
        ctx: typer.Context,
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name for the MCP server (overrides NLM_AGY_PROFILE).",
        ),
    ) -> None:
        """Launch the nlm-agy Stdio MCP server."""
        app_ctx = get_app_context(ctx, profile_override=profile)
        server = create_mcp_server(app_ctx)
        server.run(transport="stdio")
