"""CLI `status` command registration."""

from __future__ import annotations

import asyncio

import typer

from nlm_agy.cli.state import get_app_context
from nlm_agy.services.session import SessionService


def register_status_command(app: typer.Typer) -> None:
    """Register the `nlm-agy status` command."""

    @app.command("status")
    def status_cmd(
        ctx: typer.Context,
        profile: str | None = typer.Option(
            None,
            "--profile",
            "-p",
            help="Profile name to inspect (overrides NLM_AGY_PROFILE).",
        ),
    ) -> None:
        """Inspect active Profile readiness and Session health."""
        app_ctx = get_app_context(ctx, profile_override=profile)
        report = asyncio.run(SessionService(app_ctx).get_status())
        typer.echo(f"Profile: {report.profile}")
        typer.echo(f"State:   {report.state.value}")
        typer.echo(f"Ready:   {'yes' if report.ready else 'no'}")
        typer.echo(f"Message: {report.message}")
        if report.remediation:
            typer.echo(f"Action:  {report.remediation}")
